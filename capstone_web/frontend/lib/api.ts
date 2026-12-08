/**
 * The only file that talks to the backends.
 *
 *  RAG  : POST {NEXT_PUBLIC_RAG_URL}/ask   multipart/form-data
 *         payload = JSON (AskPayload)    files = 0..n uploaded documents
 *         -> RagResponse (see lib/types.ts), or the notebook's raw form {answer, cited: ["[1] (BOE) law - article (status) url"]}
 *  OCR  : POST {NEXT_PUBLIC_OCR_URL}/ocr/stream?correct=0|1   multipart/form-data, file=<image|pdf>
 *         -> one JSON object per line: {event:"page", page, pages} before each page, {event:"correcting", word, words}
 *            while a local language model checks doubtful words, then
 *            {event:"done", text, corrected?, changes?, correction:{status}, pages:[{page, text, lines, unread_lines}]}
 *            or {event:"error", code, message, limit?}
 *         (POST /ocr is the same without progress: it answers { text, corrected, ... } when everything is done)
 *
 * With no URL set, askRAG() returns sample answers (demo mode) and runOCR() reports "not ready".
 * The full contract is in README.md.
 */
import type { Lang, OcrDoc, RagResponse, Source, ToolId } from "./types";
import { sampleAnswer } from "./mock";

export const RAG_URL = (process.env.NEXT_PUBLIC_RAG_URL || "").replace(/\/$/, "");
export const OCR_URL = (process.env.NEXT_PUBLIC_OCR_URL || "").replace(/\/$/, "");
export const DEMO = !RAG_URL;

export interface AskPayload {
  question: string;
  tool: ToolId | null; // which Ask Bar tool was picked (memo = memorandum review, case = analyze case documents …)
  lang: Lang;
  case_id: string | null;
  history: { role: "user" | "assistant"; content: string }[]; // previous turns of this chat, oldest first
  ocr_text?: string; // text the OCR service extracted from attached scans, when available
}

export class ApiError extends Error {
  constructor(message: string, public status?: number) {
    super(message);
  }
}

export async function askRAG(payload: AskPayload, files: File[], signal?: AbortSignal): Promise<RagResponse> {
  if (DEMO) return sampleAnswer(payload, signal);
  const form = new FormData();
  form.append("payload", JSON.stringify(payload));
  files.forEach((f) => form.append("files", f, f.name));
  let r: Response;
  try {
    r = await fetch(`${RAG_URL}/ask`, { method: "POST", body: form, signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("network");
  }
  if (!r.ok) throw new ApiError(await r.text().catch(() => r.statusText), r.status);
  return normalize(await r.json());
}

export class OcrNotReady extends Error {}

/** Why the OCR service did not read a file. `code` picks the message shown to the user (lib/i18n.ts ocrErr). */
export class OcrError extends Error {
  constructor(public code: string, message = code, public limit?: number) {
    super(message);
  }
}

export interface OcrStep {
  page?: number; // the page being read ...
  pages?: number;
  word?: number; // ... or the doubtful word being checked by the language model
  words?: number;
}

/** Reads one scan. `onStep` is called when the service starts a page, and for each word it checks afterwards. */
export async function runOCR(file: File, signal?: AbortSignal, onStep?: (step: OcrStep) => void, correct = false): Promise<OcrDoc> {
  if (!OCR_URL) throw new OcrNotReady("OCR service not connected");
  const form = new FormData();
  form.append("file", file, file.name);
  let r: Response;
  try {
    r = await fetch(`${OCR_URL}/ocr/stream?correct=${correct ? 1 : 0}`, { method: "POST", body: form, signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new OcrError("unreachable");
  }
  if (!r.ok || !r.body) {
    const d = (await r.json().catch(() => null))?.detail;
    throw new OcrError(d?.code ?? "failed", d?.message, d?.limit);
  }
  const lines = r.body.pipeThrough(new TextDecoderStream()).getReader();
  for (let buf = ""; ; ) {
    const { value, done } = await lines.read().catch((e) => {
      if ((e as Error).name === "AbortError") throw e;
      throw new OcrError("unreachable"); // the connection broke while the server was reading
    });
    if (done) throw new OcrError("failed", "the OCR answer ended early");
    buf += value;
    for (let end; (end = buf.indexOf("\n")) >= 0; buf = buf.slice(end + 1)) {
      const ev = JSON.parse(buf.slice(0, end));
      if (ev.event === "page") onStep?.({ page: ev.page, pages: ev.pages });
      else if (ev.event === "correcting") onStep?.({ word: ev.word, words: ev.words });
      else if (ev.event === "error") throw new OcrError(ev.code, ev.message, ev.limit);
      else if (ev.event === "done") {
        const sum = (k: "lines" | "unread_lines") => (ev.pages as Record<typeof k, number>[]).reduce((n, p) => n + p[k], 0);
        // the corrected text is what the user gets to edit; the OCR's own text and the list of changed words stay beside it
        const changes = ((ev.changes ?? []) as { from: string; to: string }[]).map((c) => ({ from: String(c.from), to: String(c.to) }));
        return { name: file.name, text: String(ev.corrected ?? ev.text), raw: String(ev.text), changes, pages: ev.pages.length, lines: sum("lines"), unread: sum("unread_lines"), correction: ev.correction?.status };
      }
    }
  }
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
