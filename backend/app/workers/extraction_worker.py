from __future__ import annotations

import logging
import threading
import time

from app.config import get_settings
from app.database.session import get_session_factory
from app.services.extraction.pipeline import run_extraction
from app.services.po_service import claim_pending_job

logger = logging.getLogger(__name__)

_stop = threading.Event()
_thread: threading.Thread | None = None


def _close_quietly(session) -> None:
    """Close a session without letting a dead connection end the worker.

    When SQL Server drops the connection (e.g. it restarted), close() rolls back on the dead
    connection and pyodbc raises 08S01. The session is unusable either way; the next iteration
    opens a new one from the pool.
    """
    try:
        session.close()
    except Exception as exc:  # noqa: BLE001 - must never escape the worker loop
        logger.warning("Extraction worker could not close its database session: %s", exc)


def _rollback_quietly(session) -> None:
    try:
        session.rollback()
    except Exception as exc:  # noqa: BLE001 - must never escape the worker loop
        logger.warning("Extraction worker could not roll back its database session: %s", exc)


def _run_once(factory, settings) -> bool:
    """One poll: claim and extract a pending PO. Returns True if a PO was handled."""
    session = factory()
    try:
        po_id = claim_pending_job(session, settings)
        if po_id is None:
            return False
        from app.models.llm_call import LlmCall

        prior_calls = session.query(LlmCall).filter(LlmCall.po_request_id == po_id).count()
        call_type = "reextract" if prior_calls else "extract"
        logger.info("Extracting PO %s (%s)", po_id, call_type)
        run_extraction(session, po_id, call_type=call_type)
        return True
    except Exception:
        _rollback_quietly(session)
        raise
    finally:
        # Also closes before the idle wait, so no connection sits in an open transaction while polling.
        _close_quietly(session)


def worker_loop() -> None:
    settings = get_settings()
    factory = get_session_factory()
    logger.info("Extraction worker started provider=%s", settings.extraction_provider)
    while not _stop.is_set():
        try:
            handled = _run_once(factory, settings)
        except Exception:  # noqa: BLE001 - one bad iteration must not end the thread
            logger.exception("Extraction worker iteration failed")
            handled = False
        if not handled:
            _stop.wait(settings.worker_poll_seconds)
    logger.info("Extraction worker stopped")


def start_worker() -> None:
    global _thread
    settings = get_settings()
    if not settings.worker_enabled:
        logger.info("Extraction worker disabled")
        return
    if _thread is not None and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=worker_loop, name="extraction-worker", daemon=True)
    _thread.start()


def stop_worker() -> None:
    _stop.set()
    if _thread is not None:
        _thread.join(timeout=5)


def worker_alive() -> bool:
    return _thread is not None and _thread.is_alive()


def recover_stale_jobs() -> int:
    """Stale pending jobs are claimed by the normal worker loop using HEARTBEAT_STALE_SECONDS."""
    time.sleep(0)
    return 0
