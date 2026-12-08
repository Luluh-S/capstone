"use client";
import { useEffect, useRef, useState } from "react";
import { useStore } from "@/lib/store";
import { useUI, usePresence } from "./ui";
import { Icon } from "./Icons";
import { statusClass } from "./Messages";
import type { Source } from "@/lib/types";

export function SourceDrawer({ source, onClose }: { source: Source | null; onClose: () => void }) {
  const { t } = useStore();
  const ui = useUI();
  const { mounted, leaving } = usePresence(!!source, 300);
  const [shown, setShown] = useState<Source | null>(source);
  const box = useRef<HTMLElement>(null);
  if (source && source !== shown) setShown(source);

  useEffect(() => {
    if (!source) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    addEventListener("keydown", k);
    setTimeout(() => box.current?.querySelector<HTMLElement>("button")?.focus(), 80);
    return () => removeEventListener("keydown", k);
  }, [source, onClose]);

  if (!mounted || !shown) return null;
  const s = shown;
  const org = s.source === "MOJ" ? t.moj : s.source === "BOE" ? t.boeFull : s.source;
  return (
    <>
      <div className={`scrim ${leaving ? "out" : ""}`} onClick={onClose} />
      <aside ref={box} className={`drawer ${leaving ? "out" : ""}`} role="dialog" aria-modal="true" aria-label={s.law}>
        <header>
          <span className="num" style={{ minWidth: 26, height: 26, fontSize: 13, borderRadius: 8 }}>
            {s.n}
          </span>
          <b>{s.law}</b>
          <button className="ib" onClick={onClose} data-tip={t.close} aria-label={t.close}>
            <Icon name="x" />
          </button>
        </header>
        <div className="meta">
          {s.article && <span>{s.article}</span>}
          {org && <span>{org}</span>}
          {s.status && (
            <span className={`badge ${statusClass(s.status)}`} style={{ margin: 0 }}>
              {t.status}: {s.status}
            </span>
          )}
          {typeof s.score === "number" && (
            <span>
              {t.relevance} {Math.round(s.score * 100)}%
            </span>
          )}
        </div>
        <article dir="auto">{s.text ? s.text : <span className="muted">{`${s.law} — ${s.article}`}</span>}</article>
        <footer>
          {s.url && (
            <a className="btn p" href={s.url} target="_blank" rel="noopener noreferrer">
              <Icon name="ext" />
              {t.openOfficial}
            </a>
          )}
          <button
            className="btn o"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(`${s.law} - ${s.article}\n${s.text ?? ""}`);
                ui.toast(t.copied);
              } catch {
                /* blocked */
              }
            }}
          >
            <Icon name="copy" />
            {t.copyArticle}
          </button>
        </footer>
      </aside>
    </>
  );
}
