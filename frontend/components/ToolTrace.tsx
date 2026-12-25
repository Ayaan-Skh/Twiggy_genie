"use client";

import { useState } from "react";

export interface TraceEntry {
  name: string;
  args: Record<string, unknown>;
  ok?: boolean;
  ms?: number;
  summary?: string;
}

export default function ToolTrace({ items }: { items: TraceEntry[] }) {
  const [open, setOpen] = useState(false);
  if (!items || items.length === 0) return null;

  return (
    <div className="mt-2 rounded-lg border border-zinc-200 bg-zinc-50 text-xs dark:border-zinc-800 dark:bg-zinc-950">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between px-3 py-1.5 font-medium text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
      >
        <span>Tools used ({items.length})</span>
        <span>{open ? "Hide" : "Show"}</span>
      </button>
      {open && (
        <ul className="space-y-1.5 border-t border-zinc-200 p-2 dark:border-zinc-800">
          {items.map((t, i) => (
            <li
              key={`${t.name}-${i}`}
              className="rounded border border-zinc-200 bg-white p-2 font-mono text-[11px] dark:border-zinc-800 dark:bg-zinc-900"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold">{t.name}</span>
                <span className="flex items-center gap-2">
                  {typeof t.ms === "number" && (
                    <span className="text-zinc-500">{t.ms} ms</span>
                  )}
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] ${
                      t.ok === false
                        ? "bg-red-100 text-red-700 dark:bg-red-950 dark:text-red-300"
                        : "bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300"
                    }`}
                  >
                    {t.ok === false ? "fail" : t.ok === true ? "ok" : "run"}
                  </span>
                </span>
              </div>
              <div className="mt-1 break-all text-zinc-500">
                {JSON.stringify(t.args)}
              </div>
              {t.summary && (
                <div className="mt-1 text-zinc-700 dark:text-zinc-300">
                  {t.summary}
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
