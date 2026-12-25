"use client";

import { CartView } from "@/lib/api";

interface CartPanelProps {
  cart: CartView | null;
  busy?: boolean;
  onUpdateQty: (dishId: string, qty: number) => void;
  onClear: () => void;
}

export default function CartPanel({
  cart,
  busy,
  onUpdateQty,
  onClear,
}: CartPanelProps) {
  const items = cart?.items || [];

  return (
    <section className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Cart</h2>
        {items.length > 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={onClear}
            className="text-xs text-red-600 hover:underline disabled:opacity-50"
          >
            Clear
          </button>
        )}
      </div>

      {cart?.restaurant && (
        <p className="mt-1 text-xs text-zinc-500">
          {cart.restaurant.name} • ETA ~{cart.eta_minutes} min
        </p>
      )}

      {items.length === 0 ? (
        <p className="mt-4 text-xs text-zinc-500">Your cart is empty.</p>
      ) : (
        <div className="mt-3 space-y-2">
          {items.map((it) => (
            <div
              key={it.dish_id}
              className="flex items-center justify-between gap-2 rounded-lg border border-zinc-200 p-2 text-xs dark:border-zinc-800"
            >
              <div className="min-w-0">
                <div className="truncate font-medium">{it.name}</div>
                <div className="text-zinc-500">₹{it.unit_price} each</div>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onUpdateQty(it.dish_id, it.qty - 1)}
                  className="h-6 w-6 rounded border border-zinc-300 text-xs font-bold hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800"
                >
                  −
                </button>
                <span className="w-4 text-center font-medium">{it.qty}</span>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onUpdateQty(it.dish_id, it.qty + 1)}
                  className="h-6 w-6 rounded border border-zinc-300 text-xs font-bold hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800"
                >
                  +
                </button>
              </div>
            </div>
          ))}

          <div className="mt-3 flex items-center justify-between border-t border-zinc-200 pt-2 text-sm font-semibold dark:border-zinc-800">
            <span>Subtotal</span>
            <span>₹{cart?.subtotal || 0}</span>
          </div>

          {cart?.warnings?.map((w, i) => (
            <p
              key={i}
              className="rounded bg-amber-50 px-2 py-1 text-[11px] text-amber-800 dark:bg-amber-950 dark:text-amber-200"
            >
              {w}
            </p>
          ))}
        </div>
      )}
    </section>
  );
}
