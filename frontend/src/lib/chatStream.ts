/**
 * Incremental NDJSON chat client.
 *
 * The backend streams `{"type":"chunk","text":...}` lines and finishes with a
 * `{"type":"done", ...}` line. Two behaviours matter:
 *
 *  1. `done.reply` is EMPTY whenever the backend also returned candidates —
 *     the visible answer only exists in the chunks. The old client threw the
 *     chunks away and rendered a blank assistant bubble. Here we accumulate
 *     them and fall back to `done.reply` when no chunks arrived.
 *  2. True incremental streaming: we read the body with a reader so text
 *     appears as it arrives instead of after the whole response.
 */
import { getToken, ApiError, ChatDone, API_URL } from "./api";

export interface ChatStreamHandlers {
  onChunk?: (text: string) => void;
}

export interface ChatStreamResult {
  text: string;
  done: ChatDone;
}

export async function chatStream(
  message: string,
  threadId: string | undefined,
  handlers: ChatStreamHandlers = {},
  signal?: AbortSignal,
): Promise<ChatStreamResult> {
  const token = getToken();
  const res = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ message, thread_id: threadId ?? null }),
    signal,
  });

  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }

  if (!res.body) {
    // Very old browsers: fall back to reading the whole body.
    const text = await res.text();
    return parse(text, handlers);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let streamed = "";
  let done: ChatDone | null = null;

  const consume = (line: string) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    let obj: Record<string, unknown>;
    try {
      obj = JSON.parse(trimmed);
    } catch {
      return; // tolerate a partial line
    }
    if (obj.type === "chunk" && typeof obj.text === "string") {
      streamed += obj.text;
      handlers.onChunk?.(obj.text);
    } else if (obj.type === "done") {
      done = obj as unknown as ChatDone;
    }
  };

  while (true) {
    const { value, done: finished } = await reader.read();
    if (finished) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) consume(line);
  }
  if (buffer) consume(buffer);

  if (!done) throw new ApiError(500, "The stream ended without a final event.");
  const finalDone = done as ChatDone;
  return {
    text: (streamed || finalDone.reply || "").trim(),
    done: finalDone,
  };
}

function parse(text: string, handlers: ChatStreamHandlers): ChatStreamResult {
  let streamed = "";
  let done: ChatDone | null = null;
  for (const line of text.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    let obj: Record<string, unknown>;
    try {
      obj = JSON.parse(trimmed);
    } catch {
      continue;
    }
    if (obj.type === "chunk" && typeof obj.text === "string") {
      streamed += obj.text;
      handlers.onChunk?.(obj.text);
    } else if (obj.type === "done") {
      done = obj as unknown as ChatDone;
    }
  }
  if (!done) throw new ApiError(500, "The stream ended without a final event.");
  const finalDone = done as ChatDone;
  return { text: (streamed || finalDone.reply || "").trim(), done: finalDone };
}

/** Shape of one row from GET /threads/{id}/events. */
export interface NodeTimelineEvent {
  id?: number;
  thread_id: string;
  user_id?: string;
  node: string;
  status: string;
  payload_summary: string;
  created_at: string;
}
