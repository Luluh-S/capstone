"use client";
import { useMemo, useRef, useState } from "react";
import { useStore } from "@/lib/store";
import { useApp } from "./MueenApp";
import { useUI } from "./ui";
import { Icon } from "./Icons";
import { kind } from "@/lib/files";
import type { Chat, FileMeta } from "@/lib/types";

export default function Sidebar() {
  const { s, set, t } = useStore();
  const app = useApp();
  const ui = useUI();
  const [q, setQ] = useState<string | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  const match = (x: string) => !q || x.toLowerCase().includes(q.trim().toLowerCase());
  const loose = useMemo(() => s.chats.filter((c) => !c.caseId && match(c.title)), [s.chats, q]); // eslint-disable-line react-hooks/exhaustive-deps
  const cases = useMemo(
    () => s.cases.filter((c) => match(c.name) || s.chats.some((ch) => ch.caseId === c.id && match(ch.title))),
    [s.cases, s.chats, q], // eslint-disable-line react-hooks/exhaustive-deps
  );

  const chatMenu = (btn: HTMLElement, c: Chat) =>
    ui.openMenu(btn, [
      { icon: "pen", label: t.rename, onSelect: () => app.open({ kind: "renameChat", id: c.id }) },
      { icon: "move", label: t.moveTo, onSelect: () => app.open({ kind: "move", id: c.id }) },
      "-",
      { icon: "trash", label: t.del, danger: true, onSelect: () => app.deleteChat(c.id) },
    ]);

  const fileMenu = (btn: HTMLElement, f: FileMeta) =>
    ui.openMenu(btn, [
      { icon: "eye", label: t.preview, onSelect: () => app.open({ kind: "preview", id: f.id }) },
      { icon: "down", label: t.download, onSelect: () => app.download(f.id) },
      "-",
      { icon: "trash", label: t.del, danger: true, onSelect: () => app.deleteFile(f.id) },
    ]);

  const caseMenu = (btn: HTMLElement, id: string) =>
    ui.openMenu(btn, [
      { icon: "compose", label: t.newChat, onSelect: () => app.startNew(id) },
      { icon: "pen", label: t.rename, onSelect: () => app.open({ kind: "case", id }) },
      "-",
      { icon: "trash", label: t.del, danger: true, onSelect: () => app.deleteCase(id) },
    ]);

  const acctMenu = (btn: HTMLElement) => {
    if (!s.auth) return app.open({ kind: "auth", step: "welcome" });
    const guest = s.auth.type === "guest";
    ui.openMenu(
      btn,
      [
        { icon: "gear", label: t.settings, onSelect: () => app.open({ kind: "settings", tab: "general" }) },
        ...(guest ? [] : [{ icon: "user", label: t.account, onSelect: () => app.open({ kind: "settings", tab: "account" }) }]),
        "-",
        guest
          ? { icon: "user", label: t.signin, onSelect: () => app.open({ kind: "auth", step: "signin" }) }
          : { icon: "out", label: t.signout, onSelect: () => set((d) => void (d.auth = null)) },
      ],
      { above: true },
    );
  };

  const ChatRow = ({ c }: { c: Chat }) => (
    <div className={`it row ${s.activeChat === c.id ? "on" : ""}`} role="button" tabIndex={0} onClick={() => app.openChat(c.id)} onKeyDown={(e) => e.key === "Enter" && app.openChat(c.id)}>
      <Icon name="msg" />
      <span className="lbl" dir="auto">{c.title}</span>
      <button className="more" aria-label={t.more} aria-haspopup="menu" onClick={(e) => (e.stopPropagation(), chatMenu(e.currentTarget, c))}>
        <Icon name="dots" />
      </button>
    </div>
  );

  const auth = s.auth;
  const initial = auth?.type === "user" ? (auth.name || auth.email || "?")[0].toUpperCase() : "";

  return (
    <aside className="side" aria-label={t.appName}>
      <div className="brand">
        <img src="/logo.png" alt="" />
        <b className="fadeable">{t.appName}</b>
        <button className="ib" onClick={app.toggleSide} data-tip={s.collapsed ? t.expand : t.collapse} aria-label={t.collapse}>
          <Icon name="side" />
        </button>
      </div>
      <button className="it pri" onClick={() => app.startNew()} data-tip={s.collapsed ? t.newChat : undefined}>
        <Icon name="compose" />
        <span className="lbl fadeable">{t.newChat}</span>
      </button>
      {q === null ? (
        <button
          className="it"
          data-tip={s.collapsed ? t.search : undefined}
          onClick={() => {
            if (s.collapsed) set((d) => void (d.collapsed = false));
            setQ("");
            setTimeout(() => searchRef.current?.focus(), 30);
          }}
        >
          <Icon name="search" />
          <span className="lbl fadeable">{t.search}</span>
        </button>
      ) : (
        <label className="search fadeable">
          <Icon name="search" />
          <input ref={searchRef} value={q} placeholder={t.searchPh} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setQ(null)} />
          <button className="ib" style={{ width: 26, height: 26 }} onClick={() => setQ(null)} aria-label={t.close}>
            <Icon name="x" />
          </button>
        </label>
      )}

      <div className="sbody fadeable">
        <div className="sec">
          {t.cases}
          <button className="ib" data-tip={t.newCase} aria-label={t.newCase} onClick={() => app.open({ kind: "case" })}>
            <Icon name="plus" />
          </button>
        </div>
        {!s.cases.length && (
          <div className="empty">
            <Icon name="folder" />
            {t.noCases}
            <button className="btn o sm" onClick={() => app.open({ kind: "case" })}>{t.newCase}</button>
          </div>
        )}
        {cases.map((c) => {
          const open = !!s.openCases[c.id] || (!!q && q.trim() !== "");
          const chats = s.chats.filter((ch) => ch.caseId === c.id && match(ch.title));
          const files = s.files.filter((f) => f.caseId === c.id);
          const active = s.draftCase === c.id || chats.some((ch) => ch.id === s.activeChat);
          return (
            <div key={c.id}>
              <div
                className={`it row ${s.draftCase === c.id ? "on" : ""}`}
                role="button"
                tabIndex={0}
                aria-expanded={open}
                onClick={() => set((d) => void (d.openCases[c.id] = !open))}
                onKeyDown={(e) => e.key === "Enter" && set((d) => void (d.openCases[c.id] = !open))}
              >
                <Icon name="chev" className={`chev ${open ? "open" : ""}`} />
                <Icon name="folder" className={active ? "" : ""} />
                <span className="lbl">
                  {c.name}
                  {c.number && <small>{c.number}</small>}
                </span>
                <button className="more" aria-label={t.more} aria-haspopup="menu" onClick={(e) => (e.stopPropagation(), caseMenu(e.currentTarget, c.id))}>
                  <Icon name="dots" />
                </button>
              </div>
              <div className={`nest ${open ? "open" : ""}`}>
                <div>
                  <button className="it row" onClick={() => app.startNew(c.id)}>
                    <Icon name="plus" />
                    <span className="lbl">{t.newChat}</span>
                  </button>
                  {chats.map((ch) => (
                    <ChatRow key={ch.id} c={ch} />
                  ))}
                  {!!files.length && <div className="sub">{t.files}</div>}
                  {files.map((f) => (
                    <div key={f.id} className="it row" role="button" tabIndex={0} onClick={() => app.open({ kind: "preview", id: f.id })}>
                      <span className={`fic ${kind(f.name, f.type)}`}>{(f.name.split(".").pop() || "").slice(0, 4).toUpperCase()}</span>
                      <span className="lbl">{f.name}</span>
                      <button className="more" aria-label={t.more} onClick={(e) => (e.stopPropagation(), fileMenu(e.currentTarget, f))}>
                        <Icon name="dots" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          );
        })}

        {!!loose.length && <div className="sec">{t.recent}</div>}
        {loose.map((c) => (
          <ChatRow key={c.id} c={c} />
        ))}
        {q && !loose.length && !cases.length && <div className="empty">{t.noResults}</div>}
      </div>

      <div className="acct">
        <button className="it" onClick={(e) => acctMenu(e.currentTarget)} aria-haspopup="menu">
          {auth?.type === "user" ? (
            <span className="ava">{initial}</span>
          ) : (
            <span className="ava g">
              <Icon name="user" />
            </span>
          )}
          <span className="lbl fadeable">
            {auth?.type === "user" ? auth.name || auth.email : auth?.type === "guest" ? t.guestName : t.signin}
            {auth?.type === "user" && auth.name && <small>{auth.email}</small>}
          </span>
        </button>
      </div>
    </aside>
  );
}
