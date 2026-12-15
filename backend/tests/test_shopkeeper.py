from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.exceptions import AppError, ConflictError
from app.models.erp_write_audit import ErpWriteAudit
from app.schemas.po import LineItemIn, PoUpdate
from app.services.extraction.fake import FakeExtractionProvider
from app.services.extraction.pipeline import run_extraction
from app.services.po_service import confirm_reviewed, create_from_upload, get_po, save_draft, to_summary
from app.services.shopkeeper.fake import FakeShopKeeper
from app.services.shopkeeper.types import PriceQuote
from app.services.shopkeeper.writer import (
    acknowledge_credit_hold,
    acknowledge_duplicate,
    check_matrix_price,
    create_job_for_line,
    delete_shopkeeper_job,
    lookup_customers,
    lookup_parts,
    lookup_prices,
    reset_erp,
    resolve_customer,
    resolve_part,
    set_cert_required,
    skip_line,
    suggest_price,
    unskip_line,
)
from tests.helpers import make_text_pdf, pdf_upload


def _extracted_po(db, settings, **line_updates):
    po = create_from_upload(db, filename="po.pdf", content_type="application/pdf", pdf_bytes=make_text_pdf())
    run_extraction(db, po.id, provider=FakeExtractionProvider(), settings=settings)
    po = get_po(db, po.id)
    line = po.line_items[0]
    for key, value in line_updates.items():
        setattr(line, key, value)
    db.add(line)
    db.commit()
    db.refresh(po)
    return po


def _ready_line(db, settings, customer="BAYADV", part="SUB-BEC-12352-0016", rev="A", fake=None):
    po = _extracted_po(db, settings)
    line = po.line_items[0]
    resolve_customer(db, po, line, customer, True, fake)
    resolve_part(db, po, line, part, rev, fake)
    po = confirm_reviewed(db, po)
    return po, po.line_items[0]


def test_customer_lookup_excludes_ship_to_and_requires_reviewer_choice():
    fake = FakeShopKeeper()
    result = lookup_customers("Bay Advanced", fake)
    numbers = [row["customer_number"] for row in result["matches"]]
    assert numbers == ["BAYADV"]
    assert result["exact_one"] is True
    assert "BAYADV-S" not in numbers


def test_customer_lookup_matches_starts_with():
    fake = FakeShopKeeper()
    by_name = lookup_customers("Bay", fake)
    assert [row["customer_number"] for row in by_name["matches"]] == ["BAYADV"]
    by_number = lookup_customers("COR", fake)
    assert [row["customer_number"] for row in by_number["matches"]] == ["CORTEC"]
    assert lookup_customers("Advanced", fake)["matches"] == []


def _matrix(fake, *rows):
    """Replace part 101's (SUB-BEC-12352-0016 rev A) price matrix with (qty, price, expires) rows."""
    fake.matrix_prices = [
        {"id": 500 + index, "pm_linkid": 101, "qty": qty, "price": Decimal(price), "expires": expires}
        for index, (qty, price, expires) in enumerate(rows)
    ]


def test_expired_matrix_is_reported_and_autofill_falls_back_to_job_price():
    fake = FakeShopKeeper()
    yesterday = date.today() - timedelta(days=1)
    last_month = date.today() - timedelta(days=30)
    _matrix(fake, (1, "10.00", last_month), (10, "8.50", yesterday))

    quotes = lookup_prices("BAYADV", "SUB-BEC-12352-0016", "A", 5, fake)
    matrix = [quote for quote in quotes if quote.source == "matrix"]
    assert [(quote.quantity, quote.expired) for quote in matrix] == [(1, True), (10, True)]

    suggestion = suggest_price("BAYADV", "SUB-BEC-12352-0016", "A", 5, fake)
    assert suggestion.source == "history"
    assert suggestion.job_number == "199101"
    assert suggestion.matrix_expired_date == yesterday  # the latest expiry: when the matrix ran out


def test_larger_break_used_because_smaller_break_expired_is_flagged():
    fake = FakeShopKeeper()
    expired_on = date.today() - timedelta(days=3)
    _matrix(fake, (1, "10.00", None), (5, "9.00", expired_on), (10, "8.50", None))

    flagged = suggest_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, fake)
    assert (flagged.source, flagged.quantity, str(flagged.unit_price)) == ("matrix", 10, "8.50")
    assert (flagged.expired_break_qty, flagged.expired_break_date) == (5, expired_on)

    for qty in (1, 12):  # the 1 break applies, or above every break: nothing expired would have applied
        quote = suggest_price("BAYADV", "SUB-BEC-12352-0016", "A", qty, fake)
        assert quote.expired_break_qty is None

    listed = [q for q in lookup_prices("BAYADV", "SUB-BEC-12352-0016", "A", None, fake) if q.source == "matrix"]
    assert [(q.quantity, q.expired) for q in listed] == [(1, False), (10, False), (5, True)]  # expired last


def test_line_price_differing_from_matrix_is_reported():
    fake = FakeShopKeeper()
    _matrix(fake, (1, "10.00", None), (10, "8.50", None))
    differs = check_matrix_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, "$9.50", fake)
    assert differs == {
        "line_price": Decimal("9.50"),
        "matrix_price": Decimal("8.50"),
        "qty_break": 10,
        "expires": None,
    }
    assert check_matrix_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, "$8.50", fake) is None
    assert check_matrix_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, "", fake) is None
    fake.matrix_prices = []
    assert check_matrix_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, "$9.50", fake) is None  # no matrix at all


def test_price_check_reports_a_fully_expired_matrix():
    fake = FakeShopKeeper()
    yesterday = date.today() - timedelta(days=1)
    _matrix(fake, (1, "10.00", date.today() - timedelta(days=40)), (10, "8.50", yesterday))
    # Reported whether or not the line has a price yet; the latest expiry is when the matrix ran out.
    assert check_matrix_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, "$9.50", fake) == {
        "line_price": Decimal("9.50"),
        "matrix_expired_date": yesterday,
    }
    assert check_matrix_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, "", fake)["matrix_expired_date"] == yesterday
    # One current row is enough: no expired warning.
    _matrix(fake, (1, "10.00", None), (10, "8.50", yesterday))
    assert check_matrix_price("BAYADV", "SUB-BEC-12352-0016", "A", 3, "$10.00", fake) is None


