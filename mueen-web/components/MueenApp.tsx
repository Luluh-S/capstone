"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { StoreProvider, useStore, uid, autoTitle, chatOf } from "@/lib/store";
import { UIProvider, useUI } from "./ui";
import { Sprite } from "./Icons";
import type { FileMeta, Message, Source, State, ToolId } from "@/lib/types";
import { askRAG, runOCR, OCR_URL } from "@/lib/api";
import { putBlob, getBlob, delBlob, clearBlobs, kind, MAX_FILE } from "@/lib/files";
import Sidebar from "./Sidebar";
import Stage from "./Stage";
import { PENDING } from "./landing/handoff";
import { SourceDrawer } from "./SourceDrawer";
import { AuthDialog, SettingsDialog, CaseDialog, RenameDialog, MoveDialog, PreviewDialog } from "./Dialogs";

export type DialogState =
  | null
  | { kind: "auth"; step?: "welcome" | "signin" | "signup" }
  | { kind: "settings"; tab?: "general" | "account" | "data" }
  | { kind: "case"; id?: string; then?: (id: string) => void }
  | { kind: "renameChat"; id: string }
  | { kind: "move"; id: string }
  | { kind: "preview"; id: string };

interface AppCtx {
  busy: boolean;
  files: File[];
  addFiles: (list: FileList | File[]) => void;
  removeFile: (i: number) => void;
  send: (text: string, tool: ToolId | null) => void;
  stop: () => void;
  regenerate: (chatId: string, assistantId: string) => void;
  startNew: (caseId?: string | null) => void;
  openChat: (id: string) => void;
  dialog: DialogState;
  open: (d: DialogState) => void;
  showSource: (s: Source) => void;
  toggleSide: () => void;
  mobileOpen: boolean;
  setMobileOpen: (v: boolean) => void;
  deleteChat: (id: string) => Promise<void>;
  deleteCase: (id: string) => Promise<void>;
  deleteFile: (id: string) => Promise<void>;
  download: (id: string) => Promise<void>;
  wipe: (account: boolean) => Promise<void>;
  freshIds: Set<string>;
}

const Ctx = createContext<AppCtx | null>(null);
export const useApp = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error("useApp outside MueenApp");
  return c;
};

export default function MueenApp() {
  return (
    <StoreProvider>
      <UIProvider>
        <Sprite />
        <Shell />
      </UIProvider>
    </StoreProvider>
  );
}

