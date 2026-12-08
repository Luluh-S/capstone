/**
 * The only file that talks to the backend (backend/app/main.py).
 *
 *  RAG  : POST {NEXT_PUBLIC_RAG_URL}/ask   multipart/form-data
 *         payload = JSON (AskPayload)    files = 0..n documents (the backend reads PDF/Word/txt, and scans with Kraken)
 *         -> RagResponse (see lib/types.ts)
 *  OCR  : POST {NEXT_PUBLIC_OCR_URL}/ocr   multipart/form-data, file=<image|pdf>  -> { text: string }
 *         (the same backend unless NEXT_PUBLIC_OCR_URL says otherwise)
 *  Auth : POST /auth/login | /auth/signup | /auth/refresh | /auth/logout | /auth/resend | /auth/recover | /auth/password,
 *         PATCH /me  (Supabase behind the backend)
 *  Sync : GET /sync, DELETE /sync, PUT|PATCH|DELETE /chats/{id}, POST|PATCH|DELETE /cases/{id}
 *         (signed in only: the account's cases and chats; /ask itself saves each question and answer)
 *
 * Every call sends the login token. With no URL set, askRAG() returns sample answers (demo mode).
 */
import type { Lang, RagResponse, Source, ToolId } from "./types";
import { sampleAnswer } from "./mock";

export const RAG_URL = (process.env.NEXT_PUBLIC_RAG_URL || "").replace(/\/$/, "");
export const OCR_URL = (process.env.NEXT_PUBLIC_OCR_URL || process.env.NEXT_PUBLIC_RAG_URL || "").replace(/\/$/, "");
export const DEMO = !RAG_URL;

export interface AskPayload {
  question: string;
  tool: ToolId | null; // which Ask Bar tool was picked (memo = memorandum review, case = analyze case documents …)
  lang: Lang;
  case_id: string | null;
  history: { role: "user" | "assistant"; content: string }[]; // previous turns of this chat, oldest first
  ocr_text?: string; // text the OCR service extracted from attached scans, when available
  chat_id?: string | null; // signed in: the server saves this turn in that chat
  chat_title?: string;
  regenerate?: boolean; // a new answer that replaces the chat's last one
  file_names?: string[];
}

export class ApiError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
  }
}

const bearer = (token?: string): Record<string, string> => (token ? { Authorization: `Bearer ${token}` } : {});

async function detail(r: Response) {
  const body = await r.text().catch(() => r.statusText);
  try {
    const d = JSON.parse(body).detail ?? body;
    // FastAPI validation errors come as a list of {msg}
    return Array.isArray(d) ? d.map((e) => e?.msg ?? String(e)).join(" — ") : String(d);
  } catch {
    return body;
  }
}

