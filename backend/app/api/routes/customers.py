from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.customers import (
    CustomerContactIn,
    CustomerContactOut,
    CustomerCreateIn,
    CustomerListResponse,
    CustomerPageOut,
    CustomerSaveIn,
    PaymentTermsOut,
)
from app.services import customers as service
from app.services.shopkeeper.provider import get_shopkeeper_provider

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=CustomerListResponse)
def customers_list(
    q: str | None = Query(None),
    show_inactive: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
) -> CustomerListResponse:
    return service.list_customers(query=q, show_inactive=show_inactive, page=page, page_size=page_size)


@router.post("", response_model=CustomerPageOut, status_code=201)
def customers_create(payload: CustomerCreateIn, db: Session = Depends(get_db)) -> CustomerPageOut:
    result = service.create_customer(db, payload)
    db.commit()
    return result


# Registered before /{code} so "payment-terms" is not read as a customer code.
@router.get("/payment-terms", response_model=PaymentTermsOut)
def customers_payment_terms() -> PaymentTermsOut:
    return PaymentTermsOut(terms=get_shopkeeper_provider().list_payment_terms())


@router.get("/{code}", response_model=CustomerPageOut)
def customer_page(code: str, db: Session = Depends(get_db)) -> CustomerPageOut:
    return service.get_customer_page(db, code)


@router.put("/{code}", response_model=CustomerPageOut)
def customer_save(code: str, payload: CustomerSaveIn, db: Session = Depends(get_db)) -> CustomerPageOut:
    return service.save_customer(db, code, payload)


@router.post("/{code}/contacts", response_model=list[CustomerContactOut], status_code=201)
def contact_add(code: str, payload: CustomerContactIn, db: Session = Depends(get_db)) -> list[CustomerContactOut]:
    result = service.add_contact(db, code, payload)
    db.commit()
    return result


@router.put("/{code}/contacts/{contact_id}", response_model=list[CustomerContactOut])
def contact_update(
    code: str, contact_id: int, payload: CustomerContactIn, db: Session = Depends(get_db)
) -> list[CustomerContactOut]:
    result = service.update_contact(db, code, contact_id, payload)
    db.commit()
    return result


@router.delete("/{code}/contacts/{contact_id}", response_model=list[CustomerContactOut])
def contact_delete(code: str, contact_id: int, db: Session = Depends(get_db)) -> list[CustomerContactOut]:
    result = service.delete_contact(db, code, contact_id)
    db.commit()
    return result
