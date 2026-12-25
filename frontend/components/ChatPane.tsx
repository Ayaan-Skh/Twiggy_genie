"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { CartView, ContextData, PreviewData } from "@/lib/api";
import { isSpeechSynthesisSupported, looksLikeYes, speakIndianEnglish } from "@/lib/speech";
import { streamChat } from "@/lib/sse";
import MicButton from "./MicButton";
import PreviewCard from "./PreviewCard";
import SuggestionChips from "./SuggestionChips";
import ToolTrace, { TraceEntry } from "./ToolTrace";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  trace?: TraceEntry[];
  preview?: PreviewData;
  chips?: string[];
  meta?: { latency_ms?: number; tool_calls?: number; tokens?: number };
}

interface ChatPaneProps {
  context: ContextData | null;
  onCartEvent: (cart: CartView) => void;
  onOrderEvent: (orderId: string) => void;
}

export default function ChatPane({
  context,
  onCartEvent,
  onOrderEvent,
}: ChatPaneProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [speakOn, setSpeakOn] = useState(false);
  const [ttsSupported, setTtsSupported] = useState(false);
  const [voiceWarning, setVoiceWarning] = useState("");
  const [conversationId] = useState(() => `web-${Date.now()}`);
  const [activePreview, setActivePreview] = useState<PreviewData | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setTtsSupported(isSpeechSynthesisSupported());
  }, []);

  useEffect(() => {
    if (context && messages.length === 0) {
      setMessages([
        {
          id: "greeting",
          role: "assistant",
          text: context.greeting,
          chips: context.suggestion_chips,
        },
      ]);
    }
  }, [context, messages.length]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function sendMessage(text: string, fromVoice = false) {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;
    setVoiceWarning("");

    // Safety rule (PLAN.md Part 3.9): a voice "yes" cannot confirm orders > ₹2,000.
    if (fromVoice && activePreview && activePreview.total > 2000 && looksLikeYes(trimmed)) {
      setVoiceWarning(
        `For orders above ₹2,000 (this is ₹${activePreview.total}), please tap "Confirm Order" instead of using voice.`
      );
      return;
    }

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: trimmed,
    };
    const asstId = `a-${Date.now() + 1}`;
    const asstMsg: ChatMessage = {
      id: asstId,
      role: "assistant",
      text: "",
      trace: [],
    };

    setMessages((prev) => [...prev, userMsg, asstMsg]);
    setInput("");
    setStreaming(true);

    let fullText = "";
    try {
      await streamChat(trimmed, conversationId, (ev) => {
        if (ev.event === "tool_start") {
          const entry: TraceEntry = {
            name: String(ev.data.name || ""),
            args: (ev.data.args as Record<string, unknown>) || {},
          };
          setMessages((prev) =>
            prev.map((m) =>
              m.id === asstId ? { ...m, trace: [...(m.trace || []), entry] } : m
            )
          );
        } else if (ev.event === "tool_end") {
          setMessages((prev) =>
            prev.map((m) => {
              if (m.id !== asstId) return m;
              const nextTrace = [...(m.trace || [])];
              const idx = [...nextTrace]
                .reverse()
                .findIndex((t) => t.name === ev.data.name && t.ok === undefined);
              if (idx !== -1) {
                const realIdx = nextTrace.length - 1 - idx;
                nextTrace[realIdx] = {
                  ...nextTrace[realIdx],
                  ok: Boolean(ev.data.ok),
                  ms: typeof ev.data.ms === "number" ? ev.data.ms : undefined,
                  summary: String(ev.data.summary || ""),
                };
              }
              return { ...m, trace: nextTrace };
            })
          );
        } else if (ev.event === "cart" && ev.data.cart) {
          onCartEvent(ev.data.cart as CartView);
        } else if (ev.event === "preview" && ev.data.preview) {
          const preview = ev.data.preview as PreviewData;
          setActivePreview(preview);
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, preview } : m))
          );
        } else if (ev.event === "ask") {
          const chips = (ev.data.chips as string[]) || [];
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, chips } : m))
          );
        } else if (ev.event === "order" && ev.data.order_id) {
          setActivePreview(null);
          onOrderEvent(String(ev.data.order_id));
        } else if (ev.event === "token") {
          const delta = String(ev.data.text || "");
          fullText += delta;
          setMessages((prev) =>
            prev.map((m) => (m.id === asstId ? { ...m, text: m.text + delta } : m))
          );
        } else if (ev.event === "done") {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === asstId
                ? {
                    ...m,
                    meta: {
                      latency_ms: Number(ev.data.latency_ms || 0),
                      tool_calls: Number(ev.data.tool_calls || 0),
                      tokens: Number(ev.data.tokens || 0),
                    },
                  }
                : m
            )
          );
        }
      });

      if (speakOn && fullText) speakIndianEnglish(fullText);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Chat failed";
      setMessages((prev) =>
        prev.map((m) =>
          m.id === asstId ? { ...m, text: `Error: ${msg}` } : m
        )
      );
    } finally {
      setStreaming(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    sendMessage(input, false);
  }

  return (
    <div className="flex h-[calc(100vh-8rem)] flex-col rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-2.5 text-xs dark:border-zinc-800">
        <span className="font-semibold">Genie Chat</span>
        {ttsSupported && (
          <button
            type="button"
            onClick={() => setSpeakOn((v) => !v)}
            className={`rounded-full border px-2.5 py-0.5 ${
              speakOn
                ? "border-emerald-500 bg-emerald-50 text-emerald-700"
                : "border-zinc-300 text-zinc-500 dark:border-zinc-700"
            }`}
          >
            Speaker: {speakOn ? "On" : "Off"}
          </button>
        )}
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex flex-col ${
              m.role === "user" ? "items-end" : "items-start"
            }`}
          >
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm whitespace-pre-wrap ${
                m.role === "user"
                  ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
                  : "bg-zinc-100 text-zinc-900 dark:bg-zinc-800 dark:text-zinc-100"
              }`}
            >
              {m.text || (streaming && m.role === "assistant" ? "Thinking..." : "")}
            </div>

            {m.role === "assistant" && (
              <div className="w-full max-w-[85%]">
                <ToolTrace items={m.trace || []} />
                {m.preview && (
                  <PreviewCard
                    preview={m.preview}
                    disabled={streaming}
                    onConfirm={() => sendMessage("yes", false)}
                    onEdit={() => setInput("Change my cart: ")}
                  />
                )}
                {m.chips && (
                  <SuggestionChips
                    chips={m.chips}
                    disabled={streaming}
                    onSelect={(c) => sendMessage(c, false)}
                  />
                )}
                {m.meta && (
                  <div className="mt-1 text-[10px] text-zinc-400">
                    {m.meta.latency_ms} ms • {m.meta.tool_calls} tools •{" "}
                    {m.meta.tokens} tokens
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {voiceWarning && (
        <div className="mx-4 mb-2 rounded-lg bg-amber-100 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          {voiceWarning}
        </div>
      )}

      <form
        onSubmit={onSubmit}
        className="flex items-center gap-2 border-t border-zinc-200 p-3 dark:border-zinc-800"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder='Try: "kuch spicy chahiye 300 ke andar"'
          className="flex-1 rounded-lg border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950"
        />
        <MicButton
          disabled={streaming}
          onTranscript={(text) => sendMessage(text, true)}
        />
        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900"
        >
          Send
        </button>
      </form>
    </div>
  );
}
