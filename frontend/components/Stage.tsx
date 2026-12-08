"use client";
import { useEffect, useLayoutEffect, useRef } from "react";
import { useStore, chatOf } from "@/lib/store";
import { useApp } from "./MueenApp";
import { Icon } from "./Icons";
import { flip, springs, reduced } from "@/lib/motion";
import AskBar from "./AskBar";
import LangSwitch from "./LangSwitch";
import { FLIP } from "./landing/handoff";
import { UserMessage, AssistantMessage } from "./Messages";

const SUGS = {
  ar: ["التعويض عن إنهاء عقد العمل لسبب غير مشروع", "مدة الاعتراض بالاستئناف في نظام المرافعات الشرعية", "مراجعة مذكرة دفاع والتحقق من المواد الملغاة"],
  en: ["Compensation for terminating a labor contract without a valid reason", "Appeal deadline under the Law of Sharia Procedure", "Review a defense memo for repealed articles"],
};

export default function Stage() {
  const { s, set, t } = useStore();
  const app = useApp();
  const chat = chatOf(s, s.activeChat);
  const mode = chat && chat.messages.length ? "chat" : "home";
  const caseName = s.cases.find((c) => c.id === (chat?.caseId ?? s.draftCase))?.name;

  const dock = useRef<HTMLDivElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const lastRect = useRef<DOMRect | null>(null);
  const lastMode = useRef(mode);

  // FLIP the Ask Bar between the centre (home) and the bottom (chat)
  useLayoutEffect(() => {
    if (!dock.current) return;
    if (lastMode.current !== mode && lastRect.current && !flyIn(dock.current)) flip(dock.current, lastRect.current, 1.1);
    lastMode.current = mode;
    lastRect.current = dock.current.getBoundingClientRect();
  });
  useEffect(() => {
    const r = () => dock.current && (lastRect.current = dock.current.getBoundingClientRect());
    addEventListener("resize", r);
    return () => removeEventListener("resize", r);
  }, []);

  // keep the newest message in view
  const count = chat?.messages.length ?? 0;
  useEffect(() => {
    thread.current?.scrollTo({ top: thread.current.scrollHeight, behavior: count > 2 ? "smooth" : "auto" });
  }, [count, s.activeChat]);

  // mouse-following mist (desktop only; touch devices get a slow CSS drift)
  const mist = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!matchMedia("(hover: hover)").matches || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const blobs = [...(mist.current?.querySelectorAll<HTMLElement>("i") ?? [])];
    const k = [0.06, 0.035, 0.025, 0.045, 0.03],
      f = [1, -0.6, 0.45, 0.8, -0.4];
    const p = blobs.map(() => ({ x: 0, y: 0 }));
    let mx = 0,
      my = 0,
      raf = 0;
    const move = (e: PointerEvent) => {
      mx = e.clientX - innerWidth / 2;
      my = e.clientY - innerHeight / 2;
    };
    const loop = () => {
      blobs.forEach((b, i) => {
        p[i].x += (mx * 0.35 * f[i] - p[i].x) * k[i];
        p[i].y += (my * 0.35 * f[i] - p[i].y) * k[i];
        b.style.transform = `translate3d(${p[i].x}px,${p[i].y}px,0)`;
      });
      raf = requestAnimationFrame(loop);
    };
    addEventListener("pointermove", move);
    raf = requestAnimationFrame(loop);
    return () => {
      removeEventListener("pointermove", move);
      cancelAnimationFrame(raf);
    };
  }, []);

  const title = t.heroTitle.split(" ");

  return (
    <main className={`main ${mode === "chat" ? "chat" : ""}`}>
      <div className="mist" ref={mist} aria-hidden="true">
        <i className="m1" />
        <i className="m2" />
        <i className="m3" />
        <i className="m4" />
        <i className="m5" />
      </div>
      <div className="top">
        <button className="ib mob" onClick={app.toggleSide} aria-label={t.expand}>
          <Icon name="menu" />
        </button>
        <div className="crumb">
          {caseName && (
            <>
              <span>{caseName}</span>
              <Icon name="chev" />
            </>
          )}
          <b>{chat?.title}</b>
        </div>
        <LangSwitch value={s.lang} onChange={(l) => set((d) => void (d.lang = l))} />
      </div>
      <section className="stage">
        <div className="hero" aria-hidden={mode === "chat"}>
          <img src="/logo.png" alt="" />
          <h1 key={s.lang}>
            {title.map((w, i) => (
              <span key={i} style={{ animationDelay: `${0.08 + i * 0.09}s` }}>
                {w}
                {i < title.length - 1 ? " " : ""}
              </span>
            ))}
          </h1>
          <p>{caseName ? `${t.cases} · ${caseName}` : t.heroSub}</p>
        </div>
        <div className="thread" ref={thread}>
          <div className="msgs" role="log" aria-live="polite">
            {chat?.messages.map((m) =>
              m.role === "user" ? <UserMessage key={m.id} m={m} /> : <AssistantMessage key={m.id} m={m} chatId={chat.id} />,
            )}
          </div>
        </div>
        <div className="dock" ref={dock}>
          <AskBar />
          <div className="sugs">
            {SUGS[s.lang].map((q, i) => (
              <button key={q} className="sug" style={{ animationDelay: `${0.9 + i * 0.08}s` }} onClick={() => app.send(q, null)}>
                {q}
              </button>
            ))}
          </div>
        </div>
      </section>
    </main>
  );
}

/**
 * A question asked on the landing page arrives with where its ask box was on screen (mueen.flip).
 * The Ask Bar flies from that spot to its place in the chat. Returns true when it ran.
 */
function flyIn(el: HTMLElement) {
  let from: { top: number; left: number; width: number; height: number } | null = null;
  try {
    const raw = sessionStorage.getItem(FLIP);
    sessionStorage.removeItem(FLIP);
    from = raw ? JSON.parse(raw) : null;
  } catch {
    return false;
  }
  if (!from || reduced()) return false;
  const bar = (el.querySelector(".bar") as HTMLElement) ?? el;
  const to = bar.getBoundingClientRect();
  if (!to.width) return false;
  const { calm } = springs();
  bar.animate(
    [
      { transformOrigin: "0 0", transform: `translate(${from.left - to.left}px, ${from.top - to.top}px) scale(${from.width / to.width}, ${from.height / to.height})`, opacity: 0.4 },
      { transformOrigin: "0 0", transform: "none", opacity: 1 },
    ],
    { duration: calm.duration * 1.5, easing: calm.easing },
  );
  return true;
}
