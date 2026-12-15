export interface CustomerListRow {
  customer_number: string;
  company: string | null;
  city: string | null;
  state: string | null;
  active: boolean;
  credit_hold: boolean;
  payment_terms: string | null;
}

export interface CustomerListResponse {
  customers: CustomerListRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface CustomerAddress {
  company: string | null;
  street: string | null;
  suite: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  country: string | null;
}

export interface ShipTo extends CustomerAddress {
  customer_number: string;
}

export interface CustomerContact {
  id: number;
  name: string;
  title: string | null;
  email: string | null;
  phone: string | null;
  notes: string | null;
  is_primary: boolean;
  updated_at: string | null;
}

export interface CustomerContactPayload {
  name: string;
  title: string | null;
  email: string | null;
  phone: string | null;
  notes: string | null;
  is_primary: boolean;
}

/** A ShopKeeper customer: the code, active, credit hold and payment terms are view-only. */
export interface CustomerPage extends CustomerAddress {
  customer_number: string;
  active: boolean;
  credit_hold: boolean;
  payment_terms: string | null;
  cert_default: boolean;
  rowversion: string | null;
  ship_tos: ShipTo[];
  contacts: CustomerContact[];
}

export interface CustomerSavePayload {
  company: string;
  street: string | null;
  suite: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  country: string | null;
  cert_default: boolean;
  rowversion: string | null;
}

export interface CustomerCreatePayload {
  customer_number: string;
  company: string;
  street: string;
  suite: string | null;
  city: string;
  state: string;
  postal_code: string;
  country: string | null;
  payment_terms: string;
  cert_default: boolean;
}
