import {
  Activity,
  BookOpenCheck,
  Bug,
  Check,
  Code2,
  Copy,
  Download,
  FileCode2,
  Files,
  Gauge,
  Menu,
  PanelBottom,
  PanelRight,
  Plus,
  Terminal,
  Trash2,
  X,
} from "lucide-react";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import "./App.css";
import { fetchHealth, streamChat } from "./api";
import { AssistantPanel } from "./components/AssistantPanel";
import { BottomPanel, type BottomPanelTab } from "./components/BottomPanel";
import { FileExplorer } from "./components/FileExplorer";
import { WorkspaceSidebar, type RecentConversation } from "./components/WorkspaceSidebar";
import type {
  ChatMessage,
  ChatMode,
  ConversationTurn,
  HealthStatus,
  WorkspaceFile,
} from "./types";

const CodeEditor = lazy(() =>
  import("./components/CodeEditor").then((module) => ({ default: module.CodeEditor })),
);
type CodeEditorHandle = import("./components/CodeEditor").CodeEditorHandle;

const languages = [
  "Python", "Java", "JavaScript", "TypeScript", "C", "C++",
  "C#", "Go", "HTML", "CSS", "PHP", "SQL", "Rust", "Other",
];

const suggestions = [
  {
    label: "Build a Python calculator",
    language: "Python",
    mode: "generate" as ChatMode,
    prompt: "Build a Python calculator with addition, subtraction, multiplication, and division.",
  },
  {
    label: "Java student management system",
    language: "Java",
    mode: "generate" as ChatMode,
    prompt: "Create a Java student management system with add, search, update, and delete operations.",
  },
  {
    label: "Debug my React application",
    language: "TypeScript",
    mode: "debug" as ChatMode,
    prompt: "Help me debug my React application. Here is the error and relevant code:",
  },
  {
    label: "Convert JavaScript to TypeScript",
    language: "TypeScript",
    mode: "convert" as ChatMode,
    prompt: "Convert this JavaScript code to TypeScript and improve type safety:",
  },
];

const CHAT_STORAGE_KEY = "universal-code-ai.conversations";
const WORKSPACE_STORAGE_KEY = "universal-code-ai.workspace";

interface StoredConversation extends RecentConversation {
  messages: ChatMessage[];
}

interface ChatSessionState {
  conversations: StoredConversation[];
  activeId: string;
  messages: ChatMessage[];
}

interface WorkspaceState {
  files: WorkspaceFile[];
  activeFileId: string;
  openFileIds: string[];
}

function makeId() {
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function isStoredChatMessage(value: unknown): value is ChatMessage {
  if (typeof value !== "object" || value === null) return false;
  const message = value as Record<string, unknown>;
  return typeof message.id === "string" &&
    (message.role === "user" || message.role === "assistant") &&
    typeof message.content === "string";
}

function readConversations(): StoredConversation[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(CHAT_STORAGE_KEY) || "[]");
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is StoredConversation =>
      typeof item?.id === "string" &&
      typeof item?.title === "string" &&
      Array.isArray(item?.messages),
    ).map((conversation) => ({
      ...conversation,
      messages: conversation.messages.filter(isStoredChatMessage),
    }));
  } catch {
    return [];
  }
}

function createInitialChatState(): ChatSessionState {
  const conversations = readConversations()
    .sort((a, b) => b.updatedAt - a.updatedAt)
    .slice(0, 12);
  const active = conversations[0];
  return {
    conversations,
    activeId: active?.id || makeId(),
    messages: active?.messages || [],
  };
}

