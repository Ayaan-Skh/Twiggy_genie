"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import {
  ALLERGENS,
  API_URL,
  CITIES,
  DIETS,
  Locality,
  Profile,
  api,
  clearToken,
  getToken,
} from "@/lib/api";

export default function ProfilePage() {
  const router = useRouter();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [localitiesMap, setLocalitiesMap] = useState<Record<string, Locality[]>>({});
  const [name, setName] = useState("");
  const [city, setCity] = useState("");
  const [locality, setLocality] = useState("");
  const [diet, setDiet] = useState("veg");
  const [allergens, setAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState(500);
  const [statusMsg, setStatusMsg] = useState("");
  const [copied, setCopied] = useState("");

  useEffect(() => {
    const token = getToken();
    if (!token) {
      router.replace("/login");
      return;
    }
    Promise.all([api.getProfile(), api.getLocalities()])
      .then(([p, locs]) => {
        setProfile(p);
        setLocalitiesMap(locs);
        setName(p.name || "");
        setCity(p.city);
        const match = (locs[p.city] || []).find((l) =>
          p.address_line.toLowerCase().startsWith(l.name.toLowerCase())
        );
        setLocality(match?.name || locs[p.city]?.[0]?.name || "");
        setDiet(p.diet);
        setAllergens(p.allergens || []);
        setBudget(p.default_budget);
      })
      .catch(() => {
        clearToken();
        router.replace("/login");
      });
  }, [router]);

  const token = getToken() || "<your-token>";
  const cursorConfig = JSON.stringify(
    {
      mcpServers: {
        twiggy: {
          url: `${API_URL}/mcp`,
          headers: { Authorization: `Bearer ${token}` },
        },
      },
    },
    null,
    2
  );

  function toggleAllergen(item: string) {
    setAllergens((prev) =>
      prev.includes(item) ? prev.filter((a) => a !== item) : [...prev, item]
    );
  }

  async function onSave(e: FormEvent) {
    e.preventDefault();
    setStatusMsg("");
    try {
      const updated = await api.updateProfile({
        name,
        city,
        locality,
        diet,
        allergens,
        default_budget: Number(budget),
      });
      setProfile(updated);
      setStatusMsg("Profile saved.");
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Save failed.");
    }
  }

  async function copyText(label: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(label);
      setTimeout(() => setCopied(""), 2000);
    } catch {
      setCopied("Clipboard blocked");
    }
  }

  if (!profile) {
    return (
      <main className="flex min-h-screen items-center justify-center p-8 text-sm text-zinc-500">
        Loading profile...
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-2xl space-y-6 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Profile & MCP Setup</h1>
        <div className="flex gap-3 text-sm">
          <Link href="/chat" className="underline">
            Back to Chat
          </Link>
          <button
            onClick={() => {
              clearToken();
              router.push("/login");
            }}
            className="text-red-600 underline"
          >
            Log out
          </button>
        </div>
      </header>

      <form
        onSubmit={onSave}
        className="space-y-4 rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900"
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm">
            <span className="font-medium">Name</span>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="mt-1 w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
          <label className="block text-sm">
            <span className="font-medium">Default budget (₹)</span>
            <input
              type="number"
              min={50}
              value={budget}
              onChange={(e) => setBudget(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm">
            <span className="font-medium">City</span>
            <select
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setLocality(localitiesMap[e.target.value]?.[0]?.name || "");
              }}
              className="mt-1 w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950"
            >
              {CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm">
            <span className="font-medium">Locality</span>
            <select
              value={locality}
              onChange={(e) => setLocality(e.target.value)}
              className="mt-1 w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950"
            >
              {(localitiesMap[city] || []).map((l) => (
                <option key={l.name} value={l.name}>
                  {l.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <label className="block text-sm">
          <span className="font-medium">Diet</span>
          <select
            value={diet}
            onChange={(e) => setDiet(e.target.value)}
            className="mt-1 w-full rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950"
          >
            {DIETS.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>

        <fieldset className="text-sm">
          <legend className="font-medium">Allergens</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {ALLERGENS.map((a) => (
              <label
                key={a}
                className={`cursor-pointer rounded-full border px-3 py-1 text-xs ${
                  allergens.includes(a)
                    ? "border-red-500 bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300"
                    : "border-zinc-300 dark:border-zinc-700"
                }`}
              >
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={allergens.includes(a)}
                  onChange={() => toggleAllergen(a)}
                />
                {a}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="flex items-center gap-3">
          <button
            type="submit"
            className="rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900"
          >
            Save changes
          </button>
          {statusMsg && <span className="text-sm text-emerald-700">{statusMsg}</span>}
        </div>
      </form>

      <section className="space-y-3 rounded-2xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">MCP Token & Cursor Config</h2>
          <button
            onClick={() => copyText("token", token)}
            className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
          >
            {copied === "token" ? "Copied!" : "Copy MCP token"}
          </button>
        </div>
        <p className="text-xs text-zinc-500">
          Paste this into your Cursor MCP settings to connect directly to Twiggy Genie.
        </p>
        <pre className="overflow-x-auto rounded-lg bg-zinc-950 p-3 text-xs text-zinc-100">
          {cursorConfig}
        </pre>
        <button
          onClick={() => copyText("cursor", cursorConfig)}
          className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
        >
          {copied === "cursor" ? "Copied config!" : "Copy Cursor config"}
        </button>
      </section>
    </main>
  );
}
