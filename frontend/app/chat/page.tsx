"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import CartPanel from "@/components/CartPanel";
import ChatPane from "@/components/ChatPane";
import OrderTracker from "@/components/OrderTracker";
import {
  CartView,
  ContextData,
  Profile,
  api,
  clearToken,
  getToken,
} from "@/lib/api";

export default function ChatPage() {
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [context, setContext] = useState<ContextData | null>(null);
  const [cart, setCart] = useState<CartView | null>(null);
  const [activeOrderId, setActiveOrderId] = useState<string | null>(null);
  const [cartBusy, setCartBusy] = useState(false);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    Promise.all([api.getProfile(), api.getCart(), api.getContext().catch(() => null)])
      .then(([prof, initialCart, ctx]) => {
        setProfile(prof);
        setCart(initialCart);
        if (ctx) setContext(ctx);
      })
      .catch(() => {
        clearToken();
        router.replace("/login");
      });
  }, [router]);

  async function handleUpdateQty(dishId: string, qty: number) {
    setCartBusy(true);
    try {
      const updated = await api.updateCartItem(dishId, qty);
      setCart(updated);
    } finally {
      setCartBusy(false);
    }
  }

  async function handleClearCart() {
    setCartBusy(true);
    try {
      const updated = await api.clearCart();
      setCart(updated);
    } finally {
      setCartBusy(false);
    }
  }

  if (!profile) {
    return (
      <main className="flex min-h-screen items-center justify-center p-8 text-sm text-zinc-500">
        Loading Twiggy Genie...
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-zinc-50 dark:bg-zinc-950">
      <header className="border-b border-zinc-200 bg-white px-6 py-3 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link href="/" className="text-lg font-bold tracking-tight">
              Twiggy Genie
            </Link>
            <span className="hidden rounded-full bg-zinc-100 px-2.5 py-0.5 text-xs text-zinc-600 sm:inline dark:bg-zinc-800 dark:text-zinc-300">
              {profile.city} • {profile.diet}
              {profile.allergens.length > 0
                ? ` • no ${profile.allergens.join(", ")}`
                : ""}
            </span>
          </div>
          <div className="flex items-center gap-4 text-sm">
            <Link href="/profile" className="hover:underline">
              Profile & MCP
            </Link>
            <button
              type="button"
              onClick={() => {
                clearToken();
                router.push("/login");
              }}
              className="text-zinc-500 hover:underline"
            >
              Log out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto grid max-w-6xl gap-4 p-4 lg:grid-cols-[1fr_320px]">
        <ChatPane
          context={context}
          onCartEvent={(c) => setCart(c)}
          onOrderEvent={(oid) => {
            setActiveOrderId(oid);
            api.getCart().then(setCart).catch(() => {});
          }}
        />
        <aside className="space-y-4">
          <CartPanel
            cart={cart}
            busy={cartBusy}
            onUpdateQty={handleUpdateQty}
            onClear={handleClearCart}
          />
          {activeOrderId && <OrderTracker orderId={activeOrderId} />}
        </aside>
      </main>
    </div>
  );
}
