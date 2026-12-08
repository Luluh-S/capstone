"use client";
import { Fragment, memo, useEffect, useRef, useState } from "react";
import { Icon } from "../Icons";
import { LABOR_WALL, type LT } from "@/lib/landing-i18n";
import Ink from "./Ink";
import { reduced } from "@/lib/motion";

/**
 * Before / after: drag the line.
 *  before: the Labor Law's real articles, read and searched by hand (every match of the search word highlighted)
 *  after:  the same question answered by Mu'een with its source
 */
const TERM = /(العقد|عقد)/g;
const IS_TERM = /^(العقد|عقد)$/;
const HITS = LABOR_WALL.reduce((n, a) => n + (a.text.match(TERM)?.length ?? 0), 0);

// static: kept out of the per-frame re-renders of the nudge and drag
const Wall = memo(function Wall() {
  let hit = 0;
  return (
    <div className="ba-wall" dir="rtl">
      <div className="ba-scroll">
        {[0, 1].map((k) => (
          <Fragment key={k}>
            {LABOR_WALL.map((a) => (
              <p key={a.art + k}>
                <b>{a.art}:</b>{" "}
                {a.text.split(TERM).map((part, i) =>
                  IS_TERM.test(part) ? (
                    <mark key={i} className={k === 0 && hit++ === 0 ? "cur" : ""}>
                      {part}
                    </mark>
                  ) : (
                    <Fragment key={i}>{part}</Fragment>
                  ),
                )}
              </p>
            ))}
          </Fragment>
        ))}
      </div>
    </div>
  );
});

export default function BeforeAfter({ t, lang }: { t: LT; lang: "ar" | "en" }) {
  const frame = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState(50); // handle position, % from the left edge
  const [hint, setHint] = useState(true);
  const dragging = useRef(false);
  const rtl = lang === "ar";

  // a slow nudge left and right until the visitor touches it
  useEffect(() => {
    if (!hint || reduced()) return;
    const el = frame.current;
    if (!el) return;
    let raf = 0;
    const t0 = performance.now();
    const tick = (now: number) => {
      setPos(50 + Math.sin((now - t0) / 900) * 9);
      raf = requestAnimationFrame(tick);
    };
    const io = new IntersectionObserver(([e]) => {
      cancelAnimationFrame(raf);
      if (e.isIntersecting) raf = requestAnimationFrame(tick);
    });
    io.observe(el);
    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [hint]);

  const move = (clientX: number) => {
    const r = frame.current!.getBoundingClientRect();
    setPos(Math.min(96, Math.max(4, ((clientX - r.left) / r.width) * 100)));
  };

  // Mu'een's side sits after the handle in reading order: left of it in Arabic, right of it in English
  const clip = rtl ? `inset(0 ${100 - pos}% 0 0)` : `inset(0 0 0 ${pos}%)`;
  const ex = t.scenarios[0];
  const ruling = ex.answer[2];

  return (
    <section className="lp-sec ba" id="compare">
      <div className="lp-wrap">
        <div className="lp-head" data-reveal>
          <h2>{t.baTitle}</h2>
          <p className="ba-sub">{t.baSub}</p>
        </div>
        <div
          className="ba-frame"
          ref={frame}
          data-reveal
          onPointerDown={(e) => {
            dragging.current = true;
            setHint(false);
            (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
            move(e.clientX);
          }}
          onPointerMove={(e) => dragging.current && move(e.clientX)}
          onPointerUp={() => (dragging.current = false)}
        >
          {/* before: the law, by hand */}
          <div className="ba-before" aria-hidden="true">
            <div className="ba-bar">
              <span className="ba-doc">
                <Icon name="memo" />
                {t.baDoc}
              </span>
              <span className="ba-find">
                <Icon name="search" />
                عقد
                <em dir="ltr">1 / {HITS}</em>
              </span>
            </div>
            <Wall />
            <span className="ba-tag">{t.baBefore}</span>
          </div>

          {/* after: Mu'een */}
          <div className="ba-after" style={{ clipPath: clip }}>
            <div className="ba-card">
              <div className="ld-u">{ex.q}</div>
              <div className="ba-answer">
                <img src="/logo.png" alt="" />
                <div>
                  <p>
                    <b className="ld-k">{"k" in ruling ? ruling.k : ""}: </b>
                    {"p" in ruling ? ruling.p.replace(/\s*\[\d+\]/g, "") : ""}
                  </p>
                  <span className="ld-chip on">
                    <b>1</b>
                    {ex.sources[0].law} · {ex.sources[0].art}
                    <span className="ld-dot amended" />
                  </span>
                </div>
              </div>
            </div>
            <span className="ba-tag after">{t.baAfter}</span>
          </div>

          {/* the handle */}
          <div className="ba-handle" style={{ left: `${pos}%` }}>
            <i />
            <span className="ba-knob">
              <Icon name="chev" />
              <Icon name="chev" />
            </span>
            {hint && (
              <span className="ba-drag hand">
                {t.baDrag}
                <Ink shape="arrow" kind="pen" color="var(--pen)" width={3} className="ba-drag-arrow" seed={52} />
              </span>
            )}
          </div>
          <input
            className="ba-range"
            type="range"
            min={4}
            max={96}
            value={Math.round(pos)}
            onChange={(e) => (setHint(false), setPos(+e.target.value))}
            aria-label={t.baSub}
          />
        </div>
      </div>
    </section>
  );
}
