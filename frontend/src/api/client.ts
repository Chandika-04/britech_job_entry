import type {
  CertTemplate,
  CreatePrintResult,
  CustomerLookupResponse,
  CustomerSuggestion,
  DirectPrintResult,
  JobHeaderPayload,
  JobPage,
  MaterialOption,
  PartEditor,
  PartHeaderPayload,
  PartListResponse,
  PartLookupResponse,
  PartPicture,
  PoDetail,
  PoDraft,
  PoListResponse,
  MatrixPriceCheck,
  PriceLookupResponse,
  PriceMatrixPayload,
  PriceQuote,
  PrintStatus,
  ShopKeeperPoListResponse,
  ShopKeeperPoPage,
  ShopKeeperShipperListResponse,
  ShopKeeperShipperPage,
} from "@/types/po";
import type {
  CustomerContact,
  CustomerContactPayload,
  CustomerCreatePayload,
  CustomerListResponse,
  CustomerPage,
  CustomerSavePayload,
} from "@/types/customers";
import { emptyToNull, parseMoney } from "@/lib/utils";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export class ApiError extends Error {
  status: number;
  /** Stable name for errors the UI acts on, e.g. "job_on_shipper". */
  code: string | null;

  constructor(message: string, status: number, code: string | null = null) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** Delete refused because the job is on a shipper; retry with unlinkShipper to take it off and delete. */
export function isJobOnShipper(error: unknown): error is ApiError {
  return error instanceof ApiError && error.code === "job_on_shipper";
}

/**
 * Runs a job delete; if the job is on a shipper, asks (browser confirm) whether to take it off the shipper
 * and delete it, and retries with unlink on yes. "No" ends with an error saying nothing was deleted.
 */
export async function deleteJobAskingAboutShipper<T>(run: (unlinkShipper: boolean) => Promise<T>): Promise<T> {
  try {
    return await run(false);
  } catch (err) {
    if (!isJobOnShipper(err)) throw err;
    if (!window.confirm(`${err.message} The shipper itself stays in ShopKeeper with its other jobs.`)) {
      throw new Error("Job not deleted. It is still on its shipper.");
    }
    return run(true);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    throw await apiError(response);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

async function apiError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as { detail?: string; code?: string };
    if (body.detail) return new ApiError(body.detail, response.status, body.code ?? null);
  } catch {
    // keep default
  }
  return new ApiError("Something went wrong. Please try again.", response.status);
}

async function requestPdf(path: string, init?: RequestInit): Promise<Blob> {
  const response = await fetch(`${API_BASE}${path}`, init);
  if (!response.ok) {
    throw await apiError(response);
  }
  return response.blob();
}

function toNumberOrNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed.length ? trimmed : null;
}

export function draftToPayload(draft: PoDraft) {
  return {
    po_number: emptyToNull(draft.po_number),
    customer_name: emptyToNull(draft.customer_name),
    order_date: emptyToNull(draft.order_date),
    requested_ship_date: emptyToNull(draft.requested_ship_date),
    buyer_contact: emptyToNull(draft.buyer_contact),
    buyer_notes: emptyToNull(draft.buyer_notes),
    bill_to: emptyToNull(draft.bill_to),
    ship_to: emptyToNull(draft.ship_to),
    line_items: draft.line_items.map((item) => ({
      id: item.id,
      line_number: item.line_number.trim() ? Number(item.line_number) : null,
      customer_part_number: emptyToNull(item.customer_part_number),
      revision: emptyToNull(item.revision),
      description: emptyToNull(item.description),
      quantity: toNumberOrNull(item.quantity),
      unit_price: parseMoney(item.unit_price),
      uom: emptyToNull(item.uom),
      due_date: emptyToNull(item.due_date),
      notes: emptyToNull(item.notes),
    })),
  };
}