function readWorkspace(): WorkspaceState {
  const fallback: WorkspaceFile[] = [{
    id: "workspace-main",
    name: "main.py",
    language: "Python",
    content: "",
  }];
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(WORKSPACE_STORAGE_KEY) || "null");
    if (!parsed || typeof parsed !== "object" || !("files" in parsed) || !Array.isArray(parsed.files)) {
      return { files: fallback, activeFileId: fallback[0].id, openFileIds: [fallback[0].id] };
    }
    const saved = parsed as { files: unknown[]; activeFileId?: unknown; openFileIds?: unknown };
    const files = saved.files.filter((file): file is WorkspaceFile => {
      if (typeof file !== "object" || file === null) return false;
      const record = file as Record<string, unknown>;
      return typeof record.id === "string" &&
        typeof record.name === "string" &&
        typeof record.language === "string" &&
        typeof record.content === "string";
    });
    if (!files.length) {
      return { files: fallback, activeFileId: fallback[0].id, openFileIds: [fallback[0].id] };
    }
    const activeFileId = typeof saved.activeFileId === "string" &&
      files.some((file) => file.id === saved.activeFileId)
      ? saved.activeFileId
      : files[0].id;
    const openFileIds = Array.isArray(saved.openFileIds)
      ? saved.openFileIds.filter((id): id is string =>
        typeof id === "string" && files.some((file) => file.id === id),
      )
      : [activeFileId];
    if (!openFileIds.includes(activeFileId)) openFileIds.push(activeFileId);
    return { files, activeFileId, openFileIds };
  } catch {
    return { files: fallback, activeFileId: fallback[0].id, openFileIds: [fallback[0].id] };
  }
}

function languageFromFileName(name: string): string {
  const extension = name.split(".").pop()?.toLowerCase();
  const languageByExtension: Record<string, string> = {
    py: "Python",
    java: "Java",
    js: "JavaScript",
    jsx: "JavaScript",
    mjs: "JavaScript",
    ts: "TypeScript",
    tsx: "TypeScript",
    c: "C",
    h: "C",
    cc: "C++",
    cpp: "C++",
    hpp: "C++",
    cs: "C#",
    go: "Go",
    html: "HTML",
    htm: "HTML",
    css: "CSS",
    php: "PHP",
    sql: "SQL",
    rs: "Rust",
  };
  return extension ? languageByExtension[extension] || "Other" : "Other";
}

function titleFromMessages(messages: ChatMessage[], fallback: string): string {
  const firstUserMessage = messages.find((message) => message.role === "user")?.content;
  if (!firstUserMessage) return fallback;
  const title = firstUserMessage.replace(/\s+/g, " ").trim();
  return title.length > 38 ? `${title.slice(0, 38)}…` : title;
}

