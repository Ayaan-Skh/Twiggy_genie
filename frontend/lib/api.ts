export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:7860"
).replace(/\/$/, "");

// Trade-off documented in PLAN.md: JWT stored in localStorage for simple cross-domain
// Vercel -> Hugging Face Spaces auth (vs. HttpOnly cookies).
const TOKEN_KEY = "twiggy_token";

export const CITIES = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
] as const;

export const DIETS = ["veg", "jain", "eggetarian", "nonveg"] as const;

export const ALLERGENS = [
  "dairy",
  "gluten",
  "soy",
  "peanut",
  "tree_nut",
  "egg",
  "shellfish",
] as const;

export interface Locality {
  name: string;
  lat: number;
  lng: number;
}

export interface Profile {
  id: string;
  email: string;
  name: string | null;
  city: string;
  address_line: string;
  lat: number;
  lng: number;
  diet: string;
  allergens: string[];
  default_budget: number;
  is_eval?: boolean;
}

export interface CartItem {
  dish_id: string;
  name: string;
  qty: number;
  unit_price: number;
  line_total: number;
  prep_minutes: number;
  allergens: string[];
}

export interface CartView {
  ok: boolean;
  message?: string;
  restaurant: {
    restaurant_id: string;
    name: string;
    city: string;
    is_open: boolean;
    open_hours: string;
  } | null;
  items: CartItem[];
  subtotal: number;
  eta_minutes: number | null;
  session_allergens?: string[];
  warnings: string[];
}

export interface PreviewData {
  ok: boolean;
  confirmation_id: string;
  expires_at: string;
  items: {
    dish_id: string;
    name: string;
    qty: number;
    unit_price: number;
    line_total: number;
  }[];
  total: number;
  eta_minutes: number;
  deliver_to: {
    address_line: string;
    city: string;
    lat: number;
    lng: number;
  };
  checks: { name: string; passed: boolean; detail: string }[];
  needs_high_value_ack: boolean;
  over_default_budget: boolean;
}

export interface OrderStatusData {
  ok: boolean;
  order_id: string;
  status: string;
  eta_minutes?: number;
  eta_remaining_minutes?: number;
  total?: number;
  can_cancel?: boolean;
  timeline?: { status: string; at: string }[];
  message?: string;
}

export interface ContextData {
  meal_slot: string;
  weather: { temp_c: number | null; raining: boolean } | null;
  suggestion_chips: string[];
  greeting: string;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(TOKEN_KEY);
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || err.message || msg;
    } catch {
      // ignore json parse error
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export const api = {
  getLocalities: () =>
    apiFetch<Record<string, Locality[]>>("/api/localities"),
  signup: (body: {
    email: string;
    password: string;
    name: string;
    city: string;
    locality: string;
    diet: string;
    allergens: string[];
    default_budget: number;
  }) =>
    apiFetch<{ token: string; user: Profile }>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  login: (body: { email: string; password: string }) =>
    apiFetch<{ token: string; user: Profile }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getProfile: () => apiFetch<Profile>("/api/profile"),
  updateProfile: (body: {
    name?: string;
    city?: string;
    locality?: string;
    diet?: string;
    allergens?: string[];
    default_budget?: number;
  }) =>
    apiFetch<Profile>("/api/profile", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  getContext: () => apiFetch<ContextData>("/api/context"),
  getCart: () => apiFetch<CartView>("/api/cart"),
  updateCartItem: (dishId: string, quantity: number) =>
    apiFetch<CartView>(`/api/cart/items/${encodeURIComponent(dishId)}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),
  clearCart: () => apiFetch<CartView>("/api/cart", { method: "DELETE" }),
  trackOrder: (orderId: string) =>
    apiFetch<OrderStatusData>(`/api/orders/${encodeURIComponent(orderId)}`),
  cancelOrder: (orderId: string) =>
    apiFetch<OrderStatusData>(
      `/api/orders/${encodeURIComponent(orderId)}/cancel`,
      { method: "POST" }
    ),
};
