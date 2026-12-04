import { Check, Copy, Download, FileInput, Play } from "lucide-react";
import { useState, type ReactNode } from "react";
import { CodeExecutionPanel } from "./CodeExecutionPanel";

interface CodeBlockProps {
  code: string;
  language: string;
  baseName: string;
  onInsert?: (code: string) => void;
  executionDisabled?: boolean;
}

const extensions: Record<string, string> = {
  python: "py",
  javascript: "js",
  typescript: "ts",
  java: "java",
  c: "c",
  cpp: "cpp",
  html: "html",
  css: "css",
  json: "json",
  sql: "sql",
  bash: "sh",
  shell: "sh",
};

export function CodeBlock({
  code,
  language,
  baseName,
  onInsert,
  executionDisabled = false,
}: CodeBlockProps) {
  const [copied, setCopied] = useState(false);
  const [executionOpen, setExecutionOpen] = useState(false);

  const copyCode = async () => {
    await navigator.clipboard.writeText(code);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  };

  const downloadCode = () => {
    const extension = extensions[language.toLowerCase()] || "txt";
    const blob = new Blob([code], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${baseName}.${extension}`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const highlightLine = (line: string, lineIndex: number): ReactNode[] => {
    const tokens = line.split(
      /(\/\/.*$|#.*$|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`|\b(?:def|class|return|if|else|elif|for|while|import|from|const|let|var|function|async|await|public|private|protected|static|new|try|catch|finally|throw|interface|type|extends|implements|package|using|namespace)\b|\b\d+(?:\.\d+)?\b)/g,
    );
    return tokens.map((token, tokenIndex) => {
      let className = "";
      if (/^(\/\/|#)/.test(token)) className = "syntax-comment";
      else if (/^["'`]/.test(token)) className = "syntax-string";
      else if (/^(def|class|return|if|else|elif|for|while|import|from|const|let|var|function|async|await|public|private|protected|static|new|try|catch|finally|throw|interface|type|extends|implements|package|using|namespace)$/.test(token)) className = "syntax-keyword";
      else if (/^\d/.test(token)) className = "syntax-number";
      return <span className={className || undefined} key={`${lineIndex}-${tokenIndex}`}>{token}</span>;
    });
  };

  return (
    <div className="code-block">
      <div className="code-toolbar">
        <span>{language || "code"}</span>
        <div>
          <button type="button" onClick={copyCode} aria-label="Copy code">
            {copied ? <Check size={15} /> : <Copy size={15} />}
            {copied ? "Copied" : "Copy Code"}
          </button>
          <button type="button" onClick={downloadCode} aria-label="Download code">
            <Download size={15} />
            Download Code
          </button>
          <button
            type="button"
            onClick={() => setExecutionOpen((open) => !open)}
            aria-label="Run code"
            aria-expanded={executionOpen}
            disabled={executionDisabled}
            title={executionDisabled ? "Wait until code generation is complete" : "Run this code block"}
          >
            <Play size={15} />
            Run Code
          </button>
          {onInsert && (
            <button type="button" onClick={() => onInsert(code)} aria-label="Insert code into editor">
              <FileInput size={15} />
              Insert
            </button>
          )}
        </div>
      </div>
      <pre><code>{code.split("\n").map((line, index) => (
        <span className="code-line" key={index}>
          {highlightLine(line, index)}{"\n"}
        </span>
      ))}</code></pre>
      {executionOpen && !executionDisabled && (
        <CodeExecutionPanel code={code} language={language} />
      )}
    </div>
  );
}
