"use client";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { StoreProvider, useStore, uid, autoTitle, chatOf } from "@/lib/store";
import { UIProvider, useUI } from "./ui";
import { Sprite } from "./Icons";
import type { Chat, FileMeta, Message, Source, State, ToolId } from "@/lib/types";
import { askRAG, refreshSession, signOut, sync, tokenUser, ApiError, DEMO, type ServerChat, type ServerCase } from "@/lib/api";
import { putBlob, getBlob, delBlob, clearBlobs, MAX_FILE } from "@/lib/files";
import Sidebar from "./Sidebar";
import Stage from "./Stage";
import { PENDING } from "./landing/handoff";
import { SourceDrawer } from "./SourceDrawer";
import { AuthDialog, SettingsDialog, CaseDialog, RenameDialog, MoveDialog, PreviewDialog } from "./Dialogs";
import { MemoDialog } from "./MemoDialog";

export type DialogState =
  | null
  | { kind: "auth"; step?: "welcome" | "signin" | "signup" | "newpw"; why?: "ask" | "expired" }
  | { kind: "settings"; tab?: "general" | "account" | "data" }
  | { kind: "case"; id?: string; then?: (id: string) => void }
  | { kind: "renameChat"; id: string }
  | { kind: "move"; id: string }
  | { kind: "preview"; id: string }
  | { kind: "memo" };

interface AppCtx {
  busy: boolean;
  files: File[];
  addFiles: (list: FileList | File[]) => void;
  removeFile: (i: number) => void;
  send: (text: string, tool: ToolId | null) => boolean; // false: not sent (sign in first), keep the text
  draftTick: number; // changes when a question kept for sign-in was sent: the Ask Bar clears its text
  prefill: { text: string; n: number } | null; // text for the Ask Bar, e.g. the words the OCR tool read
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
  logout: () => Promise<void>;
  account: Account;
  freshIds: Set<string>;
}

/** Saves a change to the signed-in account in the background (does nothing for guests). */
export interface Account {
  saveCase: (id: string, name: string, number: string, wasSynced: boolean) => void;
  saveChat: (id: string, values: { title?: string; case_id?: string | null }, wasSynced: boolean) => void;
  /** An account call with the login token (refreshed once if it expired); undefined when not signed in. */
  withToken: <T>(fn: (token: string) => Promise<T>) => Promise<T | undefined>;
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
  // what to do once the lawyer has signed in: send the question they typed, or retry an answer whose login expired
  const pending = useRef<null | { kind: "ask"; text: string; tool: ToolId | null } | { kind: "retry"; chatId: string; assistantId: string }>(null);
  const [draftTick, setDraftTick] = useState(0);
  const [prefill, setPrefill] = useState<{ text: string; n: number } | null>(null);
  const guestsRefused = useRef(false);
  const signedIn = !DEMO && s.auth?.type === "user";

  /* ---------- the signed-in account (Supabase through the backend) ---------- */
  // an account call with the login token; an expired token is refreshed once
  const withToken = useCallback(
    async <T,>(fn: (token: string) => Promise<T>): Promise<T | undefined> => {
      const a = sRef.current.auth;
      if (DEMO || a?.type !== "user" || !a.token) return undefined;
      try {
        return await fn(a.token);
      } catch (e) {
        if (!(e instanceof ApiError && e.status === 401)) throw e;
        const fresh = a.refresh ? await refreshSession(a.refresh).catch(() => null) : null;
        if (!fresh) {
          set((d) => void (d.auth = { type: "guest" }));
          setDialog({ kind: "auth", step: "signin", why: "expired" });
          throw e;
        }
        const auth = { ...a, token: fresh.access_token, refresh: fresh.refresh_token };
        sRef.current = { ...sRef.current, auth };
        set((d) => void (d.auth = auth));
        return await fn(fresh.access_token);
      }
    },
    [set],
  );
  // background saves, one after another (a new case is saved before a chat is moved into it)
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const remote = useCallback(
    (fn: (token: string) => Promise<unknown>) => {
      queue.current = queue.current.then(() => withToken(fn)).catch(() => ui.toast(t.syncFail));
      return queue.current;
    },
    [withToken, ui, t],
  );
  const account: Account = {
    saveCase: (id, name, number, wasSynced) => {
      if (!signedIn) return;
      remote(async (tk) => {
        if (wasSynced) await sync.patchCase(tk, id, { title: name, number });
        else await sync.addCase(tk, id, name, number);
        set((d) => {
          const c = d.cases.find((x) => x.id === id);
          if (c) c.synced = true;
        });
      });
    },
    saveChat: (id, values, wasSynced) => {
      // a chat that isn't in the account yet is created there by its first answer
      if (signedIn && wasSynced) remote((tk) => sync.patchChat(tk, id, values));
    },
    withToken,
  };

