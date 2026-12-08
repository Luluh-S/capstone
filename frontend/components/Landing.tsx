"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Sprite, Icon } from "./Icons";
import { LANDING, type LT } from "@/lib/landing-i18n";
import LiveDemo from "./landing/LiveDemo";
import Journey from "./landing/Journey";
import Memo from "./landing/Memo";
import Pattern from "./landing/Pattern";
import Stats from "./landing/Stats";
import BeforeAfter from "./landing/BeforeAfter";
import LawMap from "./landing/LawMap";
import ShaderCanvas from "./landing/ShaderCanvas";
import Ink from "./landing/Ink";
import ChalkDefs from "./landing/ChalkDefs";
import { handOff } from "./landing/handoff";
import LangSwitch from "./LangSwitch";
import { reduced } from "@/lib/motion";
import { fresh, KEY } from "@/lib/store"; // the app's saved state; the landing page shares its language
import type { Lang } from "@/lib/types";
import { HERO_FRAG, END_FRAG, EMBLEM_FRAG } from "./landing/shaders";

function readLang(): Lang {
  try {
    const p = JSON.parse(localStorage.getItem(KEY) || "null");
    return p?.lang === "en" ? "en" : "ar";
  } catch {
    return "ar";
  }
}
function saveLang(lang: Lang) {
  try {
    const p = JSON.parse(localStorage.getItem(KEY) || "null");
    if (p?.v === 1) localStorage.setItem(KEY, JSON.stringify({ ...p, lang }));
    else localStorage.setItem(KEY, JSON.stringify({ ...fresh(), lang }));
  } catch {
    /* storage blocked: language just won't persist */
  }
}

// email links (confirm account, reset password) come back to the site root with the login in the hash: pass it on to the chat
if (typeof window !== "undefined" && /access_token=|error=/.test(window.location.hash)) {
  window.location.replace("/chat/" + window.location.hash);
}

const fine = () => typeof window !== "undefined" && matchMedia("(hover: hover)").matches && !reduced();

/** pointer handlers that pull an element a little toward the cursor */
const magnet = {
  onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
    if (!fine()) return;
    const el = e.currentTarget,
      r = el.getBoundingClientRect();
    el.style.transform = `translate(${(e.clientX - r.left - r.width / 2) * 0.22}px, ${(e.clientY - r.top - r.height / 2) * 0.32}px)`;
  },
  onPointerLeave: (e: React.PointerEvent<HTMLElement>) => (e.currentTarget.style.transform = ""),
};

/** pointer handlers that move a spotlight (--x, --y) across a card */
const spot = {
  onPointerMove: (e: React.PointerEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--x", `${e.clientX - r.left}px`);
    e.currentTarget.style.setProperty("--y", `${e.clientY - r.top}px`);
  },
};