function Shell() {
  const { s, set, t, ready } = useStore();
  const ui = useUI();
  const [busy, setBusy] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [dialog, setDialog] = useState<DialogState>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [dragging, setDragging] = useState(false);
  const ctrl = useRef<AbortController | null>(null);
  const freshIds = useRef(new Set<string>()).current;
  const sRef = useRef<State>(s);
  sRef.current = s;

  // a question typed on the landing page is sent right away; otherwise first visit shows the welcome popup
  useEffect(() => {
    if (!ready) return;
    let pending: string | null = null;
    try {
      pending = sessionStorage.getItem(PENDING);
      sessionStorage.removeItem(PENDING);
    } catch {
      /* ignore */
    }
    if (pending) setTimeout(() => sendRef.current(pending!, null), 0);
    else if (!s.auth) setDialog({ kind: "auth", step: "welcome" });
  }, [ready]); // eslint-disable-line react-hooks/exhaustive-deps

  const addFiles = useCallback(
    (list: FileList | File[]) => {
      const arr = [...list];
      const ok = arr.filter((f) => f.size <= MAX_FILE);
      if (ok.length < arr.length) ui.toast(t.tooBig);
      setFiles((cur) => [...cur, ...ok].slice(0, 10));
    },
    [ui, t],
  );
  const removeFile = useCallback((i: number) => setFiles((cur) => cur.filter((_, j) => j !== i)), []);

  const run = useCallback(
    async (chatId: string, assistantId: string, question: string, tool: ToolId | null, sendFiles: File[]) => {
      const st = sRef.current;
      const chat = chatOf(st, chatId);
      const history = (chat?.messages ?? [])
        .filter((m) => !m.pending && !m.error && m.id !== assistantId)
        .slice(-12)
        .map((m) => ({ role: m.role, content: m.text }));
      // drop the question being asked from the history
      if (history.length && history[history.length - 1].role === "user" && history[history.length - 1].content === question) history.pop();
      setBusy(true);
      const c = new AbortController();
      ctrl.current = c;
      try {
        let ocr_text: string | undefined;
        const scans = sendFiles.filter((f) => kind(f.name, f.type) === "img" || (tool === "ocr" && kind(f.name, f.type) === "pdf"));
        if (OCR_URL && scans.length) {
          try {
            ocr_text = (await Promise.all(scans.map((f) => runOCR(f, c.signal)))).join("\n\n");
          } catch (e) {
            if ((e as Error).name === "AbortError") throw e;
          }
        }
        const res = await askRAG({ question, tool, lang: st.lang, case_id: chat?.caseId ?? null, history, ocr_text }, sendFiles, c.signal);
        freshIds.add(assistantId);
        set((d) => {
          const m = chatOf(d, chatId)?.messages.find((x) => x.id === assistantId);
          if (!m) return;
          Object.assign(m, { pending: false, error: undefined, text: res.answer, sources: res.sources, warnings: res.warnings, rewrites: res.rewrites, notFound: res.not_found });
        });
      } catch (e) {
        const aborted = (e as Error).name === "AbortError";
        set((d) => {
          const ch = chatOf(d, chatId);
          if (!ch) return;
          if (aborted) ch.messages = ch.messages.filter((x) => x.id !== assistantId);
          else {
            const m = ch.messages.find((x) => x.id === assistantId);
            if (m) Object.assign(m, { pending: false, error: (e as Error).message || "error" });
          }
        });
      } finally {
        if (ctrl.current === c) ctrl.current = null;
        setBusy(false);
      }
    },
    [set, freshIds],
  );

  const send = useCallback(
    (text: string, tool: ToolId | null) => {
      if (busy) return;
      const question = text.trim();
      const sendFiles = files;
      if (!question && !sendFiles.length) return;
      const st = sRef.current;
      const now = Date.now();
      let chatId = st.activeChat;
      const isNew = !chatId || !chatOf(st, chatId);
      if (isNew) chatId = uid();
      const caseId = isNew ? st.draftCase : chatOf(st, chatId)!.caseId;
      const metas: FileMeta[] = sendFiles.map((f) => ({ id: uid(), name: f.name, size: f.size, type: f.type, caseId, chatId: chatId!, createdAt: now }));
      metas.forEach((m, i) => putBlob(m.id, sendFiles[i]));
      const user: Message = { id: uid(), role: "user", text: question, tool, files: metas.map((m) => m.id), createdAt: now };
      const aId = uid();
      set((d) => {
        if (isNew) {
          d.chats.unshift({ id: chatId!, title: autoTitle(question || sendFiles[0].name), caseId, messages: [], createdAt: now, updatedAt: now });
          d.activeChat = chatId;
          d.draftCase = null;
          if (caseId) d.openCases[caseId] = true;
        }
        const ch = chatOf(d, chatId)!;
        ch.messages.push(user, { id: aId, role: "assistant", text: "", pending: true, createdAt: now });
        ch.updatedAt = now;
        d.chats = [ch, ...d.chats.filter((x) => x.id !== chatId)];
        d.files.push(...metas);
      });
      setFiles([]);
      // run after the state above is applied
      setTimeout(() => run(chatId!, aId, question || t.t_case, tool, sendFiles), 0);
    },
    [busy, files, set, run, t],
  );

  const sendRef = useRef(send);
  sendRef.current = send;

  const stop = useCallback(() => ctrl.current?.abort(), []);

  const regenerate = useCallback(
    async (chatId: string, assistantId: string) => {
      if (busy) return;
      const ch = chatOf(sRef.current, chatId);
      if (!ch) return;
      const i = ch.messages.findIndex((m) => m.id === assistantId);
      const user = ch.messages.slice(0, i).reverse().find((m) => m.role === "user");
      if (!user) return;
      const fl: File[] = [];
      for (const id of user.files ?? []) {
        const meta = sRef.current.files.find((f) => f.id === id);
        const blob = meta && (await getBlob(id));
        if (meta && blob) fl.push(new File([blob], meta.name, { type: meta.type }));
      }
      set((d) => {
        const m = chatOf(d, chatId)?.messages.find((x) => x.id === assistantId);
        if (m) Object.assign(m, { pending: true, error: undefined, text: "", sources: [], warnings: [], notFound: false, feedback: null });
      });
      setTimeout(() => run(chatId, assistantId, user.text, user.tool ?? null, fl), 0);
    },
    [busy, set, run],
  );

  const startNew = useCallback(
    (caseId: string | null = null) => {
      if (busy) ctrl.current?.abort();
      set((d) => {
        d.activeChat = null;
        d.draftCase = caseId;
      });
      setMobileOpen(false);
      setTimeout(() => document.getElementById("ask")?.focus(), 80);
    },
    [busy, set],
  );

  const openChat = useCallback(
    (id: string) => {
      set((d) => {
        d.activeChat = id;
        d.draftCase = null;
      });
      setMobileOpen(false);
    },
    [set],
  );

  const deleteChat = useCallback(
    async (id: string) => {
      if (!(await ui.confirm({ title: t.confirmDel, body: t.delChatP }))) return;
      const gone = sRef.current.files.filter((f) => f.chatId === id && !f.caseId);
      gone.forEach((f) => delBlob(f.id));
      set((d) => {
        d.chats = d.chats.filter((c) => c.id !== id);
        d.files = d.files.filter((f) => !gone.some((g) => g.id === f.id));
        if (d.activeChat === id) d.activeChat = null;
      });
      ui.toast(t.deleted);
    },
    [ui, t, set],
  );

  const deleteCase = useCallback(
    async (id: string) => {
      if (!(await ui.confirm({ title: t.confirmDel, body: t.delCaseP }))) return;
      const st = sRef.current;
      const chats = st.chats.filter((c) => c.caseId === id).map((c) => c.id);
      const gone = st.files.filter((f) => f.caseId === id);
      gone.forEach((f) => delBlob(f.id));
      set((d) => {
        d.cases = d.cases.filter((c) => c.id !== id);
        d.chats = d.chats.filter((c) => c.caseId !== id);
        d.files = d.files.filter((f) => f.caseId !== id);
        if (d.activeChat && chats.includes(d.activeChat)) d.activeChat = null;
        if (d.draftCase === id) d.draftCase = null;
      });
      ui.toast(t.deleted);
    },
    [ui, t, set],
  );

  const deleteFile = useCallback(
    async (id: string) => {
      if (!(await ui.confirm({ title: t.confirmDel, body: t.delFileP }))) return;
      delBlob(id);
      set((d) => {
        d.files = d.files.filter((f) => f.id !== id);
      });
      ui.toast(t.deleted);
    },
    [ui, t, set],
  );

  const download = useCallback(async (id: string) => {
    const meta = sRef.current.files.find((f) => f.id === id);
    const blob = await getBlob(id);
    if (!meta || !blob) return;
    const url = URL.createObjectURL(blob);
    const a = Object.assign(document.createElement("a"), { href: url, download: meta.name });
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
  }, []);

  const wipe = useCallback(
    async (account: boolean) => {
      ctrl.current?.abort();
      await clearBlobs();
      set((d) => {
        d.cases = [];
        d.chats = [];
        d.files = [];
        d.activeChat = null;
        d.draftCase = null;
        d.openCases = {};
        if (account) d.auth = null;
      });
      ui.toast(t.deleted);
    },
    [set, ui, t],
  );

  const toggleSide = useCallback(() => {
    if (matchMedia("(max-width: 860px)").matches) setMobileOpen((v) => !v);
    else set((d) => void (d.collapsed = !d.collapsed));
  }, [set]);

  // drop files anywhere
  useEffect(() => {
    let depth = 0;
    const has = (e: DragEvent) => [...(e.dataTransfer?.types ?? [])].includes("Files");
    const enter = (e: DragEvent) => {
      if (!has(e)) return;
      e.preventDefault();
      depth++;
      setDragging(true);
    };
    const leave = (e: DragEvent) => {
      if (!has(e)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) setDragging(false);
    };
    const over = (e: DragEvent) => has(e) && e.preventDefault();
    const drop = (e: DragEvent) => {
      if (!has(e)) return;
      e.preventDefault();
      depth = 0;
      setDragging(false);
      if (e.dataTransfer?.files.length) addFiles(e.dataTransfer.files);
    };
    addEventListener("dragenter", enter);
    addEventListener("dragleave", leave);
    addEventListener("dragover", over);
    addEventListener("drop", drop);
    return () => {
      removeEventListener("dragenter", enter);
      removeEventListener("dragleave", leave);
      removeEventListener("dragover", over);
      removeEventListener("drop", drop);
    };
  }, [addFiles]);

  const value: AppCtx = {
    busy, files, addFiles, removeFile, send, stop, regenerate, startNew, openChat,
    dialog, open: setDialog, showSource: setSource, toggleSide, mobileOpen, setMobileOpen,
    deleteChat, deleteCase, deleteFile, download, wipe, freshIds,
  };

  return (
    <Ctx.Provider value={value}>
      <div className={`app ${s.collapsed ? "col" : ""} ${mobileOpen ? "open" : ""}`} style={{ opacity: ready ? 1 : 0, transition: "opacity .4s" }}>
        <Sidebar />
        <div className="side-scrim" onClick={() => setMobileOpen(false)} />
        <Stage />
      </div>
      <SourceDrawer source={source} onClose={() => setSource(null)} />
      <AuthDialog />
      <SettingsDialog />
      <CaseDialog />
      <RenameDialog />
      <MoveDialog />
      <PreviewDialog />
      {dragging && (
        <div className="dropzone">
          <div>
            <svg className="i"><use href="#ic-upload" /></svg>
            {t.t_upload}
          </div>
        </div>
      )}
    </Ctx.Provider>
  );
}
