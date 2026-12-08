"use client";
/** Shared overlays: toasts, confirm dialog, popover menus, tooltips, and the Dialog shell. */
import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icons";
import { useStore } from "@/lib/store";

export interface MenuItem {
  icon?: string;
  label: string;
  hint?: string;
  badge?: string;
  danger?: boolean;
  checked?: boolean;
  big?: boolean;
  onSelect: () => void;
}
export type MenuEntry = MenuItem | "-";

interface UICtx {
  toast: (msg: string) => void;
  confirm: (o: { title: string; body: string; ok?: string }) => Promise<boolean>;
  openMenu: (anchor: HTMLElement, items: MenuEntry[], opts?: { align?: "start" | "end"; above?: boolean }) => void;
  closeMenu: () => void;
}

const Ctx = createContext<UICtx | null>(null);
export const useUI = () => {
  const c = useContext(Ctx);
  if (!c) throw new Error("useUI outside UIProvider");
  return c;
};

/** Keeps something mounted while it plays its exit animation. */
export function usePresence(open: boolean, ms = 240) {
  const [mounted, setMounted] = useState(open);
  const [leaving, setLeaving] = useState(false);
  useEffect(() => {
    if (open) {
      setMounted(true);
      setLeaving(false);
      return;
    }
    if (!mounted) return;
    setLeaving(true);
    const id = setTimeout(() => {
      setMounted(false);
      setLeaving(false);
    }, ms);
    return () => clearTimeout(id);
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  return { mounted, leaving };
}

export function Dialog({ open, onClose, title, className = "", children, footer, labelledBy, hideHeader }: {
  open: boolean;
  onClose: () => void;
  title?: ReactNode;
  className?: string;
  children: ReactNode;
  footer?: ReactNode;
  labelledBy?: string;
  hideHeader?: boolean;
}) {
  const { mounted, leaving } = usePresence(open, 220);
  const { t } = useStore();
  const box = useRef<HTMLDivElement>(null);
  // onClose is a new function on every render: keep it in a ref, so typing doesn't re-run the focus below
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && closeRef.current();
    addEventListener("keydown", k);
    const prev = document.activeElement as HTMLElement | null;
    setTimeout(() => box.current?.querySelector<HTMLElement>("input,select,textarea,button.p,[data-autofocus]")?.focus(), 60);
    return () => {
      removeEventListener("keydown", k);
      prev?.focus?.();
    };
  }, [open]);
  if (!mounted) return null;
  return (
    <div className={`ov ${leaving ? "out" : ""}`} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={box} className={`dlg ${className}`} role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : undefined} aria-labelledby={labelledBy}>
        {!hideHeader && (
          <div className="dlgH">
            <h2>{title}</h2>
            <button type="button" className="ib" onClick={onClose} data-tip={t.close} aria-label={t.close}>
              <Icon name="x" />
            </button>
          </div>
        )}
        {children}
        {footer && <div className="dlgF">{footer}</div>}
      </div>
    </div>
  );
}

interface MenuState {
  items: MenuEntry[];
  x: number;
  y: number;
  origin: string;
  anchor: HTMLElement;
  key: number;
}

