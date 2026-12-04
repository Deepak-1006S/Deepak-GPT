import {
  BookOpenCheck,
  Bug,
  ChevronDown,
  Code2,
  FileCode2,
  Gauge,
  Plus,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useRef, type KeyboardEvent } from "react";
import { AssistantMessage } from "./AssistantMessage";
import type { ChatMode, ChatMessage } from "../types";

interface Suggestion {
  label: string;
  language: string;
  mode: ChatMode;
  prompt: string;
}

interface AssistantPanelProps {
  messages: ChatMessage[];
  prompt: string;
  language: string;
  mode: ChatMode;
  languages: string[];
  suggestions: Suggestion[];
  loading: boolean;
  backendOnline: boolean;
  providerLabel: string;
  backendError: string;
  onPromptChange: (value: string) => void;
  onLanguageChange: (language: string) => void;
  onModeChange: (mode: ChatMode) => void;
  onSend: () => void;
  onStop: () => void;
  onNewChat: () => void;
  onSuggestion: (suggestion: Suggestion) => void;
  onRetry: (message: ChatMessage) => void;
  onInsertCode: (code: string) => void;
  onClose: () => void;
}

const modeOptions: Array<{ value: ChatMode; label: string; icon: typeof Code2 }> = [
  { value: "generate", label: "Generate", icon: Code2 },
  { value: "debug", label: "Debug", icon: Bug },
  { value: "explain", label: "Explain", icon: BookOpenCheck },
  { value: "optimize", label: "Optimize", icon: Gauge },
  { value: "convert", label: "Convert", icon: FileCode2 },
];

export function AssistantPanel({
  messages,
  prompt,
  language,
  mode,
  languages,
  suggestions,
  loading,
  backendOnline,
  providerLabel,
  backendError,
  onPromptChange,
  onLanguageChange,
  onModeChange,
  onSend,
  onStop,
  onNewChat,
  onSuggestion,
  onRetry,
  onInsertCode,
  onClose,
}: AssistantPanelProps) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, loading]);

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      onSend();
    }
  };

  return (
    <aside className="assistant-panel" aria-label="AI coding assistant">
      <header className="assistant-header">
        <div className="assistant-heading">
          <div className="assistant-mark"><Sparkles size={15} /></div>
          <div><strong>AI Assistant</strong><span>{providerLabel}</span></div>
        </div>
        <div className="assistant-header-actions">
          <button type="button" className="subtle-icon" onClick={onNewChat} aria-label="New conversation" title="New conversation">
            <Plus size={16} />
          </button>
          <button type="button" className="subtle-icon assistant-close" onClick={onClose} aria-label="Close assistant">
            <X size={15} />
          </button>
        </div>
      </header>

      <div className="assistant-messages">
        {messages.length === 0 ? (
          <div className="assistant-welcome">
            <div className="welcome-mark"><Sparkles size={19} /></div>
            <h1>Deepak GPT AI Coding Assistant</h1>
            <p>Deepak GPT is an AI-powered coding chat workspace to generate, debug, explain, optimize, and convert code across programming languages.</p>
            <div className="suggestions">
              {suggestions.map((suggestion) => (
                <button type="button" key={suggestion.label} onClick={() => onSuggestion(suggestion)}>
                  <Sparkles size={13} /> {suggestion.label}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="message-list">
            {messages.map((message, index) => message.role === "assistant" ? (
              <AssistantMessage
                key={message.id}
                content={message.content}
                messageIndex={index}
                errorMessage={message.errorMessage}
                stopped={message.stopped}
                streaming={message.streaming}
                onInsertCode={message.streaming ? undefined : onInsertCode}
                onRetry={message.retryRequest ? () => onRetry(message) : undefined}
              />
            ) : (
              <div className="message user-message" key={message.id}>
                <div className="message-avatar">You</div>
                <div className="message-content">{message.content}</div>
              </div>
            ))}
            <div ref={endRef} />
          </div>
        )}
      </div>

      {backendError && <div className="error-banner" role="alert">Backend unavailable: {backendError}</div>}
      {!backendOnline && !backendError && (
        <div className="offline-hint" role="status">Connect the FastAPI backend to send prompts.</div>
      )}

      <div className="composer">
        <textarea
          value={prompt}
          onChange={(event) => onPromptChange(event.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={
            mode === "debug" ? "Paste code or describe the error..."
              : mode === "explain" ? "Ask me to explain code or a concept..."
                : mode === "convert" ? "Paste code and specify the target language..."
                  : mode === "optimize" ? "Paste code and describe the optimization goal..."
                    : "Describe the code you want to create..."
          }
          aria-label="Chat prompt"
        />
        <div className="composer-footer">
          <div className="composer-controls">
            <label className="compact-select">
              <span className="visually-hidden">Programming language</span>
              <select value={language} onChange={(event) => onLanguageChange(event.target.value)}>
                {languages.map((item) => <option key={item}>{item}</option>)}
              </select>
              <ChevronDown size={13} />
            </label>
            <label className="compact-select mode-select">
              <span className="visually-hidden">Task mode</span>
              <select value={mode} onChange={(event) => onModeChange(event.target.value as ChatMode)}>
                {modeOptions.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
              <ChevronDown size={13} />
            </label>
          </div>
          {loading ? (
            <button type="button" className="stop-button" onClick={onStop}>
              <span /> Stop
            </button>
          ) : (
            <button type="button" className="send-button" disabled={!prompt.trim()} onClick={onSend} aria-label="Send message">
              <Send size={14} /> Send
            </button>
          )}
        </div>
        <p className="composer-note">Enter to send · Shift + Enter for a new line</p>
      </div>
    </aside>
  );
}
