import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, Copy } from "lucide-react";

import {
  copyPoSummary,
  fillSummaryHeader,
  readSummaryHeader,
  type PoSummaryCopyRow,
  type SummaryContext,
} from "@/lib/copyPoSummary";
import { Button } from "@/components/ui/button";

type Props = SummaryContext & { rows: PoSummaryCopyRow[]; disabled?: boolean };

/** A dropdown under the button: tick the lines to include (or all), then Copy. */
export function CopyPoSummaryButton({ rows, disabled, poNumber, customer }: Props) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const wrap = useRef<HTMLDivElement>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  useEffect(() => {
    if (!open) return;
    const onDown = (event: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={wrap} className="relative">
      <Button
        type="button"
        variant="outline"
        size="sm"
        aria-expanded={open}
        disabled={disabled || rows.length === 0}
        onClick={() => setOpen((value) => !value)}
      >
        <Copy className="h-3.5 w-3.5" />
        {copied ? "Copied" : "Copy PO summary"}
        <ChevronDown className="h-3.5 w-3.5" />
      </Button>
      {open ? (
        <CopySummaryMenu
          rows={rows}
          poNumber={poNumber}
          customer={customer}
          onClose={() => setOpen(false)}
          onCopied={() => {
            setOpen(false);
            setCopied(true);
            window.clearTimeout(timer.current);
            timer.current = window.setTimeout(() => setCopied(false), 2000);
          }}
        />
      ) : null}
    </div>
  );
}

function CopySummaryMenu({
  rows,
  poNumber,
  customer,
  onClose,
  onCopied,
}: SummaryContext & { rows: PoSummaryCopyRow[]; onClose: () => void; onCopied: () => void }) {
  const [picked, setPicked] = useState<boolean[]>(() => rows.map(() => true));
  const header = fillSummaryHeader(readSummaryHeader(), { poNumber, customer });
  const [withHeader, setWithHeader] = useState(Boolean(header));
  const [error, setError] = useState<string | null>(null);
  const chosen = rows.filter((_, index) => picked[index]);
  const allPicked = chosen.length === rows.length;
  const somePicked = chosen.length > 0 && !allPicked;

  const copy = () => {
    if (!chosen.length) return;
    setError(null);
    copyPoSummary(chosen, withHeader ? header : "")
      .then(onCopied)
      .catch(() => setError("The browser blocked the copy. Try again."));
  };

  return (
    <div className="absolute left-0 top-full sm:left-auto sm:right-0 z-40 mt-1 w-[min(26rem,calc(100vw-4rem))] rounded-md border border-rule bg-white text-sm text-ink shadow-lg">
      <label className="flex items-center gap-2 border-b border-rule-soft px-3 py-2 font-semibold">
        <input
          type="checkbox"
          checked={allPicked}
          ref={(el) => {
            if (el) el.indeterminate = somePicked;
          }}
          onChange={() => setPicked(rows.map(() => !allPicked))}
        />
        All lines
      </label>
      <div className="max-h-64 overflow-auto py-1">
        {rows.map((row, index) => (
          <label key={index} className="flex cursor-pointer items-center gap-2 px-3 py-1 hover:bg-accent-soft">
            <input
              type="checkbox"
              checked={picked[index]}
              onChange={(event) => setPicked(picked.map((value, i) => (i === index ? event.target.checked : value)))}
            />
            <span className="w-8 shrink-0 text-right font-mono text-xs text-muted">{row.line || "—"}</span>
            <span className="min-w-0 flex-1 truncate font-mono">
              {row.part || "—"}
              {row.rev ? <span className="text-muted"> rev {row.rev}</span> : null}
            </span>
            <span className="shrink-0 font-mono text-xs text-muted">
              {row.qty || "—"} × {row.unitPrice || "—"}
            </span>
          </label>
        ))}
      </div>
      <div className="space-y-2 border-t border-rule-soft px-3 py-2">
        {header ? (
          <label className="flex items-start gap-2" title={header}>
            <input
              type="checkbox"
              className="mt-0.5"
              checked={withHeader}
              onChange={(event) => setWithHeader(event.target.checked)}
            />
            <span className="min-w-0">
              Include header
              <span className="line-clamp-3 block whitespace-pre-line text-xs text-muted">{header}</span>
            </span>
          </label>
        ) : (
          <p className="text-xs text-muted">
            No header set.{" "}
            <Link to="/settings/advanced" className="font-semibold text-accent hover:underline" onClick={onClose}>
              Add one in Advanced settings
            </Link>
          </p>
        )}
        {error ? <p className="text-xs text-red-800">{error}</p> : null}
        <Button type="button" size="sm" className="w-full" disabled={!chosen.length} onClick={copy}>
          <Copy className="h-3.5 w-3.5" />
          {chosen.length ? `Copy ${chosen.length} ${chosen.length === 1 ? "line" : "lines"}` : "Pick at least one line"}
        </Button>
      </div>
    </div>
  );
}
