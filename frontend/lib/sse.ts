import { API_URL, getToken } from "./api";

export interface SseEvent {
  event: string;
  data: Record<string, unknown>;
}

function parseBlock(block: string): SseEvent | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const raw of block.split("\n")) {
    const line = raw.replace(/\r$/, "");
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
    } else if (line.startsWith("data:")) {
      dataLines.push(line.slice(5).trim());
    }
  }
  if (dataLines.length === 0) return null;
  const joined = dataLines.join("\n");
  try {
    return { event, data: JSON.parse(joined) as Record<string, unknown> };
  } catch {
    return { event, data: { text: joined } };
  }
}

async function consumeSseResponse(
  res: Response,
  onEvent: (ev: SseEvent) => void
): Promise<void> {
  if (!res.ok || !res.body) {
    throw new Error(`Stream error: HTTP ${res.status}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIdx = buffer.indexOf("\n\n");
    while (sepIdx !== -1) {
      const block = buffer.slice(0, sepIdx);
      buffer = buffer.slice(sepIdx + 2);
      const parsed = parseBlock(block);
      if (parsed) onEvent(parsed);
      sepIdx = buffer.indexOf("\n\n");
    }
  }

  const tail = buffer.trim();
  if (tail) {
    const parsed = parseBlock(tail);
    if (parsed) onEvent(parsed);
  }
}

export async function streamChat(
  message: string,
  conversationId: string,
  onEvent: (ev: SseEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_URL}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, conversation_id: conversationId }),
    signal,
  });
  await consumeSseResponse(res, onEvent);
}

export async function streamOrderStatus(
  orderId: string,
  onEvent: (ev: SseEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  const token = getToken();
  const res = await fetch(
    `${API_URL}/api/orders/${encodeURIComponent(orderId)}/stream`,
    {
      method: "GET",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal,
    }
  );
  await consumeSseResponse(res, onEvent);
}
