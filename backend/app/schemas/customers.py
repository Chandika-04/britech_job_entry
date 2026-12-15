from datetime import datetime

from pydantic import BaseModel, Field


class CustomerListRow(BaseModel):
    customer_number: str
    company: str | None = None
    city: str | None = None
    state: str | None = None
    active: bool
    credit_hold: bool
    payment_terms: str | None = None


class CustomerListResponse(BaseModel):
    customers: list[CustomerListRow]
    total: int
    page: int
    page_size: int


class CustomerAddressOut(BaseModel):
    company: str | None = None
    street: str | None = None
    suite: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None


class ShipToOut(CustomerAddressOut):
    customer_number: str


class CustomerContactIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    title: str | None = Field(None, max_length=120)
    email: str | None = Field(None, max_length=200)
    phone: str | None = Field(None, max_length=60)
    notes: str | None = None
    is_primary: bool = False


class CustomerContactOut(BaseModel):
    id: int
    name: str
    title: str | None = None
    email: str | None = None
    phone: str | None = None
    notes: str | None = None
    is_primary: bool
    updated_at: datetime | None = None


class CustomerPageOut(CustomerAddressOut):
    customer_number: str
    active: bool
    credit_hold: bool
    payment_terms: str | None = None
    cert_default: bool
    rowversion: str | None = None
    ship_tos: list[ShipToOut] = []
    contacts: list[CustomerContactOut] = []


class CustomerSaveIn(BaseModel):
    """Editable on an existing customer. The code, active, credit hold and payment terms are view-only."""

    company: str = Field(..., max_length=100)
    street: str | None = Field(None, max_length=100)
    suite: str | None = Field(None, max_length=100)
    city: str | None = Field(None, max_length=100)
    state: str | None = Field(None, max_length=20)
    postal_code: str | None = Field(None, max_length=20)
    country: str | None = Field(None, max_length=40)
    cert_default: bool = False
    rowversion: str | None = None


class CustomerCreateIn(BaseModel):
    customer_number: str = Field(..., max_length=30)
    company: str = Field(..., max_length=100)
    street: str = Field(..., max_length=100)
    suite: str | None = Field(None, max_length=100)
    city: str = Field(..., max_length=100)
    state: str = Field(..., max_length=20)
    postal_code: str = Field(..., max_length=20)
    country: str | None = Field(None, max_length=40)
    payment_terms: str = Field(..., max_length=40)
    cert_default: bool = False


class PaymentTermsOut(BaseModel):
    terms: list[str]
