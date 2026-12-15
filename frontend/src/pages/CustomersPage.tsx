import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";

import { api } from "@/api/client";
import { FieldSearch } from "@/components/search/FieldSearch";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useDocumentTitle } from "@/lib/useDocumentTitle";
import { useFieldQuery, type FieldSpec } from "@/lib/useFieldQuery";
import { useListKeyboard } from "@/lib/useListKeyboard";
import { cn } from "@/lib/utils";
import type { CustomerListResponse, CustomerListRow } from "@/types/customers";

const PAGE_SIZE = 200;

// One box: matches the customer code or name anywhere.
const SEARCH_FIELDS: FieldSpec[] = [{ key: "search", placeholder: "Code or name", wide: true }];

export function CustomersPage() {
  useDocumentTitle(["Customers"]);
  const navigate = useNavigate();
  const tableRef = useRef<HTMLDivElement>(null);
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState<CustomerListResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const search = useFieldQuery(SEARCH_FIELDS);
  const showInactive = params.get("inactive") === "1";
  const requestKey = `${search.apiQuery}|${search.page}|${showInactive}`;

  const reload = useCallback(() => {
    const query = new URLSearchParams();
    const text = new URLSearchParams(search.apiQuery).get("search");
    if (text) query.set("q", text);
    if (showInactive) query.set("show_inactive", "true");
    query.set("page_size", String(PAGE_SIZE));
    query.set("page", String(Number.isFinite(search.page) && search.page > 0 ? search.page : 1));
    return api.listCustomers(query);
  }, [search.apiQuery, search.page, showInactive]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    reload()
      .then((result) => {
        if (!cancelled) {
          setData(result);
          setError(null);
          tableRef.current?.scrollTo(0, 0);
        }
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [requestKey, reload]);

  const toggleInactive = (next: boolean) => {
    setParams(
      (prev) => {
        const query = new URLSearchParams(prev);
        if (next) query.set("inactive", "1");
        else query.delete("inactive");
        query.set("page", "1");
        return query;
      },
      { replace: true },
    );
  };

  const pageCount = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const rows = data?.customers ?? [];
  const linkState = { from: "customers", listSearch: search.listSearch };
  // Up/Down highlights a customer, Enter opens it.
  const { rowProps, rowClass } = useListKeyboard(
    rows.length,
    (index) => {
      const row = rows[index];
      if (row) navigate(`/customers/${encodeURIComponent(row.customer_number)}`, { state: linkState });
    },
    requestKey,
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 flex-col gap-2 py-3 md:flex-row md:items-center md:justify-between">
        <div className="flex items-baseline gap-3">
          <h2 className="text-[13px] font-semibold uppercase tracking-[0.06em] text-ink">Customers</h2>
          {data ? <span className="font-mono text-xs text-muted tabular-nums">{data.total} {data.total === 1 ? "customer" : "customers"}</span> : null}
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <FieldSearch fields={SEARCH_FIELDS} values={search.values} onChange={search.setField} onClearAll={search.clearAll} />
          <label className="flex items-center gap-1.5 text-[13px]">
            <input type="checkbox" checked={showInactive} onChange={(event) => toggleInactive(event.target.checked)} />
            Show inactive
          </label>
          <Button asChild>
            <Link to="/customers/new" state={linkState}>
              <Plus className="h-4 w-4" />
              New customer
            </Link>
          </Button>
        </div>
      </div>

      {error ? <div className="shrink-0 border border-red-200 bg-red-50 px-4 py-2 text-[13px] text-red-800">{error}</div> : null}

      <div ref={tableRef} className="min-h-0 flex-1 overflow-auto bg-white">
        {loading && !data ? <p className="px-4 py-6 text-[13px] text-muted">Loading…</p> : null}
        {rows.length > 0 ? (
          <CustomerTable rows={rows} linkState={linkState} rowProps={rowProps} rowClass={rowClass} />
        ) : null}
        {data && rows.length === 0 ? (
          <p className="px-4 py-10 text-center text-[13px] text-muted">
            {search.anyFilled ? "No ShopKeeper customers match that search." : "No ShopKeeper customers found."}
            {!showInactive ? " Tick Show inactive to include inactive customers." : ""}
          </p>
        ) : null}
      </div>

      {data && data.total > data.page_size ? (
        <div className="sticky bottom-0 z-10 flex shrink-0 items-center justify-between border-t border-rule bg-white px-4 py-2">
          <Button variant="outline" size="sm" disabled={search.page <= 1} onClick={() => search.setPage(search.page - 1)}>
            Previous
          </Button>
          <span className="font-mono text-xs text-muted tabular-nums">
            Page {data.page} / {pageCount}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={data.page * data.page_size >= data.total}
            onClick={() => search.setPage(search.page + 1)}
          >
            Next
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function CustomerTable({
  rows,
  linkState,
  rowProps,
  rowClass,
}: {
  rows: CustomerListRow[];
  linkState: object;
  rowProps: (index: number) => object;
  rowClass: (index: number) => string | undefined;
}) {
  return (
    <table className="data-table">
      <thead>
        <tr>
          <th>Code</th>
          <th>Name</th>
          <th>City</th>
          <th>State</th>
          <th>Payment terms</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => (
          <tr key={row.customer_number} {...rowProps(index)} className={cn(!row.active && "text-muted", rowClass(index))}>
            <td className="font-mono font-medium">
              <Link
                className="text-accent hover:underline"
                to={`/customers/${encodeURIComponent(row.customer_number)}`}
                state={linkState}
              >
                {row.customer_number}
              </Link>
            </td>
            <td className="max-w-[360px] truncate">{row.company || "—"}</td>
            <td>{row.city || "—"}</td>
            <td>{row.state || "—"}</td>
            <td>{row.payment_terms || "—"}</td>
            <td className="space-x-1">
              {!row.active ? <Badge variant="muted">Inactive</Badge> : null}
              {row.credit_hold ? <Badge variant="danger">Credit hold</Badge> : null}
              {row.active && !row.credit_hold ? <span className="text-muted">—</span> : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
