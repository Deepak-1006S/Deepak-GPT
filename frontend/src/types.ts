export type ChatMode = "generate" | "debug" | "explain" | "optimize" | "convert";

export interface ConversationTurn {
  role: "user" | "assistant";
  content: string;
}

export interface ChatMessage extends ConversationTurn {
  id: string;
  errorMessage?: string;
  retryRequest?: {
    message: string;
    language: string;
    mode: ChatMode;
    history: ConversationTurn[];
  };
  stopped?: boolean;
  streaming?: boolean;
}

export interface HealthStatus {
  status: string;
  backend: string;
  ai_provider_configured: boolean;
  provider: string | null;
  model: string | null;
  max_message_chars: number;
  max_history_turns: number;
}

export interface WorkspaceFile {
  id: string;
  name: string;
  language: string;
  content: string;
}
