import { useState } from "react";

import { api } from "@/api/client";
import { Button } from "@/components/ui/button";
import { cn, formatDate, formatUsd } from "@/lib/utils";
import type { PriceQuote } from "@/types/po";

const SOURCE_LABELS: Record<string, string> = {
  contract: "Contract",
  matrix: "Price matrix",
  history: "Job history",
  proposal: "Proposal",
};

const CURRENT_SOURCES = new Set(["contract", "matrix"]);

// The second number stays available on hover: the customer PO for a past job, the quote # for a proposal.
function referenceTitle(quote: PriceQuote): string | undefined {
  if (!quote.po_number) return undefined;
  return quote.source === "proposal" ? `Quote ${quote.po_number}` : `Customer PO ${quote.po_number}`;
}

function historyTime(quote: PriceQuote): number {
  if (!quote.order_date) return Number.NEGATIVE_INFINITY;
  const parsed = Date.parse(quote.order_date);
  return Number.isNaN(parsed) ? Number.NEGATIVE_INFINITY : parsed;
}

// Contract and current matrix rows, then expired matrix rows (greyed, never picked), then history.
function orderedQuotes(quotes: PriceQuote[]): PriceQuote[] {
  const current: PriceQuote[] = [];
  const expired: PriceQuote[] = [];
  const history: PriceQuote[] = [];
  for (const quote of quotes) {
    if (quote.expired) expired.push(quote);
    else if (CURRENT_SOURCES.has(quote.source)) current.push(quote);
    else history.push(quote);
  }
  history.sort((a, b) => {
    const byDate = historyTime(b) - historyTime(a);
    if (byDate !== 0) return byDate;
    return (b.job_number || "").localeCompare(a.job_number || "");
  });
  return [...current, ...expired, ...history];
}

function dateCell(quote: PriceQuote): string {
  // Matrix prices show when they expire; job and proposal prices show when they were used.
  if (quote.source !== "matrix") return formatDate(quote.order_date);
  if (quote.expired) return `Expired ${formatDate(quote.expires)}`;
  return quote.expires ? `Expires ${formatDate(quote.expires)}` : "No expiry";
}

interface Props {
  customerNumber: string | null;
  partNumber: string | null;
  partRevision: string | null;
  quantity?: string;
  disabled?: boolean;
  currentPrice?: string;
  pickLabel?: string;
  /** Leave out for a view-only lookup (rows are not clickable). */
  onPick?: (price: string) => void;
  onAfterPick?: () => void;
}

export function PriceLookup({
  customerNumber,
  partNumber,
  partRevision,
  quantity,
  disabled,
  currentPrice,
  pickLabel,
  onPick,
  onAfterPick,
}: Props) {
  const [quotes, setQuotes] = useState<PriceQuote[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  // Prices cover every revision of the part number; the revision only picks which price matrix to show.
  const ready = Boolean(customerNumber && partNumber);
  const showing = open && quotes !== null;
  const pickable = Boolean(onPick) && !disabled;

  const search = async () => {
    if (!customerNumber || !partNumber) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.lookupPrices(customerNumber, partNumber, partRevision ?? "", quantity);
      setQuotes(result.quotes);
      setOpen(true);
      if (result.quotes.length === 0) setError("No contract, matrix, job, or proposal prices found for this customer and part.");
    } catch (err) {
      setQuotes([]);
      setOpen(true);
      setError(err instanceof Error ? err.message : "Price lookup failed.");
    } finally {
      setBusy(false);
    }
  };

  const toggle = () => {
    if (showing) {
      setOpen(false);
      return;
    }
    if (quotes) {
      setOpen(true);
      return;
    }
    void search();
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="outline" size="sm" disabled={disabled || busy || !ready} onClick={toggle}>
          {busy ? "Looking up…" : showing ? "Hide prices" : "Price lookup"}
        </Button>
        {currentPrice ? <span className="font-mono text-xs tabular-nums">{currentPrice}</span> : null}
        {!ready ? <span className="text-xs text-muted">Match the customer and ShopKeeper part first.</span> : null}
      </div>
      {showing && error ? <p className="text-xs text-muted">{error}</p> : null}
      {showing && quotes && quotes.length > 0 ? (
        // Auto-width columns that never wrap; in a narrow spot (the Review page line details) the table
        // scrolls sideways instead of squeezing Qty into the job number.
        <div className="max-h-72 min-w-0 overflow-auto rounded-md border border-rule bg-white">
          <table className="data-table [&_td]:whitespace-nowrap">
            <thead>
              <tr>
                <th>Source</th>
                <th className="num">Price</th>
                <th className="num">Qty</th>
                <th>Rev</th>
                <th className="pl-5">Job / proposal #</th>
                <th>Date</th>
                {pickLabel && onPick ? <th /> : null}
              </tr>
            </thead>
            <tbody>
              {orderedQuotes(quotes).map((quote, index) => {
                // Expired matrix rows are for reference only: greyed out and never picked.
                const rowPickable = pickable && !quote.expired;
                return (
                <tr
                  key={`${quote.source}-${quote.expired ? "x" : ""}${quote.job_number ?? quote.quantity ?? index}-${quote.unit_price}-${index}`}
                  className={cn(
                    rowPickable ? "pick-row" : onPick ? "pick-row is-disabled" : undefined,
                    quote.expired && "text-faint",
                  )}
                  title={quote.expired ? "Expired price matrix row: not used for prices." : undefined}
                  tabIndex={!rowPickable || pickLabel ? undefined : 0}
                  onClick={() => {
                    if (!rowPickable || pickLabel) return;
                    onPick?.(formatUsd(quote.unit_price));
                    onAfterPick?.();
                  }}
                  onKeyDown={(event) => {
                    if (!rowPickable || pickLabel) return;
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      onPick?.(formatUsd(quote.unit_price));
                      onAfterPick?.();
                    }
                  }}
                >
                  <td>{SOURCE_LABELS[quote.source] ?? quote.source}</td>
                  <td className="num font-mono">{formatUsd(quote.unit_price)}</td>
                  <td className="num font-mono">{quote.quantity ?? "—"}</td>
                  <td className="font-mono text-xs">{quote.part_revision || "—"}</td>
                  <td className="pl-5 font-mono text-xs" title={referenceTitle(quote)}>
                    {/* One number: the job number for past jobs, the proposal number for proposals. */}
                    {quote.job_number || quote.note || "—"}
                  </td>
                  <td className="whitespace-nowrap font-mono text-xs">
                    {dateCell(quote)}
                    {quote.expired_break_qty != null ? (
                      <span className="ml-2 font-sans text-amber-800">
                        qty {quote.expired_break_qty} break expired {formatDate(quote.expired_break_date)}
                      </span>
                    ) : null}
                  </td>
                  {pickLabel && onPick ? (
                    <td>
                      <Button
                        type="button"
                        size="sm"
                        disabled={disabled || quote.expired}
                        onClick={() => {
                          onPick?.(formatUsd(quote.unit_price));
                          onAfterPick?.();
                        }}
                      >
                        {pickLabel}
                      </Button>
                    </td>
                  ) : null}
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
