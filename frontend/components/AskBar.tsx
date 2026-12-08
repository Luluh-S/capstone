"use client";
import { useEffect, useRef, useState } from "react";
import { useStore } from "@/lib/store";
import { useApp } from "./MueenApp";
import { useUI } from "./ui";
import { Icon } from "./Icons";
import { ACCEPT, kind } from "@/lib/files";
import { OCR_URL } from "@/lib/api";
import type { ToolId } from "@/lib/types";

const TOOL_ICON: Record<ToolId | "draft", string> = { draft: "pen", upload: "upload", ocr: "ocr", memo: "memo", laws: "scale", case: "files" };

// minimal typing for the Web Speech API
type Rec = { lang: string; interimResults: boolean; continuous: boolean; start(): void; stop(): void; onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null; onend: (() => void) | null; onerror: (() => void) | null };

export default function AskBar() {
  const { s, t } = useStore();
  const app = useApp();
  const ui = useUI();
  const [text, setText] = useState("");
  const [tool, setTool] = useState<ToolId | null>(null);
  const [rec, setRec] = useState<Rec | null>(null);
  const [canDictate, setCanDictate] = useState(false);
  const ta = useRef<HTMLTextAreaElement>(null);
  const fileIn = useRef<HTMLInputElement>(null);
  const base = useRef("");

  useEffect(() => {
    const w = window as unknown as Record<string, unknown>;
    setCanDictate(!!(w.SpeechRecognition || w.webkitSpeechRecognition));
  }, []);

  const autosize = () => {
    const el = ta.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(200, el.scrollHeight) + "px";
    el.style.overflowY = el.scrollHeight > 200 ? "auto" : "hidden";
  };
  useEffect(autosize, [text]);

  const ready = !!text.trim() || app.files.length > 0;

  const submit = () => {
    if (app.busy) return app.stop();
    if (!ready) return;
    rec?.stop();
    if (!app.send(text, tool)) return; // asked to sign in first: keep the text
    setText("");
    setTool(null);
  };
  // text read from a scan: into the box (after anything already typed), ready to edit and send
  useEffect(() => {
    if (!app.prefill) return;
    const words = app.prefill.text;
    setText((cur) => (cur.trim() ? `${cur.trim()}\n${words}` : words));
    setTimeout(() => ta.current?.focus(), 0);
  }, [app.prefill]); // eslint-disable-line react-hooks/exhaustive-deps

  // the question kept while signing in was sent
  useEffect(() => {
    if (app.draftTick) {
      setText("");
      setTool(null);
    }
  }, [app.draftTick]);

  const pickFiles = (accept = ACCEPT) => {
    if (!fileIn.current) return;
    fileIn.current.accept = accept;
    fileIn.current.click();
  };

  const tools: { id: ToolId | "draft"; label: string; hint: string; badge?: string }[] = [
    { id: "draft", label: t.t_draft, hint: t.t_draft_s },
    { id: "upload", label: t.t_upload, hint: t.t_upload_s },
    { id: "ocr", label: t.t_ocr, hint: t.t_ocr_s, badge: OCR_URL ? undefined : t.soon },
    { id: "memo", label: t.t_memo, hint: t.t_memo_s },
    { id: "laws", label: t.t_laws, hint: t.t_laws_s },
    { id: "case", label: t.t_case, hint: t.t_case_s },
  ];

  const choose = (id: ToolId | "draft") => {
    if (id === "draft") return app.open({ kind: "memo" });
    if (id === "ocr" && !OCR_URL) return ui.toast(t.ocrSoon);
    if (id === "upload") return pickFiles();
    setTool(id);
    if (id === "ocr") pickFiles(".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff");
    if (id === "memo") pickFiles(".pdf,.doc,.docx,.txt");
    if (id === "case") pickFiles();
    ta.current?.focus();
  };

  const toggleDictation = () => {
    if (rec) return rec.stop();
    const w = window as unknown as Record<string, new () => Rec>;
    const R = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!R) return;
    const r = new R();
    r.lang = s.lang === "ar" ? "ar-SA" : "en-US";
    r.interimResults = true;
    r.continuous = true;
    base.current = text ? text.trimEnd() + " " : "";
    r.onresult = (e) => {
      let said = "";
      for (let i = 0; i < e.results.length; i++) said += e.results[i][0].transcript;
      setText(base.current + said);
    };
    r.onend = () => setRec(null);
    r.onerror = () => setRec(null);
    r.start();
    setRec(r);
  };

  const current = tools.find((x) => x.id === tool);

  return (
    <form
      className="bar"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      {(current || app.files.length > 0) && (
        <div className="chips">
          {current && (
            <span className="chip">
              <Icon name={TOOL_ICON[current.id]} />
              <span>{current.label}</span>
              <button type="button" aria-label={t.remove} onClick={() => setTool(null)}>
                <Icon name="x" />
              </button>
            </span>
          )}
          {app.files.map((f, i) => (
            <span key={f.name + i} className="chip file">
              <span className={`fic ${kind(f.name, f.type)}`}>{(f.name.split(".").pop() || "").slice(0, 4).toUpperCase()}</span>
              <span>{f.name}</span>
              <button type="button" aria-label={t.remove} onClick={() => app.removeFile(i)}>
                <Icon name="x" />
              </button>
            </span>
          ))}
        </div>
      )}
      <div className="barrow">
        <button
          type="button"
          className="ib"
          data-tip={t.tools}
          aria-label={t.tools}
          aria-haspopup="menu"
          onClick={(e) =>
            ui.openMenu(
              e.currentTarget,
              tools.map((x) => ({ icon: TOOL_ICON[x.id], label: x.label, hint: x.hint, badge: x.badge, big: true, checked: tool === x.id, onSelect: () => choose(x.id) })),
            )
          }
        >
          <Icon name="plus" />
        </button>
        <textarea
          id="ask"
          ref={ta}
          rows={1}
          value={text}
          placeholder={t.placeholder}
          aria-label={t.placeholder}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          onPaste={(e) => {
            if (e.clipboardData.files.length) {
              e.preventDefault();
              app.addFiles(e.clipboardData.files);
            }
          }}
        />
        {canDictate && (
          <button type="button" className={`ib ${rec ? "rec" : ""}`} data-tip={rec ? t.stopDictate : t.dictate} aria-label={t.dictate} onClick={toggleDictation}>
            <Icon name="mic" />
          </button>
        )}
        <button
          type="submit"
          className={`send ${app.busy ? "on stop" : ready ? "on" : ""}`}
          data-tip={app.busy ? t.stop : t.send}
          aria-label={app.busy ? t.stop : t.send}
          disabled={!app.busy && !ready}
        >
          <Icon name={app.busy ? "stop" : "up"} />
        </button>
      </div>
      <input
        ref={fileIn}
        type="file"
        multiple
        hidden
        onChange={(e) => {
          if (e.target.files?.length) app.addFiles(e.target.files);
          e.target.value = "";
        }}
      />
    </form>
  );
}
