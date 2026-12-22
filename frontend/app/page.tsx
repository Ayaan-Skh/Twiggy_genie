"use client";

import { useEffect, useState } from "react";

const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:7860").replace(
  /\/$/,
  ""
);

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
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        const data = await res.json();
        if (!cancelled) {
          setHealth({ status: "ok", data });
        }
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
      <div className="w-full max-w-md rounded-xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
        <h1 className="text-2xl font-semibold tracking-tight">Twiggy Genie</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Backend health check ({API_URL}/health)
        </p>

        <div className="mt-4 rounded-lg border border-zinc-200 bg-zinc-50 p-4 font-mono text-sm dark:border-zinc-800 dark:bg-zinc-950">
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
      </div>
    </main>
  );
}
