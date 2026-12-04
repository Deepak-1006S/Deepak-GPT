export type ChatMode = "generate" | "debug" | "explain" | "optimize" | "convert";
export type ExecutionLanguage = "python" | "javascript" | "c" | "cpp" | "java" | "php";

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

export interface CodeExecutionRequest {
  language: ExecutionLanguage;
  code: string;
  stdin: string;
}

export interface CodeExecutionResponse {
  status: "queued" | "running" | "completed" | "failed";
  execution_status: string;
  stdout: string | null;
  stderr: string | null;
  compile_output: string | null;
  execution_time: string | null;
  memory: number | null;
  message: string | null;
}

export interface WorkspaceFile {
  id: string;
  name: string;
  language: string;
  content: string;
}
