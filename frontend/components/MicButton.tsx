"use client";

import { useEffect, useState } from "react";
import { isSpeechRecognitionSupported, startVoiceRecognition } from "@/lib/speech";

interface MicButtonProps {
  disabled?: boolean;
  onTranscript: (text: string) => void;
}

export default function MicButton({ disabled, onTranscript }: MicButtonProps) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);

  useEffect(() => {
    setSupported(isSpeechRecognitionSupported());
  }, []);

  if (!supported) return null;

  function onClick() {
    if (listening) return;
    setListening(true);
    startVoiceRecognition(
      (text) => onTranscript(text),
      () => setListening(false),
      () => setListening(false)
    );
  }

  return (
    <button
      type="button"
      disabled={disabled || listening}
      onClick={onClick}
      title="Voice input (en-IN)"
      className={`rounded-lg border px-3 py-2 text-xs font-medium transition ${
        listening
          ? "border-red-500 bg-red-50 text-red-700"
          : "border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
      } disabled:opacity-50`}
    >
      {listening ? "Listening..." : "Mic"}
    </button>
  );
}
