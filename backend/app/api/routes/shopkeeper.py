from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.po import PoDetail
from app.schemas.shopkeeper import (
    AcknowledgeIn,
    CreateShipperIn,
    CustomerLookupResponse,
    CustomerSuggestionResponse,
    DuplicateCheckOut,
    MatrixPriceCheckOut,
    PartLookupResponse,
    PriceLookupResponse,
    PriceQuoteOut,
    ResetErpIn,
    ResolveCustomerIn,
    ResolvePartIn,
    SetCertRequiredIn,
    ShopKeeperJobOut,
    ShopKeeperPoListResponse,
    ShopKeeperPoPageOut,
    ShopKeeperShipperListResponse,
    ShopKeeperShipperOut,
    ShopKeeperShipperPageOut,
    SkipLineIn,
)
from app.exceptions import AppError, NotFoundError
from app.services.shopkeeper.lookup import normalize_search_by, normalize_shipper_search_by
from app.services.po_service import get_po, to_detail
from app.services.shopkeeper import get_shopkeeper_provider
from app.services.shopkeeper.writer import (
    acknowledge_credit_hold,
    acknowledge_duplicate,
    check_matrix_price,
    create_shipper_for_po,
    delete_shopkeeper_job_for_line,
    find_duplicates,
    get_line,
    lookup_customers,
    lookup_parts,
    lookup_prices,
    reset_erp,
    resolve_customer,
    resolve_part,
    set_cert_required,
    skip_line,
    suggest_customer,
    suggest_price,
    unskip_line,
)

router = APIRouter(tags=["shopkeeper"])


@router.get("/shopkeeper/status")
def shopkeeper_status() -> dict:
    provider = get_shopkeeper_provider()
    return {"database": provider.current_database()}


@router.get("/shopkeeper/purchase-orders", response_model=ShopKeeperPoListResponse)
def shopkeeper_purchase_orders(
    q: str | None = Query(None),
    search_by: str = Query("po"),
    po: str | None = Query(None),
    job: str | None = Query(None),
    part: str | None = Query(None),
    customer: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(300, ge=1, le=300),  # job list page size
) -> ShopKeeperPoListResponse:
    field = normalize_search_by(search_by)
    provider = get_shopkeeper_provider()
    jobs, total = provider.list_purchase_orders(
        query=q,
        search_by=field,
        page=page,
        page_size=page_size,
        po=po,
        job=job,
        part=part,
        customer=customer,
    )
    return ShopKeeperPoListResponse(
        items=[ShopKeeperJobOut.model_validate(job, from_attributes=True) for job in jobs],
        total=total,
        page=page,
        page_size=page_size,
        query=q,
        search_by=field,
    )


@router.get("/shopkeeper/purchase-orders/detail", response_model=ShopKeeperPoPageOut)
def shopkeeper_po_detail(
    customer_code: str = Query(..., min_length=1),
    po: str = Query(""),
) -> ShopKeeperPoPageOut:
    page = get_shopkeeper_provider().get_purchase_order(customer_code, po)
    if page is None:
        raise NotFoundError("Purchase order not found.")
    return ShopKeeperPoPageOut.model_validate(page, from_attributes=True)


