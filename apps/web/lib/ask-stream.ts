import { API_BASE } from "@/lib/api-client";
import type { Citation } from "@/lib/api-client";

export interface AskStreamHandlers {
  onConversation?: (conversationId: string) => void;
  onDelta?: (text: string) => void;
  onDone?: (evidenceNote: string, citations: Citation[]) => void;
  onError?: (message: string) => void;
}

export async function streamAsk(question: string, conversationId: string | null, handlers: AskStreamHandlers): Promise<void> {
  const response = await fetch(`${API_BASE}/api/ask`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, conversation_id: conversationId }),
  });

  if (!response.ok || !response.body) {
    let message = response.statusText;
    try {
      const body = await response.json();
      message = body.detail || message;
    } catch {
      // ignore
    }
    handlers.onError?.(message || "The assistant request failed.");
    return;
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";

    for (const raw of events) {
      if (!raw.trim()) continue;
      const lines = raw.split("\n");
      let eventName = "message";
      let data = "";
      for (const line of lines) {
        if (line.startsWith("event: ")) eventName = line.slice("event: ".length);
        else if (line.startsWith("data: ")) data = line.slice("data: ".length);
      }
      if (!data) continue;
      const parsed = JSON.parse(data);

      if (eventName === "conversation") handlers.onConversation?.(parsed.conversation_id);
      else if (eventName === "delta") handlers.onDelta?.(parsed.text);
      else if (eventName === "done") handlers.onDone?.(parsed.evidence_note, parsed.citations);
      else if (eventName === "error") handlers.onError?.(parsed.message);
    }
  }
}
