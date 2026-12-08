export type Lang = "ar" | "en";

/** One legal source the RAG answer cites as [n]. Mirrors the notebook's `cite()` output. */
export interface Source {
  n: number;
  source: string; // "BOE" (هيئة الخبراء) | "MOJ" (وزارة العدل)
  law: string;
  article: string;
  status: string; // سارية | معدلة | ملغاة
  url?: string;
  text?: string;
  score?: number; // reranker score 0..1
}

/** What the RAG server returns for a question. */
export interface RagResponse {
  answer: string;
  sources: Source[];
  warnings?: string[]; // eg "المادة (12) من نظام ...: ملغاة"
  rewrites?: string[]; // the search queries the LLM wrote
  not_found?: boolean;
}

export type ToolId = "upload" | "ocr" | "memo" | "laws" | "case";

/** The text the OCR service read from one attached scan (an image, or a PDF of up to a few pages). */
export interface OcrDoc {
  name: string;
  text: string; // the pages joined by a blank line, after the automatic word correction; the user may edit it
  raw?: string; // exactly what the OCR read; never edited (missing in chats saved before the correction existed)
  changes?: { from: string; to: string }[]; // every word the language model replaced in `raw`
  correction?: "done" | "skipped" | "failed" | "off"; // skipped: the language model could not run (memory); the text is the OCR's
  pages: number;
  lines: number; // lines with text
  unread: number; // lines that were found but could not be read
}

export interface FileMeta {
  id: string;
  name: string;
  size: number;
  type: string;
  caseId: string | null;
  chatId: string | null;
  createdAt: number;
}

export interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  tool?: ToolId | null;
  files?: string[]; // FileMeta ids
  ocrCorrect?: boolean; // the user's choice for this upload, reused on retry
  sources?: Source[];
  warnings?: string[];
  rewrites?: string[];
  notFound?: boolean;
  ocr?: OcrDoc[]; // what the OCR service read from this turn's scans
  ocrError?: { code: string; limit?: number }; // why OCR failed (lib/i18n.ts ocrErr)
  sample?: boolean; // a demo-mode sample answer, not an answer from the RAG server
  error?: string;
  pending?: boolean;
  feedback?: "up" | "down" | null;
  createdAt: number;
}

export interface Chat {
  id: string;
  title: string;
  caseId: string | null;
  messages: Message[];
  createdAt: number;
  updatedAt: number;
}

export interface Case {
  id: string;
  name: string;
  number?: string;
  createdAt: number;
}

export type Auth = null | { type: "guest" } | { type: "user"; email: string; name?: string };

export interface State {
  v: 1;
  lang: Lang;
  cases: Case[];
  chats: Chat[];
  files: FileMeta[];
  activeChat: string | null;
  draftCase: string | null;
  openCases: Record<string, boolean>;
  auth: Auth;
  collapsed: boolean;
}
