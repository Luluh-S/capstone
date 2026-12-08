"use client";
import { Fragment, useEffect, useLayoutEffect, useMemo, useState, type ReactNode } from "react";
import { useStore } from "@/lib/store";
import { useApp } from "./MueenApp";
import { useUI } from "./ui";
import { Icon } from "./Icons";
import { kind } from "@/lib/files";
import type { Message, OcrDoc, Source, ToolId } from "@/lib/types";

const TOOL_ICON: Record<ToolId, string> = { upload: "upload", ocr: "ocr", memo: "memo", laws: "scale", case: "files" };

export function UserMessage({ m }: { m: Message }) {
  const { s, t } = useStore();
  const app = useApp();
  const files = (m.files ?? []).map((id) => s.files.find((f) => f.id === id)).filter(Boolean);
  const toolLabel = m.tool ? ({ upload: t.t_upload, ocr: t.t_ocr, memo: t.t_memo, laws: t.t_laws, case: t.t_case } as const)[m.tool] : null;
  return (
    <div className="u">
      {toolLabel && (
        <span className="tag">
          <Icon name={TOOL_ICON[m.tool!]} />
          {toolLabel}
        </span>
      )}
      {!!files.length && (
        <div className="fchips">
          {files.map((f) => (
            <button key={f!.id} className="fchip" onClick={() => app.open({ kind: "preview", id: f!.id })} data-tip={t.preview}>
              <span className={`fic ${kind(f!.name, f!.type)}`}>{(f!.name.split(".").pop() || "").slice(0, 4).toUpperCase()}</span>
              <span>{f!.name}</span>
            </button>
          ))}
        </div>
      )}
      {m.text && <div className="bub" dir="auto">{m.text}</div>}
    </div>
  );
}

/* ---------- a tiny markdown reader: headings, bullets, numbers, **bold**, and [n] citations ---------- */
type Tok = { k: "w"; v: string; b?: boolean } | { k: "c"; n: number };
type Block = { k: "p" | "h" | "ul" | "ol"; items: Tok[][] };

function inline(line: string): Tok[] {
  const out: Tok[] = [];
  for (const part of line.split(/(\*\*[^*]+\*\*|\[\d+\])/)) {
    if (!part) continue;
    const c = part.match(/^\[(\d+)\]$/);
    if (c) out.push({ k: "c", n: +c[1] });
    else {
      const bold = /^\*\*[^*]+\*\*$/.test(part);
      (bold ? part.slice(2, -2) : part).split(/(\s+)/).forEach((w) => w && out.push({ k: "w", v: w, b: bold }));
    }
  }
  return out;
}

