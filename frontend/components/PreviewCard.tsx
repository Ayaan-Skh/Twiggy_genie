"use client";

import { PreviewData } from "@/lib/api";

interface PreviewCardProps {
  preview: PreviewData;
  disabled?: boolean;
  onConfirm: () => void;
  onEdit: () => void;
}

export default function PreviewCard({
  preview,
  disabled,
  onConfirm,
  onEdit,
}: PreviewCardProps) {
  return (
    <div className="mt-3 rounded-xl border border-emerald-300 bg-emerald-50/50 p-4 text-xs dark:border-emerald-800 dark:bg-emerald-950/30">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold">Order Preview</h3>
        <span className="font-mono text-[10px] text-zinc-500">
          {preview.confirmation_id}
        </span>
      </div>

      <ul className="mt-2 space-y-1">
        {preview.items.map((it) => (
          <li key={it.dish_id} className="flex justify-between">
            <span>
              {it.qty}× {it.name}
            </span>
            <span>₹{it.line_total}</span>
          </li>
        ))}
      </ul>

      <div className="mt-2 flex justify-between border-t border-emerald-200 pt-2 text-sm font-semibold dark:border-emerald-900">
        <span>Total</span>
        <span>
          ₹{preview.total} • {preview.eta_minutes} min
        </span>
      </div>

      <p className="mt-1 text-zinc-600 dark:text-zinc-400">
        Deliver to: {preview.deliver_to.address_line}
      </p>

      <ul className="mt-2 space-y-1">
        {preview.checks.map((c) => (
          <li key={c.name} className="flex items-start gap-1.5">
            <span className={c.passed ? "text-emerald-600" : "text-amber-600"}>
              {c.passed ? "✓" : "!"}
            </span>
            <span>
              <strong className="capitalize">{c.name.replace("_", " ")}:</strong>{" "}
              {c.detail}
            </span>
          </li>
        ))}
      </ul>

      {preview.needs_high_value_ack && (
        <p className="mt-2 rounded bg-amber-100 p-2 text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          Over ₹2,000: please tap Confirm to approve (voice &quot;yes&quot; is disabled for
          high-value orders).
        </p>
      )}

      <div className="mt-3 flex gap-2">
        <button
          type="button"
          disabled={disabled}
          onClick={onConfirm}
          className="flex-1 rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
        >
          Confirm Order
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={onEdit}
          className="rounded-lg border border-zinc-300 bg-white px-3 py-2 text-xs font-medium hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-900 dark:hover:bg-zinc-800"
        >
          Edit
        </button>
      </div>
    </div>
  );
}
