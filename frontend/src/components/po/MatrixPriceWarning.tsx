import { useEffect, useState } from "react";

import { api } from "@/api/client";
import { formatDate, formatUsd } from "@/lib/utils";
import { wholeQty } from "@/lib/usePriceAutofill";
import type { MatrixPriceCheck } from "@/types/po";

const DEBOUNCE_MS = 500;

/**
 * Non-blocking note when a line's unit price differs from the current price-matrix break for its
 * quantity (e.g. the PO's own price), or when the part's price matrix has only expired rows (shown even
 * before a price is entered). Shows nothing when they match or the part has no matrix. Never stops
 * Create job.
 */
export function MatrixPriceWarning({
  customer,
  part,
  rev,
  quantity,
  price,
}: {
  customer: string | null | undefined;
  part: string | null | undefined;
  rev: string | null | undefined;
  quantity: string;
  price: string;
}) {
  const [check, setCheck] = useState<MatrixPriceCheck | null>(null);
  const qty = wholeQty(quantity || "");
  const linePrice = (price || "").trim();

  useEffect(() => {
    if (!customer || !part || !qty) {
      setCheck(null);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      api
        .checkMatrixPrice(customer, part, rev || "", qty, linePrice)
        .then((result) => {
          if (!cancelled) setCheck(result);
        })
        .catch(() => {
          if (!cancelled) setCheck(null); // a convenience check: stay quiet if ShopKeeper can't be reached
        });
    }, DEBOUNCE_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [customer, part, rev, qty, linePrice]);

  if (!check) return null;
  if (check.matrix_expired_date) {
    return (
      <p className="text-xs text-amber-800" role="status">
        Price matrix expired {formatDate(check.matrix_expired_date)} — no current matrix price to compare with.
      </p>
    );
  }
  if (check.matrix_price == null) return null;
  return (
    <p className="text-xs text-amber-800" role="status">
      PO price {formatUsd(check.line_price)} differs from the price matrix {formatUsd(check.matrix_price)} (qty break{" "}
      {check.qty_break}).
    </p>
  );
}
