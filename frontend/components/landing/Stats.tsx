"use client";
import { useEffect, useRef, useState } from "react";
import { CORPUS_STATS as S } from "@/lib/corpus-data";
import type { LT } from "@/lib/landing-i18n";
import Ink from "./Ink";
import { reduced } from "@/lib/motion";

/** Real numbers from the team notebook's run, counting up when they come into view. */
export default function Stats({ t }: { t: LT }) {
  const ref = useRef<HTMLElement>(null);
  const [p, setP] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (reduced()) return setP(1);
    let raf = 0;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      const t0 = performance.now();
      const tick = (now: number) => {
        const k = Math.min(1, (now - t0) / 1700);
        setP(1 - Math.pow(1 - k, 4));
        if (k < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    }, { threshold: 0.35 });
    io.observe(el);
    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, []);

  const fmt = (n: number) => Math.round(n).toLocaleString("en-US");
  const items = [
    { v: fmt((S.moj + S.boe) * p), label: t.st1, note: t.st1n(fmt(S.chunks)) },
    { v: `${Math.round(S.recall5 * 100 * p)}%`, label: t.st2, note: t.st2n(S.evalQuestions) },
    { v: fmt(S.canceled * p), label: t.st3, note: t.st3n },
    { v: `${Math.round(S.refused * 100 * p)}%`, label: t.st4, note: t.st4n(S.outOfScope) },
  ];

  return (
    <section className="lp-sec stx" ref={ref} id="numbers">
      <div className="lp-wrap">
        <div className="lp-head" data-reveal>
          <h2>{t.statsTitle}</h2>
        </div>
        <div className="stx-grid">
          {items.map((it, i) => (
            <div key={i} className="stx-item" data-reveal style={{ transitionDelay: `${i * 0.08}s` }}>
              <b className="stx-v" dir="ltr">
                {it.v}
              </b>
              <p>{it.label}</p>
              <span className="hand stx-note">
                {it.note}
                <Ink shape="underline" kind="pen" color="var(--pen)" width={3} delay={0.9 + i * 0.15} className="stx-ink" seed={40 + i} />
              </span>
            </div>
          ))}
        </div>
        <p className="stx-foot" data-reveal>
          {t.statsFoot(S.evalQuestions, Math.round(S.citedRight * 100))}
        </p>
      </div>
    </section>
  );
}