function parse(text: string): Block[] {
  const blocks: Block[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    let m;
    if ((m = line.match(/^#{1,4}\s+(.*)$/))) blocks.push({ k: "h", items: [inline(m[1])] });
    else if ((m = line.match(/^[-*•]\s+(.*)$/))) {
      const last = blocks[blocks.length - 1];
      if (last?.k === "ul") last.items.push(inline(m[1]));
      else blocks.push({ k: "ul", items: [inline(m[1])] });
    } else if ((m = line.match(/^\d+[.)-]\s+(.*)$/))) {
      const last = blocks[blocks.length - 1];
      if (last?.k === "ol") last.items.push(inline(m[1]));
      else blocks.push({ k: "ol", items: [inline(m[1])] });
    } else blocks.push({ k: "p", items: [inline(line)] });
  }
  return blocks;
}

const STEPS = ["st_rewrite", "st_search", "st_rank", "st_write"] as const;

function Steps() {
  const { t } = useStore();
  const [at, setAt] = useState(0);
  useEffect(() => {
    const times = [700, 1700, 2400];
    const ids = times.map((ms, i) => setTimeout(() => setAt(i + 1), ms));
    return () => ids.forEach(clearTimeout);
  }, []);
  return (
    <div className="steps" aria-label={t[STEPS[at]]}>
      {STEPS.slice(0, at + 1).map((k, i) => (
        <div key={k} className={`step ${i < at ? "done" : "run"}`}>
          <span className="dot">{i < at && <Icon name="check" />}</span>
          <span className="t">{t[k]}</span>
        </div>
      ))}
    </div>
  );
}

/** The text read from one scan: right-to-left, editable (machine reading needs correcting), with a copy button. */
function OcrText({ doc, onChange }: { doc: OcrDoc; onChange: (text: string) => void }) {
  const { t } = useStore();
  const [text, setText] = useState(doc.text);
  const [copied, setCopied] = useState(false);
  const [asRead, setAsRead] = useState(false); // look at the OCR's own text; the user's text is not touched meanwhile
  const shown = asRead ? doc.raw ?? text : text;
  // a correction is saved shortly after the last keystroke, and at once when the box is left
  useEffect(() => {
    if (text === doc.text) return;
    const id = setTimeout(() => onChange(text), 400);
    return () => clearTimeout(id);
  }, [text, doc.text]); // eslint-disable-line react-hooks/exhaustive-deps

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(shown);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked */
    }
  };

  return (
    <section className="ocr" aria-label={`${t.ocrTitle}: ${doc.name}`}>
      <header>
        <Icon name="ocr" />
        <b dir="auto">{doc.name}</b>
        <span>{t.ocrStats(doc.pages, doc.lines)}</span>
        {doc.unread > 0 && <span className="unread">{t.ocrUnread(doc.unread)}</span>}
        {doc.lines > 0 && (
          <button className={`ib ${copied ? "good" : ""}`} data-tip={copied ? t.copied : t.copy} aria-label={t.copy} onClick={copy}>
            <Icon name={copied ? "check" : "copy"} />
          </button>
        )}
      </header>
      {doc.raw !== undefined && (text !== doc.raw || !!doc.changes?.length) && (
        <div className="fixes">
          {!!doc.changes?.length && <span>{t.ocrFixed(doc.changes.length)}</span>}
          {doc.changes?.map((c, i) => (
            <span key={i} className="fix">
              <s>{c.from}</s> ← {c.to}
            </span>
          ))}
          <button type="button" className="btn o sm" aria-pressed={asRead} onClick={() => setAsRead(!asRead)}>
            {asRead ? t.ocrShowFixed : t.ocrShowRaw}
          </button>
        </div>
      )}
      {(doc.correction === "skipped" || doc.correction === "failed") && <p className="fixes">{t.ocrFixSkipped}</p>}
      {doc.lines > 0 ? (
        <textarea
          aria-label={t.ocrTitle}
          spellCheck={false}
          rows={Math.min(16, Math.max(3, shown.split("\n").length + 1))}
          value={shown}
          readOnly={asRead}
          onChange={(e) => setText(e.target.value)}
          onBlur={() => text !== doc.text && onChange(text)}
        />
      ) : (
        <p>{t.ocrEmpty}</p>
      )}
    </section>
  );
}

