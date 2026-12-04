import { StreamLanguage } from "@codemirror/language";
import type { Extension } from "@codemirror/state";
import { oneDark } from "@codemirror/theme-one-dark";
import { EditorView } from "@codemirror/view";
import CodeMirror from "@uiw/react-codemirror";
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";

export interface CodeEditorHandle {
  getSelectedText: () => string;
  insertText: (text: string) => void;
  clear: () => void;
}

interface CodeEditorProps {
  language: string;
  value: string;
  theme: "dark" | "light";
  onChange: (value: string) => void;
  onSelectionChange: (selection: string) => void;
}

async function loadLanguageExtension(language: string): Promise<Extension[]> {
  switch (language) {
    case "Python": {
      const { python } = await import("@codemirror/lang-python");
      return [python()];
    }
    case "Java": {
      const { java } = await import("@codemirror/lang-java");
      return [java()];
    }
    case "JavaScript": {
      const { javascript } = await import("@codemirror/lang-javascript");
      return [javascript({ jsx: true })];
    }
    case "TypeScript": {
      const { javascript } = await import("@codemirror/lang-javascript");
      return [javascript({ jsx: true, typescript: true })];
    }
    case "C":
    case "C++": {
      const { cpp } = await import("@codemirror/lang-cpp");
      return [cpp()];
    }
    case "C#": {
      const { csharp } = await import("@codemirror/legacy-modes/mode/clike");
      return [StreamLanguage.define(csharp)];
    }
    case "Go": {
      const { go } = await import("@codemirror/lang-go");
      return [go()];
    }
    case "HTML": {
      const { html } = await import("@codemirror/lang-html");
      return [html()];
    }
    case "CSS": {
      const { css } = await import("@codemirror/lang-css");
      return [css()];
    }
    case "PHP": {
      const { php } = await import("@codemirror/lang-php");
      return [php()];
    }
    case "SQL": {
      const { sql } = await import("@codemirror/lang-sql");
      return [sql()];
    }
    case "Rust": {
      const { rust } = await import("@codemirror/lang-rust");
      return [rust()];
    }
    case "JSON": {
      const { json } = await import("@codemirror/lang-json");
      return [json()];
    }
    default: return [];
  }
}

export const CodeEditor = forwardRef<CodeEditorHandle, CodeEditorProps>(
  function CodeEditor({ language, value, theme, onChange, onSelectionChange }, ref) {
    const viewRef = useRef<EditorView | null>(null);
    const [languageSupport, setLanguageSupport] = useState<{
      language: string;
      extensions: Extension[];
      error: boolean;
    }>({ language: "", extensions: [], error: false });

    useEffect(() => {
      let active = true;
      void loadLanguageExtension(language)
        .then((extensions) => {
          if (active) setLanguageSupport({ language, extensions, error: false });
        })
        .catch(() => {
          if (active) setLanguageSupport({ language, extensions: [], error: true });
        });
      return () => { active = false; };
    }, [language]);

    const languageExtensions = languageSupport.language === language
      ? languageSupport.extensions
      : [];
    const languageError = languageSupport.language === language && languageSupport.error;

    useImperativeHandle(ref, () => ({
      getSelectedText() {
        const view = viewRef.current;
        if (!view) return "";
        const { from, to } = view.state.selection.main;
        return view.state.sliceDoc(from, to);
      },
      insertText(text) {
        const view = viewRef.current;
        if (!view) return;
        const { from, to } = view.state.selection.main;
        view.dispatch({
          changes: { from, to, insert: text },
          selection: { anchor: from + text.length },
        });
        view.focus();
      },
      clear() {
        const view = viewRef.current;
        if (!view) return;
        view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: "" } });
        view.focus();
      },
    }), []);

    return (
      <>
        {languageError && (
          <div className="editor-syntax-warning" role="status">
            Syntax highlighting could not be loaded. Editing remains available.
          </div>
        )}
        <CodeMirror
          value={value}
          height="100%"
          theme={theme === "dark" ? oneDark : "light"}
          extensions={languageExtensions}
          onChange={onChange}
          onCreateEditor={(view) => { viewRef.current = view; }}
          onUpdate={(update) => {
            if (update.selectionSet) {
              const { from, to } = update.state.selection.main;
              onSelectionChange(update.state.sliceDoc(from, to));
            }
          }}
          basicSetup={{
            lineNumbers: true,
            foldGutter: true,
            highlightActiveLine: true,
            highlightActiveLineGutter: true,
            autocompletion: true,
            bracketMatching: true,
            closeBrackets: true,
            tabSize: 2,
          }}
        />
      </>
    );
  },
);
