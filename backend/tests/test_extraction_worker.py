from types import SimpleNamespace

from app.workers import extraction_worker


class _DeadConnectionSession:
    """A session whose connection is gone: rollback() and close() both raise, like pyodbc 08S01."""

    def __init__(self, log):
        self.log = log

    def rollback(self):
        self.log.append("rollback")
        raise RuntimeError("08S01 connection forcibly closed")

    def close(self):
        self.log.append("close")
        raise RuntimeError("08S01 connection forcibly closed")


def test_worker_loop_survives_close_and_rollback_errors(monkeypatch):
    log: list[str] = []
    calls = {"claim": 0}

    def claim(session, settings):
        calls["claim"] += 1
        if calls["claim"] >= 4:
            extraction_worker._stop.set()  # enough iterations: let the loop end normally
            return None
        if calls["claim"] == 1:
            raise RuntimeError("08S01 connection forcibly closed")  # error path: rollback raises too
        return None  # idle path: close raises

    settings = SimpleNamespace(extraction_provider="fake", worker_poll_seconds=0)
    monkeypatch.setattr(extraction_worker, "get_settings", lambda: settings)
    monkeypatch.setattr(extraction_worker, "get_session_factory", lambda: lambda: _DeadConnectionSession(log))
    monkeypatch.setattr(extraction_worker, "claim_pending_job", claim)
    extraction_worker._stop.clear()
    try:
        extraction_worker.worker_loop()  # returns only when _stop is set; an escaped exception fails the test
    finally:
        extraction_worker._stop.clear()

    assert calls["claim"] == 4  # kept polling after every failure
    assert log.count("rollback") == 1
    assert log.count("close") == 4  # every session closed, including the idle ones before waiting


def test_health_reports_worker_state(client):
    body = client.get("/api/health").json()
    assert body["worker_alive"] is False  # the worker is not started in tests
    assert "worker_enabled" in body