@router.get("/shopkeeper/shippers", response_model=ShopKeeperShipperListResponse)
def shopkeeper_shippers(
    q: str | None = Query(None),
    search_by: str = Query("shipper"),
    shipper: str | None = Query(None),
    po: str | None = Query(None),
    job: str | None = Query(None),
    customer: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(300, ge=1, le=300),
) -> ShopKeeperShipperListResponse:
    field = normalize_shipper_search_by(search_by)
    provider = get_shopkeeper_provider()
    rows, total = provider.list_shippers(
        query=q,
        search_by=field,
        page=page,
        page_size=page_size,
        shipper=shipper,
        po=po,
        job=job,
        customer=customer,
    )
    return ShopKeeperShipperListResponse(
        items=[ShopKeeperShipperOut.model_validate(row, from_attributes=True) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        query=q,
        search_by=field,
    )


@router.get("/shopkeeper/shippers/{ship_number}", response_model=ShopKeeperShipperPageOut)
def shopkeeper_shipper(ship_number: str) -> ShopKeeperShipperPageOut:
    shipper = get_shopkeeper_provider().get_shipper(ship_number)
    if shipper is None:
        raise NotFoundError("Shipper not found.")
    return ShopKeeperShipperPageOut.model_validate(shipper, from_attributes=True)


@router.get("/shopkeeper/customers", response_model=CustomerLookupResponse)
def shopkeeper_customers(q: str = Query(..., min_length=1)) -> CustomerLookupResponse:
    return CustomerLookupResponse.model_validate(lookup_customers(q))


@router.get("/shopkeeper/parts", response_model=PartLookupResponse)
def shopkeeper_parts(
    part_number: str = Query(..., min_length=1),
    part_revision: str | None = Query(None),
) -> PartLookupResponse:
    return PartLookupResponse.model_validate(lookup_parts(part_number, part_revision or None))


@router.get("/shopkeeper/prices", response_model=PriceLookupResponse)
def shopkeeper_prices(
    customer_number: str = Query(""),
    part_number: str = Query(..., min_length=1),
    part_revision: str = Query("", max_length=5),
    quantity: int | None = Query(None, ge=1),
    all_customers: bool = Query(False),
) -> PriceLookupResponse:
    """all_customers widens job history to every customer (contract, matrix and proposals unchanged)."""
    customer_number = customer_number.strip()
    if not customer_number and not all_customers:
        raise AppError("Choose a customer, or tick All customers.", status_code=422)
    quotes = lookup_prices(customer_number, part_number, part_revision, quantity, all_customers=all_customers)
    return PriceLookupResponse(
        customer_number=customer_number,
        part_number=part_number,
        part_revision=part_revision,
        quantity=quantity,
        quotes=[PriceQuoteOut.model_validate(quote, from_attributes=True) for quote in quotes],
    )


@router.get("/shopkeeper/prices/suggest", response_model=PriceQuoteOut | None)
def shopkeeper_price_suggestion(
    customer_number: str = Query(..., min_length=1),
    part_number: str = Query(..., min_length=1),
    part_revision: str = Query("", max_length=5),
    quantity: int = Query(..., ge=1),
) -> PriceQuoteOut | None:
    """Autofill price: price-matrix break for the quantity, else the last job price for this customer."""
    quote = suggest_price(customer_number, part_number, part_revision, quantity)
    return PriceQuoteOut.model_validate(quote, from_attributes=True) if quote else None


@router.get("/shopkeeper/prices/check", response_model=MatrixPriceCheckOut | None)
def shopkeeper_price_check(
    customer_number: str = Query(..., min_length=1),
    part_number: str = Query(..., min_length=1),
    part_revision: str = Query("", max_length=5),
    quantity: int = Query(..., ge=1),
    unit_price: str = Query(""),
) -> MatrixPriceCheckOut | None:
    """The line's price vs the current price-matrix break, or that the whole matrix has expired; null when
    there is nothing to warn about."""
    result = check_matrix_price(customer_number, part_number, part_revision, quantity, unit_price)
    return MatrixPriceCheckOut(**result) if result else None


@router.get("/po/{po_id}/customer-suggestion", response_model=CustomerSuggestionResponse)
def po_customer_suggestion(po_id: int, db: Session = Depends(get_db)) -> CustomerSuggestionResponse:
    po = get_po(db, po_id)
    return CustomerSuggestionResponse.model_validate(suggest_customer(db, po))


@router.get("/po/{po_id}/lines/{line_id}/duplicates", response_model=DuplicateCheckOut)
def line_duplicates(po_id: int, line_id: int, db: Session = Depends(get_db)) -> DuplicateCheckOut:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    jobs = find_duplicates(po, line)
    db.commit()
    return DuplicateCheckOut(po_number=po.po_number or "", po_line=str(line.line_number or ""), job_numbers=jobs)


@router.post("/po/{po_id}/lines/{line_id}/resolve-customer", response_model=PoDetail)
def line_resolve_customer(
    po_id: int,
    line_id: int,
    payload: ResolveCustomerIn,
    db: Session = Depends(get_db),
) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    resolve_customer(db, po, line, payload.customer_number, payload.apply_to_all_lines)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/resolve-part", response_model=PoDetail)
def line_resolve_part(
    po_id: int,
    line_id: int,
    payload: ResolvePartIn,
    db: Session = Depends(get_db),
) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    resolve_part(db, po, line, payload.part_number, payload.part_revision)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/cert-required", response_model=PoDetail)
def line_set_cert_required(
    po_id: int,
    line_id: int,
    payload: SetCertRequiredIn,
    db: Session = Depends(get_db),
) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    set_cert_required(po, line, payload.cert_required, payload.apply_to_all_lines)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/acknowledge-credit-hold", response_model=PoDetail)
def line_ack_credit_hold(
    po_id: int,
    line_id: int,
    payload: AcknowledgeIn,
    db: Session = Depends(get_db),
) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    acknowledge_credit_hold(line, po, payload.acknowledge)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/acknowledge-duplicate", response_model=PoDetail)
def line_ack_duplicate(
    po_id: int,
    line_id: int,
    payload: AcknowledgeIn,
    db: Session = Depends(get_db),
) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    acknowledge_duplicate(line, po, payload.acknowledge)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/skip", response_model=PoDetail)
def line_skip(
    po_id: int,
    line_id: int,
    payload: SkipLineIn,
    db: Session = Depends(get_db),
) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    skip_line(db, po, line, payload.reason)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/unskip", response_model=PoDetail)
def line_unskip(po_id: int, line_id: int, db: Session = Depends(get_db)) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    unskip_line(db, po, line)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/create-shipper", response_model=PoDetail)
def po_create_shipper(
    po_id: int,
    payload: CreateShipperIn = Body(default_factory=CreateShipperIn),
    db: Session = Depends(get_db),
) -> PoDetail:
    from app.exceptions import AppError

    po = get_po(db, po_id)
    try:
        create_shipper_for_po(db, po, prepared_by=payload.prepared_by)
    except AppError:
        db.commit()
        raise
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/reset-erp", response_model=PoDetail)
def line_reset_erp(
    po_id: int,
    line_id: int,
    payload: ResetErpIn,
    db: Session = Depends(get_db),
) -> PoDetail:
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    reset_erp(db, po, line, payload.reason)
    db.commit()
    db.refresh(po)
    return to_detail(po)


@router.post("/po/{po_id}/lines/{line_id}/delete-shopkeeper-job", response_model=PoDetail)
def line_delete_shopkeeper_job(
    po_id: int,
    line_id: int,
    unlink_shipper: bool = Query(False),
    db: Session = Depends(get_db),
) -> PoDetail:
    """unlink_shipper: take the job off its shipper and delete it (otherwise 409, code job_on_shipper)."""
    po = get_po(db, po_id)
    line = get_line(po, line_id)
    try:
        delete_shopkeeper_job_for_line(db, po, line, unlink_shipper=unlink_shipper)
    except AppError:
        db.commit()
        raise
    db.commit()
    db.refresh(po)
    return to_detail(po)
