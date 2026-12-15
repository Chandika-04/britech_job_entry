"""Customers tab: ShopKeeper customers (name, address, cert default) plus the app's own contacts."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.exceptions import AppError, NotFoundError
from app.models.customer_contact import CustomerContact
from app.schemas.customers import (
    CustomerContactIn,
    CustomerContactOut,
    CustomerCreateIn,
    CustomerListResponse,
    CustomerListRow,
    CustomerPageOut,
    CustomerSaveIn,
    ShipToOut,
)
from app.services.shopkeeper.provider import ShopKeeperProvider, get_shopkeeper_provider
from app.services.shopkeeper.types import CustomerRecord, CustomerWrite


def _clean(value: str | None) -> str | None:
    text = (value or "").strip()
    return text or None


def _required(value: str | None, label: str) -> str:
    text = _clean(value)
    if not text:
        raise AppError(f"Enter the {label}.", status_code=422)
    return text


def list_customers(
    *,
    query: str | None = None,
    show_inactive: bool = False,
    page: int = 1,
    page_size: int = 100,
    provider: ShopKeeperProvider | None = None,
) -> CustomerListResponse:
    """Bill To / Both customers, sorted by code. The search matches the code or name anywhere."""
    provider = provider or get_shopkeeper_provider()
    needle = (query or "").strip().casefold()
    rows = [
        row
        for row in provider.list_customers()
        if (show_inactive or row.active)
        and (
            not needle
            or needle in row.customer_number.casefold()
            or needle in (row.company or "").casefold()
        )
    ]
    rows.sort(key=lambda row: row.customer_number.casefold())
    start = max(0, (page - 1) * page_size)
    return CustomerListResponse(
        customers=[
            CustomerListRow(
                customer_number=row.customer_number,
                company=row.company,
                city=row.city,
                state=row.state,
                active=row.active,
                credit_hold=row.credit_hold,
                payment_terms=row.payment_terms,
            )
            for row in rows[start : start + page_size]
        ],
        total=len(rows),
        page=page,
        page_size=page_size,
    )


def _find_customer(code: str, provider: ShopKeeperProvider) -> CustomerRecord:
    record = provider.get_customer((code or "").strip())
    if record is None:
        raise NotFoundError(f"Customer {code} was not found in ShopKeeper.")
    return record


def _contacts(db: Session, code: str) -> list[CustomerContact]:
    return (
        db.query(CustomerContact)
        .filter(CustomerContact.customer_code == code)
        .order_by(CustomerContact.is_primary.desc(), CustomerContact.name, CustomerContact.id)
        .all()
    )


def _contact_out(row: CustomerContact) -> CustomerContactOut:
    return CustomerContactOut(
        id=row.id,
        name=row.name,
        title=row.title,
        email=row.email,
        phone=row.phone,
        notes=row.notes,
        is_primary=row.is_primary,
        updated_at=row.updated_at,
    )


# ShopKeeper's column names are the wrong way round for how Britech fills them: the street address
# ("44865 Fremont Blvd") is in the Suite column, and the unit or PO box ("Suite 3", "#7") is in the
# Street column. The customer page shows them by meaning, so `street` here is the Suite column and
# `suite` is the Street column. CustomerRecord and CustomerWrite keep ShopKeeper's column names.


def get_customer_page(db: Session, code: str, provider: ShopKeeperProvider | None = None) -> CustomerPageOut:
    provider = provider or get_shopkeeper_provider()
    record = _find_customer(code, provider)
    return CustomerPageOut(
        customer_number=record.customer_number,
        company=record.company,
        street=record.suite,
        suite=record.street,
        city=record.city,
        state=record.state,
        postal_code=record.postal_code,
        country=record.country,
        active=record.active,
        credit_hold=record.credit_hold,
        payment_terms=record.payment_terms,
        cert_default=record.cert_default,
        rowversion=record.rowversion,
        ship_tos=[
            ShipToOut(
                customer_number=row.customer_number,
                company=row.company,
                street=row.suite,
                suite=row.street,
                city=row.city,
                state=row.state,
                postal_code=row.postal_code,
                country=row.country,
            )
            for row in provider.lookup_ship_tos(record.customer_number)
        ],
        contacts=[_contact_out(row) for row in _contacts(db, record.customer_number)],
    )


def save_customer(
    db: Session, code: str, payload: CustomerSaveIn, provider: ShopKeeperProvider | None = None
) -> CustomerPageOut:
    """Name, address and cert default go to ShopKeeper; the code is never changed."""
    provider = provider or get_shopkeeper_provider()
    record = _find_customer(code, provider)
    provider.update_customer(
        record.customer_number,
        CustomerWrite(
            company=_required(payload.company, "customer name"),
            street=_clean(payload.suite),
            suite=_clean(payload.street),
            city=_clean(payload.city),
            state=_clean(payload.state),
            postal_code=_clean(payload.postal_code),
            country=_clean(payload.country),
            cert_default=payload.cert_default,
        ),
        payload.rowversion,
    )
    return get_customer_page(db, record.customer_number, provider)


def create_customer(
    db: Session, payload: CustomerCreateIn, provider: ShopKeeperProvider | None = None
) -> CustomerPageOut:
    provider = provider or get_shopkeeper_provider()
    code = _required(payload.customer_number, "customer code")
    if provider.get_customer(code) is not None:
        raise AppError(f"Customer code {code} is already used in ShopKeeper.", status_code=409)
    provider.create_customer(
        code,
        CustomerWrite(
            company=_required(payload.company, "customer name"),
            street=_clean(payload.suite),
            suite=_required(payload.street, "street"),
            city=_required(payload.city, "city"),
            state=_required(payload.state, "state"),
            postal_code=_required(payload.postal_code, "ZIP code"),
            country=_clean(payload.country),
            cert_default=payload.cert_default,
            payment_terms=_required(payload.payment_terms, "payment terms"),
        ),
    )
    return get_customer_page(db, code, provider)


def _apply_contact(db: Session, row: CustomerContact, payload: CustomerContactIn) -> None:
    row.name = _required(payload.name, "contact name")
    row.title = _clean(payload.title)
    row.email = _clean(payload.email)
    row.phone = _clean(payload.phone)
    row.notes = _clean(payload.notes)
    row.is_primary = payload.is_primary
    if payload.is_primary:  # one primary contact per customer
        for other in _contacts(db, row.customer_code):
            if other is not row:
                other.is_primary = False


def add_contact(
    db: Session, code: str, payload: CustomerContactIn, provider: ShopKeeperProvider | None = None
) -> list[CustomerContactOut]:
    provider = provider or get_shopkeeper_provider()
    record = _find_customer(code, provider)
    row = CustomerContact(customer_code=record.customer_number, name="")
    db.add(row)
    _apply_contact(db, row, payload)
    db.flush()
    return [_contact_out(item) for item in _contacts(db, record.customer_number)]


def _get_contact(db: Session, code: str, contact_id: int) -> CustomerContact:
    row = db.get(CustomerContact, contact_id)
    if row is None or row.customer_code.casefold() != (code or "").strip().casefold():
        raise NotFoundError("Contact not found.")
    return row


def update_contact(db: Session, code: str, contact_id: int, payload: CustomerContactIn) -> list[CustomerContactOut]:
    row = _get_contact(db, code, contact_id)
    _apply_contact(db, row, payload)
    db.flush()
    return [_contact_out(item) for item in _contacts(db, row.customer_code)]


def delete_contact(db: Session, code: str, contact_id: int) -> list[CustomerContactOut]:
    row = _get_contact(db, code, contact_id)
    customer_code = row.customer_code
    db.delete(row)
    db.flush()
    return [_contact_out(item) for item in _contacts(db, customer_code)]