export function AssistantMessage({ m, chatId }: { m: Message; chatId: string }) {
  const { set, t } = useStore();
  const app = useApp();
  const ui = useUI();
  const blocks = useMemo(() => parse(m.text || ""), [m.text]);
  const total = useMemo(() => blocks.reduce((n, b) => n + b.items.reduce((a, it) => a + it.length, 0), 0), [blocks]);
  const streaming0 = app.freshIds.has(m.id);
  const [shown, setShown] = useState(streaming0 ? 0 : Infinity);
  const [hl, setHl] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);

  // reveal a freshly arrived answer word by word
  useLayoutEffect(() => {
    if (!app.freshIds.has(m.id) || m.pending) return;
    setShown(0);
    let n = 0,
      raf = 0,
      last = 0;
    const tick = (now: number) => {
      if (now - last > 16) {
        n += Math.max(1, Math.round(total / 140));
        last = now;
        setShown(n);
      }
      if (n < total) raf = requestAnimationFrame(tick);
      else {
        app.freshIds.delete(m.id);
        setShown(Infinity);
      }
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [m.id, m.pending, m.text]); // eslint-disable-line react-hooks/exhaustive-deps

  const done = shown >= total;
  const streaming = !done;

  let idx = 0;
  const renderToks = (toks: Tok[]): ReactNode[] =>
    toks.map((tk) => {
      const i = idx++;
      if (i >= shown) return null;
      const cls = streaming ? "w" : undefined;
      if (tk.k === "c")
        return (
          <Fragment key={i}>
            {" "}
            <button
              className={`cite ${cls ?? ""} ${hl === tk.n ? "hl" : ""}`}
              onMouseEnter={() => setHl(tk.n)}
              onMouseLeave={() => setHl(null)}
              onClick={() => openSource(tk.n)}
              aria-label={`${t.sources} ${tk.n}`}
            >
              {tk.n}
            </button>{" "}
          </Fragment>
        );
      const w = tk.b ? <strong key={i} className={cls}>{tk.v}</strong> : /^\s+$/.test(tk.v) ? tk.v : <span key={i} className={cls}>{tk.v}</span>;
      return typeof w === "string" ? <Fragment key={i}>{w}</Fragment> : w;
    });

  const openSource = (n: number) => {
    const src = m.sources?.find((x) => x.n === n) ?? m.sources?.[n - 1];
    if (src) app.showSource(src);
  };

  const copy = async () => {
    const plain = (m.text || "").replace(/\*\*/g, "");
    const refs = (m.sources ?? []).map((x) => `[${x.n}] ${x.law} - ${x.article} (${x.status})${x.url ? " " + x.url : ""}`).join("\n");
    try {
      await navigator.clipboard.writeText(refs ? `${plain}\n\n${t.sources}:\n${refs}` : plain);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked */
    }
  };

  const feedback = (v: "up" | "down") =>
    set((d) => {
      const msg = d.chats.find((c) => c.id === chatId)?.messages.find((x) => x.id === m.id);
      if (msg) msg.feedback = msg.feedback === v ? null : v;
    });

  const editOcr = (i: number, text: string) =>
    set((d) => {
      const doc = d.chats.find((c) => c.id === chatId)?.messages.find((x) => x.id === m.id)?.ocr?.[i];
      if (doc) doc.text = text;
    });

  return (
    <div className="a">
      <div className="mark">
        <img src="/logo.png" alt="" />
      </div>
      <div className="body">
        {!m.pending && !!m.ocr?.length && (
          <div className="ocrs">
            {m.ocr.map((doc, i) => (
              <OcrText key={i} doc={doc} onChange={(text) => editOcr(i, text)} />
            ))}
            <p className="ocrnote">
              <Icon name="info" />
              <span>
                {t.ocrNote}
                {m.ocr.some((doc) => doc.changes?.length) && ` ${t.ocrFixNote}`}
              </span>
            </p>
          </div>
        )}
        {!m.pending && m.sample && (
          <div className="trace" role="note">
            <Icon name="info" />
            {t.sampleNote}
          </div>
        )}
        {!m.pending && !m.error && !!m.warnings?.length && (
          <div className="warnbox" role="note">
            <Icon name="alert" />
            <ul>
              {m.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </div>
        )}
        {m.pending ? (
          app.ocrStep ? (
            <div className="steps" role="status">
              <div className="step run">
                <span className="dot" />
                <span className="t">
                  {app.ocrStep.words ? t.ocrChecking(app.ocrStep.name, app.ocrStep.word ?? 0, app.ocrStep.words) : t.ocrReading(app.ocrStep.name, app.ocrStep.page, app.ocrStep.pages)}
                </span>
              </div>
            </div>
          ) : (
            <Steps />
          )
        ) : m.error ? (
          <div className="err" role="alert">
            <Icon name="alert" />
            {m.ocrError ? t.ocrErr(m.ocrError.code, m.ocrError.limit) : t.errTitle}
            <button className="btn o sm" onClick={() => app.regenerate(chatId, m.id)}>
              <Icon name="redo" />
              {t.retry}
            </button>
          </div>
        ) : m.ocr && !m.text ? null : m.notFound && !m.sources?.length ? (
          <div className="nf">
            <Icon name="info" />
            <div>
              <b>{t.notFoundTitle}</b>
              <span>{t.notFoundHint}</span>
            </div>
          </div>
        ) : (
          <>
            {!!m.sources?.length && (
              <div className="trace">
                <Icon name="check" />
                {t.traced(m.sources.length, m.rewrites?.length ?? 0)}
              </div>
            )}
            <div className="ans">
              {blocks.map((b, bi) => {
                if (b.k === "h") return <h3 dir="auto" key={bi}>{renderToks(b.items[0])}</h3>;
                if (b.k === "p") return <p dir="auto" key={bi}>{renderToks(b.items[0])}</p>;
                const L = b.k === "ul" ? "ul" : "ol";
                return (
                  <L key={bi} dir="auto">
                    {b.items.map((it, ii) => {
                      const before = idx;
                      const kids = renderToks(it);
                      return before < shown ? <li dir="auto" key={ii}>{kids}</li> : null;
                    })}
                  </L>
                );
              })}
            </div>
            {done && !!m.sources?.length && (
              <div className="srcs">
                {m.sources.map((src, i) => (
                  <SourceCard key={src.n} src={src} i={i} hl={hl === src.n} onHover={setHl} onOpen={() => app.showSource(src)} />
                ))}
              </div>
            )}
            {done && (
              <div className="acts">
                <button className={`ib ${copied ? "good" : ""}`} data-tip={copied ? t.copied : t.copy} aria-label={t.copy} onClick={copy}>
                  <Icon name={copied ? "check" : "copy"} />
                </button>
                <button className="ib" data-tip={t.regenerate} aria-label={t.regenerate} onClick={() => app.regenerate(chatId, m.id)} disabled={app.busy}>
                  <Icon name="redo" />
                </button>
                <button className={`ib ${m.feedback === "up" ? "on" : ""}`} data-tip={t.good} aria-label={t.good} aria-pressed={m.feedback === "up"} onClick={(e) => (bump(e.currentTarget), feedback("up"), m.feedback !== "up" && ui.toast(t.good))}>
                  <Icon name="like" />
                </button>
                <button className={`ib ${m.feedback === "down" ? "on" : ""}`} data-tip={t.bad} aria-label={t.bad} aria-pressed={m.feedback === "down"} onClick={(e) => (bump(e.currentTarget), feedback("down"))}>
                  <Icon name="dislike" />
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

function bump(el: HTMLElement) {
  el.animate([{ transform: "scale(1)" }, { transform: "scale(1.28)" }, { transform: "scale(1)" }], { duration: 420, easing: "cubic-bezier(.3,1.6,.5,1)" });
}

export function statusClass(status: string) {
  if (/ملغ|لاغ|repeal|cancel/i.test(status)) return "bad";
  if (/معدل|amend/i.test(status)) return "mod";
  return "ok";
}

function SourceCard({ src, i, hl, onHover, onOpen }: { src: Source; i: number; hl: boolean; onHover: (n: number | null) => void; onOpen: () => void }) {
  const { t } = useStore();
  return (
    <button className={`src ${hl ? "hl" : ""}`} style={{ animationDelay: `${i * 0.07}s` }} onMouseEnter={() => onHover(src.n)} onMouseLeave={() => onHover(null)} onClick={onOpen}>
      <span className="h">
        <span className="num">{src.n}</span>
        {src.source === "MOJ" ? t.moj : src.source === "BOE" ? t.boe : src.source}
        {src.status && <span className={`badge ${statusClass(src.status)}`}>{src.status}</span>}
      </span>
      <b>
        {src.law}
        {src.article ? ` — ${src.article}` : ""}
      </b>
      {src.text && <span className="x">{src.text}</span>}
    </button>
  );
}
