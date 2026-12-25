interface SpeechRecognitionLike {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

function getRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor;
    webkitSpeechRecognition?: SpeechRecognitionCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function isSpeechRecognitionSupported(): boolean {
  return getRecognitionCtor() !== null;
}

export function isSpeechSynthesisSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

export function startVoiceRecognition(
  onTranscript: (text: string) => void,
  onEnd: () => void,
  onError?: (err: string) => void
): SpeechRecognitionLike | null {
  const Ctor = getRecognitionCtor();
  if (!Ctor) return null;

  const rec = new Ctor();
  rec.lang = "en-IN";
  rec.interimResults = false;
  rec.maxAlternatives = 1;

  rec.onresult = (event) => {
    const transcript = event.results?.[0]?.[0]?.transcript || "";
    if (transcript.trim()) onTranscript(transcript.trim());
  };
  rec.onerror = (event) => {
    if (onError) onError(event.error || "speech_error");
  };
  rec.onend = () => onEnd();

  rec.start();
  return rec;
}

export function speakIndianEnglish(text: string): void {
  if (!isSpeechSynthesisSupported() || !text.trim()) return;
  try {
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    const voices = window.speechSynthesis.getVoices();
    const inVoice =
      voices.find((v) => v.lang.toLowerCase() === "en-in") ||
      voices.find((v) => v.lang.toLowerCase().startsWith("en"));
    if (inVoice) utter.voice = inVoice;
    utter.lang = inVoice?.lang || "en-IN";
    window.speechSynthesis.speak(utter);
  } catch {
    // ignore speech synthesis errors
  }
}

export function looksLikeYes(text: string): boolean {
  const norm = text.toLowerCase().replace(/[^\w\s]/g, " ").trim();
  return [
    "yes",
    "yeah",
    "yep",
    "confirm",
    "haan",
    "ha",
    "kar do",
    "kardo",
    "ok",
    "okay",
    "done",
  ].some((p) => norm === p || norm.startsWith(`${p} `));
}
