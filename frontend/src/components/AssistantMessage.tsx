import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { CodeBlock } from "./CodeBlock";

interface AssistantMessageProps {
  content: string;
  messageIndex: number;
  errorMessage?: string;
  stopped?: boolean;
  streaming?: boolean;
  onRetry?: () => void;
  onInsertCode?: (code: string) => void;
}

export function AssistantMessage({
  content,
  messageIndex,
  errorMessage,
  stopped,
  streaming,
  onRetry,
  onInsertCode,
}: AssistantMessageProps) {
  const parts: Array<{ type: "markdown" | "code"; value: string; language?: string }> = [];
  const fence = /```([\w+-]*)[ \t]*\n([\s\S]*?)(?:```|$)/g;
  let cursor = 0;
  let match: RegExpExecArray | null;
  while ((match = fence.exec(content)) !== null) {
    if (match.index > cursor) {
      parts.push({ type: "markdown", value: content.slice(cursor, match.index) });
    }
    parts.push({
      type: "code",
      language: match[1] || "code",
      value: match[2].replace(/\n$/, ""),
    });
    cursor = fence.lastIndex;
  }
  if (cursor < content.length) {
    parts.push({ type: "markdown", value: content.slice(cursor) });
  }

  return (
    <div className="message ai-message">
      <div className="message-avatar">AI</div>
      <div className="message-content">
        {parts.map((part, index) => {
          if (part.type === "code") {
            return (
              <CodeBlock
                key={index}
                language={part.language || "code"}
                code={part.value}
                baseName={`deepak-gpt-${messageIndex}-${index}`}
                onInsert={onInsertCode}
                executionDisabled={streaming}
              />
            );
          }
          if (!part.value.trim()) return null;
          return (
            <div key={index} className="markdown-content">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{part.value}</ReactMarkdown>
            </div>
          );
        })}
        {errorMessage && (
          <div className="message-error">
            <p>{errorMessage}</p>
            {onRetry && <button type="button" onClick={onRetry}>Retry</button>}
          </div>
        )}
        {stopped && <p className="stream-stopped">Generation stopped.</p>}
        {streaming && !content && <div className="loading-message"><span /><span /><span /></div>}
      </div>
    </div>
  );
}
