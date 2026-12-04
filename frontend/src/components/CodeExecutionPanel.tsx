import { AlertCircle, LoaderCircle, Play, Terminal } from "lucide-react";
import { useState } from "react";
import { executeCode } from "../api";
import type {
  CodeExecutionResponse,
  ExecutionLanguage,
} from "../types";

interface CodeExecutionPanelProps {
  code: string;
  language: string;
}

const supportedLanguages: Array<{ value: ExecutionLanguage; label: string }> = [
  { value: "python", label: "Python" },
  { value: "javascript", label: "JavaScript" },
  { value: "c", label: "C" },
  { value: "cpp", label: "C++" },
  { value: "java", label: "Java" },
  { value: "php", label: "PHP" },
];

const languageAliases: Record<string, ExecutionLanguage> = {
  python: "python",
  py: "python",
  javascript: "javascript",
  js: "javascript",
  node: "javascript",
  nodejs: "javascript",
  "node.js": "javascript",
  c: "c",
  cpp: "cpp",
  "c++": "cpp",
  cxx: "cpp",
  java: "java",
  php: "php",
};

function languageFromFence(language: string): ExecutionLanguage | "" {
  return languageAliases[language.trim().toLowerCase()] || "";
}

function statusClass(result: CodeExecutionResponse): string {
  if (result.status === "completed") return "execution-status-success";
  if (result.status === "failed") return "execution-status-failure";
  return "execution-status-pending";
}

export function CodeExecutionPanel({ code, language }: CodeExecutionPanelProps) {
  const [selectedLanguage, setSelectedLanguage] = useState(
    () => languageFromFence(language),
  );
  const [stdin, setStdin] = useState("");
  const [result, setResult] = useState<CodeExecutionResponse | null>(null);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  const runCode = async () => {
    if (!selectedLanguage || running) return;
    setRunning(true);
    setResult(null);
    setError("");
    try {
      const execution = await executeCode({
        language: selectedLanguage,
        code,
        stdin,
      });
      setResult(execution);
    } catch (executionError) {
      setError(
        executionError instanceof Error
          ? executionError.message
          : "The code execution request failed.",
      );
    } finally {
      setRunning(false);
    }
  };

  return (
    <section className="code-execution-panel" aria-label="Code execution">
      <div className="execution-inputs">
        {selectedLanguage ? (
          <span className="execution-language">
            Language: {supportedLanguages.find(({ value }) => value === selectedLanguage)?.label}
          </span>
        ) : (
          <label className="execution-language-picker">
            Choose a language
            <select
              aria-label="Execution language"
              value={selectedLanguage}
              onChange={(event) =>
                setSelectedLanguage(event.target.value as ExecutionLanguage | "")
              }
            >
              <option value="">Select language...</option>
              {supportedLanguages.map(({ value, label }) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
        )}
        <label className="execution-stdin-label">
          Standard input
          <textarea
            aria-label="Standard input"
            value={stdin}
            maxLength={16 * 1024}
            onChange={(event) => setStdin(event.target.value)}
            placeholder="Optional input passed to stdin"
            rows={3}
          />
        </label>
        <button
          type="button"
          className="execution-run-button"
          onClick={() => void runCode()}
          disabled={!selectedLanguage || running}
        >
          {running ? <LoaderCircle className="execution-spinner" size={14} /> : <Play size={14} />}
          {running ? "Running..." : result ? "Run Again" : "Run Code"}
        </button>
      </div>

      {error && (
        <div className="execution-error" role="alert">
          <AlertCircle size={14} />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="execution-terminal" role="status" aria-live="polite">
          <div className="execution-terminal-header">
            <span><Terminal size={14} /> Execution result</span>
            <span className={`execution-status ${statusClass(result)}`}>
              {result.execution_status}
            </span>
          </div>
          <div className="execution-metrics">
            {result.execution_time !== null && (
              <span>Runtime: {result.execution_time}s</span>
            )}
            {result.memory !== null && <span>Memory: {result.memory} KB</span>}
          </div>
          {result.compile_output && (
            <div className="execution-output execution-output-error">
              <strong>Compilation output</strong>
              <pre>{result.compile_output}</pre>
            </div>
          )}
          {result.stdout && (
            <div className="execution-output">
              <strong>stdout</strong>
              <pre>{result.stdout}</pre>
            </div>
          )}
          {result.stderr && (
            <div className="execution-output execution-output-error">
              <strong>stderr</strong>
              <pre>{result.stderr}</pre>
            </div>
          )}
          {result.message && <p className="execution-message">{result.message}</p>}
          {!result.stdout && !result.stderr && !result.compile_output && !result.message && (
            <p className="execution-empty-output">No output.</p>
          )}
        </div>
      )}
    </section>
  );
}