export const api = {
  health() {
    return request<{ status: string; worker_enabled?: boolean; worker_alive?: boolean }>("/api/health");
  },
  listPos(params: URLSearchParams) {
    return request<PoListResponse>(`/api/po?${params.toString()}`);
  },
  getPo(id: number | string) {
    return request<PoDetail>(`/api/po/${id}`);
  },
  async upload(file: File) {
    const body = new FormData();
    body.append("file", file);
    return request<{ id: number; status: string; message: string }>("/api/upload", {
      method: "POST",
      body,
    });
  },
  createManual(draft?: PoDraft) {
    return request<PoDetail>("/api/po/manual", {
      method: "POST",
      ...(draft
        ? {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(draftToPayload(draft)),
          }
        : {}),
    });
  },
  saveDraft(id: number | string, draft: PoDraft) {
    return request<PoDetail>(`/api/po/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(draftToPayload(draft)),
    });
  },
  review(id: number | string, action: "save_draft" | "confirm", draft: PoDraft) {
    return request<PoDetail>(`/api/po/${id}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, po: draftToPayload(draft) }),
    });
  },
  reextract(id: number | string) {
    return request<{ id: number; status: string; message: string }>(`/api/po/${id}/reextract`, {
      method: "POST",
    });
  },
  deletePo(id: number | string) {
    return request<{ message: string }>(`/api/po/${id}`, { method: "DELETE" });
  },
  attachmentUrl(id: number | string) {
    return `${API_BASE}/api/po/${id}/attachment`;
  },
  pageUrl(id: number | string, page: number) {
    return `${API_BASE}/api/po/${id}/attachment/page/${page}`;
  },
  lookupCustomers(query: string) {
    const params = new URLSearchParams({ q: query });
    return request<CustomerLookupResponse>(`/api/shopkeeper/customers?${params.toString()}`);
  },
  suggestCustomer(poId: number | string) {
    return request<CustomerSuggestion>(`/api/po/${poId}/customer-suggestion`);
  },
  lookupParts(partNumber: string, partRevision?: string) {
    const params = new URLSearchParams({ part_number: partNumber });
    if (partRevision) params.set("part_revision", partRevision);
    return request<PartLookupResponse>(`/api/shopkeeper/parts?${params.toString()}`);
  },
  /** allCustomers widens job history to every customer; then the customer may be left blank. */
  lookupPrices(customerNumber: string, partNumber: string, partRevision: string, quantity?: string, allCustomers = false) {
    const params = new URLSearchParams({
      customer_number: customerNumber,
      part_number: partNumber,
      part_revision: partRevision,
    });
    const qty = quantity?.trim();
    if (qty) params.set("quantity", qty);
    if (allCustomers) params.set("all_customers", "true");
    return request<PriceLookupResponse>(`/api/shopkeeper/prices?${params.toString()}`);
  },
  suggestPrice(customerNumber: string, partNumber: string, partRevision: string, quantity: number) {
    const params = new URLSearchParams({
      customer_number: customerNumber,
      part_number: partNumber,
      part_revision: partRevision,
      quantity: String(quantity),
    });
    return request<PriceQuote | null>(`/api/shopkeeper/prices/suggest?${params.toString()}`);
  },
  checkMatrixPrice(customerNumber: string, partNumber: string, partRevision: string, quantity: number, unitPrice: string) {
    const params = new URLSearchParams({
      customer_number: customerNumber,
      part_number: partNumber,
      part_revision: partRevision,
      quantity: String(quantity),
      unit_price: unitPrice,
    });
    return request<MatrixPriceCheck | null>(`/api/shopkeeper/prices/check?${params.toString()}`);
  },
  listShopKeeperPurchaseOrders(params: URLSearchParams) {
    return request<ShopKeeperPoListResponse>(`/api/shopkeeper/purchase-orders?${params.toString()}`);
  },
  getShopKeeperPo(customerCode: string, poNumber: string) {
    const params = new URLSearchParams({ customer_code: customerCode, po: poNumber });
    return request<ShopKeeperPoPage>(`/api/shopkeeper/purchase-orders/detail?${params.toString()}`);
  },
  listShopKeeperShippers(params: URLSearchParams) {
    return request<ShopKeeperShipperListResponse>(`/api/shopkeeper/shippers?${params.toString()}`);
  },
  getShipper(shipNumber: string) {
    return request<ShopKeeperShipperPage>(`/api/shopkeeper/shippers/${encodeURIComponent(shipNumber)}`);
  },
  resolveCustomer(poId: number | string, lineId: number | string, customerNumber: string, applyToAllLines = true) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/resolve-customer`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ customer_number: customerNumber, apply_to_all_lines: applyToAllLines }),
    });
  },
  resolvePart(poId: number | string, lineId: number | string, partNumber: string, partRevision: string) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/resolve-part`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ part_number: partNumber, part_revision: partRevision }),
    });
  },
  setCertRequired(poId: number | string, lineId: number | string, certRequired: boolean, applyToAllLines = false) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/cert-required`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cert_required: certRequired, apply_to_all_lines: applyToAllLines }),
    });
  },
  acknowledgeCreditHold(poId: number | string, lineId: number | string) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/acknowledge-credit-hold`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ acknowledge: true }),
    });
  },
  acknowledgeDuplicate(poId: number | string, lineId: number | string) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/acknowledge-duplicate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ acknowledge: true }),
    });
  },
  skipLine(poId: number | string, lineId: number | string, reason?: string) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/skip`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason: reason || "Reviewer skipped ShopKeeper job creation." }),
    });
  },
  createJob(poId: number | string, lineId: number | string) {
    return request<CreatePrintResult>(`/api/po/${poId}/lines/${lineId}/create-job`, { method: "POST" });
  },
  getJob(jobNumber: string) {
    return request<JobPage>(`/api/jobs/${encodeURIComponent(jobNumber)}`);
  },
  /** unlinkShipper takes the job off its shipper first; without it a job on a shipper is refused (isJobOnShipper). */
  deleteShopKeeperJob(jobNumber: string, unlinkShipper = false) {
    const query = unlinkShipper ? "?unlink_shipper=true" : "";
    return request<void>(`/api/jobs/${encodeURIComponent(jobNumber)}${query}`, { method: "DELETE" });
  },
  deleteShopKeeperJobForLine(poId: number | string, lineId: number | string, unlinkShipper = false) {
    const query = unlinkShipper ? "?unlink_shipper=true" : "";
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/delete-shopkeeper-job${query}`, { method: "POST" });
  },
  saveJob(jobNumber: string, payload: JobHeaderPayload) {
    return request<JobPage>(`/api/jobs/${encodeURIComponent(jobNumber)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  saveJobOperations(jobNumber: string, operations: JobPage["operations"]) {
    return request<JobPage["operations"]>(`/api/jobs/${encodeURIComponent(jobNumber)}/operations`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ operations }),
    });
  },
  copyJobTemplate(jobNumber: string, templateId: number) {
    return request<JobPage["operations"]>(`/api/jobs/${encodeURIComponent(jobNumber)}/copy-template`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template_id: templateId }),
    });
  },
  copyJobPartOps(jobNumber: string) {
    return request<JobPage["operations"]>(`/api/jobs/${encodeURIComponent(jobNumber)}/copy-part-ops`, {
      method: "POST",
    });
  },
  getTravelerPdf(jobNumber: string) {
    return requestPdf(`/api/jobs/${encodeURIComponent(jobNumber)}/print/traveler`);
  },
  getCertificationPdf(jobNumber: string) {
    return requestPdf(`/api/jobs/${encodeURIComponent(jobNumber)}/print/certification`);
  },
  markTravelerPrinted(jobNumber: string) {
    return request<void>(`/api/jobs/${encodeURIComponent(jobNumber)}/print/mark-traveler`, { method: "POST" });
  },
  getShipperPdf(shipNumber: string, copies: string[], preparedBy?: string | null) {
    const params = new URLSearchParams();
    for (const copy of copies) params.append("copies", copy);
    if (preparedBy) params.set("prepared_by", preparedBy);
    return requestPdf(`/api/shopkeeper/shippers/${encodeURIComponent(shipNumber)}/print?${params.toString()}`);
  },
  getPrintStatus() {
    return request<PrintStatus>("/api/print/status");
  },
  printJobDirect(jobNumber: string, documents: { traveler: boolean; certification: boolean; printer?: string | null }) {
    return request<DirectPrintResult>(`/api/jobs/${encodeURIComponent(jobNumber)}/print/direct`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(documents),
    });
  },
  printShipperDirect(shipNumber: string, copies: string[], preparedBy?: string | null, printer?: string | null) {
    return request<DirectPrintResult>(`/api/shopkeeper/shippers/${encodeURIComponent(shipNumber)}/print/direct`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ copies, prepared_by: preparedBy ?? null, printer: printer || null }),
    });
  },
  markShipperPrinted(shipNumber: string) {
    return request<void>(`/api/shopkeeper/shippers/${encodeURIComponent(shipNumber)}/print/mark`, { method: "POST" });
  },
  listParts(params: URLSearchParams) {
    return request<PartListResponse>(`/api/parts?${params.toString()}`);
  },
  listCustomers(params: URLSearchParams) {
    return request<CustomerListResponse>(`/api/customers?${params.toString()}`);
  },
  getCustomer(code: string) {
    return request<CustomerPage>(`/api/customers/${encodeURIComponent(code)}`);
  },
  /** Name, address and cert default go to ShopKeeper; the code never changes. */
  saveCustomer(code: string, payload: CustomerSavePayload) {
    return request<CustomerPage>(`/api/customers/${encodeURIComponent(code)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  createCustomer(payload: CustomerCreatePayload) {
    return request<CustomerPage>("/api/customers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  listPaymentTerms() {
    return request<{ terms: string[] }>("/api/customers/payment-terms");
  },
  addCustomerContact(code: string, payload: CustomerContactPayload) {
    return request<CustomerContact[]>(`/api/customers/${encodeURIComponent(code)}/contacts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  updateCustomerContact(code: string, contactId: number, payload: CustomerContactPayload) {
    return request<CustomerContact[]>(`/api/customers/${encodeURIComponent(code)}/contacts/${contactId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  deleteCustomerContact(code: string, contactId: number) {
    return request<CustomerContact[]>(`/api/customers/${encodeURIComponent(code)}/contacts/${contactId}`, {
      method: "DELETE",
    });
  },
  createPart(payload: PartHeaderPayload) {
    return request<PartEditor>(`/api/parts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  getPart(pmLinkId: number | string) {
    return request<PartEditor>(`/api/parts/${pmLinkId}`);
  },
  listMaterials(includeHidden = false) {
    return request<MaterialOption[]>(`/api/settings/materials${includeHidden ? "?include_hidden=true" : ""}`);
  },
  addMaterial(name: string) {
    return request<MaterialOption[]>(`/api/settings/materials`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
  },
  setMaterialActive(id: number, active: boolean) {
    return request<MaterialOption[]>(`/api/settings/materials/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ active }),
    });
  },
  reorderMaterials(ids: number[]) {
    return request<MaterialOption[]>(`/api/settings/materials/order`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    });
  },
  listCertTemplates() {
    return request<CertTemplate[]>(`/api/settings/cert-templates`);
  },
  createCertTemplate(payload: { id: string; description: string | null; text: string }) {
    return request<CertTemplate[]>(`/api/settings/cert-templates`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  updateCertTemplate(id: string, payload: { description: string | null; text: string; rowversion: string | null }) {
    // IDs can contain spaces or "/", so encode each path segment.
    const path = id.split("/").map(encodeURIComponent).join("/");
    return request<CertTemplate[]>(`/api/settings/cert-templates/${path}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  savePartHeader(pmLinkId: number | string, payload: PartHeaderPayload) {
    return request<PartEditor>(`/api/parts/${pmLinkId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  savePartOperations(pmLinkId: number | string, operations: PartEditor["operations"]) {
    return request<PartEditor["operations"]>(`/api/parts/${pmLinkId}/operations`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ operations }),
    });
  },
  copyPartTemplate(pmLinkId: number | string, templateId: number) {
    return request<PartEditor["operations"]>(`/api/parts/${pmLinkId}/copy-template`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ template_id: templateId }),
    });
  },
  addPartPrice(pmLinkId: number | string, payload: PriceMatrixPayload) {
    return request<PartEditor>(`/api/parts/${pmLinkId}/prices`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  updatePartPrice(pmLinkId: number | string, pmpmId: number, payload: PriceMatrixPayload) {
    return request<PartEditor>(`/api/parts/${pmLinkId}/prices/${pmpmId}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },
  deletePartPrice(pmLinkId: number | string, pmpmId: number, rowversion: string | null) {
    const params = new URLSearchParams();
    if (rowversion) params.set("rowversion", rowversion);
    return request<PartEditor>(`/api/parts/${pmLinkId}/prices/${pmpmId}?${params.toString()}`, { method: "DELETE" });
  },
  setQualityHold(pmLinkId: number | string, hold: boolean, note?: string | null) {
    return request<PartEditor>(`/api/parts/${pmLinkId}/quality-hold`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ hold, note: note || null }),
    });
  },
  linkCert(pmLinkId: number | string, ctxtId: string) {
    return request<PartEditor>(`/api/parts/${pmLinkId}/certs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ctxt_id: ctxtId }),
    });
  },
  unlinkCert(pmLinkId: number | string, ctxtId: string) {
    return request<PartEditor>(`/api/parts/${pmLinkId}/certs/${encodeURIComponent(ctxtId)}`, { method: "DELETE" });
  },
  async uploadPartPicture(pmLinkId: number | string, file: File) {
    return request<PartPicture>(`/api/parts/${pmLinkId}/pictures`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: file.name }),
    });
  },
  unlinkPartPicture(pmLinkId: number | string, pmpId: number) {
    return request<PartEditor>(`/api/parts/${pmLinkId}/pictures/${pmpId}`, { method: "DELETE" });
  },
  partPictureUrl(pmLinkId: number | string, pmpId: number) {
    return `${API_BASE}/api/parts/${pmLinkId}/pictures/${pmpId}`;
  },
  partPreviewUrl(target: { pmLinkId?: number | null; partNumber?: string | null; partRevision?: string | null }) {
    if (target.pmLinkId) return `${API_BASE}/api/parts/${target.pmLinkId}/preview-picture`;
    const part = (target.partNumber || "").trim();
    if (!part) return null;
    const params = new URLSearchParams({ part_number: part, part_revision: (target.partRevision || "").trim() });
    return `${API_BASE}/api/parts/preview-picture?${params.toString()}`;
  },
  createShipper(poId: number | string, preparedBy?: string | null) {
    return request<PoDetail>(`/api/po/${poId}/create-shipper`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prepared_by: preparedBy ?? null }),
    });
  },
  unskipLine(poId: number | string, lineId: number | string) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/unskip`, { method: "POST" });
  },
  resetErp(poId: number | string, lineId: number | string, reason?: string) {
    return request<PoDetail>(`/api/po/${poId}/lines/${lineId}/reset-erp`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reason: reason || "Admin reset after ShopKeeper job was deleted." }),
    });
  },
};
