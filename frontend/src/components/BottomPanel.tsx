import { Terminal, CircleAlert, Files, X } from "lucide-react";

export type BottomPanelTab = "terminal" | "problems" | "output";

interface BottomPanelProps {
  activeTab: BottomPanelTab;
  streamStatus: string;
  onSelectTab: (tab: BottomPanelTab) => void;
  onClose: () => void;
}

const tabs: Array<{ value: BottomPanelTab; label: string; icon: typeof Terminal }> = [
  { value: "terminal", label: "Terminal", icon: Terminal },
  { value: "problems", label: "Problems", icon: CircleAlert },
  { value: "output", label: "Output", icon: Files },
];

export function BottomPanel({ activeTab, streamStatus, onSelectTab, onClose }: BottomPanelProps) {
  return (
    <section className="bottom-panel" aria-label={`${activeTab} panel`}>
      <div className="bottom-tabs" role="tablist" aria-label="Editor output panels">
        {tabs.map(({ value, label, icon: Icon }) => (
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === value}
            key={value}
            className={`bottom-tab ${activeTab === value ? "active" : ""}`}
            onClick={() => onSelectTab(value)}
          >
            <Icon size={14} /> {label}
          </button>
        ))}
        <button type="button" className="subtle-icon bottom-close" onClick={onClose} aria-label="Close bottom panel">
          <X size={15} />
        </button>
      </div>
      <div className="bottom-content" role="tabpanel">
        {activeTab === "terminal" ? (
          <p><span className="terminal-prompt">$</span> Shell execution is not available in this browser workspace.</p>
        ) : activeTab === "problems" ? (
          <p>No compiler or diagnostics service is connected.</p>
        ) : (
          <p>AI stream status: <strong>{streamStatus}</strong></p>
        )}
      </div>
    </section>
  );
}
