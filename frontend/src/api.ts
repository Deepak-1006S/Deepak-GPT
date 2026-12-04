import type {
  ChatMode,
  CodeExecutionRequest,
  CodeExecutionResponse,
  ConversationTurn,
  HealthStatus,
} from "./types";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

interface ChatRequest {
  message: string;
  language: string;
  mode: ChatMode;
  history: ConversationTurn[];
}

interface ChatResponse {
  response: string;
  provider: string;
  model: string;
}

export interface StreamChatRequest {
  message: string;
  language: string;
  mode: ChatMode;
  history: ConversationTurn[];
}

interface ErrorPayload {
  error?: {
    message?: string;
  };
  detail?: unknown;
}

type ChatLimits = Pick<HealthStatus, "max_message_chars" | "max_history_turns">;

let cachedChatLimits: ChatLimits | null = null;

async function readError(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as ErrorPayload;
    if (payload.error?.message) return payload.error.message;
  } catch {
    // Keep a useful fallback when the backend has no JSON error body.
  }
  return `Request failed with status ${response.status}.`;
}

export async function fetchHealth(): Promise<HealthStatus> {
  const response = await fetch(`${API_BASE_URL}/api/health`);
  if (!response.ok) throw new Error(await readError(response));
  const status = (await response.json()) as HealthStatus;
  if (
    !Number.isInteger(status.max_message_chars) ||
    status.max_message_chars < 1 ||
    !Number.isInteger(status.max_history_turns) ||
    status.max_history_turns < 1
  ) {
    throw new Error("The backend did not provide valid chat request limits.");
  }
  cachedChatLimits = {
    max_message_chars: status.max_message_chars,
    max_history_turns: status.max_history_turns,
  };
  return status;
}

async function getChatLimits(): Promise<ChatLimits> {
  if (cachedChatLimits) return cachedChatLimits;
  const health = await fetchHealth();
  return {
    max_message_chars: health.max_message_chars,
    max_history_turns: health.max_history_turns,
  };
}

function prepareHistory(
  history: unknown,
  currentMessage: string,
  limits: ChatLimits,
): ConversationTurn[] {
  if (!Array.isArray(history)) return [];

  const validTurns: ConversationTurn[] = [];
  for (const candidate of history) {
    if (typeof candidate !== "object" || candidate === null) continue;
    const turn = candidate as { role?: unknown; content?: unknown };
    if (
      (turn.role !== "user" && turn.role !== "assistant") ||
      typeof turn.content !== "string" ||
      !turn.content.trim()
    ) {
      continue;
    }

    const content = turn.content.slice(0, limits.max_message_chars);
    if (content.trim()) {
      validTurns.push({ role: turn.role, content });
    }
  }

  const latest = validTurns[validTurns.length - 1];
  if (latest?.role === "user" && latest.content.trim() === currentMessage.trim()) {
    validTurns.pop();
  }
  return validTurns.slice(-limits.max_history_turns);
}

async function requestBody(
  request: ChatRequest | StreamChatRequest,
): Promise<string> {
  const limits = await getChatLimits();
  return JSON.stringify({
    ...request,
    history: prepareHistory(request.history, request.message, limits),
  });
}

export async function sendChat(request: ChatRequest): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: await requestBody(request),
  });
  if (!response.ok) throw new Error(await readError(response));
  return (await response.json()) as ChatResponse;
}

export async function executeCode(
  request: CodeExecutionRequest,
  signal?: AbortSignal,
): Promise<CodeExecutionResponse> {
  const response = await fetch(`${API_BASE_URL}/api/code/execute`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify(request),
    signal,
  });
  if (!response.ok) throw new Error(await readError(response));
  return (await response.json()) as CodeExecutionResponse;
}

export async function streamChat(
  request: StreamChatRequest,
  signal: AbortSignal,
  onDelta: (content: string) => void,
): Promise<{ provider: string; model: string }> {
  const response = await fetch(`${API_BASE_URL}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: await requestBody(request),
    signal,
  });
  if (!response.ok) throw new Error(await readError(response));
  if (!response.body) throw new Error("The server did not provide a streaming response.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let provider = "";
  let model = "";
  let finished = false;

  const processEvent = (rawEvent: string) => {
    let eventName = "message";
    const dataLines: string[] = [];
    for (const line of rawEvent.split("\n")) {
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
    }
    if (!dataLines.length) return;
    const payload = JSON.parse(dataLines.join("\n")) as {
      content?: string;
      provider?: string;
      model?: string;
      code?: string;
      message?: string;
    };
    if (eventName === "meta") {
      provider = payload.provider || "";
      model = payload.model || "";
    } else if (eventName === "delta" && payload.content) {
      onDelta(payload.content);
    } else if (eventName === "error") {
      throw new Error(payload.message || "The AI provider could not complete the request.");
    } else if (eventName === "done") {
      finished = true;
    }
  };

  try {
    while (!finished) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = buffer.replace(/\r\n/g, "\n");
      let separator = buffer.indexOf("\n\n");
      while (separator !== -1) {
        processEvent(buffer.slice(0, separator));
        buffer = buffer.slice(separator + 2);
        separator = buffer.indexOf("\n\n");
      }
    }
    buffer += decoder.decode();
    if (buffer.trim()) processEvent(buffer);
    if (!finished && !signal.aborted) {
      throw new Error("The AI stream ended before the response was complete.");
    }
    return { provider, model };
  } finally {
    if (!finished) await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
