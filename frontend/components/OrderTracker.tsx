"use client";

import { useEffect, useState } from "react";
import { OrderStatusData, api } from "@/lib/api";
import { streamOrderStatus } from "@/lib/sse";

const STEPS = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
] as const;

export default function OrderTracker({ orderId }: { orderId: string }) {
  const [data, setData] = useState<OrderStatusData | null>(null);
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    let active = true;

    async function startPollFallback() {
      if (!active || pollTimer) return;
      pollTimer = setInterval(async () => {
        try {
          const res = await api.trackOrder(orderId);
          if (active && res.ok) {
            setData(res);
            if (res.status === "DELIVERED" || res.status === "CANCELLED") {
              if (pollTimer) clearInterval(pollTimer);
            }
          }
        } catch {
          // ignore transient poll errors
        }
      }, 5000);
    }

    streamOrderStatus(
      orderId,
      (ev) => {
        if (ev.event === "status" && active) {
          setData(ev.data as unknown as OrderStatusData);
        }
      },
      controller.signal
    ).catch(() => {
      if (!controller.signal.aborted) startPollFallback();
    });

    return () => {
      active = false;
      controller.abort();
      if (pollTimer) clearInterval(pollTimer);
    };
  }, [orderId]);

  async function onCancel() {
    setCancelling(true);
    try {
      const res = await api.cancelOrder(orderId);
      setData((prev) => ({ ...(prev || { ok: true, order_id: orderId, status: "CANCELLED" }), ...res }));
    } catch {
      // ignore
    } finally {
      setCancelling(false);
    }
  }

  const status = data?.status || "PLACED";
  const currentIdx = STEPS.indexOf(status as (typeof STEPS)[number]);
  const cancelled = status === "CANCELLED";

  return (
    <section className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Order Tracker</h2>
        <span className="font-mono text-[10px] text-zinc-500">
          {orderId.slice(0, 8)}…
        </span>
      </div>

      <p className="mt-1 text-xs font-medium">
        {cancelled ? (
          <span className="text-red-600">CANCELLED</span>
        ) : (
          <span>
            {status.replaceAll("_", " ")}
            {typeof data?.eta_remaining_minutes === "number" && status !== "DELIVERED"
              ? ` • ~${data.eta_remaining_minutes} min left`
              : ""}
          </span>
        )}
      </p>

      {!cancelled && (
        <div className="mt-3 grid grid-cols-5 gap-1">
          {STEPS.map((step, idx) => (
            <div key={step} className="space-y-1">
              <div
                className={`h-1.5 rounded-full ${
                  idx <= currentIdx
                    ? "bg-emerald-500"
                    : "bg-zinc-200 dark:bg-zinc-700"
                }`}
              />
              <div className="truncate text-[9px] text-zinc-500">
                {step.split("_")[0]}
              </div>
            </div>
          ))}
        </div>
      )}

      {data?.can_cancel && (
        <button
          type="button"
          disabled={cancelling}
          onClick={onCancel}
          className="mt-3 w-full rounded-lg border border-red-300 px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50 disabled:opacity-50 dark:border-red-900 dark:hover:bg-red-950"
        >
          {cancelling ? "Cancelling..." : "Cancel order"}
        </button>
      )}
    </section>
  );
}