export function UIProvider({ children }: { children: ReactNode }) {
  const { t } = useStore();
  const [toasts, setToasts] = useState<{ id: number; msg: string; out?: boolean }[]>([]);
  const [conf, setConf] = useState<{ title: string; body: string; ok?: string; resolve: (v: boolean) => void } | null>(null);
  const [menu, setMenu] = useState<MenuState | null>(null);
  const [menuOut, setMenuOut] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const pending = useRef<{ anchor: HTMLElement; items: MenuEntry[]; opts?: { align?: "start" | "end"; above?: boolean } } | null>(null);

  const toast = useCallback((msg: string) => {
    const id = Date.now() + Math.random();
    setToasts((a) => [...a, { id, msg }]);
    setTimeout(() => setToasts((a) => a.map((x) => (x.id === id ? { ...x, out: true } : x))), 2300);
    setTimeout(() => setToasts((a) => a.filter((x) => x.id !== id)), 2600);
  }, []);

  const confirm = useCallback((o: { title: string; body: string; ok?: string }) => new Promise<boolean>((resolve) => setConf({ ...o, resolve })), []);

  const live = useRef<MenuState | null>(null);
  useEffect(() => {
    live.current = menu;
  }, [menu]);

  const closeMenu = useCallback(() => {
    const m = live.current;
    if (!m) return;
    live.current = null;
    m.anchor.setAttribute("aria-expanded", "false");
    setMenuOut(true);
    setTimeout(() => {
      setMenu((cur) => (cur && cur.key === m.key ? null : cur));
      setMenuOut(false);
    }, 170);
  }, []);

  const openMenu = useCallback((anchor: HTMLElement, items: MenuEntry[], opts?: { align?: "start" | "end"; above?: boolean }) => {
    pending.current = { anchor, items, opts };
    anchor.setAttribute("aria-expanded", "true");
    setMenuOut(false);
    setMenu({ items, x: -9999, y: -9999, origin: "top right", anchor, key: Date.now() });
  }, []);

  // position after the menu has a size
  useLayoutEffect(() => {
    if (!menu || menu.x !== -9999 || !menuRef.current || !pending.current) return;
    const { anchor, opts } = pending.current;
    const r = anchor.getBoundingClientRect();
    const m = menuRef.current.getBoundingClientRect();
    const rtl = document.documentElement.dir === "rtl";
    const above = opts?.above ?? r.bottom + m.height + 12 > innerHeight;
    const y = above ? Math.max(8, r.top - m.height - 8) : r.bottom + 8;
    // align the menu's inline-start edge with the anchor's inline-start edge
    const alignEnd = opts?.align === "end";
    let x = rtl !== alignEnd ? r.right - m.width : r.left;
    x = Math.min(Math.max(8, x), innerWidth - m.width - 8);
    const origin = `${above ? "bottom" : "top"} ${rtl !== alignEnd ? "right" : "left"}`;
    setMenu({ ...menu, x, y, origin });
  }, [menu]);

  useEffect(() => {
    if (!menu) return;
    const down = (e: PointerEvent) => {
      if (menuRef.current?.contains(e.target as Node) || menu.anchor.contains(e.target as Node)) return;
      closeMenu();
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        closeMenu();
        menu.anchor.focus();
      }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const items = [...(menuRef.current?.querySelectorAll<HTMLButtonElement>("button.it") ?? [])];
        const i = items.indexOf(document.activeElement as HTMLButtonElement);
        items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus();
      }
    };
    const scroll = () => closeMenu();
    addEventListener("pointerdown", down, true);
    addEventListener("keydown", key);
    addEventListener("resize", scroll);
    return () => {
      removeEventListener("pointerdown", down, true);
      removeEventListener("keydown", key);
      removeEventListener("resize", scroll);
    };
  }, [menu, closeMenu]);

  // global tooltips from data-tip
  useEffect(() => {
    const tip = document.getElementById("tip");
    if (!tip) return;
    let cur: Element | null = null;
    let timer: ReturnType<typeof setTimeout>;
    const over = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      const el = (e.target as Element).closest?.("[data-tip]");
      if (el === cur) return;
      cur = el;
      clearTimeout(timer);
      if (!el) return tip.classList.remove("on");
      timer = setTimeout(() => {
        tip.textContent = el.getAttribute("data-tip");
        const r = el.getBoundingClientRect();
        const w = tip.offsetWidth;
        tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + "px";
        const below = r.bottom + 40 < innerHeight;
        tip.style.top = (below ? r.bottom + 8 : r.top - tip.offsetHeight - 8) + "px";
        tip.classList.add("on");
      }, 280);
    };
    const hide = () => {
      cur = null;
      clearTimeout(timer);
      tip.classList.remove("on");
    };
    addEventListener("pointerover", over);
    addEventListener("pointerdown", hide);
    addEventListener("scroll", hide, true);
    return () => {
      removeEventListener("pointerover", over);
      removeEventListener("pointerdown", hide);
      removeEventListener("scroll", hide, true);
    };
  }, []);

  // the same object every render, so opening a menu doesn't re-render everything that uses useUI()
  const api = useMemo(() => ({ toast, confirm, openMenu, closeMenu }), [toast, confirm, openMenu, closeMenu]);

  const answer = (v: boolean) => {
    conf?.resolve(v);
    setConf(null);
  };

  return (
    <Ctx.Provider value={api}>
      {children}
      {menu && (
        <div
          ref={menuRef}
          key={menu.key}
          className={`pm ${menuOut ? "out" : ""}`}
          role="menu"
          style={{ left: menu.x, top: menu.y, ["--o" as string]: menu.origin, visibility: menu.x === -9999 ? "hidden" : "visible" }}
        >
          {menu.items.map((it, i) =>
            it === "-" ? (
              <hr key={i} />
            ) : (
              <button
                key={i}
                role="menuitem"
                className={`it ${it.big ? "big" : ""} ${it.danger ? "danger" : ""}`}
                style={{ animationDelay: `${i * 0.03}s` }}
                onClick={() => {
                  closeMenu();
                  it.onSelect();
                }}
              >
                {it.icon && (it.big ? <span className="ic"><Icon name={it.icon} /></span> : <Icon name={it.icon} />)}
                <span className="lbl">
                  {it.label}
                  {it.hint && <small>{it.hint}</small>}
                </span>
                {it.badge && <span className="soon">{it.badge}</span>}
                {it.checked && <Icon name="check" className="check" />}
              </button>
            ),
          )}
        </div>
      )}
      <Dialog
        open={!!conf}
        onClose={() => answer(false)}
        title={conf?.title}
        footer={
          <>
            <button className="btn o" onClick={() => answer(false)}>{t.cancel}</button>
            <button className="btn d" data-autofocus onClick={() => answer(true)}>{conf?.ok || t.del}</button>
          </>
        }
      >
        <div className="dlgB"><p>{conf?.body}</p></div>
      </Dialog>
      <div className="toasts" aria-live="polite">
        {toasts.map((x) => (
          <div key={x.id} className={`toast ${x.out ? "out" : ""}`}>
            <Icon name="check" />
            {x.msg}
          </div>
        ))}
      </div>
      <div className="tip" id="tip" role="tooltip" />
    </Ctx.Provider>
  );
}
