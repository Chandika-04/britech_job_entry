import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Plus } from "lucide-react";

import { api } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useDocumentTitle } from "@/lib/useDocumentTitle";
import { cn, handleEnterAdvance } from "@/lib/utils";
import type { CustomerContact, CustomerContactPayload, CustomerPage as CustomerPageData, ShipTo } from "@/types/customers";

// ShopKeeper Customers column sizes.
const MAX = { code: 30, company: 100, street: 100, suite: 100, city: 100, state: 20, postal: 20, country: 40, terms: 40 };

type Draft = {
  customer_number: string;
  company: string;
  street: string;
  suite: string;
  city: string;
  state: string;
  postal_code: string;
  country: string;
  payment_terms: string;
  cert_default: boolean;
};

const EMPTY_DRAFT: Draft = {
  customer_number: "",
  company: "",
  street: "",
  suite: "",
  city: "",
  state: "",
  postal_code: "",
  country: "",
  payment_terms: "",
  cert_default: false,
};

function toDraft(customer: CustomerPageData): Draft {
  return {
    customer_number: customer.customer_number,
    company: customer.company ?? "",
    street: customer.street ?? "",
    suite: customer.suite ?? "",
    city: customer.city ?? "",
    state: customer.state ?? "",
    postal_code: customer.postal_code ?? "",
    country: customer.country ?? "",
    payment_terms: customer.payment_terms ?? "",
    cert_default: customer.cert_default,
  };
}

const EDITABLE: (keyof Draft)[] = ["company", "street", "suite", "city", "state", "postal_code", "country", "cert_default"];

function blankToNull(value: string): string | null {
  const text = value.trim();
  return text ? text : null;
}

function customersBack(state: unknown): string {
  if (state && typeof state === "object" && (state as { from?: string }).from === "customers") {
    return `/customers${(state as { listSearch?: string }).listSearch || ""}`;
  }
  return "/customers";
}

