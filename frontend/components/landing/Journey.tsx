"use client";
import { useEffect, useRef, useState } from "react";
import { Icon } from "../Icons";
import Ink from "./Ink";
import { SCORES, TILES, type LT } from "@/lib/landing-i18n";

/** Sticky scroll story: one question → rewrites → search → ranking → answer. */
const W = 560,
  H = 470;
const COLS = 5,
  TW = 100,
  TH = 58,
  GX = 10,
  GY = 12,
  X0 = 5,
  Y0 = 178;

export default function Journey({ t, lang }: { t: LT; lang: "ar" | "en" }) {
  const sec = useRef<HTMLElement>(null);
  const holder = useRef<HTMLDivElement>(null);
  const [p, setP] = useState(0);
  const [scale, setScale] = useState(1);
  const rtl = lang === "ar";

  useEffect(() => {
    const el = sec.current;
    const sc = el?.closest(".lp");
    if (!el || !sc) return;
    let raf = 0;
    const upd = () => {
      raf = 0;
      const r = el.getBoundingClientRect();
      const span = r.height - innerHeight;
      setP(Math.min(1, Math.max(0, -r.top / (span || 1))));
      if (holder.current) setScale(Math.min(1, holder.current.clientWidth / W));
    };
    const on = () => raf || (raf = requestAnimationFrame(upd));
    upd();
    sc.addEventListener("scroll", on, { passive: true });
    addEventListener("resize", on);
    return () => {
      sc.removeEventListener("scroll", on);
      removeEventListener("resize", on);
      cancelAnimationFrame(raf);
    };
  }, []);

  const ch = Math.min(3, Math.floor(p * 4 + 0.0001));
  const within = Math.min(1, p * 4 - ch);
  const mx = (x: number, w: number) => (rtl ? W - x - w : x);

  const tileStyle = (i: number, match?: number) => {
    const col = i % COLS,
      row = Math.floor(i / COLS);
    let x = X0 + col * (TW + GX),
      y = Y0 + row * (TH + GY),
      w = TW,
      h = TH,
      o = 1,
      z = 1;
    if (ch === 0) o = 0.28;
    if (ch >= 2) {
      if (match) {
        const top = ch === 2 ? 120 : 92;
        const step = ch === 2 ? 76 : 58;
        x = 90;
        w = 380;
        h = ch === 2 ? 64 : 50;
        y = top + (match - 1) * step;
        z = 3;
        if (ch === 3 && match > 1) o = 0.55;
      } else {
        o = 0;
        y += 30;
      }
    }
    return { transform: `translate(${mx(x, w)}px, ${y}px)`, width: w, height: h, opacity: o, zIndex: z, transitionDelay: ch === 2 && match ? `${match * 0.08}s` : "0s" };
  };

  return (
    <section className="jr" id="journey" ref={sec}>
      <div className="jr-pin">
        <div className="lp-wrap jr-grid">
          <div className="jr-text">
            <h2>{t.jTitle}</h2>
            <ol className="jr-chs">
              {t.chapters.map((c, i) => (
                <li key={c.t} className={i === ch ? "on" : i < ch ? "past" : ""}>
                  <span className="jr-num">
                    {t.jStep} {i + 1}
                  </span>
                  <b>{c.t}</b>
                  <p>{c.d}</p>
                  <i className="jr-bar" style={{ transform: `scaleX(${i < ch ? 1 : i === ch ? within : 0})` }} />
                </li>
              ))}
            </ol>
          </div>

          <div className="jr-holder" ref={holder} style={{ height: H * scale }}>
            <div className={`jr-stage c${ch}`} style={{ width: W, height: H, transform: `scale(${scale})` }} dir="ltr">
              <div className="jr-paper" aria-hidden="true" />
              {/* the question */}
              <div className="jr-q" dir={rtl ? "rtl" : "ltr"}>
                <Icon name="msg" />
                {t.jQ}
              </div>
              {/* rewrites */}
              {t.jRewrites.map((r, i) => (
                <div key={r} className={`jr-rw r${i}`} dir={rtl ? "rtl" : "ltr"} style={{ transitionDelay: `${0.15 + i * 0.12}s` }}>
                  <Icon name="redo" />
                  {r}
                </div>
              ))}
              {/* scan beam */}
              <div className="jr-beam" />
              {/* article tiles */}
              {TILES.map((tl, i) => (
                <div key={i} className={`jr-tile ${tl.match ? "m" : ""} ${tl.match && ch >= 1 ? "hit" : ""}`} style={tileStyle(i, tl.match)} dir={rtl ? "rtl" : "ltr"}>
                  {tl.match && ch >= 2 && <span className="jr-rank">{tl.match}</span>}
                  <div className="jr-tile-tx">
                    <small>{tl.law[lang]}</small>
                    <b>{rtl ? `المادة ${tl.art}` : `Art. ${tl.art}`}</b>
                  </div>
                  {tl.match && (
                    <div className="jr-score">
                      <i style={{ transform: `scaleX(${ch >= 2 ? SCORES[tl.match] : 0})` }} />
                      <em>{SCORES[tl.match].toFixed(2)}</em>
                    </div>
                  )}
                </div>
              ))}
              {/* pen ring around the closest article */}
              <div className={`jr-ring r${ch}`}>
                <Ink shape="circle" kind="marker" color="#5bb6dc" width={3.2} active={ch >= 2} delay={0.7} seed={5} />
              </div>
              {/* the answer */}
              <div className="jr-ans" dir={rtl ? "rtl" : "ltr"}>
                <img src="/logo.png" alt="" />
                <p>
                  {t.jAnswer} <span className="ld-cite on">1</span>
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
