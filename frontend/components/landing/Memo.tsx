"use client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Icon } from "../Icons";
import Ink from "./Ink";
import type { LT } from "@/lib/landing-i18n";

/** A memo on paper; when it scrolls into view Mu'een "reads" it and pins notes beside the cited articles. */
export default function Memo({ t, lang }: { t: LT; lang: "ar" | "en" }) {
  const ref = useRef<HTMLDivElement>(null);
  const [step, setStep] = useState(0); // 0 idle · 1 scanning · 2 first note · 3 second note
  const [tops, setTops] = useState<[number, number]>([170, 290]);

  // line each margin note up with the citation it is about
  useLayoutEffect(() => {
    const place = () => {
      const desk = ref.current;
      if (!desk) return;
      const marks = desk.querySelectorAll<HTMLElement>(".mm-paper mark");
      const base = desk.getBoundingClientRect().top;
      if (marks.length !== 2) return;
      const a = marks[0].getBoundingClientRect().top - base - 8;
      const okH = desk.querySelector<HTMLElement>(".mm-note.ok")?.offsetHeight ?? 44;
      setTops([a, Math.max(marks[1].getBoundingClientRect().top - base - 8, a + okH + 8)]);
    };
    place();
    document.fonts?.ready.then(place);
    addEventListener("resize", place);
    return () => removeEventListener("resize", place);
  }, [lang]);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let timers: number[] = [];
    const io = new IntersectionObserver(
      ([e]) => {
        timers.forEach(clearTimeout);
        timers = [];
        if (e.isIntersecting) {
          setStep(1);
          timers.push(window.setTimeout(() => setStep(2), 1300), window.setTimeout(() => setStep(3), 2300));
        } else setStep(0);
      },
      { threshold: 0.45 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      timers.forEach(clearTimeout);
    };
  }, []);

  // highlight the cited phrase, and put a pen mark (tick or circle) on the article number inside it
  const mark = (text: string, re: RegExp, cls: "ok" | "warn", on: boolean) => {
    const m = text.match(re);
    if (!m || m.index === undefined) return text;
    const num = m[0].match(/\(\d+\)/);
    const inner =
      num && num.index !== undefined ? (
        <>
          {m[0].slice(0, num.index)}
          <span className="mm-num">
            {num[0]}
            {cls === "warn" ? (
              <Ink shape="circle" kind="pen" color="var(--redpen)" width={3.2} active={on} delay={0.15} className="mm-circle" seed={14} />
            ) : (
              <Ink shape="tick" kind="pen" color="var(--greenpen)" width={4} active={on} delay={0.1} className="mm-tick" seed={17} />
            )}
          </span>
          {m[0].slice(num.index + num[0].length)}
        </>
      ) : (
        m[0]
      );
    return (
      <>
        {text.slice(0, m.index)}
        <mark className={`${cls} ${on ? "on" : ""}`}>{inner}</mark>
        {text.slice(m.index + m[0].length)}
      </>
    );
  };

  return (
    <section className="lp-sec mm" id="memo">
      <div className="lp-wrap mm-grid">
        <div className="mm-text" data-reveal>
          <h2>{t.mTitle}</h2>
          <p>{t.mSub}</p>
          <ul>
            {t.mPoints.map((x) => (
              <li key={x}>
                <Icon name="check" />
                {x}
              </li>
            ))}
          </ul>
        </div>

        <div className={`mm-desk s${step}`} ref={ref}>
          <div className="mm-file">
            <i className="fic pdf">PDF</i>
            {lang === "ar" ? "مذكرة_اعتراض.pdf" : "objection_memo.pdf"}
            <span>{step >= 1 && step < 3 ? t.scanning : step === 3 ? <Icon name="check" /> : null}</span>
          </div>
          <div className="mm-paper">
            <div className="mm-scan" />
            <div className="mm-head">
              <img src="/logo.png" alt="" />
              <div>
                <b>{t.paperTitle}</b>
                <small>{lang === "ar" ? "القضية رقم: ــــــــ" : "Case no.: ________"}</small>
              </div>
            </div>
            <p className="mm-to">{t.paperTo}</p>
            <p className="mm-to">{t.paperGreeting}</p>
            <p>{mark(t.paperL1, /(المادة \(187\)|Article \(187\))/, "ok", step >= 2)}</p>
            <p>{mark(t.paperL2, /(تقدّره هيئة تسوية الخلافات العمالية وفقًا للمادة \(77\)|assessed by the labor disputes commission under Article \(77\))/, "warn", step >= 3)}</p>
            <p>{t.paperL3}</p>
            <div className="mm-lines">
              <i />
              <i />
              <i style={{ width: "40%" }} />
            </div>
            <span className={`mm-scrawl hand ${step >= 3 ? "on" : ""}`} aria-hidden="true">
              {t.memoScrawl}
            </span>
            <div className="mm-sign">{lang === "ar" ? "وكيل المدعي" : "Plaintiff's counsel"}</div>
          </div>
          <div className={`mm-note ok ${step >= 2 ? "in" : ""}`} style={{ top: tops[0] }}>
            <Icon name="check" />
            {t.noteOk}
          </div>
          <div className={`mm-note warn ${step >= 3 ? "in" : ""}`} style={{ top: tops[1] }}>
            <Icon name="alert" />
            {t.noteWarn}
          </div>
        </div>
      </div>
    </section>
  );
}
