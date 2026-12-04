import { FileCode2, FilePlus2, Search, X } from "lucide-react";
import { useState, type FormEvent } from "react";

export interface ExplorerFile {
  id: string;
  name: string;
  language: string;
}

interface FileExplorerProps {
  files: ExplorerFile[];
  activeFileId: string;
  onOpenFile: (id: string) => void;
  onCreateFile: (name: string) => void;
  onClose: () => void;
  error?: string;
}

export function FileExplorer({
  files,
  activeFileId,
  onOpenFile,
  onCreateFile,
  onClose,
  error,
}: FileExplorerProps) {
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");

  const submitNewFile = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    onCreateFile(trimmed);
    setName("");
    setCreating(false);
  };

  return (
    <aside className="file-explorer" aria-label="File explorer">
      <div className="panel-heading">
        <span>EXPLORER</span>
        <div className="panel-heading-actions">
          <button type="button" className="subtle-icon" onClick={() => setCreating(true)} aria-label="Create file">
            <FilePlus2 size={15} />
          </button>
          <button type="button" className="subtle-icon explorer-close" onClick={onClose} aria-label="Close explorer">
            <X size={15} />
          </button>
        </div>
      </div>
      <div className="explorer-root">
        <span className="root-chevron">⌄</span>
        <span>DEEPAK-GPT</span>
      </div>
      {creating && (
        <form className="new-file-form" onSubmit={submitNewFile}>
          <FileCode2 size={15} />
          <input
            autoFocus
            value={name}
            onChange={(event) => setName(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape") setCreating(false);
            }}
            placeholder="filename.ext"
            aria-label="New file name"
          />
          <button type="submit" className="subtle-icon" aria-label="Create file"><FilePlus2 size={14} /></button>
        </form>
      )}
      {error && <p className="explorer-error" role="alert">{error}</p>}
      <div className="file-list">
        {files.map((file) => (
          <button
            key={file.id}
            type="button"
            className={`file-item ${activeFileId === file.id ? "active" : ""}`}
            onClick={() => onOpenFile(file.id)}
          >
            <FileCode2 size={15} />
            <span>{file.name}</span>
          </button>
        ))}
      </div>
      <div className="explorer-footer">
        <Search size={14} />
        <span>Browser workspace · stored locally</span>
      </div>
    </aside>
  );
}