async function post(path: string, body: BodyInit, token?: string, signal?: AbortSignal, json = false) {
  let r: Response;
  try {
    r = await fetch(`${RAG_URL}${path}`, {
      method: "POST",
      body,
      signal,
      headers: { ...bearer(token), ...(json ? { "Content-Type": "application/json" } : {}) },
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("network");
  }
  if (!r.ok) throw new ApiError(await detail(r), r.status);
  return r.json();
}

export async function askRAG(payload: AskPayload, files: File[], signal?: AbortSignal, token?: string): Promise<RagResponse & { saved?: boolean }> {
  if (DEMO) return sampleAnswer(payload, signal);
  const form = new FormData();
  form.append("payload", JSON.stringify(payload));
  files.forEach((f) => form.append("files", f, f.name));
  const raw = await post("/ask", form, token, signal);
  return { ...normalize(raw), saved: Boolean(raw?.saved) };
}

/** JSON call with the login token; 401 comes back as ApiError(status 401) for the caller to refresh. */
async function call<T = unknown>(method: string, path: string, token: string, body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`${RAG_URL}${path}`, {
      method,
      headers: { ...bearer(token), ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("network");
  }
  if (!r.ok) throw new ApiError(await detail(r), r.status);
  return r.json();
}

/* ---------- the account's cases and chats ---------- */
export interface ServerMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  meta: { tool?: ToolId | null; files?: string[]; warnings?: string[]; rewrites?: string[]; not_found?: boolean };
  created_at: string;
}
export interface ServerChat { id: string; title: string; case_id: string | null; created_at: string; updated_at: string; messages: ServerMessage[] }
export interface ServerCase { id: string; title: string; number: string; created_at: string }

export const sync = {
  pull: (token: string) => call<{ cases: ServerCase[]; chats: ServerChat[] }>("GET", "/sync", token),
  wipe: (token: string) => call("DELETE", "/sync", token),
  putChat: (token: string, id: string, title: string, case_id: string | null) => call("PUT", `/chats/${id}`, token, { title, case_id }),
  patchChat: (token: string, id: string, values: { title?: string; case_id?: string | null }) => call("PATCH", `/chats/${id}`, token, values),
  delChat: (token: string, id: string) => call("DELETE", `/chats/${id}`, token),
  addCase: (token: string, id: string, title: string, number: string) => call("POST", "/cases", token, { id, title, number }),
  patchCase: (token: string, id: string, values: { title?: string; number?: string }) => call("PATCH", `/cases/${id}`, token, values),
  delCase: (token: string, id: string) => call("DELETE", `/cases/${id}`, token),
};

/* ---------- login (the backend passes it to Supabase Auth) ---------- */
export interface Session {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  user_id: string;
}

/** The email and name inside a Supabase access token (a JWT); only for showing who is signed in. */
export function tokenUser(token: string): { email: string; name?: string } {
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    const p = JSON.parse(decodeURIComponent(escape(atob(part))));
    return { email: String(p.email || ""), name: p.user_metadata?.full_name ? String(p.user_metadata.full_name) : undefined };
  } catch {
    return { email: "" };
  }
}

export const signIn = (email: string, password: string): Promise<Session> =>
  post("/auth/login", JSON.stringify({ email, password }), undefined, undefined, true);

/** Returns a session, or {confirm_email: true} when Supabase sent a confirmation email first. */
export const signUp = (email: string, password: string, full_name: string): Promise<Session | { confirm_email: true }> =>
  post("/auth/signup", JSON.stringify({ email, password, full_name: full_name || email.split("@")[0] }), undefined, undefined, true);

export const refreshSession = (refresh_token: string): Promise<Session> =>
  post("/auth/refresh", JSON.stringify({ refresh_token }), undefined, undefined, true);

export const signOut = (token: string) => post("/auth/logout", "", token).catch(() => null);

/** The confirmation email again (it can be slow, or land in spam). */
export const resendConfirmation = (email: string) => post("/auth/resend", JSON.stringify({ email }), undefined, undefined, true);

/** Emails a link that signs the user in to set a new password. Always "ok", whether or not the email has an account. */
export const sendPasswordReset = (email: string) => post("/auth/recover", JSON.stringify({ email }), undefined, undefined, true);

/** New password; current_password is left out right after a reset link. */
export const changePassword = (token: string, password: string, current_password?: string) =>
  call("POST", "/auth/password", token, current_password === undefined ? { password } : { password, current_password });

export const saveName = (token: string, full_name: string) => call<{ full_name: string }>("PATCH", "/me", token, { full_name });

/* ---------- memos (muin_tools memo drafting) ---------- */
export interface MemoType { key: string; name: string; stage: string; filed_by: string; judgment: boolean; joinder: boolean; deadline: boolean }
export interface MemoParty { role: string; name: string; id?: string; agent?: string }
export interface MemoCase {
  court?: string; case_number?: string; parties: MemoParty[];
  judgment?: { number?: string; date?: string; court?: string }; joinder?: { name: string } | null;
  facts: string; points?: string; lawyer?: string; delivered_date?: string | null; commercial?: boolean;
}
export interface MemoDraft {
  name: string; text: string; todo: string[]; docx: string; pdf: string; // the Word and PDF files, base64
  sections: { title: string; writer: "form" | "model" | "lawyer"; text: string; sources?: string[] }[];
  check: { ok: boolean; problems: string[]; warnings: string[] };
}
export const memoTypes = (token = "") => call<MemoType[]>("GET", "/memos/types", token);
export const draftMemo = (memo_type: string, c: MemoCase, token = "") => call<MemoDraft>("POST", "/memos/draft", token, { memo_type, case: c });

export class OcrNotReady extends Error {}

export async function runOCR(file: File, signal?: AbortSignal, token?: string): Promise<string> {
  if (!OCR_URL) throw new OcrNotReady("OCR service not connected");
  const form = new FormData();
  form.append("file", file, file.name);
  const r = await fetch(`${OCR_URL}/ocr`, { method: "POST", body: form, signal, headers: bearer(token) });
  if (r.status === 503) throw new OcrNotReady(await detail(r));
  if (!r.ok) throw new ApiError(await detail(r), r.status);
  const data = await r.json();
  return String(data.text ?? "");
}

const NOT_FOUND = "لم أجد نصًا نظاميًا يجيب عن هذا السؤال.";
// "[1] (BOE) نظام العمل - المادة السابعة والسبعون (معدلة) https://..."  — the notebook's cite() lines
const CITE = /^\[(\d+)\]\s*\((\w+)\)\s*(.+?)\s+-\s+(.+?)\s*\(([^()]+)\)\s*(\S+)?\s*$/;

/** Accepts the documented RagResponse or the notebook's raw output, and fills in what is missing. */
export function normalize(raw: unknown): RagResponse {
  const d = (raw ?? {}) as Record<string, unknown>;
  const answer = String(d.answer ?? d.reply ?? "");
  let sources: Source[] = [];
  if (Array.isArray(d.sources)) {
    sources = (d.sources as Record<string, unknown>[]).map((s, i) => ({
      n: Number(s.n ?? i + 1),
      source: String(s.source ?? ""),
      law: String(s.law ?? ""),
      article: String(s.article ?? ""),
      status: String(s.status ?? ""),
      url: s.url ? String(s.url) : undefined,
      text: s.text ? String(s.text) : undefined,
      score: typeof s.score === "number" ? s.score : undefined,
    }));
  } else if (Array.isArray(d.cited)) {
    sources = (d.cited as string[]).flatMap((line, i) => {
      const m = String(line).match(CITE);
      return m ? [{ n: +m[1], source: m[2], law: m[3], article: m[4], status: m[5], url: m[6] }] : [{ n: i + 1, source: "", law: String(line), article: "", status: "" }];
    });
  }
  return {
    answer,
    sources,
    warnings: Array.isArray(d.warnings) ? (d.warnings as string[]).map(String) : [],
    rewrites: Array.isArray(d.rewrites) ? (d.rewrites as string[]).map(String) : [],
    not_found: Boolean(d.not_found) || answer.trim() === NOT_FOUND,
  };
}
