"use client";
import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Icon } from "../Icons";
import { askRAG, RAG_URL } from "@/lib/api";
import type { RagResponse } from "@/lib/types";
import type { Block, DemoSource, LT, Scenario, Status } from "@/lib/landing-i18n";
import { handOff } from "./handoff";

/**
 * A replica of the Mu'een app.
 *  - On its own it plays real example questions end to end: typing → search stages → streamed answer → source drawer.
 *  - Click its ask bar and type: with a RAG server connected (NEXT_PUBLIC_RAG_URL) the real answer and sources
 *    are shown right here; without one the question is handed to the app, which answers in demo mode.
 */
type Phase = "type" | "think" | "write" | "source" | "hold";
type Live = Scenario & { pending?: boolean };

export default function LiveDemo({ t, lang }: { t: LT; lang: "ar" | "en" }) {
  const router = useRouter();
  const [live, setLive] = useState<Live | null>(null);
  const list: Live[] = useMemo(() => (live ? [...t.scenarios, live] : t.scenarios), [t.scenarios, live]);
  const [sc, setSc] = useState(0);
  const [run, setRun] = useState(0); // bump to restart
  const s = list[Math.min(sc, list.length - 1)];
  const isLive = !!live && sc === list.length - 1;
  const tokens = useMemo(() => tokenize(s.answer), [s]);
  const [phase, setPhase] = useState<Phase>("type");
  const [typed, setTyped] = useState(0);
  const [stage, setStage] = useState(0);
  const [words, setWords] = useState(0);
  const [openSrc, setOpenSrc] = useState<DemoSource | null>(null);
  const [visible, setVisible] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const box = useRef<HTMLDivElement>(null);
  const thread = useRef<HTMLDivElement>(null);
  const askRef = useRef<HTMLFormElement>(null);
  const reduced = useRef(false);
  const ctrl = useRef<AbortController | null>(null);

  useEffect(() => {
    reduced.current = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.25 });
    if (box.current) io.observe(box.current);
    return () => {
      io.disconnect();
      ctrl.current?.abort();
    };
  }, []);

  // reset when the scenario, language or run changes (a live question starts at the search stages)
  useEffect(() => {
    setOpenSrc(null);
    setWords(0);
    if (isLive) {
      setTyped(s.q.length);
      setStage(0);
      setPhase("think");
      return;
    }
    if (reduced.current) {
      setPhase("hold");
      setTyped(s.q.length);
      setStage(4);
      setWords(tokens.length);
      setOpenSrc(s.sources[0] ?? null);
      return;
    }
    setPhase("type");
    setTyped(0);
    setStage(0);
  }, [sc, run, lang]); // eslint-disable-line react-hooks/exhaustive-deps

  // the timeline (paused while the visitor is typing)
  useEffect(() => {
    if (!visible || editing || (reduced.current && !isLive)) return;
    let id = 0;
    const next = (fn: () => void, ms: number) => (id = window.setTimeout(fn, ms));
    if (phase === "type") {
      if (typed < s.q.length) next(() => setTyped((n) => n + 1), 28 + Math.random() * 38);
      else next(() => setPhase("think"), 450);
    } else if (phase === "think") {
      // a live question keeps cycling the stages until the server answers
      if (isLive && live?.pending) next(() => setStage((n) => (n + 1) % 4), 900);
      else if (stage < 4) next(() => setStage((n) => n + 1), stage === 0 ? 500 : 650);
      else next(() => setPhase("write"), 250);
    } else if (phase === "write") {
      if (words < tokens.length) next(() => setWords((n) => n + 1), tokens[words]?.cite ? 120 : 30 + Math.random() * 28);
      else next(() => (setPhase("source"), setOpenSrc(s.sources[0] ?? null)), 700);
    } else if (phase === "source") {
      next(() => setPhase("hold"), 5200);
    } else if (phase === "hold" && !isLive) {
      next(() => {
        setOpenSrc(null);
        next(() => setSc((n) => (n + 1) % t.scenarios.length), 600);
      }, 400);
    }
    return () => clearTimeout(id);
  }, [visible, editing, phase, typed, stage, words, tokens, s, isLive, live?.pending, t.scenarios.length]);

  // keep the newest words in view
  useEffect(() => {
    const el = thread.current;
    if (el && phase === "write") el.scrollTop = el.scrollHeight;
  }, [words, phase]);

  const ask = async (q: string) => {
    const question = q.trim();
    setEditing(false);
    setDraft("");
    if (!question) return;
    if (!RAG_URL) {
      // no server: let the app answer it (demo mode there), flying the ask bar across
      handOff(question, askRef.current);
      router.push("/chat/");
      return;
    }
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    const placeholder: Live = { tab: t.liveTab, q: question, trace: "", answer: [], sources: [], pending: true };
    setLive(placeholder);
    setSc(t.scenarios.length);
    setRun((r) => r + 1);
    try {
      const res = await askRAG({ question, tool: null, lang, case_id: null, history: [] }, [], c.signal);
      setLive(fromRag(res, question, t));
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      setLive({ ...placeholder, pending: false, answer: [{ p: t.liveError }] });
    }
  };

  const sent = phase !== "type";
  const pg = {
    type: (typed / Math.max(1, s.q.length)) * 0.3,
    think: 0.3 + (stage / 4) * 0.2,
    write: 0.5 + (words / Math.max(1, tokens.length)) * 0.35,
    source: 0.9,
    hold: 1,
  }[phase];
  const answering = phase === "write" || phase === "source" || phase === "hold";

  return (
    <div className="ld" ref={box}>
      <div className="ld-tabs" role="tablist">
        {list.map((x, i) => (
          <button
            key={x.tab + i}
            role="tab"
            aria-selected={i === sc}
            className={i === sc ? "on" : ""}
            style={i === sc ? ({ "--pg": pg } as React.CSSProperties) : undefined}
            onClick={() => (i === sc ? setRun((r) => r + 1) : setSc(i))}
          >
            {x.tab}
          </button>
        ))}
        <button className="ld-replay" onClick={() => setRun((r) => r + 1)} aria-label={t.replay}>
          <Icon name="redo" />
        </button>
      </div>

      <div className="ld-win">
        <aside className="ld-side">
          <div className="ld-brand">
            <img src="/logo.png" alt="" />
            <b>{t.brand}</b>
          </div>
          <div className="ld-it pri">
            <Icon name="compose" />
            {t.demoNew}
          </div>
          <div className="ld-sec">{t.demoCases}</div>
          <div className={`ld-it ${sc === 0 ? "on" : ""}`}>
            <Icon name="folder" />
            {t.demoCase1}
          </div>
          <div className={`ld-it ${sc === 1 ? "on" : ""}`}>
            <Icon name="folder" />
            {t.demoCase2}
          </div>
          <div className="ld-acct">
            <span className="ava">م</span>
            <i />
          </div>
        </aside>

        <div className="ld-main">
          <div className="ld-mist" aria-hidden="true" />
          <div className="ld-thread" ref={thread}>
            {!sent && (
              <div className="ld-hello">
                <img src="/logo.png" alt="" />
                <span>{lang === "ar" ? "كيف أقدر أساعدك؟" : "How can I help you?"}</span>
              </div>
            )}
            {sent && <div className="ld-u">{s.q}</div>}
            {sent && (
              <div className="ld-a">
                <img className="ld-av" src="/logo.png" alt="" />
                <div className="ld-a-body">
                  {!answering ? (
                    <div className="ld-stages">
                      {t.stages.map((st, i) => (
                        <div key={st} className={i < stage ? "done" : i === stage ? "now" : ""}>
                          <i>{i < stage && <Icon name="check" />}</i>
                          {st}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <>
                      {s.trace && (
                        <div className="ld-trace">
                          <Icon name="check" />
                          {s.trace}
                        </div>
                      )}
                      <Answer blocks={s.answer} tokens={tokens} shown={words} onCite={(n) => setOpenSrc(s.sources.find((x) => x.n === n) ?? null)} active={openSrc?.n} />
                      {words >= tokens.length && s.sources.length > 0 && (
                        <div className="ld-chips">
                          {s.sources.map((src) => (
                            <button key={src.n} className={`ld-chip ${openSrc?.n === src.n ? "on" : ""}`} onClick={() => setOpenSrc(src)}>
                              <b>{src.n}</b>
                              {src.law} · {src.art}
                              <span className={`ld-dot ${src.status}`} />
                            </button>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            )}
          </div>

          {editing ? (
            <form
              ref={askRef}
              className="ld-ask live"
              onSubmit={(e) => {
                e.preventDefault();
                ask(draft);
              }}
            >
              <Icon name="plus" />
              <input
                autoFocus
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onBlur={() => !draft.trim() && setEditing(false)}
                onKeyDown={(e) => e.key === "Escape" && setEditing(false)}
                placeholder={t.livePh}
                aria-label={t.livePh}
              />
              <button type="submit" className={`ld-send ${draft.trim() ? "on" : ""}`} aria-label={t.ctaAsk}>
                <Icon name="up" />
              </button>
            </form>
          ) : (
            <button type="button" className="ld-ask" onClick={() => setEditing(true)} aria-label={t.livePh}>
              <Icon name="plus" />
              <span className={typed && !sent ? "" : "ph"}>
                {!sent ? (typed ? s.q.slice(0, typed) : t.demoAskPh) : t.livePh}
                {!sent && typed > 0 && <b className="caret" />}
              </span>
              <i className={`ld-send ${typed && !sent ? "on" : ""}`}>
                <Icon name="up" />
              </i>
            </button>
          )}
        </div>

        <aside className={`ld-drawer ${openSrc ? "open" : ""}`} aria-hidden={!openSrc}>
          {openSrc && (
            <>
              <div className="ld-dr-head">
                <span className="ld-n">{openSrc.n}</span>
                <div>
                  <strong>{openSrc.law}</strong>
                  <small>{openSrc.art}</small>
                </div>
                <button onClick={() => setOpenSrc(null)} aria-label="close">
                  <Icon name="x" />
                </button>
              </div>
              <div className="ld-dr-meta">
                <span className={`ld-badge ${openSrc.status}`}>{t.st[openSrc.status]}</span>
                <span className="ld-boe">{openSrc.from ?? "BOE"}</span>
              </div>
              {openSrc.text && (
                <p className="ld-dr-text" dir="rtl">
                  {openSrc.text}
                </p>
              )}
              {openSrc.url && (
                <a className="ld-dr-link" href={openSrc.url} target="_blank" rel="noreferrer">
                  {t.demoOpen}
                  <Icon name="ext" />
                </a>
              )}
            </>
          )}
        </aside>
      </div>
    </div>
  );
}

/* ---- a real RAG response → the demo's scenario shape ---- */
const STATUS: Record<string, Status> = { سارية: "ok", ساري: "ok", معدلة: "amended", معدّلة: "amended", ملغاة: "repealed", ملغية: "repealed", ملغي: "repealed" };

function fromRag(res: RagResponse, q: string, t: LT): Live {
  const sources: DemoSource[] = res.sources.map((x) => ({
    n: x.n,
    law: x.law,
    art: x.article,
    status: STATUS[x.status.trim()] ?? "ok",
    text: x.text ?? "",
    url: x.url ?? "",
    from: x.source || undefined,
  }));
  if (res.not_found) return { tab: t.liveTab, q, trace: "", answer: [{ p: t.notFound }, { p: t.notFoundHint }], sources: [] };
  const blocks: Block[] = [];
  let list: string[] | null = null;
  for (const raw of res.answer.split("\n")) {
    const line = raw.replace(/\*\*/g, "").replace(/^#+\s*/, "").trim();
    if (!line) continue;
    const bullet = line.match(/^[-•*]\s+(.*)$/) ?? line.match(/^\d+[.)]\s+(.*)$/);
    if (bullet) {
      if (!list) blocks.push({ li: (list = []) });
      list.push(bullet[1]);
      continue;
    }
    list = null;
    const kv = line.match(/^([^:：\n]{2,16})\s*[:：]\s*(.+)$/);
    blocks.push(kv ? { k: kv[1], p: kv[2] } : { p: line });
  }
  return { tab: t.liveTab, q, trace: t.traceLive(sources.length), answer: blocks.length ? blocks : [{ p: res.answer }], sources };
}

/* ---- answer streaming ---- */
type Tok = { w?: string; cite?: number; block: number; item?: number };

function tokenize(blocks: Block[]): Tok[] {
  const out: Tok[] = [];
  const split = (text: string, block: number, item?: number) => {
    for (const part of text.split(/(\[\d+\])/)) {
      const m = part.match(/^\[(\d+)\]$/);
      if (m) out.push({ cite: +m[1], block, item });
      else for (const w of part.split(/(\s+)/).filter(Boolean)) out.push({ w, block, item });
    }
  };
  blocks.forEach((b, bi) => ("li" in b ? b.li.forEach((x, ii) => split(x, bi, ii)) : split(b.p, bi)));
  return out;
}

function Answer({ blocks, tokens, shown, onCite, active }: { blocks: Block[]; tokens: Tok[]; shown: number; onCite: (n: number) => void; active?: number }) {
  const vis = tokens.slice(0, shown);
  const render = (list: Tok[]) =>
    list.map((tk, i) =>
      tk.cite ? (
        <button key={i} className={`ld-cite ${active === tk.cite ? "on" : ""}`} onClick={() => onCite(tk.cite!)}>
          {tk.cite}
        </button>
      ) : (
        <Fragment key={i}>{tk.w}</Fragment>
      ),
    );
  return (
    <div className="ld-ans">
      {blocks.map((b, bi) => {
        const inBlock = vis.filter((x) => x.block === bi);
        if (!inBlock.length) return null;
        if ("li" in b)
          return (
            <ul key={bi}>
              {b.li.map((_, ii) => {
                const items = inBlock.filter((x) => x.item === ii);
                return items.length ? <li key={ii}>{render(items)}</li> : null;
              })}
            </ul>
          );
        return (
          <p key={bi}>
            {b.k && <b className="ld-k">{b.k}: </b>}
            {render(inBlock)}
          </p>
        );
      })}
    </div>
  );
}