def test_job_history_for_all_customers():
    fake = FakeShopKeeper()
    fake.price_history.append(
        PriceQuote(source="history", unit_price=Decimal("7.77"), job_number="300555",
                   order_date=date(2026, 3, 1), note="ACME SUB-BEC-12352-0016 A")
    )

    def jobs(**kwargs):
        quotes = lookup_prices(kwargs.pop("customer"), "SUB-BEC-12352-0016", "A", None, fake, **kwargs)
        return {q.job_number: q.customer for q in quotes if q.source == "history"}

    assert "300555" not in jobs(customer="BAYADV")
    everyone = jobs(customer="BAYADV", all_customers=True)
    assert everyone["300555"] == "ACME"
    assert everyone["199101"] == "BAYADV"

    # No customer: job history only (contract and proposal prices need a customer).
    no_customer = lookup_prices("", "SUB-BEC-12352-0016", "A", None, fake, all_customers=True)
    assert {q.source for q in no_customer} == {"matrix", "history"}
    assert "300555" in {q.job_number for q in no_customer}
    # Autofill still uses only this customer's jobs.
    assert suggest_price("ACME", "SUB-BEC-12352-0016", "A", 5, fake).source == "matrix"


def test_price_lookup_route_needs_customer_or_all_customers(client):
    params = {"part_number": "SUB-BEC-12352-0016", "part_revision": "A"}
    missing = client.get("/api/shopkeeper/prices", params=params)
    assert missing.status_code == 422
    assert missing.json()["detail"] == "Choose a customer, or tick All customers."
    everyone = client.get("/api/shopkeeper/prices", params={**params, "all_customers": "true"})
    assert everyone.status_code == 200
    assert all(q["customer"] for q in everyone.json()["quotes"] if q["source"] == "history")


def test_part_lookup_ignores_revision():
    fake = FakeShopKeeper()
    for rev in (None, "B", "Z"):
        matches = lookup_parts("MULTI-REV", rev, fake)["matches"]
        assert [row["part_revision"] for row in matches] == ["B", "A"]  # every rev, newest first
    assert lookup_parts("DEAD-PART", "A", fake)["matches"] == []


def test_price_lookup_covers_every_revision():
    fake = FakeShopKeeper()
    fake.price_history += [
        PriceQuote(source="history", unit_price=Decimal("3.00"), job_number="300001",
                   order_date=date(2026, 1, 1), note="CORTEC MULTI-REV A"),
        PriceQuote(source="history", unit_price=Decimal("4.00"), job_number="300002",
                   order_date=date(2026, 2, 1), note="CORTEC MULTI-REV B"),
    ]
    fake.matrix_prices += [
        {"id": 900, "pm_linkid": 103, "qty": 1, "price": Decimal("5.00"), "expires": None},
        {"id": 901, "pm_linkid": 104, "qty": 1, "price": Decimal("6.00"), "expires": None},
    ]

    def summary(rev):
        return [(q.source, q.part_revision, str(q.unit_price)) for q in lookup_prices("CORTEC", "MULTI-REV", rev, None, fake)]

    history = [("history", "B", "4.00"), ("history", "A", "3.00")]
    # History from both revs whatever rev is asked for; the matrix is the asked rev's, else the newest rev's.
    assert summary("A") == [("matrix", "A", "5.00"), *history]
    assert summary("") == [("matrix", "B", "6.00"), *history]
    assert summary("C") == [("matrix", "B", "6.00"), *history]


def test_part_lookup_matches_starts_with():
    fake = FakeShopKeeper()
    prefix = lookup_parts("SUB", None, fake)
    assert [row["part_number"] for row in prefix["matches"]] == ["SUB-BEC-12352-0016"]
    assert lookup_parts("BEC", None, fake)["matches"] == []
    assert fake.get_part("SUB", "A") is None
    assert fake.get_part("SUB-BEC-12352-0016", "A") is not None


