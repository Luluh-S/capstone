"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { Chat, State } from "./types";
import { DICT, type T } from "./i18n";

export const KEY = "mueen.web.v1";

export const fresh = (): State => ({
  v: 1,
  lang: "ar",
  cases: [],
  chats: [],
  files: [],
  activeChat: null,
  draftCase: null,
  openCases: {},
  auth: null,
  collapsed: false,
});

// UUIDs: the same ids are used for the account's cases and chats in the database
export const uid = (): string =>
  typeof crypto !== "undefined" && crypto.randomUUID
    ? crypto.randomUUID()
    : "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) => (+c ^ (Math.random() * 16) >> (+c / 4)).toString(16));

interface Ctx {
  s: State;
  set: (fn: (draft: State) => void) => void;
  t: T;
  ready: boolean;
}

const StoreCtx = createContext<Ctx | null>(null);

export function StoreProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<State>(fresh);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(KEY);
      if (raw) {
        const p = JSON.parse(raw) as State;
        if (p?.v === 1) {
          p.chats.forEach((c) => (c.messages = c.messages.filter((m) => !m.pending)));
          setS({ ...fresh(), ...p, activeChat: null });
        }
      }
    } catch {
      /* private mode / blocked storage: start empty */
    }
    setReady(true);
  }, []);

  useEffect(() => {
    if (!ready) return;
    const id = setTimeout(() => {
      try {
        // the open chat is per tab, so two tabs showing different chats don't keep rewriting each other
        const json = JSON.stringify({ ...s, activeChat: null });
        if (localStorage.getItem(KEY) !== json) localStorage.setItem(KEY, json);
      } catch {
        /* ignore */
      }
    }, 250);
    return () => clearTimeout(id);
  }, [s, ready]);

  // another tab changed something (signed in from the email link, signed out, a new chat):
  // take it, instead of overwriting it with this tab's older copy
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== KEY || !e.newValue) return;
      try {
        const p = JSON.parse(e.newValue) as State;
        if (p?.v !== 1) return;
        setS((prev) => ({ ...fresh(), ...p, activeChat: p.chats.some((c) => c.id === prev.activeChat) ? prev.activeChat : null }));
      } catch {
        /* ignore */
      }
    };
    addEventListener("storage", onStorage);
    return () => removeEventListener("storage", onStorage);
  }, []);

  useEffect(() => {
    const r = document.documentElement;
    r.lang = s.lang;
    r.dir = s.lang === "ar" ? "rtl" : "ltr";
  }, [s.lang]);

  const set = useCallback((fn: (d: State) => void) => {
    setS((prev) => {
      const d = structuredClone(prev);
      fn(d);
      return d;
    });
  }, []);

  const value = useMemo(() => ({ s, set, t: DICT[s.lang], ready }), [s, set, ready]);
  return <StoreCtx.Provider value={value}>{children}</StoreCtx.Provider>;
}

export function useStore() {
  const c = useContext(StoreCtx);
  if (!c) throw new Error("useStore outside StoreProvider");
  return c;
}

export const chatOf = (s: State, id: string | null): Chat | undefined => (id ? s.chats.find((c) => c.id === id) : undefined);

export function autoTitle(text: string) {
  const one = text.replace(/\s+/g, " ").trim();
  return one.length > 48 ? one.slice(0, 46).trimEnd() + "…" : one;
}
