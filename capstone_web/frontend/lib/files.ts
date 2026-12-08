import type { ToolId } from "./types";

/** File blobs live in IndexedDB (localStorage only keeps their metadata). */
const DB = "mueen-web";
const STORE = "files";
let dbp: Promise<IDBDatabase> | null = null;

function db() {
  if (!dbp)
    dbp = new Promise((res, rej) => {
      const r = indexedDB.open(DB, 1);
      r.onupgradeneeded = () => r.result.createObjectStore(STORE);
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
  return dbp;
}

async function tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const d = await db();
  return new Promise((res, rej) => {
    const r = fn(d.transaction(STORE, mode).objectStore(STORE));
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

export const putBlob = (id: string, blob: Blob) => tx("readwrite", (s) => s.put(blob, id)).catch(() => undefined);
export const getBlob = (id: string) => tx<Blob | undefined>("readonly", (s) => s.get(id)).catch(() => undefined);
export const delBlob = (id: string) => tx("readwrite", (s) => s.delete(id)).catch(() => undefined);
export const clearBlobs = () => tx("readwrite", (s) => s.clear()).catch(() => undefined);

export const MAX_FILE = 25 * 1024 * 1024;
export const ACCEPT = ".pdf,.doc,.docx,.txt,.png,.jpg,.jpeg,.webp,.tif,.tiff";

export function fmtSize(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export function kind(name: string, type = ""): "pdf" | "doc" | "img" | "txt" | "other" {
  const e = name.split(".").pop()?.toLowerCase() || "";
  if (e === "pdf" || type === "application/pdf") return "pdf";
  if (["doc", "docx"].includes(e)) return "doc";
  if (type.startsWith("image/") || ["png", "jpg", "jpeg", "webp", "tif", "tiff"].includes(e)) return "img";
  if (e === "txt") return "txt";
  return "other";
}

export function isOcrScan(file: File, tool: ToolId | null) {
  const type = kind(file.name, file.type);
  return type === "img" || (tool === "ocr" && type === "pdf");
}
