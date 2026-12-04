import {
  BookOpenCheck,
  Bug,
  ChevronDown,
  Code2,
  FileCode2,
  Gauge,
  MessageSquare,
  Plus,
  Settings,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { ChatMode } from "../types";

export interface RecentConversation {
  id: string;
  title: string;
  updatedAt: number;
}

interface WorkspaceSidebarProps {
  open: boolean;
  mode: ChatMode;
  activeConversationId: string;
  conversations: RecentConversation[];
  onNewChat: () => void;
  onSelectMode: (mode: ChatMode) => void;
  onSelectConversation: (id: string) => void;
  onSettings: () => void;
  onClose: () => void;
}

const modes: Array<{ value: ChatMode; label: string; icon: typeof Code2 }> = [
  { value: "generate", label: "Code Assistant", icon: Code2 },
  { value: "debug", label: "Code Debugger", icon: Bug },
  { value: "explain", label: "Code Explainer", icon: BookOpenCheck },
  { value: "optimize", label: "Code Optimizer", icon: Gauge },
  { value: "convert", label: "Code Converter", icon: FileCode2 },
];

export function WorkspaceSidebar({
  open,
  mode,
  activeConversationId,
  conversations,
  onNewChat,
  onSelectMode,
  onSelectConversation,
  onSettings,
  onClose,
}: WorkspaceSidebarProps) {
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!profileMenuOpen) return;

    const handlePointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !profileRef.current?.contains(event.target)) {
        setProfileMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setProfileMenuOpen(false);
    };

    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [profileMenuOpen]);

  return (
    <aside className={`sidebar ${open ? "" : "collapsed"}`} aria-label="Main navigation">
      <div className="brand">
        <div className="brand-mark"><Code2 size={18} /></div>
        <div className="brand-name"><strong>Deepak</strong><span>GPT</span></div>
        <button type="button" className="subtle-icon sidebar-close" onClick={onClose} aria-label="Collapse sidebar">
          <X size={16} />
        </button>
      </div>
      <button type="button" className="new-chat" onClick={onNewChat}>
        <Plus size={16} /> New Chat
      </button>
      <nav className="side-nav" aria-label="AI coding modes">
        <span className="nav-label">ASSISTANT</span>
        {modes.map(({ value, label, icon: Icon }) => (
          <button
            type="button"
            key={value}
            className={`side-item ${mode === value ? "active" : ""}`}
            onClick={() => onSelectMode(value)}
          >
            <Icon size={16} />
            <span>{label}</span>
          </button>
        ))}
      </nav>
      <section className="recent">
        <div className="recent-heading"><span className="nav-label">RECENT CHATS</span></div>
        {conversations.length === 0 ? (
          <p className="empty-recent">Your conversations will appear here.</p>
        ) : conversations.map((conversation) => (
          <button
            type="button"
            key={conversation.id}
            className={`recent-item ${activeConversationId === conversation.id ? "active" : ""}`}
            onClick={() => onSelectConversation(conversation.id)}
            title={conversation.title}
          >
            <MessageSquare size={14} />
            <span>{conversation.title}</span>
          </button>
        ))}
      </section>
      <div className="sidebar-footer">
        <button type="button" className="side-item settings-link" onClick={onSettings}>
          <Settings size={16} /><span>Settings</span>
        </button>
        <div className="profile-container" ref={profileRef}>
          <button
            type="button"
            className="profile"
            onClick={() => setProfileMenuOpen((open) => !open)}
            aria-label="Open profile menu"
            aria-expanded={profileMenuOpen}
            aria-controls="profile-menu"
          >
            <img
              className="avatar"
              src="/images/deepak-profile-avatar.webp.jpg"
              alt=""
            />
            <span className="profile-copy">
              <strong>Deepak S.</strong>
              <span>Personal workspace</span>
            </span>
            <ChevronDown
              className={`profile-chevron ${profileMenuOpen ? "open" : ""}`}
              size={14}
              aria-hidden="true"
            />
          </button>
          {profileMenuOpen && (
            <section
              className="profile-menu"
              id="profile-menu"
              aria-label="Profile menu"
            >
              <div className="profile-menu-heading">
                <img
                  className="avatar profile-menu-avatar"
                  src="/images/deepak-profile-avatar.webp.jpg"
                  alt=""
                />
                <div className="profile-menu-identity">
                  <strong>Deepak S.</strong>
                  <span>Aspiring Software Engineer</span>
                </div>
              </div>
              <a
                className="profile-menu-email"
                href="mailto:deepak1006.dev@gmail.com"
              >
                deepak1006.dev@gmail.com
              </a>
              <div className="profile-menu-workspace">
                <span>Workspace</span>
                <strong>Personal workspace</strong>
              </div>
            </section>
          )}
        </div>
      </div>
    </aside>
  );
}