export default function Landing() {
  const [lang, setLang] = useState<Lang>("ar");
  const [ready, setReady] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const t = LANDING[lang] as LT;

  useEffect(() => {
    setLang(readLang());
    setReady(true);
  }, []);
  useEffect(() => {
    const r = document.documentElement;
    r.lang = lang;
    r.dir = lang === "ar" ? "rtl" : "ltr";
  }, [lang]);

  // reveal on scroll
  useEffect(() => {
    if (!ready) return;
    const els = root.current?.querySelectorAll<HTMLElement>("[data-reveal]:not(.in)") ?? [];
    const io = new IntersectionObserver((es) => es.forEach((e) => e.isIntersecting && (e.target.classList.add("in"), io.unobserve(e.target))), { threshold: 0.12 });
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [ready, lang]);

  // reading progress line
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    let raf = 0;
    const upd = () => {
      raf = 0;
      const p = el.scrollTop / Math.max(1, el.scrollHeight - el.clientHeight);
      bar.current?.style.setProperty("transform", `scaleX(${p})`);
    };
    const on = () => raf || (raf = requestAnimationFrame(upd));
    el.addEventListener("scroll", on, { passive: true });
    return () => el.removeEventListener("scroll", on);
  }, []);

  const go = (id: string) => (e: React.MouseEvent) => {
    e.preventDefault();
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  // the demo window leans toward the cursor
  const tilt = {
    onPointerMove: (e: React.PointerEvent<HTMLDivElement>) => {
      if (!fine()) return;
      const r = e.currentTarget.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - 0.5,
        y = (e.clientY - r.top) / r.height - 0.5;
      e.currentTarget.style.setProperty("--ry", `${x * 7}deg`);
      e.currentTarget.style.setProperty("--rx", `${-y * 6}deg`);
    },
    onPointerLeave: (e: React.PointerEvent<HTMLDivElement>) => {
      e.currentTarget.style.setProperty("--ry", "0deg");
      e.currentTarget.style.setProperty("--rx", "0deg");
    },
  };

  return (
    <div className="lp" ref={root}>
      <Sprite />
      <ChalkDefs />
      <div className="lp-progress" ref={bar} />
      <Nav t={t} lang={lang} onLang={(l) => (setLang(l), saveLang(l))} go={go} root={root} />

      {/* ---------- hero ---------- */}
      <section className="hx" id="top">
        <div className="hx-bg" aria-hidden="true">
          <ShaderCanvas frag={HERO_FRAG} className="hx-gl" fallback={<Pattern cols={14} rows={8} />} />
          <div className="hx-watermark" />
        </div>
        <div className="lp-wrap hx-grid">
          <div className="hx-text">
            <h1 key={lang}>
              <span className="l1">{t.titleA}</span>
              <span className="l2">
                {t.titleB}{" "}
                <span className="hx-mark">
                  {t.titleMark}
                  <Ink shape="underline" kind="marker" color="#5bb6dc" width={7} delay={0.8} className="hx-under" />
                  <span className="hx-aside" aria-hidden="true">
                    <span className="hand">{t.heroAside}</span>
                    <Ink shape="arrow" kind="pen" color="var(--pen)" width={3} delay={1.9} className="hx-aside-arrow" seed={8} />
                  </span>
                </span>
              </span>
            </h1>
            <p className="hx-sub">{t.sub}</p>
            <div className="hx-ctas">
              <a className="lp-btn pri" href="/chat/" {...magnet}>
                {t.ctaAsk}
                <Icon name="chev" className="dir" />
              </a>
              <a className="lp-btn ghost" href="#journey" onClick={go("journey")}>
                {t.ctaWatch}
              </a>
            </div>
          </div>
          <div className="hx-demo" id="demo" {...tilt}>
            <div className="hx-hint" aria-hidden="true">
              <span className="hand">{t.demoHint}</span>
              <Ink shape="arrow" kind="pen" color="var(--pen)" width={3} delay={2.4} className="hx-hint-arrow" seed={11} />
            </div>
            <LiveDemo t={t} lang={lang} />
          </div>
        </div>
      </section>

      <BeforeAfter t={t} lang={lang} />
      <Stats t={t} />
      <Journey t={t} lang={lang} />
      <LawMap t={t} />
      <Memo t={t} lang={lang} />

      {/* ---------- limits ---------- */}
      <section className="lp-sec lm" id="limits">
        <div className="lp-wrap">
          <div className="lp-head" data-reveal>
            <h2>{t.lTitle}</h2>
          </div>
          <div className="lm-grid">
            {t.limits.map((l, i) => (
              <div key={l.t} className={`lm-card k${i}`} data-reveal style={{ transitionDelay: `${i * 0.1}s` }} {...spot}>
                <div className="lm-art">
                  {i === 0 && (
                    <div className="lm-src">
                      <span className="ld-cite on">1</span>
                      <div>
                        <b>{lang === "ar" ? "نظام العمل" : "Labor Law"}</b>
                        <small>{lang === "ar" ? "المادة السابعة والسبعون" : "Article 77"}</small>
                      </div>
                      <Icon name="ext" />
                    </div>
                  )}
                  {i === 1 && (
                    <div className="lm-nf">
                      <Icon name="search" />
                      <b>{t.notFound}</b>
                      <small>{t.notFoundHint}</small>
                    </div>
                  )}
                  {i === 2 && (
                    <ShaderCanvas
                      frag={EMBLEM_FRAG}
                      className="lm-emblem"
                      dprMax={2}
                      fallback={
                        <div className="lm-seal">
                          <Icon name="scale" />
                        </div>
                      }
                    />
                  )}
                </div>
                <h3>{l.t}</h3>
                <p>{l.d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <End t={t} />
    </div>
  );
}

/* ---------------- nav ---------------- */
function Nav({ t, lang, onLang, go, root }: { t: LT; lang: Lang; onLang: (l: Lang) => void; go: (id: string) => (e: React.MouseEvent) => void; root: React.RefObject<HTMLDivElement | null> }) {
  const [scrolled, setScrolled] = useState(false);
  const [active, setActive] = useState("top");
  // highlight the link of the section in view
  useEffect(() => {
    const ids = ["top", "compare", "numbers", "journey", "map", "memo", "limits", "ask"];
    const io = new IntersectionObserver((es) => es.forEach((e) => e.isIntersecting && setActive(e.target.id)), { rootMargin: "-45% 0px -50% 0px" });
    ids.forEach((id) => {
      const el = document.getElementById(id);
      if (el) io.observe(el);
    });
    return () => io.disconnect();
  }, []);
  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const on = () => setScrolled(el.scrollTop > 12);
    on();
    el.addEventListener("scroll", on, { passive: true });
    return () => el.removeEventListener("scroll", on);
  }, [root]);
  return (
    <header className={`lp-nav ${scrolled ? "sc" : ""} ${active === "ask" || active === "map" ? "dark" : ""}`}>
      <div className="lp-nav-in">
        <a className="lp-brand" href="#top" onClick={go("top")}>
          <img src="/logo.png" alt="" />
          <b>{t.brand}</b>
        </a>
        <nav className="lp-links">
          <a href="#demo" onClick={go("demo")} className={active === "top" ? "on" : ""}>{t.navDemo}</a>
          <a href="#journey" onClick={go("journey")} className={active === "journey" ? "on" : ""}>{t.navJourney}</a>
          <a href="#map" onClick={go("map")} className={active === "map" ? "on" : ""}>{t.navMap}</a>
          <a href="#memo" onClick={go("memo")} className={active === "memo" ? "on" : ""}>{t.navMemo}</a>
          <a href="#limits" onClick={go("limits")} className={active === "limits" ? "on" : ""}>{t.navLimits}</a>
        </nav>
        <div className="lp-nav-end">
          <LangSwitch value={lang} onChange={onLang} />
          <a className="lp-btn pri sm" href="/chat/" {...magnet}>
            {t.start}
          </a>
        </div>
      </div>
    </header>
  );
}

/* ---------------- closing ---------------- */
function End({ t }: { t: LT }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const form = useRef<HTMLFormElement>(null);
  const send = (text: string) => {
    handOff(text, form.current);
    router.push("/chat/");
  };
  return (
    <section className="end" id="ask">
      <ShaderCanvas frag={END_FRAG} className="end-gl" dprMax={1.5} fallback={<Pattern cols={14} rows={6} className="end-kp" />} />
      <div className="lp-wrap end-in" data-reveal>
        <img src="/logo.png" alt="" />
        <h2>
          {t.endTitle.split(" ").slice(0, -1).join(" ")}{" "}
          <span className="end-word">
            {t.endTitle.split(" ").slice(-1)[0]}
            <Ink shape="underline" kind="chalk" color="#eef5f9" width={13} delay={0.5} className="end-under" seed={21} />
          </span>
        </h2>
        <div className="end-hint" aria-hidden="true">
          <span className="hand">{t.endHint}</span>
          <Ink shape="arrow" kind="chalk" color="#d6ecf6" width={4.5} delay={1.2} className="end-hint-arrow" seed={31} />
        </div>
        <form
          ref={form}
          className="end-ask"
          onSubmit={(e) => {
            e.preventDefault();
            send(q);
          }}
        >
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t.demoAskPh} aria-label={t.demoAskPh} />
          <button type="submit" aria-label={t.ctaAsk}>
            <Icon name="up" />
          </button>
        </form>
        <div className="end-chips">
          {t.scenarios.map((s) => (
            <button key={s.q} onClick={() => send(s.q)}>
              {s.q}
            </button>
          ))}
        </div>
      </div>
      <footer className="lp-wrap end-foot">
        <div className="lp-brand">
          <img src="/logo.png" alt="" />
          <b>{t.brand}</b>
        </div>
        <p>{t.footNote}</p>
        <small>
          © 2026 {t.brand} · {t.rights}
        </small>
      </footer>
    </section>
  );
}
