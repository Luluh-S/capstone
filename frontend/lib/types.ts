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
  sources?: Source[];
  warnings?: string[];
  rewrites?: string[];
  notFound?: boolean;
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
  synced?: boolean; // saved in the signed-in account
}

export interface Case {
  id: string;
  name: string;
  number?: string;
  createdAt: number;
  synced?: boolean; // saved in the signed-in account
}

/** token / refresh: the backend login session (Supabase). The password is never stored. */
export type Auth =
  | null
  | { type: "guest" }
  // stashGuest: just signed in from guest mode: put the guest's chats aside before showing the account's
  | { type: "user"; email: string; name?: string; token?: string; refresh?: string; stashGuest?: boolean };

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
  // the guest's chats, kept aside while someone is signed in; they come back on sign-out (never sent to an account)
  guest?: { cases: Case[]; chats: Chat[]; files: FileMeta[] } | null;
}