export function CustomerPage() {
  const { code } = useParams<{ code: string }>();
  const isNew = !code;
  const location = useLocation();
  const navigate = useNavigate();
  const [customer, setCustomer] = useState<CustomerPageData | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [terms, setTerms] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A new customer's page opens with the "added" message carried over from the New customer form.
  const [notice, setNotice] = useState<string | null>(() => (location.state as { notice?: string } | null)?.notice ?? null);
  useDocumentTitle([isNew ? "New customer" : customer?.customer_number ?? code ?? "", "Customers"]);

  useEffect(() => {
    setError(null);
    if (isNew) {
      setCustomer(null);
      setDraft(EMPTY_DRAFT);
      api
        .listPaymentTerms()
        .then((result) => setTerms(result.terms))
        .catch(() => setTerms([]));
      return;
    }
    let cancelled = false;
    api
      .getCustomer(code)
      .then((result) => {
        if (cancelled) return;
        setCustomer(result);
        setDraft(toDraft(result));
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [code, isNew]);

  const run = async (work: () => Promise<void>, ok?: string) => {
    setBusy(true);
    setNotice(null);
    try {
      await work();
      setError(null);
      if (ok) setNotice(ok);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  };

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((current) => ({ ...current, [key]: value }));
  const saved = customer ? toDraft(customer) : null;
  const dirty = Boolean(saved && EDITABLE.some((key) => draft[key] !== saved[key]));
  const missing = isNew
    ? (["customer_number", "company", "street", "city", "state", "postal_code", "payment_terms"] as const).filter(
        (key) => !String(draft[key]).trim(),
      )
    : draft.company.trim()
      ? []
      : (["company"] as const);

  const save = () =>
    run(async () => {
      if (!customer) return;
      const next = await api.saveCustomer(customer.customer_number, {
        company: draft.company.trim(),
        street: blankToNull(draft.street),
        suite: blankToNull(draft.suite),
        city: blankToNull(draft.city),
        state: blankToNull(draft.state),
        postal_code: blankToNull(draft.postal_code),
        country: blankToNull(draft.country),
        cert_default: draft.cert_default,
        rowversion: customer.rowversion,
      });
      setCustomer(next);
      setDraft(toDraft(next));
    }, "Saved to ShopKeeper.");

  const create = () =>
    run(async () => {
      const created = await api.createCustomer({
        customer_number: draft.customer_number.trim(),
        company: draft.company.trim(),
        street: draft.street.trim(),
        suite: blankToNull(draft.suite),
        city: draft.city.trim(),
        state: draft.state.trim(),
        postal_code: draft.postal_code.trim(),
        country: blankToNull(draft.country),
        payment_terms: draft.payment_terms.trim(),
        cert_default: draft.cert_default,
      });
      const back = location.state && typeof location.state === "object" ? location.state : {};
      navigate(`/customers/${encodeURIComponent(created.customer_number)}`, {
        replace: true,
        state: { ...back, notice: "Customer added to ShopKeeper. You can add contacts now." },
      });
    });

  const disabled = busy || (!isNew && !customer);

  return (
    <div className="space-y-4">
      <Link to={customersBack(location.state)} className="inline-flex items-center gap-1 text-sm text-muted hover:text-accent">
        <ArrowLeft className="h-4 w-4" />
        Back to customers
      </Link>
      {error ? <p className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}
      {notice ? <p className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">{notice}</p> : null}
      {!isNew && !customer && !error ? <p className="text-sm text-muted">Loading customer…</p> : null}

      <div className="grid items-start gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex flex-wrap items-center gap-2 text-[15px] font-semibold normal-case tracking-normal">
              <span>{isNew ? "New customer" : `Customer ${customer?.customer_number ?? code}`}</span>
              {customer ? (
                customer.active ? <Badge variant="confirmed">Active</Badge> : <Badge variant="muted">Inactive</Badge>
              ) : null}
              {customer?.credit_hold ? <Badge variant="danger">Credit hold</Badge> : null}
              {dirty ? (
                <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-900">Unsaved changes</span>
              ) : null}
            </CardTitle>
          </CardHeader>
          {/* Enter moves to the next field. */}
          <CardContent className="space-y-3 text-sm" data-enter-form onKeyDown={handleEnterAdvance}>
            <Field label="Code">
              {isNew ? (
                <Input
                  autoFocus
                  aria-label="Code"
                  maxLength={MAX.code}
                  disabled={disabled}
                  value={draft.customer_number}
                  onChange={(event) => set("customer_number", event.target.value)}
                />
              ) : (
                <p className="pt-1.5 font-mono font-semibold">{customer?.customer_number ?? code}</p>
              )}
              {isNew ? <p className="mt-1 text-xs text-muted">Can't be changed once the customer is saved.</p> : null}
            </Field>
            <Field label="Name">
              <Input maxLength={MAX.company} disabled={disabled} aria-label="Name"
                  value={draft.company} onChange={(event) => set("company", event.target.value)} />
            </Field>
            <Field label="Street">
              <Input maxLength={MAX.street} disabled={disabled} aria-label="Street"
                  value={draft.street} onChange={(event) => set("street", event.target.value)} />
            </Field>
            <Field label="Suite">
              <Input
                maxLength={MAX.suite}
                disabled={disabled}
                placeholder="Optional"
                aria-label="Suite"
                  value={draft.suite}
                onChange={(event) => set("suite", event.target.value)}
              />
            </Field>
            <Field label="City">
              <Input maxLength={MAX.city} disabled={disabled} aria-label="City"
                  value={draft.city} onChange={(event) => set("city", event.target.value)} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="State">
                <Input maxLength={MAX.state} disabled={disabled} aria-label="State"
                  value={draft.state} onChange={(event) => set("state", event.target.value)} />
              </Field>
              <Field label="ZIP" narrow>
                <Input
                  maxLength={MAX.postal}
                  disabled={disabled}
                  aria-label="ZIP"
                  value={draft.postal_code}
                  onChange={(event) => set("postal_code", event.target.value)}
                />
              </Field>
            </div>
            <Field label="Country">
              <Input
                maxLength={MAX.country}
                disabled={disabled}
                placeholder="Optional"
                aria-label="Country"
                  value={draft.country}
                onChange={(event) => set("country", event.target.value)}
              />
            </Field>
            <Field label="Payment terms">
              {isNew ? (
                <>
                  <Input
                    list="payment-terms"
                    maxLength={MAX.terms}
                    disabled={disabled}
                    placeholder="Pick or type, e.g. Net 30"
                    aria-label="Payment terms"
                  value={draft.payment_terms}
                    onChange={(event) => set("payment_terms", event.target.value)}
                  />
                  <datalist id="payment-terms">
                    {terms.map((term) => (
                      <option key={term} value={term} />
                    ))}
                  </datalist>
                </>
              ) : (
                <p className="pt-1.5">{customer?.payment_terms || "—"}</p>
              )}
            </Field>
            <Field label="Cert">
              <label className="flex items-center gap-2 pt-1.5">
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={draft.cert_default}
                  onChange={(event) => set("cert_default", event.target.checked)}
                />
                Certificate of conformance by default
              </label>
              <p className="mt-1 text-xs text-muted">Used when a PO is matched to this customer. Jobs already created keep their setting.</p>
            </Field>
            <div className="flex flex-wrap items-center gap-3 pt-1">
              {isNew ? (
                <Button disabled={busy || missing.length > 0} onClick={() => void create()}>
                  Create customer
                </Button>
              ) : (
                <Button disabled={disabled || !dirty || missing.length > 0} onClick={() => void save()}>
                  Save to ShopKeeper
                </Button>
              )}
              {isNew && missing.length > 0 ? (
                <span className="text-xs text-muted">Fill in the code, name, street, city, state, ZIP and payment terms.</span>
              ) : null}
              {!isNew && missing.length > 0 ? <span className="text-xs text-amber-800">Enter a name.</span> : null}
            </div>
            {isNew ? (
              <p className="text-xs text-muted">
                Saved in ShopKeeper as Bill To / Ship To (Both), active, sales tax and other charge N/A, taxable code non.
              </p>
            ) : null}
          </CardContent>
        </Card>

        <div className="space-y-3">
          {customer ? (
            <ContactsCard
              code={customer.customer_number}
              contacts={customer.contacts}
              onChange={(contacts) => setCustomer((current) => (current ? { ...current, contacts } : current))}
            />
          ) : isNew ? (
            <Card>
              <CardHeader>
                <CardTitle>Contacts</CardTitle>
              </CardHeader>
              <CardContent className="text-sm text-muted">Create the customer first, then add contacts.</CardContent>
            </Card>
          ) : null}
          {customer && customer.ship_tos.length > 0 ? <ShipTosCard shipTos={customer.ship_tos} /> : null}
        </div>
      </div>
    </div>
  );
}

function Field({ label, narrow, children }: { label: string; narrow?: boolean; children: ReactNode }) {
  return (
    <div className="flex items-start gap-2">
      <span className={cn("shrink-0 pt-1.5 text-[13px] text-ink", narrow ? "w-[2.5rem]" : "w-[6.5rem]")}>{label}</span>
      <div className="min-w-0 flex-1">{children}</div>
    </div>
  );
}

const EMPTY_CONTACT: CustomerContactPayload = { name: "", title: null, email: null, phone: null, notes: null, is_primary: false };

function ContactsCard({
  code,
  contacts,
  onChange,
}: {
  code: string;
  contacts: CustomerContact[];
  onChange: (contacts: CustomerContact[]) => void;
}) {
  // null: nothing being edited; "new": the add form; a number: that contact's id.
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [draft, setDraft] = useState<CustomerContactPayload>(EMPTY_CONTACT);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = (target: number | "new", from?: CustomerContact) => {
    setEditing(target);
    setError(null);
    setDraft(
      from
        ? { name: from.name, title: from.title, email: from.email, phone: from.phone, notes: from.notes, is_primary: from.is_primary }
        : { ...EMPTY_CONTACT, is_primary: contacts.length === 0 },
    );
  };

  const run = async (work: () => Promise<CustomerContact[]>) => {
    setBusy(true);
    try {
      onChange(await work());
      setEditing(null);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  };

  const save = () => {
    const payload: CustomerContactPayload = {
      name: draft.name.trim(),
      title: blankToNull(draft.title ?? ""),
      email: blankToNull(draft.email ?? ""),
      phone: blankToNull(draft.phone ?? ""),
      notes: blankToNull(draft.notes ?? ""),
      is_primary: draft.is_primary,
    };
    return run(() =>
      editing === "new" ? api.addCustomerContact(code, payload) : api.updateCustomerContact(code, editing as number, payload),
    );
  };

  const form = (
    <div className="space-y-2 rounded-md border border-rule bg-head/40 p-3" data-enter-form onKeyDown={handleEnterAdvance}>
      <div className="grid gap-2 sm:grid-cols-2">
        <Input
          autoFocus
          aria-label="Contact name"
          placeholder="Name"
          maxLength={120}
          value={draft.name}
          onChange={(event) => setDraft({ ...draft, name: event.target.value })}
        />
        <Input
          aria-label="Title"
          placeholder="Title (optional)"
          maxLength={120}
          value={draft.title ?? ""}
          onChange={(event) => setDraft({ ...draft, title: event.target.value })}
        />
        <Input
          aria-label="Email"
          type="email"
          placeholder="Email (optional)"
          maxLength={200}
          value={draft.email ?? ""}
          onChange={(event) => setDraft({ ...draft, email: event.target.value })}
        />
        <Input
          aria-label="Phone"
          placeholder="Phone (optional)"
          maxLength={60}
          value={draft.phone ?? ""}
          onChange={(event) => setDraft({ ...draft, phone: event.target.value })}
        />
      </div>
      <Textarea
        aria-label="Notes"
        placeholder="Notes (optional)"
        value={draft.notes ?? ""}
        onChange={(event) => setDraft({ ...draft, notes: event.target.value })}
      />
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-1.5 text-[13px]">
          <input
            type="checkbox"
            checked={draft.is_primary}
            onChange={(event) => setDraft({ ...draft, is_primary: event.target.checked })}
          />
          Primary contact
        </label>
        <div className="ml-auto flex gap-2">
          <Button variant="outline" size="sm" disabled={busy} onClick={() => setEditing(null)}>
            Cancel
          </Button>
          <Button size="sm" disabled={busy || !draft.name.trim()} onClick={() => void save()}>
            {editing === "new" ? "Add contact" : "Save contact"}
          </Button>
        </div>
      </div>
    </div>
  );

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>Contacts</CardTitle>
        {editing === null ? (
          <Button variant="outline" size="sm" onClick={() => start("new")}>
            <Plus className="h-4 w-4" />
            Add contact
          </Button>
        ) : null}
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p className="text-xs text-muted">Kept in this app only, not in ShopKeeper.</p>
        {error ? <p className="text-red-800">{error}</p> : null}
        {editing === "new" ? form : null}
        {contacts.length === 0 && editing !== "new" ? <p className="text-muted">No contacts yet.</p> : null}
        {contacts.length > 0 ? (
          <ul className="divide-y divide-rule-soft">
            {contacts.map((contact) =>
              editing === contact.id ? (
                <li key={contact.id} className="py-2">
                  {form}
                </li>
              ) : (
                <li key={contact.id} className="flex items-start gap-3 py-2">
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <p>
                      <span className="font-semibold">{contact.name}</span>
                      {contact.title ? <span className="text-muted"> · {contact.title}</span> : null}
                      {contact.is_primary ? (
                        <Badge variant="ready" className="ml-2">
                          Primary
                        </Badge>
                      ) : null}
                    </p>
                    {contact.email || contact.phone ? (
                      <p className="text-[13px]">
                        {contact.email ? (
                          <a className="text-accent hover:underline" href={`mailto:${contact.email}`}>
                            {contact.email}
                          </a>
                        ) : null}
                        {contact.email && contact.phone ? <span className="text-muted"> · </span> : null}
                        {contact.phone ? <span className="font-mono">{contact.phone}</span> : null}
                      </p>
                    ) : null}
                    {contact.notes ? <p className="whitespace-pre-wrap text-xs text-muted">{contact.notes}</p> : null}
                  </div>
                  {editing === null ? (
                    <div className="flex shrink-0 gap-1">
                      <Button variant="ghost" size="sm" disabled={busy} onClick={() => start(contact.id, contact)}>
                        Edit
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        disabled={busy}
                        onClick={() => {
                          if (!window.confirm(`Delete contact ${contact.name}?`)) return;
                          void run(() => api.deleteCustomerContact(code, contact.id));
                        }}
                      >
                        Delete
                      </Button>
                    </div>
                  ) : null}
                </li>
              ),
            )}
          </ul>
        ) : null}
      </CardContent>
    </Card>
  );
}

function ShipTosCard({ shipTos }: { shipTos: ShipTo[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Ship-to addresses</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <p className="text-xs text-muted">Separate ship-to records in ShopKeeper. View only.</p>
        {shipTos.map((row) => (
          <div key={row.customer_number} className="rounded-md border border-rule-soft px-3 py-2">
            <p className="font-mono text-xs text-muted">{row.customer_number}</p>
            <p className="font-semibold">{row.company || "—"}</p>
            {row.street ? <p>{row.street}</p> : null}
            {row.suite ? <p>{row.suite}</p> : null}
            <p>{[row.city, [row.state, row.postal_code].filter(Boolean).join(" ")].filter(Boolean).join(", ") || "—"}</p>
            {row.country ? <p>{row.country}</p> : null}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}