  // signing in (or opening the site signed in): show the account's cases and chats.
  // Guest and account never mix: a fresh sign-in puts the guest's chats aside, sign-out brings them back.
  const [syncReady, setSyncReady] = useState(false);
  const syncedFor = useRef<string | null>(null);
  useEffect(() => {
    const a = s.auth;
    if (DEMO || a?.type !== "user" || !a.token) {
      syncedFor.current = null;
      setSyncReady(false);
      return;
    }
    if (syncedFor.current === a.email) return;
    syncedFor.current = a.email;
    if (a.stashGuest) set((d) => stashGuest(d));
    (async () => {
      try {
        const data = await withToken((tk) => sync.pull(tk));
        if (data) set((d) => applyServer(d, data));
      } catch {
        ui.toast(t.syncFail);
      } finally {
        setSyncReady(true);
      }
    })();
  }, [s.auth]); // eslint-disable-line react-hooks/exhaustive-deps

  // first visit: welcome popup (sign in / continue as guest), or send the question typed on the landing page
  useEffect(() => {
    if (!ready) return;
    // back from the "confirm your email" link: Supabase puts the session (or an error) in the address hash
    const h = new URLSearchParams(window.location.hash.slice(1));
    if (h.get("access_token") || h.get("error")) history.replaceState(null, "", window.location.pathname);
    const token = h.get("access_token");
    if (token) {
      const { email, name } = tokenUser(token);
      set((d) => {
        const same = d.auth?.type === "user" && d.auth.email === email;
        d.auth = { type: "user", email, name: name || (same && d.auth?.type === "user" ? d.auth.name : undefined), token,
          refresh: h.get("refresh_token") || undefined, stashGuest: d.auth?.type !== "user" };
      });
      if (h.get("type") === "recovery") {
        // the "forgot password" link: signed in now, so ask for the new password
        setDialog({ kind: "auth", step: "newpw" });
      } else {
        ui.toast(t.confirmed);
      }
      return;
    }
    if (h.get("error")) {
      setDialog({ kind: "auth", step: "signin" });
      ui.toast(t.linkExpired);
      return;
    }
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
  // an email link pasted into this already open tab only changes the hash: load it like a fresh visit
  useEffect(() => {
    const onHash = () => {
      if (/access_token=|error=/.test(window.location.hash)) window.location.reload();
    };
    addEventListener("hashchange", onHash);
    return () => removeEventListener("hashchange", onHash);
  }, []);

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
    async (chatId: string, assistantId: string, question: string, tool: ToolId | null, sendFiles: File[], regen = false) => {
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
        // the backend reads the attached files itself: PDF / Word / txt directly, scans with Kraken (OCR)
        const auth = st.auth?.type === "user" ? st.auth : null;
        const payload = {
          question, tool, lang: st.lang, case_id: chat?.caseId ?? null, history,
          // signed in: the server saves this question and answer in the account's copy of the chat
          chat_id: auth ? chatId : null,
          chat_title: chat?.title ?? "",
          regenerate: regen && !!chat?.synced,
          file_names: sendFiles.map((f) => f.name),
        };
        let res;
        try {
          res = await askRAG(payload, sendFiles, c.signal, auth?.token);
        } catch (e) {
          if (!(e instanceof ApiError && e.status === 401)) throw e;
          // login expired: refresh it once, otherwise ask the lawyer to sign in again
          if (!auth?.refresh) throw new ApiError("signin", 401);
          const fresh = await refreshSession(auth.refresh).catch(() => null);
          if (!fresh) throw new ApiError("signin", 401);
          set((d) => void (d.auth = { ...auth, token: fresh.access_token, refresh: fresh.refresh_token }));
          res = await askRAG(payload, sendFiles, c.signal, fresh.access_token);
        }
        freshIds.add(assistantId);
        // the OCR tool with no question: the words it read also go into the Ask Bar, to edit and ask about
        if (tool === "ocr" && !question && !res.not_found) {
          const words = res.answer
            .split("\n")
            .filter((l) => !/^\[[^\]]+\]$/.test(l.trim())) // the "[file name]" line before each file
            .join("\n")
            .replace(/\[\[([^\]]+)\]\]/g, "$1") // words the OCR was unsure of are marked [[...]]
            .trim();
          if (words && !words.startsWith("لم أجد نصًا في الملف")) setPrefill({ text: words, n: Date.now() });
        }
        set((d) => {
          const m = chatOf(d, chatId)?.messages.find((x) => x.id === assistantId);
          if (!m) return;
          Object.assign(m, { pending: false, error: undefined, text: res.answer, sources: res.sources, warnings: res.warnings, rewrites: res.rewrites, notFound: res.not_found });
          const ch = chatOf(d, chatId);
          if (ch && res.saved) ch.synced = true;
        });
      } catch (e) {
        const aborted = (e as Error).name === "AbortError";
        const status = e instanceof ApiError ? e.status : undefined;
        if (status === 401) {
          const wasUser = sRef.current.auth?.type === "user";
          if (!wasUser) guestsRefused.current = true; // this server answers signed-in lawyers only
          pending.current = { kind: "retry", chatId, assistantId };
          set((d) => void (d.auth = { type: "guest" }));
          setDialog({ kind: "auth", step: "signin", why: wasUser ? "expired" : "ask" });
        }
        // what the message shows: log in first / answer model not ready / server unreachable / other server error
        const reason = status === 401 ? "signin" : status === 503 ? "notready" : (e as Error).message === "network" ? "network" : "server";
        set((d) => {
          const ch = chatOf(d, chatId);
          if (!ch) return;
          if (aborted) ch.messages = ch.messages.filter((x) => x.id !== assistantId);
          else {
            const m = ch.messages.find((x) => x.id === assistantId);
            if (m) Object.assign(m, { pending: false, error: reason });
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
      if (busy) return false;
      const question = text.trim();
      const sendFiles = files;
      if (!question && !sendFiles.length) return false;
      const st = sRef.current;
      // guests can ask too; only if the server turns guests away (401) do we keep the question and ask to sign in
      if (!DEMO && st.auth?.type !== "user" && guestsRefused.current) {
        pending.current = { kind: "ask", text, tool };
        setDialog({ kind: "auth", step: st.auth ? "signin" : "welcome", why: "ask" });
        return false;
      }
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
      // a file with no question: the OCR tool shows the file's text, other tools get a default question
      setTimeout(() => run(chatId!, aId, question || (tool === "ocr" ? "" : t.t_case), tool, sendFiles), 0);
      return true;
    },
    [busy, files, set, run, t],
  );

  const sendRef = useRef(send);
  sendRef.current = send;

  const stop = useCallback(() => ctrl.current?.abort(), []);

  useEffect(() => {
    const p = pending.current;
    if (!p || dialog) return;
    if (signedIn && !syncReady) return; // the account's chats first, then the question
    pending.current = null;
    if (!signedIn) return;
    if (p.kind === "ask") {
      if (send(p.text, p.tool)) setDraftTick((n) => n + 1);
    } else {
      regenerateRef.current(p.chatId, p.assistantId);
    }
  }, [signedIn, dialog, syncReady]); // eslint-disable-line react-hooks/exhaustive-deps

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
      setTimeout(() => run(chatId, assistantId, user.text, user.tool ?? null, fl, true), 0);
    },
    [busy, set, run],
  );
  const regenerateRef = useRef(regenerate);
  regenerateRef.current = regenerate;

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
      const wasSynced = !!chatOf(sRef.current, id)?.synced;
      const gone = sRef.current.files.filter((f) => f.chatId === id && !f.caseId);
      gone.forEach((f) => delBlob(f.id));
      if (signedIn && wasSynced) remote((tk) => sync.delChat(tk, id));
      set((d) => {
        d.chats = d.chats.filter((c) => c.id !== id);
        d.files = d.files.filter((f) => !gone.some((g) => g.id === f.id));
        if (d.activeChat === id) d.activeChat = null;
      });
      ui.toast(t.deleted);
    },
    [ui, t, set, signedIn, remote],
  );

  const deleteCase = useCallback(
    async (id: string) => {
      if (!(await ui.confirm({ title: t.confirmDel, body: t.delCaseP }))) return;
      const st = sRef.current;
      if (signedIn && st.cases.find((c) => c.id === id)?.synced) remote((tk) => sync.delCase(tk, id)); // its chats go too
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
    [ui, t, set, signedIn, remote],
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
      if (signedIn) await remote((tk) => sync.wipe(tk));
      await clearBlobs();
      set((d) => {
        d.cases = [];
        d.chats = [];
        d.files = [];
        d.activeChat = null;
        d.draftCase = null;
        d.openCases = {};
        d.guest = null;
        if (account) d.auth = null;
      });
      ui.toast(t.deleted);
    },
    [set, ui, t, signedIn, remote],
  );

  // signing out: the account keeps its chats, this browser forgets them; the guest's chats come back
  const logout = useCallback(async () => {
    const st = sRef.current;
    if (st.auth?.type === "user" && st.auth.token) signOut(st.auth.token);
    ctrl.current?.abort();
    st.files.forEach((f) => delBlob(f.id)); // the account's attached files (the guest's are in st.guest)
    set((d) => {
      d.cases = d.guest?.cases ?? [];
      d.chats = d.guest?.chats ?? [];
      d.files = d.guest?.files ?? [];
      d.guest = null;
      d.activeChat = null;
      d.draftCase = null;
      d.auth = null;
    });
  }, [set]);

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
    busy, files, addFiles, removeFile, send, draftTick, prefill, stop, regenerate, startNew, openChat,
    dialog, open: setDialog, showSource: setSource, toggleSide, mobileOpen, setMobileOpen,
    deleteChat, deleteCase, deleteFile, download, wipe, logout, account, freshIds,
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
      <MemoDialog />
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