def test_inactive_customer_cannot_be_resolved(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _extracted_po(db, settings)
    with pytest.raises(AppError, match="inactive"):
        resolve_customer(db, po, po.line_items[0], "OLDCO", True, fake)


def test_credit_hold_blocks_ready_until_acknowledged(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _extracted_po(db, settings)
    line = po.line_items[0]
    resolve_customer(db, po, line, "HOLDCO", True, fake)
    resolve_part(db, po, line, "SUB-BEC-12352-0016", "A", fake)
    po = confirm_reviewed(db, po)
    line = po.line_items[0]
    assert line.customer_credit_hold is True
    assert line.erp_status == "pending"
    with pytest.raises(AppError, match="credit hold"):
        create_job_for_line(db, po, line, fake)
    acknowledge_credit_hold(line, po, True)
    assert line.erp_status == "ready"


def test_duplicate_matches_customer_po_and_part_not_line(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _extracted_po(db, settings)
    po.po_number = "PO-4501"
    line = po.line_items[0]
    line_id = line.id
    line.line_number = 99
    db.add(po)
    db.commit()
    db.refresh(line)
    resolve_customer(db, po, line, "BAYADV", True, fake)
    assert line.duplicate_job_numbers == []
    resolve_part(db, po, line, "SUB-BEC-12352-0016", "A", fake)
    assert line.duplicate_job_numbers == ["199101"]
    po = confirm_reviewed(db, po)
    line = next(item for item in po.line_items if item.id == line_id)
    assert line.erp_status == "pending"
    with pytest.raises(AppError, match="customer, PO, and part"):
        create_job_for_line(db, po, line, fake)
    acknowledge_duplicate(line, po, True)
    assert line.erp_status == "ready"

    other_part = _extracted_po(db, settings)
    other_part.po_number = "PO-4501"
    other_line = other_part.line_items[0]
    resolve_customer(db, other_part, other_line, "BAYADV", True, fake)
    resolve_part(db, other_part, other_line, "4022.656.2799", "A", fake)
    assert other_line.duplicate_job_numbers == ["199102"]

    other_customer = _extracted_po(db, settings)
    other_customer.po_number = "PO-4501"
    cortec_line = other_customer.line_items[0]
    resolve_customer(db, other_customer, cortec_line, "CORTEC", True, fake)
    resolve_part(db, other_customer, cortec_line, "SUB-BEC-12352-0016", "A", fake)
    assert cortec_line.duplicate_job_numbers == []


def test_write_time_checks_do_not_write(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    line.quantity = Decimal("2.5")
    db.add(line)
    db.commit()
    with pytest.raises(AppError, match="positive integer"):
        create_job_for_line(db, po, line, fake)
    assert fake.jobs == []
    assert line.erp_status == "failed"
    assert line.erp_job_number is None


def test_create_job_writes_reviewed_price_and_customer_tax(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, customer="CORTEC", fake=fake)
    line = create_job_for_line(db, po, line, fake)
    db.commit()
    assert line.erp_status == "created"
    assert line.erp_job_number == "200001"
    assert fake.last_payload is not None
    assert fake.last_payload.unit_price == Decimal(str(line.unit_price))
    assert fake.last_payload.customer_code == "CORTEC"
    assert fake.last_payload.taxable is False
    assert fake.last_payload.tax_code == "NT"
    assert fake.last_payload.cert_required is False
    assert fake.last_payload.part_description == "Test housing"
    assert fake.last_payload.unit == "Each"
    audits = db.query(ErpWriteAudit).filter_by(line_item_id=line.id).all()
    assert {row.action for row in audits} >= {"attempt", "create_job"}


def test_taxable_customer_uses_customer_tax_code(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, customer="TAXCO", fake=fake)
    create_job_for_line(db, po, line, fake)
    assert fake.last_payload is not None
    assert fake.last_payload.taxable is True
    assert fake.last_payload.tax_code == "CA"
    assert fake.last_payload.cert_required is False


def test_cert_default_from_customer_is_written_to_job(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, customer="BAYADV", fake=fake)
    assert line.cert_required is True
    create_job_for_line(db, po, line, fake)
    assert fake.last_payload is not None
    assert fake.last_payload.cert_required is True


def test_cert_override_is_written_instead_of_customer_default(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, customer="CORTEC", fake=fake)
    assert line.cert_required is False
    set_cert_required(po, line, True)
    db.commit()
    db.refresh(line)
    create_job_for_line(db, po, line, fake)
    assert fake.last_payload is not None
    assert fake.last_payload.cert_required is True


def test_cert_all_lines_skips_created_jobs(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, _ = _ready_line(db, settings, customer="CORTEC", fake=fake)
    for line in po.line_items:
        if not line.resolved_part_number:
            resolve_part(db, po, line, "SUB-BEC-12352-0016", "A", fake)
    db.commit()
    db.refresh(po)
    create_job_for_line(db, po, po.line_items[0], fake)
    db.commit()
    db.refresh(po)
    set_cert_required(po, po.line_items[1], True, apply_to_all=True)
    db.commit()
    db.refresh(po)
    assert po.line_items[0].cert_required is False
    assert po.line_items[1].cert_required is True


def test_created_line_rejects_second_create(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    create_job_for_line(db, po, line, fake)
    db.commit()
    with pytest.raises(ConflictError, match="already created"):
        create_job_for_line(db, po, line, fake)
    assert fake.jobs == [("PO-1001", "1", "200001")]


def test_crash_after_commit_recovers_existing_job(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    _shopkeeper_has_job(fake, "200099", po.po_number, "1", line.resolved_customer_code, line.resolved_part_number)
    line.erp_status = "creating"
    db.add(line)
    db.commit()
    line = create_job_for_line(db, po, line, fake)
    db.commit()
    assert line.erp_status == "created"
    assert line.erp_job_number == "200099"
    assert fake.jobs == []  # nothing new was written
    assert db.query(ErpWriteAudit).filter_by(action="recover").count() == 1


def _shopkeeper_has_job(fake, job_number, po_number, po_line, customer, part):
    from app.services.shopkeeper.types import ShopKeeperJobRow

    fake.job_records.append(
        ShopKeeperJobRow(
            job_number=job_number, po_number=po_number, po_line=po_line, customer_code=customer,
            customer_name=None, part_number=part, part_revision="A", description=None, quantity=1,
            status="", order_date=date.today(), cert_required=False, shipper_number=None,
        )
    )


def test_failed_check_never_borrows_another_customers_job(db, settings):
    """Customers can reuse PO numbers. A create stopped by a check must not adopt another customer's job."""
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, customer="HOLDCO", fake=fake)  # credit hold, not acknowledged
    _shopkeeper_has_job(fake, "200077", po.po_number, "1", "BAYADV", line.resolved_part_number)
    with pytest.raises(AppError, match="credit hold"):
        create_job_for_line(db, po, line, fake)
    assert line.erp_status != "created" and line.erp_job_number is None
    # Trying again after the failed check still does not adopt it.
    with pytest.raises(AppError, match="credit hold"):
        create_job_for_line(db, po, line, fake)
    assert line.erp_job_number is None


def test_second_copy_of_a_po_warns_instead_of_taking_the_first_copys_job(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po_a, line_a = _ready_line(db, settings, fake=fake)
    po_b, line_b = _ready_line(db, settings, fake=fake)
    assert line_b.erp_status == "ready"  # no job existed yet when copy B was checked
    create_job_for_line(db, po_a, line_a, fake)
    db.commit()
    with pytest.raises(AppError, match="Create anyway"):
        create_job_for_line(db, po_b, line_b, fake)
    assert line_b.erp_job_number is None
    assert line_b.duplicate_job_numbers == [line_a.erp_job_number]
    assert line_b.erp_status == "pending"  # waiting for Create anyway / Skip, not "failed"
    assert line_b.erp_failure_reason is None
    db.commit()
    acknowledge_duplicate(line_b, po_b, True)
    db.commit()
    create_job_for_line(db, po_b, line_b, fake)
    assert line_b.erp_job_number not in {None, line_a.erp_job_number}


def test_recovery_ignores_a_job_another_app_line_already_owns(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po_a, line_a = _ready_line(db, settings, fake=fake)
    create_job_for_line(db, po_a, line_a, fake)
    db.commit()
    po_b, line_b = _ready_line(db, settings, fake=fake)
    acknowledge_duplicate(line_b, po_b, True)
    line_b.erp_status = "creating"  # as if copy B's create was cut off
    db.commit()
    create_job_for_line(db, po_b, line_b, fake)
    assert line_b.erp_job_number not in {None, line_a.erp_job_number}  # wrote its own job


def test_same_part_twice_on_one_po_is_not_a_duplicate(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, _ = _ready_line(db, settings, customer="CORTEC", fake=fake)
    for line in po.line_items:
        if not line.resolved_part_number:
            resolve_part(db, po, line, "SUB-BEC-12352-0016", "A", fake)
    db.commit()
    db.refresh(po)
    first, second = po.line_items[0], po.line_items[1]
    create_job_for_line(db, po, first, fake)
    db.commit()
    create_job_for_line(db, po, second, fake)
    assert second.duplicate_job_numbers == []
    assert second.erp_job_number not in {None, first.erp_job_number}


def test_fail_after_commit_recovers_on_same_request(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    fake.fail_after_commit = True
    line = create_job_for_line(db, po, line, fake)
    assert line.erp_status == "created"
    assert line.erp_job_number == "200001"


def test_step_failure_rolls_back_and_consumes_reserved_number(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    fake.fail_step = "jobship"
    with pytest.raises(AppError, match="jobship"):
        create_job_for_line(db, po, line, fake)
    assert line.erp_status == "failed"
    assert fake.jobs == []
    assert fake.reserved_numbers == ["200001"]
    fake.fail_step = None
    line.erp_status = "ready"
    line = create_job_for_line(db, po, line, fake)
    assert line.erp_job_number == "200002"


def test_mismatched_database_stops_before_write(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    fake.database_name = "SkData"
    with pytest.raises(AppError, match="expected SkData_Test"):
        create_job_for_line(db, po, line, fake)
    assert fake.jobs == []
    assert line.erp_status == "ready"


def test_unconfirmed_po_cannot_create_job(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _extracted_po(db, settings)
    line = po.line_items[0]
    resolve_customer(db, po, line, "BAYADV", True, fake)
    resolve_part(db, po, line, "SUB-BEC-12352-0016", "A", fake)
    assert line.erp_status == "pending"
    with pytest.raises(ConflictError, match="confirmed"):
        create_job_for_line(db, po, line, fake)


def test_skip_and_admin_reset(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    skip_line(db, po, line, "Not needed")
    db.commit()
    db.refresh(line)
    assert line.erp_status == "skipped"
    with pytest.raises(ConflictError, match="skipped"):
        create_job_for_line(db, po, line, fake)
    unskip_line(db, po, line)
    assert line.erp_status == "ready"
    assert line.erp_failure_reason is None
    with pytest.raises(ConflictError, match="Only skipped"):
        unskip_line(db, po, line)
    db.commit()
    created = create_job_for_line(db, po, line, fake)
    assert created.erp_status == "created"
    line.erp_status = "created"
    line.erp_job_number = "200001"
    reset_erp(db, po, line, "Deleted in ShopKeeper")
    assert line.erp_status == "ready"
    assert line.erp_job_number is None
    assert fake.get_job_page("200001") is not None


def test_delete_shopkeeper_job_removes_job_and_clears_line(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    line = create_job_for_line(db, po, line, fake)
    job = line.erp_job_number
    assert job
    deleted = delete_shopkeeper_job(db, job, fake)
    db.commit()
    db.refresh(line)
    assert deleted is not None
    assert line.erp_status == "ready"
    assert line.erp_job_number is None
    assert fake.get_job_page(job) is None
    assert ("Jobs", job, "AUTO", "Delete Job") in fake.lock_info
    audits = db.query(ErpWriteAudit).filter_by(line_item_id=line.id, action="delete_job").all()
    assert any(row.status == "success" for row in audits)


def test_delete_job_already_deleted_in_shopkeeper_clears_line(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    line = create_job_for_line(db, po, line, fake)
    job = line.erp_job_number
    fake.delete_job(job)  # someone deleted it in ShopKeeper itself
    deleted = delete_shopkeeper_job(db, job, fake)
    db.commit()
    db.refresh(line)
    assert deleted is not None
    assert line.erp_status == "ready"
    assert line.erp_job_number is None
    audit = db.query(ErpWriteAudit).filter_by(line_item_id=line.id, action="delete_job").one()
    assert audit.status == "success" and "already gone" in audit.error_message
    # A job number no app line knows about still reports "not found".
    with pytest.raises(AppError, match="not found"):
        delete_shopkeeper_job(db, "999999", fake)


def test_delete_job_on_shipper_asks_then_unlinks(db, settings):
    fake = FakeShopKeeper.reset_shared()
    from app.exceptions import JOB_ON_SHIPPER
    from app.services.shopkeeper.writer import create_shipper_for_po

    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    po = create_shipper_for_po(db, po, fake, prepared_by="CR")
    line, other = po.line_items[0], po.line_items[1]
    job, ship = line.erp_job_number, po.shipper_number
    with pytest.raises(AppError, match=f"on shipper {ship}") as refused:
        delete_shopkeeper_job(db, job, fake)
    assert refused.value.code == JOB_ON_SHIPPER and refused.value.status_code == 409
    db.refresh(line)
    assert line.erp_status == "created" and fake.get_job_page(job) is not None
    assert not db.query(ErpWriteAudit).filter_by(line_item_id=line.id, action="delete_job").count()

    delete_shopkeeper_job(db, job, fake, unlink_shipper=True)
    db.commit()
    db.refresh(line)
    assert line.erp_status == "ready" and line.erp_job_number is None and line.erp_shipper_number is None
    assert fake.get_job_page(job) is None
    ship_jobs = dict(fake.shippers)[ship]
    assert job not in ship_jobs and other.erp_job_number in ship_jobs  # the shipper and its other jobs stay
    assert fake.job_to_ship[other.erp_job_number] == ship


def test_empty_shipper_is_not_listed(db, settings):
    fake = FakeShopKeeper.reset_shared()
    from app.services.shopkeeper.writer import create_shipper_for_po

    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    po = create_shipper_for_po(db, po, fake, prepared_by="CR")
    ship = po.shipper_number
    listed = lambda: [row.shipper_number for row in fake.list_shippers(page_size=100)[0]]  # noqa: E731
    assert ship in listed()
    for line in list(po.line_items):
        delete_shopkeeper_job(db, line.erp_job_number, fake, unlink_shipper=True)
    assert ship not in listed()
    assert fake.list_shippers(page_size=100)[1] == len(listed())


def test_delete_job_ignores_other_shopkeeper_records(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    line = create_job_for_line(db, po, line, fake)
    job = line.erp_job_number
    fake.mark_traveler_printed(job)
    fake.locked_jobs.add(job)
    fake.kitted_qty[job] = 2
    fake.po_line_jobs.add(job)
    fake.serial_jobs.add(job)
    fake.op_children.update(row.id for row in fake.job_ops.get(job, []) if row.id is not None)
    delete_shopkeeper_job(db, job, fake)
    db.commit()
    db.refresh(line)
    assert fake.get_job_page(job) is None
    assert line.erp_status == "ready"


def test_delete_job_on_shipper_via_api(client, db, settings):
    fake = FakeShopKeeper.reset_shared()
    from app.services.shopkeeper.writer import create_shipper_for_po

    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    po = create_shipper_for_po(db, po, fake, prepared_by="CR")
    db.commit()
    line_id, job = po.line_items[0].id, po.line_items[0].erp_job_number
    url = f"/api/po/{po.id}/lines/{line_id}/delete-shopkeeper-job"
    refused = client.post(url)
    assert refused.status_code == 409 and refused.json()["code"] == "job_on_shipper"
    deleted = client.post(url, params={"unlink_shipper": "true"})
    assert deleted.status_code == 200
    assert fake.get_job_page(job) is None


def test_lookup_and_create_via_api(client, db, settings):
    upload = client.post("/api/upload", files=pdf_upload("po.pdf", make_text_pdf()))
    po_id = upload.json()["id"]
    run_extraction(db, po_id, provider=FakeExtractionProvider(), settings=settings)
    detail = client.get(f"/api/po/{po_id}").json()
    line_id = detail["line_items"][0]["id"]

    customers = client.get("/api/shopkeeper/customers", params={"q": "Bay"})
    assert customers.status_code == 200
    assert [row["customer_number"] for row in customers.json()["matches"]] == ["BAYADV"]

    parts = client.get("/api/shopkeeper/parts", params={"part_number": "MULTI-REV"})
    assert parts.status_code == 200
    assert parts.json()["exact_one"] is False

    resolved = client.post(
        f"/api/po/{po_id}/lines/{line_id}/resolve-customer",
        json={"customer_number": "BAYADV", "apply_to_all_lines": True},
    )
    assert resolved.status_code == 200
    resolved = client.post(
        f"/api/po/{po_id}/lines/{line_id}/resolve-part",
        json={"part_number": "SUB-BEC-12352-0016", "part_revision": "A"},
    )
    assert resolved.status_code == 200

    confirm = client.post(
        f"/api/po/{po_id}/review",
        json={
            "action": "confirm",
            "po": {
                "po_number": detail["po_number"],
                "customer_name": detail["customer_name"],
                "order_date": detail["order_date"],
                "requested_ship_date": detail["requested_ship_date"],
                "buyer_contact": detail["buyer_contact"],
                "buyer_notes": detail["buyer_notes"],
                "bill_to": detail["bill_to"],
                "ship_to": detail["ship_to"],
                "line_items": detail["line_items"],
            },
        },
    )
    assert confirm.status_code == 200
    assert confirm.json()["line_items"][0]["erp_status"] == "ready"

    created = client.post(f"/api/po/{po_id}/lines/{line_id}/create-job")
    assert created.status_code == 200
    body = created.json()
    assert body["printed"] is True
    assert body["po"]["line_items"][0]["erp_status"] == "created"
    assert body["po"]["line_items"][0]["erp_job_number"] == "200001"

    again = client.post(f"/api/po/{po_id}/lines/{line_id}/create-job")
    assert again.status_code == 409


def test_delete_shopkeeper_job_via_api(client, db, settings):
    upload = client.post("/api/upload", files=pdf_upload("po.pdf", make_text_pdf()))
    po_id = upload.json()["id"]
    run_extraction(db, po_id, provider=FakeExtractionProvider(), settings=settings)
    detail = client.get(f"/api/po/{po_id}").json()
    line_id = detail["line_items"][0]["id"]
    client.post(f"/api/po/{po_id}/lines/{line_id}/resolve-customer", json={"customer_number": "BAYADV"})
    client.post(f"/api/po/{po_id}/lines/{line_id}/resolve-part", json={"part_number": "SUB-BEC-12352-0016", "part_revision": "A"})
    detail = client.get(f"/api/po/{po_id}").json()
    client.post(
        f"/api/po/{po_id}/review",
        json={
            "action": "confirm",
            "po": {
                "po_number": detail["po_number"],
                "customer_name": detail["customer_name"],
                "order_date": detail["order_date"],
                "requested_ship_date": detail["requested_ship_date"],
                "buyer_contact": detail["buyer_contact"],
                "buyer_notes": detail["buyer_notes"],
                "bill_to": detail["bill_to"],
                "ship_to": detail["ship_to"],
                "line_items": detail["line_items"],
            },
        },
    )
    created = client.post(f"/api/po/{po_id}/lines/{line_id}/create-job")
    assert created.status_code == 200
    job = next(item for item in created.json()["po"]["line_items"] if item["id"] == line_id)["erp_job_number"]
    deleted = client.post(f"/api/po/{po_id}/lines/{line_id}/delete-shopkeeper-job")
    assert deleted.status_code == 200
    line = next(item for item in deleted.json()["line_items"] if item["id"] == line_id)
    assert line["erp_status"] == "ready"
    assert line["erp_job_number"] is None
    missing = client.get(f"/api/jobs/{job}")
    assert missing.status_code == 404
    gone = client.delete(f"/api/jobs/{job}")
    assert gone.status_code == 404


def _ready_all_lines(db, settings, fake):
    po, _ = _ready_line(db, settings, fake=fake)
    extra_parts = ["MULTI-REV"]
    extra_index = 0
    for line in po.line_items:
        if not line.resolved_part_number:
            resolve_part(db, po, line, extra_parts[extra_index], "A", fake)
            extra_index += 1
    db.commit()
    db.refresh(po)
    return po


def _create_all_jobs(db, po, fake):
    for line in po.line_items:
        create_job_for_line(db, po, line, fake)
    db.commit()
    db.refresh(po)
    return po


def _po_update(po, extra_lines: list[LineItemIn] | None = None) -> PoUpdate:
    items = [
        LineItemIn(
            id=item.id,
            line_number=item.line_number,
            customer_part_number=item.customer_part_number,
            revision=item.revision,
            description=item.description,
            quantity=item.quantity,
            unit_price=item.unit_price,
            uom=item.uom,
            due_date=item.due_date,
            notes=item.notes,
        )
        for item in po.line_items
    ]
    if extra_lines:
        items.extend(extra_lines)
    return PoUpdate(
        po_number=po.po_number,
        customer_name=po.customer_name,
        order_date=po.order_date,
        requested_ship_date=po.requested_ship_date,
        buyer_contact=po.buyer_contact,
        buyer_notes=po.buyer_notes,
        bill_to=po.bill_to,
        ship_to=po.ship_to,
        line_items=items,
    )


def test_create_shipper_for_two_created_jobs(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    assert len(po.line_items) == 2
    assert all(line.erp_status == "created" for line in po.line_items)

    from app.services.shopkeeper.writer import create_shipper_for_po

    po = create_shipper_for_po(db, po, fake, prepared_by="cr")
    db.commit()
    db.refresh(po)
    assert po.shipper_number == "500001"
    assert fake.reserved_ship_numbers == ["500001"]
    assert fake.shippers == [("500001", ["200001", "200002"])]
    assert fake.last_ship_payload is not None
    assert fake.last_ship_payload.ship_via == "UPS"
    assert fake.last_ship_payload.ship_by == "CR"
    assert [line.job_number for line in fake.last_ship_payload.lines] == ["200001", "200002"]
    assert [line.quantity for line in fake.last_ship_payload.lines] == [25, 10]
    assert all(line.erp_shipper_number == "500001" for line in po.line_items)
    assert to_summary(po).shipper_needs_attach is False
    audits = db.query(ErpWriteAudit).filter_by(po_id=po.id).all()
    assert {row.action for row in audits} >= {"attempt_shipper", "create_shipper"}


def test_create_shipper_second_click_is_idempotent(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    from app.services.shopkeeper.writer import create_shipper_for_po

    create_shipper_for_po(db, po, fake, prepared_by="CR")
    db.commit()
    db.refresh(po)
    po = create_shipper_for_po(db, po, fake)
    db.commit()
    db.refresh(po)
    assert po.shipper_number == "500001"
    assert fake.next_ship == 500002
    assert fake.shippers == [("500001", ["200001", "200002"])]


def test_added_line_inherits_customer_and_attaches_to_existing_shipper(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    from app.services.shopkeeper.writer import create_shipper_for_po

    po = create_shipper_for_po(db, po, fake, prepared_by="CR")
    db.commit()
    db.refresh(po)
    first = po.line_items[0]
    po = save_draft(
        db,
        po,
        _po_update(
            po,
            [
                LineItemIn(
                    line_number=3,
                    customer_part_number="4022.656.2799",
                    revision="A",
                    description="Missed page",
                    quantity=Decimal("5"),
                    unit_price=Decimal("12.00"),
                    uom="Each",
                    due_date=date.today(),
                )
            ],
        ),
    )
    added = next(item for item in po.line_items if item.line_number == 3)
    assert added.resolved_customer_code == first.resolved_customer_code
    assert added.cert_required == first.cert_required
    assert added.customer_credit_hold == first.customer_credit_hold
    assert added.credit_hold_acknowledged == first.credit_hold_acknowledged
    assert added.erp_status == "pending"

    resolve_part(db, po, added, "4022.656.2799", "A", fake)
    po = confirm_reviewed(db, po)
    added = next(item for item in po.line_items if item.line_number == 3)
    assert added.erp_status == "ready"
    create_job_for_line(db, po, added, fake)
    db.commit()
    db.refresh(po)
    added = next(item for item in po.line_items if item.line_number == 3)
    assert added.erp_shipper_number is None
    assert to_summary(po).shipper_needs_attach is True
    po = create_shipper_for_po(db, po, fake)
    db.commit()
    db.refresh(po)
    assert po.shipper_number == "500001"
    assert fake.next_ship == 500002
    assert fake.shippers == [("500001", ["200001", "200002", "200003"])]
    assert all(line.erp_shipper_number == "500001" for line in po.line_items)
    assert to_summary(po).shipper_needs_attach is False
    audits = db.query(ErpWriteAudit).filter_by(po_id=po.id, action="attach_shipper").all()
    assert len(audits) == 1


def test_create_shipper_rejects_incomplete_po(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po, line = _ready_line(db, settings, fake=fake)
    create_job_for_line(db, po, line, fake)
    db.commit()
    db.refresh(po)
    from app.services.shopkeeper.writer import create_shipper_for_po

    with pytest.raises(ConflictError, match="Every line must have a created"):
        create_shipper_for_po(db, po, fake)
    assert po.shipper_number is None
    assert fake.shippers == []


def test_create_shipper_recovers_after_commit_failure(db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    from app.services.shopkeeper.writer import create_shipper_for_po

    fake.fail_after_commit = True
    po = create_shipper_for_po(db, po, fake, prepared_by="CR")
    db.commit()
    db.refresh(po)
    assert po.shipper_number == "500001"
    audits = db.query(ErpWriteAudit).filter_by(po_id=po.id, action="recover_shipper").all()
    assert len(audits) == 1


def test_create_shipper_via_api(client, db, settings):
    fake = FakeShopKeeper.reset_shared()
    po = _create_all_jobs(db, _ready_all_lines(db, settings, fake), fake)
    po_id = po.id
    missing = client.post(f"/api/po/{po_id}/create-shipper")
    assert missing.status_code == 400
    assert "Prepared by" in missing.json()["detail"]
    created = client.post(f"/api/po/{po_id}/create-shipper", json={"prepared_by": "CR"})
    assert created.status_code == 200
    assert created.json()["shipper_number"] == "500001"
    listed = client.get("/api/po").json()["items"]
    match = next(item for item in listed if item["id"] == po_id)
    assert match["shipper_number"] == "500001"
    assert match["shipper_needs_attach"] is False
    again = client.post(f"/api/po/{po_id}/create-shipper")
    assert again.status_code == 200
    assert again.json()["shipper_number"] == "500001"
    assert fake.next_ship == 500002


def test_normalize_prepared_by():
    from app.services.shopkeeper.writer import normalize_prepared_by

    assert normalize_prepared_by(" cr ") == "CR"
    assert normalize_prepared_by("j.d") == "J.D"
    assert normalize_prepared_by("") is None
    with pytest.raises(AppError, match="20 characters"):
        normalize_prepared_by("A" * 21)
    with pytest.raises(AppError, match="letters"):
        normalize_prepared_by("C/")


def test_format_ship_number_pads_when_format_is_zeros():
    from app.services.shopkeeper.sqlserver import _format_ship_number

    assert _format_ship_number(12, "S", "000000", None) == "S000012"
    assert _format_ship_number(12, None, None, None) == "12"
    assert _format_ship_number(12, "A", None, "X") == "A12X"


def test_shopkeeper_purchase_orders_lists_recent_jobs(client):
    FakeShopKeeper.reset_shared()
    response = client.get("/api/shopkeeper/purchase-orders")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 4
    assert body["search_by"] == "po"
    assert [item["job_number"] for item in body["items"]] == ["199201", "199102", "199101", "198301"]
    assert body["items"][0]["po_number"] == "PO-8802"
    assert body["items"][0]["shipper_number"] == "S000012"
    assert body["items"][0]["status"] == "S"


def test_shopkeeper_purchase_orders_search_and_paging(client):
    FakeShopKeeper.reset_shared()
    by_job = client.get("/api/shopkeeper/purchase-orders", params={"q": "199102", "search_by": "job"})
    assert by_job.status_code == 200
    jobs = by_job.json()["items"]
    assert [item["job_number"] for item in jobs] == ["199102"]

    by_po = client.get("/api/shopkeeper/purchase-orders", params={"q": "PO-4501", "search_by": "po"})
    assert [item["job_number"] for item in by_po.json()["items"]] == ["199102", "199101"]

    by_part = client.get("/api/shopkeeper/purchase-orders", params={"q": "MULTI-REV", "search_by": "part"})
    assert [item["job_number"] for item in by_part.json()["items"]] == ["199201"]

    by_customer = client.get("/api/shopkeeper/purchase-orders", params={"q": "Bay", "search_by": "customer"})
    assert [item["job_number"] for item in by_customer.json()["items"]] == ["199102", "199101"]

    paged = client.get("/api/shopkeeper/purchase-orders", params={"page": 2, "page_size": 2})
    assert paged.status_code == 200
    body = paged.json()
    assert body["total"] == 4
    assert [item["job_number"] for item in body["items"]] == ["199101", "198301"]


def test_shopkeeper_shippers_lists_and_search(client):
    FakeShopKeeper.reset_shared()
    response = client.get("/api/shopkeeper/shippers")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["search_by"] == "shipper"
    assert body["items"][0]["shipper_number"] == "S000012"
    assert body["items"][0]["job_count"] == 1
    assert body["items"][0]["po_numbers"] == "PO-8802"
    assert body["items"][0]["customer_code"] == "CORTEC"
    assert body["items"][0]["status"] == "S"

    by_job = client.get("/api/shopkeeper/shippers", params={"q": "199201", "search_by": "job"})
    assert [item["shipper_number"] for item in by_job.json()["items"]] == ["S000012"]

    by_po = client.get("/api/shopkeeper/shippers", params={"q": "PO-8802", "search_by": "po"})
    assert [item["shipper_number"] for item in by_po.json()["items"]] == ["S000012"]

    by_customer = client.get("/api/shopkeeper/shippers", params={"q": "Cortec", "search_by": "customer"})
    assert [item["shipper_number"] for item in by_customer.json()["items"]] == ["S000012"]

    missing = client.get("/api/shopkeeper/shippers", params={"q": "no-such", "search_by": "shipper"})
    assert missing.json()["items"] == []
    assert missing.json()["total"] == 0


def test_shopkeeper_shipper_detail(client):
    FakeShopKeeper.reset_shared()
    response = client.get("/api/shopkeeper/shippers/S000012")
    assert response.status_code == 200
    body = response.json()
    assert body["shipper_number"] == "S000012"
    assert body["customer_name"] == "Cortec"
    assert body["po_numbers"] == "PO-8802"
    assert [job["job_number"] for job in body["jobs"]] == ["199201"]
    missing = client.get("/api/shopkeeper/shippers/nope")
    assert missing.status_code == 404


def test_shopkeeper_purchase_orders_empty_search(client):
    FakeShopKeeper.reset_shared()
    response = client.get("/api/shopkeeper/purchase-orders", params={"q": "no-such-po", "search_by": "po"})
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 0


def test_shopkeeper_po_detail(client):
    FakeShopKeeper.reset_shared()
    assert client.get("/api/shopkeeper/purchase-order-groups").status_code == 404

    detail = client.get(
        "/api/shopkeeper/purchase-orders/detail",
        params={"customer_code": "BAYADV", "po": "PO-4501"},
    )
    assert detail.status_code == 200
    page = detail.json()
    assert page["customer_code"] == "BAYADV"
    assert page["job_count"] == 2
    assert [job["job_number"] for job in page["jobs"]] == ["199102", "199101"]
    # Price and unit come back so Copy PO summary can fill Unit price and Ext.
    assert [(job["unit_price"], job["unit"]) for job in page["jobs"]] == [("150.00", "Lot"), ("9.25", "Each")]

    missing = client.get(
        "/api/shopkeeper/purchase-orders/detail",
        params={"customer_code": "BAYADV", "po": "no-such"},
    )
    assert missing.status_code == 404


def test_shopkeeper_purchase_orders_field_filters_and(client):
    FakeShopKeeper.reset_shared()
    both = client.get("/api/shopkeeper/purchase-orders", params={"po": "PO-4501", "part": "4022"})
    assert [item["job_number"] for item in both.json()["items"]] == ["199102"]

    short = client.get("/api/shopkeeper/purchase-orders", params={"po": "P"})
    assert short.json()["total"] == 4

    by_job = client.get("/api/shopkeeper/purchase-orders", params={"job": "1991"})
    assert [item["job_number"] for item in by_job.json()["items"]] == ["199102", "199101"]


def test_shopkeeper_shippers_field_filters_and(client):
    FakeShopKeeper.reset_shared()
    both = client.get("/api/shopkeeper/shippers", params={"po": "PO-8802", "customer": "Cortec"})
    assert [item["shipper_number"] for item in both.json()["items"]] == ["S000012"]

    missing = client.get("/api/shopkeeper/shippers", params={"po": "PO-8802", "customer": "Bay"})
    assert missing.json()["items"] == []

    short = client.get("/api/shopkeeper/shippers", params={"po": "P"})
    assert short.json()["total"] == 1


def test_shopkeeper_shipper_detail_includes_customer_code(client):
    FakeShopKeeper.reset_shared()
    body = client.get("/api/shopkeeper/shippers/S000012").json()
    assert body["customer_code"] == "CORTEC"


def _pdf_pages(content: bytes) -> list[str]:
    import fitz

    doc = fitz.open(stream=content, filetype="pdf")
    try:
        # Embedded Arial extracts spaces as NBSP and hyphens as soft hyphens.
        return [page.get_text().replace("\xa0", " ").replace("\xad", "-") for page in doc]
    finally:
        doc.close()


def test_shipper_print_builds_sk055_packing_list(client):
    FakeShopKeeper.reset_shared()
    response = client.get("/api/shopkeeper/shippers/S000012/print", params={"copies": ["Office Copy"]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    pages = _pdf_pages(response.content)
    assert len(pages) == 1
    text = pages[0]
    for expected in ("Packing List", "S000012", "PO-8802", "MULTI-REV", "199201 Rel 1", "Office Copy"):
        assert expected in text
    assert "SK055" not in text


def test_shipper_print_defaults_to_customer_and_shipping_copies_and_marks_printed(client):
    FakeShopKeeper.reset_shared()
    labels = ("Customer Copy", "Shipping Dept Copy", "Office Copy")
    default = _pdf_pages(client.get("/api/shopkeeper/shippers/S000012/print").content)
    assert [label for page in default for label in labels if label in page] == ["Customer Copy", "Shipping Dept Copy"]
    every = _pdf_pages(
        client.get("/api/shopkeeper/shippers/S000012/print", params={"copies": list(labels)}).content
    )
    assert [label for page in every for label in labels if label in page] == list(labels)
    assert client.get("/api/shopkeeper/shippers/S000012").json()["printed"] is False
    assert client.post("/api/shopkeeper/shippers/S000012/print/mark").status_code == 204
    assert client.get("/api/shopkeeper/shippers/S000012").json()["printed"] is True


def test_shipper_print_uses_prepared_by_initials(client):
    FakeShopKeeper.reset_shared()
    url = "/api/shopkeeper/shippers/S000012/print"
    mine = _pdf_pages(client.get(url, params={"copies": ["Office Copy"], "prepared_by": "cr"}).content)[0]
    assert "Prepared By:  CR" in mine
    assert "Jane Sales" not in mine
    # Without initials (an API caller), fall back to the shipper's Jsm_ShipBy.
    fallback = _pdf_pages(client.get(url, params={"copies": ["Office Copy"]}).content)[0]
    assert "Prepared By:  Jane Sales" in fallback
    assert client.get(url, params={"prepared_by": "C R!"}).status_code >= 400


def test_multi_page_shipper_has_signature_lines_on_every_page(client):
    from dataclasses import replace

    fake = FakeShopKeeper.reset_shared()
    first = next(row for row in fake.job_records if row.shipper_number == "S000012")
    fake.job_records.extend(
        replace(first, job_number=f"1993{i:02d}", po_line=str(i + 2)) for i in range(10)
    )
    fake.shipper_meta["S000012"]["note"] = "Handle with care"
    pages = _pdf_pages(
        client.get("/api/shopkeeper/shippers/S000012/print", params={"copies": ["Customer Copy"]}).content
    )
    assert len(pages) == 2
    for page in pages:
        assert "Received by:" in page
        assert "Comments:" in page
        assert "Handle with care" in page


def test_shipper_print_unknown_shipper_is_404(client):
    FakeShopKeeper.reset_shared()
    assert client.get("/api/shopkeeper/shippers/NOPE/print").status_code == 404
    assert client.post("/api/shopkeeper/shippers/NOPE/print/mark").status_code == 404


def test_part_lookup_lists_newest_revision_first():
    from app.services.shopkeeper.lookup import revision_rank, sort_parts_newest_rev_first
    from app.services.shopkeeper.types import PartRecord

    def part(number, rev):
        return PartRecord(number, rev, None, "Production", 1, False)

    def revs(rows):
        return [(row.part_number, row.part_revision) for row in sort_parts_newest_rev_first(rows)]

    assert revs([part("P1", "A"), part("P1", "C"), part("P1", "B")]) == [("P1", "C"), ("P1", "B"), ("P1", "A")]
    numeric = revs([part("P1", "01"), part("P1", "10"), part("P1", "03"), part("P1", "2")])
    assert numeric == [("P1", "10"), ("P1", "03"), ("P1", "2"), ("P1", "01")]  # 10 is newer than 2, not text order
    # Part numbers stay A-Z; "-" (no revision) is oldest; letters rank above numbers.
    assert revs([part("P2", "-"), part("P1", "A"), part("P2", "B"), part("P2", "1")]) == [
        ("P1", "A"), ("P2", "B"), ("P2", "1"), ("P2", "-"),
    ]
    assert revision_rank("10") > revision_rank("9") > revision_rank("") 

    FakeShopKeeper.reset_shared()
    matches = lookup_parts("MULTI")["matches"]
    assert [row["part_revision"] for row in matches] == ["B", "A"]


def test_cod_customer_packing_list_says_must_receive_check(client):
    from app.services.print.documents import is_cod_terms

    assert all(is_cod_terms(value) for value in ("C.O.D.", "COD", "cod", " C.O.D ", "COD - cash"))
    assert not any(is_cod_terms(value) for value in ("Net 30", "Credit Hold", "", None))

    fake = FakeShopKeeper.reset_shared()
    url = "/api/shopkeeper/shippers/S000012/print"
    copies = {"copies": ["Customer Copy", "Shipping Dept Copy", "Office Copy"]}
    normal = _pdf_pages(client.get(url, params=copies).content)
    assert not any("Receive Check" in page for page in normal)

    cortec = next(row for row in fake.customers if row.customer_number == "CORTEC")
    cortec.payment_terms = "C.O.D."
    cod = _pdf_pages(client.get(url, params=copies).content)
    assert len(cod) == 3
    assert all("C.O.D. Must" in page and "Receive Check" in page for page in cod)