function App() {
  const [prompt, setPrompt] = useState("");
  const [language, setLanguage] = useState("Python");
  const [mode, setMode] = useState<ChatMode>("generate");
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth > 820);
  const [explorerOpen, setExplorerOpen] = useState(() => window.innerWidth > 820);
  const [assistantOpen, setAssistantOpen] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [chatState, setChatState] = useState(createInitialChatState);
  const [workspace, setWorkspace] = useState(readWorkspace);
  const [fileError, setFileError] = useState("");
  const [selectedCode, setSelectedCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [healthError, setHealthError] = useState("");
  const [providerOnline, setProviderOnline] = useState(false);
  const [bottomPanelOpen, setBottomPanelOpen] = useState(false);
  const [bottomPanelTab, setBottomPanelTab] = useState<BottomPanelTab>("terminal");
  const [streamStatus, setStreamStatus] = useState("Idle");
  const [mobileView, setMobileView] = useState<"editor" | "assistant">("editor");
  const [actionNotice, setActionNotice] = useState("");
  const editorRef = useRef<CodeEditorHandle>(null);
  const generationController = useRef<AbortController | null>(null);

  const messages = chatState.messages;
  const activeFile = workspace.files.find((file) => file.id === workspace.activeFileId) || workspace.files[0];
  const conversations = chatState.conversations;
  const recentConversations: RecentConversation[] = conversations.map(({ id, title, updatedAt }) => ({
    id,
    title,
    updatedAt,
  }));
  const backendOnline = Boolean(health);
  const providerConfigured = Boolean(health?.ai_provider_configured);

  const updateConversationMessages = (
    conversationId: string,
    updater: (current: ChatMessage[]) => ChatMessage[],
  ) => {
    setChatState((current) => {
      const currentMessages = current.activeId === conversationId
        ? current.messages
        : current.conversations.find((conversation) => conversation.id === conversationId)?.messages || [];
      const nextMessages = updater(currentMessages);
      if (!nextMessages.length) {
        return current.activeId === conversationId
          ? { ...current, messages: nextMessages }
          : current;
      }
      const previous = current.conversations.find((conversation) => conversation.id === conversationId);
      const nextConversation: StoredConversation = {
        id: conversationId,
        title: titleFromMessages(nextMessages, previous?.title || "New conversation"),
        updatedAt: Date.now(),
        messages: nextMessages,
      };
      return {
        ...current,
        messages: current.activeId === conversationId ? nextMessages : current.messages,
        conversations: [nextConversation, ...current.conversations.filter((item) => item.id !== conversationId)]
          .slice(0, 12),
      };
    });
  };

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    const timeout = window.setTimeout(() => {
      try {
        localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(chatState.conversations));
      } catch {
        window.setTimeout(() => setActionNotice("Conversation history could not be saved in this browser."), 0);
      }
    }, 180);
    return () => window.clearTimeout(timeout);
  }, [chatState.conversations]);

  useEffect(() => {
    try {
      localStorage.setItem(WORKSPACE_STORAGE_KEY, JSON.stringify(workspace));
    } catch {
      window.setTimeout(() => setActionNotice("Workspace files could not be saved in this browser."), 0);
    }
  }, [workspace]);

  useEffect(() => {
    let active = true;
    const refreshHealth = async () => {
      try {
        const status = await fetchHealth();
        if (!active) return;
        setHealth(status);
        setHealthError("");
      } catch (error) {
        if (!active) return;
        setHealth(null);
        setHealthError(error instanceof Error ? error.message : "The backend is unavailable.");
      }
    };
    const initialCheck = window.setTimeout(() => void refreshHealth(), 0);
    const interval = window.setInterval(() => void refreshHealth(), 30000);
    return () => {
      active = false;
      window.clearTimeout(initialCheck);
      window.clearInterval(interval);
    };
  }, []);

  useEffect(() => () => generationController.current?.abort(), []);

  const startNewChat = () => {
    generationController.current?.abort();
    generationController.current = null;
    setLoading(false);
    setPrompt("");
    setChatState((current) => ({
      ...current,
      activeId: makeId(),
      messages: [],
    }));
    setStreamStatus("Idle");
    setMobileView("assistant");
  };

  const clearHistory = () => {
    generationController.current?.abort();
    generationController.current = null;
    setLoading(false);
    setPrompt("");
    setChatState({ conversations: [], activeId: makeId(), messages: [] });
    setStreamStatus("Idle");
  };

  const selectConversation = (conversationId: string) => {
    const conversation = conversations.find((item) => item.id === conversationId);
    if (!conversation) return;
    generationController.current?.abort();
    generationController.current = null;
    setLoading(false);
    setPrompt("");
    setChatState((current) => ({
      ...current,
      activeId: conversation.id,
      messages: conversation.messages,
    }));
    setMobileView("assistant");
  };

  const runRequest = async (
    request: { message: string; language: string; mode: ChatMode; history: ConversationTurn[] },
    retryMessageId?: string,
    conversationId = chatState.activeId,
  ) => {
    if (loading) return;
    const assistantId = retryMessageId || makeId();
    if (retryMessageId) {
      updateConversationMessages(conversationId, (current) => current.map((item) =>
        item.id === assistantId
          ? { ...item, content: "", errorMessage: undefined, stopped: false, streaming: true }
          : item,
      ));
    } else {
      updateConversationMessages(conversationId, (current) => [
        ...current,
        { id: makeId(), role: "user", content: request.message },
        { id: assistantId, role: "assistant", content: "", streaming: true },
      ]);
    }
    setLoading(true);
    setStreamStatus("Streaming");
    const controller = new AbortController();
    generationController.current = controller;
    try {
      await streamChat(
        {
          message: request.message,
          language: request.language,
          mode: request.mode,
          history: request.history.map(({ role, content }) => ({ role, content })),
        },
        controller.signal,
        (content) => {
          updateConversationMessages(conversationId, (current) => current.map((item) =>
            item.id === assistantId
              ? { ...item, content: item.content + content, streaming: true }
              : item,
          ));
        },
      );
      setProviderOnline(true);
      updateConversationMessages(conversationId, (current) => current.map((item) =>
        item.id === assistantId ? { ...item, streaming: false } : item,
      ));
      if (generationController.current === controller) setStreamStatus("Complete");
    } catch (error) {
      const aborted = error instanceof DOMException && error.name === "AbortError";
      if (aborted) {
        updateConversationMessages(conversationId, (current) => current.map((item) =>
          item.id === assistantId ? { ...item, streaming: false, stopped: true } : item,
        ));
        if (generationController.current === controller) setStreamStatus("Stopped");
      } else {
        const message = error instanceof Error ? error.message : "The request failed.";
        setProviderOnline(false);
        updateConversationMessages(conversationId, (current) => current.map((item) =>
          item.id === assistantId
            ? {
                ...item,
                streaming: false,
                errorMessage: message,
                retryRequest: {
                  message: request.message,
                  language: request.language,
                  mode: request.mode,
                  history: request.history.map(({ role, content }) => ({ role, content })),
                },
              }
            : item,
        ));
        if (generationController.current === controller) setStreamStatus("Error");
      }
    } finally {
      if (generationController.current === controller) {
        generationController.current = null;
        setLoading(false);
      }
    }
  };

  const submitPrompt = () => {
    const message = prompt.trim();
    if (!message || loading) return;
    const history = messages
      .filter((item) => !item.errorMessage && !item.streaming)
      .map(({ role, content }) => ({ role, content }));
    setPrompt("");
    void runRequest({ message, language, mode, history });
  };

  const retryMessage = (message: ChatMessage) => {
    if (!message.retryRequest || loading) return;
    void runRequest(message.retryRequest, message.id);
  };

  const applySuggestion = (suggestion: (typeof suggestions)[number]) => {
    setLanguage(suggestion.language);
    setMode(suggestion.mode);
    setPrompt(suggestion.prompt);
  };

  const handleSelectionAction = (selectionMode: "debug" | "explain" | "optimize") => {
    const code = editorRef.current?.getSelectedText().trim();
    if (!code || loading || !activeFile) return;
    const modePrompts: Record<typeof selectionMode, string> = {
      debug: "Debug the selected code. Identify the issue, explain the fix, and provide corrected code.",
      explain: "Explain the selected code and describe its important behavior.",
      optimize: "Review the selected code for meaningful performance or maintainability improvements and provide an improved version.",
    };
    const message = `${modePrompts[selectionMode]}\n\n\`\`\`${activeFile.language.toLowerCase()}\n${code}\n\`\`\``;
    const history = messages
      .filter((item) => !item.errorMessage && !item.streaming)
      .map(({ role, content }) => ({ role, content }));
    setMode(selectionMode);
    setMobileView("assistant");
    void runRequest({
      message,
      language: activeFile.language,
      mode: selectionMode,
      history,
    });
  };

  const stopGeneration = () => generationController.current?.abort();

  const openFile = (fileId: string) => {
    const selectedFile = workspace.files.find((file) => file.id === fileId);
    if (!selectedFile) return;
    setWorkspace((current) => ({
      ...current,
      activeFileId: fileId,
      openFileIds: current.openFileIds.includes(fileId)
        ? current.openFileIds
        : [...current.openFileIds, fileId],
    }));
    setLanguage(selectedFile.language);
  };

  const createFile = (name: string) => {
    if (!/^[\w.-]+$/.test(name) || name === "." || name === "..") {
      setFileError("Use a filename with letters, numbers, dots, dashes, or underscores.");
      return;
    }
    if (workspace.files.some((file) => file.name.toLowerCase() === name.toLowerCase())) {
      setFileError("A file with that name already exists.");
      return;
    }
    const file: WorkspaceFile = {
      id: makeId(),
      name,
      language: languageFromFileName(name),
      content: "",
    };
    setWorkspace((current) => ({
      files: [...current.files, file],
      activeFileId: file.id,
      openFileIds: [...current.openFileIds, file.id],
    }));
    setLanguage(file.language);
    setFileError("");
  };

  const closeFileTab = (fileId: string) => {
    if (workspace.openFileIds.length <= 1) return;
    const remainingFileIds = workspace.openFileIds.filter((id) => id !== fileId);
    const nextActiveFileId = workspace.activeFileId === fileId
      ? remainingFileIds[remainingFileIds.length - 1]
      : workspace.activeFileId;
    setWorkspace((current) => {
      const openFileIds = current.openFileIds.filter((id) => id !== fileId);
      return {
        ...current,
        openFileIds,
        activeFileId: nextActiveFileId || openFileIds[openFileIds.length - 1],
      };
    });
    const nextLanguage = workspace.files.find((file) => file.id === nextActiveFileId)?.language;
    if (nextLanguage) setLanguage(nextLanguage);
  };

  const updateEditor = (content: string) => {
    if (!activeFile) return;
    setWorkspace((current) => ({
      ...current,
      files: current.files.map((file) =>
        file.id === current.activeFileId ? { ...file, content } : file,
      ),
    }));
  };

  const copyEditor = async () => {
    if (!activeFile) return;
    try {
      await navigator.clipboard.writeText(activeFile.content);
      setActionNotice("Editor contents copied.");
    } catch {
      setActionNotice("Clipboard access is unavailable in this browser.");
    }
  };

  const downloadEditor = () => {
    if (!activeFile) return;
    const blob = new Blob([activeFile.content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = activeFile.name;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setActionNotice(`Downloaded ${activeFile.name}.`);
  };

  const insertCode = (code: string) => {
    editorRef.current?.insertText(code);
    setActionNotice("Code inserted at the editor selection.");
  };

  const selectBottomPanel = (tab: BottomPanelTab) => {
    setBottomPanelTab(tab);
    setBottomPanelOpen(true);
  };

  const providerLabel = providerOnline
    ? `${health?.provider || "AI provider"} responding`
    : providerConfigured
      ? `${health?.provider || "AI provider"} · configured`
      : "No model connected";

  return (
    <div className={`app-shell ${sidebarOpen ? "" : "sidebar-is-collapsed"}`}>
      <WorkspaceSidebar
        open={sidebarOpen}
        mode={mode}
        activeConversationId={chatState.activeId}
        conversations={recentConversations}
        onNewChat={startNewChat}
        onSelectMode={setMode}
        onSelectConversation={selectConversation}
        onSettings={() => setSettingsOpen(true)}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="workspace">
        <header className="topbar">
          {!sidebarOpen && (
            <button type="button" className="icon-button" onClick={() => setSidebarOpen(true)} aria-label="Open navigation">
              <Menu size={17} />
            </button>
          )}
          <div className="workspace-title">
  <h1
    style={{
      margin: 0,
      font: "inherit",
      fontWeight: 700,
    }}
  >
    Welcome to Deepak GPT
  </h1>
  <small>
    Personal workspace <span>/</span> {activeFile?.name || "No file open"}
  </small>
</div>
          <div className="topbar-actions">
            <button type="button" className="top-action" onClick={startNewChat}>
              <Plus size={15} /> New chat
            </button>
            <span className={`connection ${backendOnline ? "online" : "offline"}`} title={healthError || providerLabel}>
              <span className="status-dot" />
              <span>{backendOnline ? "Backend online" : "Backend offline"}</span>
            </span>
            <button
              type="button"
              className="icon-button panel-toggle"
              onClick={() => setAssistantOpen((open) => !open)}
              aria-label={assistantOpen ? "Hide AI assistant" : "Show AI assistant"}
              title={assistantOpen ? "Hide AI assistant" : "Show AI assistant"}
            >
              <PanelRight size={17} />
            </button>
          </div>
          <div className="mobile-view-switch" role="tablist" aria-label="Workspace view">
            <button type="button" className={mobileView === "editor" ? "active" : ""} onClick={() => setMobileView("editor")}>
              <Code2 size={14} /> Editor
            </button>
            <button
              type="button"
              className={mobileView === "assistant" ? "active" : ""}
              onClick={() => {
                setAssistantOpen(true);
                setMobileView("assistant");
              }}
            >
              <Activity size={14} /> AI chat
            </button>
          </div>
        </header>

        <div className="workbench">
          <section className={`editor-workspace ${explorerOpen ? "explorer-open" : ""} ${mobileView === "assistant" ? "mobile-hidden" : ""}`}>
            {explorerOpen && (
              <FileExplorer
                files={workspace.files}
                activeFileId={workspace.activeFileId}
                onOpenFile={openFile}
                onCreateFile={createFile}
                onClose={() => setExplorerOpen(false)}
                error={fileError}
              />
            )}

            <main className="editor-main" aria-label="Code editor workspace">
              <div className="editor-tabs" role="tablist" aria-label="Open files">
                {workspace.openFileIds.map((fileId) => {
                  const file = workspace.files.find((item) => item.id === fileId);
                  if (!file) return null;
                  return (
                    <div className={`editor-tab ${workspace.activeFileId === file.id ? "active" : ""}`} key={file.id}>
                      <button type="button" role="tab" aria-selected={workspace.activeFileId === file.id} onClick={() => openFile(file.id)}>
                        <FileCode2 size={14} /> {file.name}
                      </button>
                      {workspace.openFileIds.length > 1 && (
                        <button type="button" className="tab-close" aria-label={`Close ${file.name}`} onClick={() => closeFileTab(file.id)}>
                          <X size={13} />
                        </button>
                      )}
                    </div>
                  );
                })}
                <button type="button" className="subtle-icon new-tab" onClick={() => setExplorerOpen(true)} aria-label="Show files to open or create">
                  <Plus size={15} />
                </button>
              </div>

              {activeFile ? (
                <>
                  <div className="editor-toolbar">
                    <div className="editor-file-label">
                      <FileCode2 size={15} />
                      <span>{activeFile.name}</span>
                      <span className="editor-language">{activeFile.language}</span>
                    </div>
                    <div className="editor-actions">
                      {!explorerOpen && (
                        <button type="button" className="editor-action" onClick={() => setExplorerOpen(true)} title="Show explorer">
                          <Files size={14} /> <span>Explorer</span>
                        </button>
                      )}
                      <button type="button" className="editor-action" disabled={!selectedCode.trim() || loading} onClick={() => handleSelectionAction("debug")} title="Debug selected code">
                        <Bug size={14} /> <span>Debug</span>
                      </button>
                      <button type="button" className="editor-action" disabled={!selectedCode.trim() || loading} onClick={() => handleSelectionAction("explain")} title="Explain selected code">
                        <BookOpenCheck size={14} /> <span>Explain</span>
                      </button>
                      <button type="button" className="editor-action" disabled={!selectedCode.trim() || loading} onClick={() => handleSelectionAction("optimize")} title="Optimize selected code">
                        <Gauge size={14} /> <span>Optimize</span>
                      </button>
                      <span className="toolbar-divider" />
                      <button type="button" className="editor-action" onClick={() => void copyEditor()} title="Copy editor contents">
                        <Copy size={14} /> <span>Copy</span>
                      </button>
                      <button type="button" className="editor-action" onClick={downloadEditor} title="Download current file">
                        <Download size={14} /> <span>Download</span>
                      </button>
                      <button type="button" className="editor-action clear-editor" onClick={() => editorRef.current?.clear()} title="Clear editor">
                        <Trash2 size={14} /> <span>Clear</span>
                      </button>
                    </div>
                  </div>
                  <div className="code-editor">
                    <Suspense fallback={<div className="editor-loading">Loading code editor…</div>}>
                      <CodeEditor
                        ref={editorRef}
                        language={activeFile.language}
                        value={activeFile.content}
                        theme={theme}
                        onChange={updateEditor}
                        onSelectionChange={setSelectedCode}
                      />
                    </Suspense>
                  </div>
                </>
              ) : (
                <div className="no-file-open">
                  <FileCode2 size={24} />
                  <p>No file is open.</p>
                  <button type="button" onClick={() => setExplorerOpen(true)}>Open the file explorer</button>
                </div>
              )}

              {bottomPanelOpen ? (
                <BottomPanel
                  activeTab={bottomPanelTab}
                  streamStatus={streamStatus}
                  onSelectTab={setBottomPanelTab}
                  onClose={() => setBottomPanelOpen(false)}
                />
              ) : (
                <div className="bottom-strip">
                  <button type="button" onClick={() => selectBottomPanel("terminal")}><Terminal size={14} /> Terminal</button>
                  <button type="button" onClick={() => selectBottomPanel("problems")}><Gauge size={14} /> Problems</button>
                  <button type="button" onClick={() => selectBottomPanel("output")}><PanelBottom size={14} /> Output</button>
                  <span>{streamStatus}</span>
                </div>
              )}
            </main>
          </section>

          {assistantOpen && (
            <div className={`assistant-slot ${mobileView === "editor" ? "mobile-hidden" : ""}`}>
              <AssistantPanel
                messages={messages}
                prompt={prompt}
                language={language}
                mode={mode}
                languages={languages}
                suggestions={suggestions}
                loading={loading}
                backendOnline={backendOnline}
                providerLabel={providerLabel}
                backendError={healthError}
                onPromptChange={setPrompt}
                onLanguageChange={setLanguage}
                onModeChange={setMode}
                onSend={submitPrompt}
                onStop={stopGeneration}
                onNewChat={startNewChat}
                onSuggestion={applySuggestion}
                onRetry={retryMessage}
                onInsertCode={insertCode}
                onClose={() => setAssistantOpen(false)}
              />
            </div>
          )}
          {!assistantOpen && (
            <button type="button" className="show-assistant-button" onClick={() => setAssistantOpen(true)}>
              <PanelRight size={15} /> Show AI assistant
            </button>
          )}
        </div>
      </div>

      {actionNotice && (
        <div className="action-notice" role="status">
          <Check size={14} /> {actionNotice}
          <button type="button" onClick={() => setActionNotice("")} aria-label="Dismiss notification"><X size={13} /></button>
        </div>
      )}

      {settingsOpen && (
        <div className="settings-overlay" role="presentation" onMouseDown={() => setSettingsOpen(false)}>
          <aside
            className="settings-panel"
            role="dialog"
            aria-modal="true"
            aria-label="Settings"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <div className="settings-header">
              <div><span>WORKSPACE</span><h2>Settings</h2></div>
              <button type="button" className="icon-button" onClick={() => setSettingsOpen(false)} aria-label="Close settings">
                <X size={18} />
              </button>
            </div>
            <div className="settings-section">
              <label>Theme</label>
              <div className="theme-options">
                <button type="button" className={theme === "dark" ? "active" : ""} onClick={() => setTheme("dark")}>Dark</button>
                <button type="button" className={theme === "light" ? "active" : ""} onClick={() => setTheme("light")}>Light</button>
              </div>
            </div>
            <div className="settings-section">
              <label>Backend connection</label>
              <div className="setting-status">
                <span className={`status-dot ${backendOnline ? "online" : "offline"}`} />
                {backendOnline ? "FastAPI backend online" : "Backend unavailable"}
              </div>
              {healthError && <p role="alert">{healthError}</p>}
            </div>
            <div className="settings-section">
              <label>AI provider</label>
              <div className="setting-status">
                <span className={`status-dot ${providerOnline ? "online" : providerConfigured ? "configured" : "offline"}`} />
                {providerOnline
                  ? `${health?.provider || "AI provider"} responding`
                  : providerConfigured
                    ? `${health?.provider || "AI provider"} · configured, not verified`
                    : "Not configured"}
              </div>
              <p>Provider credentials are read from backend environment variables and are never sent to the browser.</p>
            </div>
            <div className="settings-section">
              <label>Workspace storage</label>
              <p>Editor files and recent conversations are saved locally in this browser.</p>
            </div>
            <button
              type="button"
              className="clear-history"
              onClick={() => {
                clearHistory();
                setSettingsOpen(false);
              }}
            >
              <Trash2 size={15} /> Clear conversation history
            </button>
          </aside>
        </div>
      )}

      <div className="sr-only">
        {health?.model ? `Configured model: ${health.model}` : "No model configured"}
      </div>
    </div>
  );
}

export default App;