/** A fresh sign-in from guest mode: the guest's cases, chats and files go aside (st.guest), unchanged. */
function stashGuest(d: State) {
  if (d.auth?.type === "user") d.auth.stashGuest = false;
  if (!d.guest) d.guest = { cases: d.cases, chats: d.chats, files: d.files };
  d.cases = [];
  d.chats = [];
  d.files = [];
  d.activeChat = null;
  d.draftCase = null;
}

/** The account's cases and chats replace the list on screen. Kept from this browser: attached files,
 *  thumbs up/down, and a chat that is being answered right now. */
function applyServer(d: State, data: { cases: ServerCase[]; chats: ServerChat[] }) {
  const time = (v: string) => Date.parse(v) || Date.now();
  const local = new Map(d.chats.map((c) => [c.id, c]));
  const busy = d.chats.filter((c) => c.messages.some((m) => m.pending));
  d.cases = data.cases.map((c) => ({ id: c.id, name: c.title, number: c.number || undefined, createdAt: time(c.created_at), synced: true }));
  const fromServer: Chat[] = data.chats
    .filter((c) => !busy.some((b) => b.id === c.id))
    .map((c) => {
      const old = (local.get(c.id)?.messages ?? []).filter((m) => !m.pending && !m.error);
      return {
        id: c.id,
        title: c.title,
        caseId: c.case_id,
        createdAt: time(c.created_at),
        updatedAt: time(c.updated_at),
        synced: true,
        messages: c.messages.map((m, i): Message => {
          const o = old[i]?.role === m.role ? old[i] : undefined;
          return {
            id: o?.id ?? `s${m.id}`,
            role: m.role,
            text: m.content,
            tool: m.meta?.tool ?? null,
            files: o?.files,
            sources: m.sources,
            warnings: m.meta?.warnings,
            rewrites: m.meta?.rewrites,
            notFound: m.meta?.not_found,
            feedback: o?.feedback,
            createdAt: time(m.created_at),
          };
        }),
      };
    });
  d.chats = [...busy, ...fromServer];
  if (d.activeChat && !d.chats.some((c) => c.id === d.activeChat)) d.activeChat = null;
  if (d.draftCase && !d.cases.some((c) => c.id === d.draftCase)) d.draftCase = null;
  d.files = d.files.filter((x) => (x.chatId && d.chats.some((c) => c.id === x.chatId)) || (x.caseId && d.cases.some((c) => c.id === x.caseId)));
}
