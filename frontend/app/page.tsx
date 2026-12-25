"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";

type HealthState =
  | { status: "loading" }
  | { status: "ok"; data: unknown }
  | { status: "error"; message: string };

export default function Home() {
  const [health, setHealth] = useState<HealthState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    async function checkHealth() {
      try {
        const res = await fetch(`${API_URL}/health`, { cache: "no-store" });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!cancelled) setHealth({ status: "ok", data });
      } catch (err) {
        if (!cancelled) {
          setHealth({
            status: "error",
            message: err instanceof Error ? err.message : "Request failed",
          });
        }
      }
    }
    checkHealth();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-zinc-50 p-8 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-50">
      <div className="w-full max-w-md rounded-2xl border border-zinc-200 bg-white p-7 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
        <h1 className="text-2xl font-bold tracking-tight">Twiggy Genie</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Safety-first food ordering assistant powered by MCP + LangGraph.
        </p>

        <div className="mt-4 rounded-lg border border-zinc-200 bg-zinc-50 p-3 font-mono text-xs dark:border-zinc-800 dark:bg-zinc-950">
          <div className="mb-1 text-zinc-500">Backend: {API_URL}/health</div>
          {health.status === "loading" && <span>Checking /health...</span>}
          {health.status === "ok" && (
            <span className="text-emerald-700 dark:text-emerald-400">
              {JSON.stringify(health.data)}
            </span>
          )}
          {health.status === "error" && (
            <span className="text-red-700 dark:text-red-400">
              Error: {health.message}
            </span>
          )}
        </div>

        <div className="mt-6 flex gap-3">
          <Link
            href="/signup"
            className="flex-1 rounded-lg bg-zinc-900 px-4 py-2 text-center text-sm font-medium text-white hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            Sign up
          </Link>
          <Link
            href="/login"
            className="flex-1 rounded-lg border border-zinc-300 px-4 py-2 text-center text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
          >
            Log in
          </Link>
          <Link
            href="/chat"
            className="rounded-lg border border-emerald-600 px-4 py-2 text-center text-sm font-medium text-emerald-700 hover:bg-emerald-50 dark:text-emerald-400 dark:hover:bg-emerald-950"
          >
            Chat
          </Link>
        </div>
      </div>
    </main>
  );
}
