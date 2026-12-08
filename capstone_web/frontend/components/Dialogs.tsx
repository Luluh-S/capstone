"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useStore, uid } from "@/lib/store";
import { useApp, type DialogState } from "./MueenApp";
import { Dialog, useUI } from "./ui";
import { Icon } from "./Icons";
import { getBlob, kind, fmtSize } from "@/lib/files";

type Kind = NonNullable<DialogState>["kind"];
type Of<K extends Kind> = Extract<NonNullable<DialogState>, { kind: K }>;

/** The dialog state of one kind, kept while its exit animation plays. */
function useDialog<K extends Kind>(k: K) {
  const app = useApp();
  const cur = app.dialog?.kind === k ? (app.dialog as Of<K>) : null;
  const last = useRef<Of<K> | null>(cur);
  if (cur) last.current = cur;
  return { open: !!cur, d: cur ?? last.current, close: () => app.open(null) };
}

const EMAIL = /^\S+@\S+\.\S+$/;

function Field({ label, name, type = "text", value, onChange, error, auto, placeholder }: {
  label: string; name: string; type?: string; value: string; onChange: (v: string) => void; error?: string; auto?: string; placeholder?: string;
}) {
  return (
    <label className={`fld ${error ? "bad" : ""}`}>
      <span>{label}</span>
      <input name={name} type={type} value={value} placeholder={placeholder} autoComplete={auto} onChange={(e) => onChange(e.target.value)} aria-invalid={!!error} />
      {error && <i className="er">{error}</i>}
    </label>
  );
}

/* ---------------- welcome / sign in / sign up ---------------- */
export function AuthDialog() {
  const { s, set, t } = useStore();
  const { open, d, close } = useDialog("auth");
  const [step, setStep] = useState<"welcome" | "signin" | "signup">("welcome");
  const [f, setF] = useState({ name: "", email: "", pw: "" });
  const [err, setErr] = useState<Record<string, string>>({});
  useEffect(() => {
    if (open) {
      setStep(d?.step ?? "welcome");
      setF({ name: "", email: "", pw: "" });
      setErr({});
    }
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  // closing without choosing = continue as guest
  const dismiss = () => {
    if (!s.auth) set((x) => void (x.auth = { type: "guest" }));
    close();
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const er: Record<string, string> = {};
    if (!EMAIL.test(f.email)) er.email = t.needEmail;
    if (!f.pw) er.pw = t.needPw;
    else if (step === "signup" && f.pw.length < 8) er.pw = t.pwShort;
    setErr(er);
    if (Object.keys(er).length) return;
    // UI only: no account server yet, and the password is never stored
    set((x) => void (x.auth = { type: "user", email: f.email.trim(), name: f.name.trim() || undefined }));
    close();
  };

  return (
    <Dialog open={open} onClose={dismiss} className="auth" hideHeader title={t.welcomeTitle}>
      <div className="dlgB" style={{ position: "relative" }}>
        <button className="ib x" onClick={dismiss} aria-label={t.close} data-tip={t.close}>
          <Icon name="x" />
        </button>
        <img className="lgo" src="/logo.png" alt="" />
        {step === "welcome" ? (
          <div className="pane" key="w">
            <h2>{t.welcomeTitle}</h2>
            <p className="sub">{t.welcomeSub}</p>
            <div className="stack">
              <button className="btn p w" onClick={() => setStep("signin")}>{t.signin}</button>
              <button className="btn o w" onClick={() => setStep("signup")}>{t.signup}</button>
              <button className="btn w" style={{ color: "var(--ink2)" }} onClick={dismiss}>{t.guest}</button>
            </div>
          </div>
        ) : (
          <form className="pane" key={step} onSubmit={submit} noValidate>
            <h2 style={{ textAlign: "center" }}>{step === "signin" ? t.signin : t.signup}</h2>
            <p className="sub" style={{ textAlign: "center" }}>{t.welcomeSub}</p>
            {step === "signup" && <Field label={t.name} name="name" value={f.name} onChange={(v) => setF({ ...f, name: v })} auto="name" />}
            <Field label={t.email} name="email" type="email" value={f.email} onChange={(v) => setF({ ...f, email: v })} error={err.email} auto="email" />
            <Field label={t.password} name="pw" type="password" value={f.pw} onChange={(v) => setF({ ...f, pw: v })} error={err.pw} auto={step === "signin" ? "current-password" : "new-password"} />
            <button className="btn p w" style={{ marginTop: 6 }}>{step === "signin" ? t.signin : t.signup}</button>
            <div className="switch" style={{ textAlign: "center" }}>
              {step === "signin" ? t.noAccount : t.haveAccount}{" "}
              <button type="button" onClick={() => setStep(step === "signin" ? "signup" : "signin")}>{step === "signin" ? t.signup : t.signin}</button>
              {" · "}
              <button type="button" onClick={() => setStep("welcome")}>{t.back}</button>
            </div>
          </form>
        )}
      </div>
    </Dialog>
  );
}

/* ---------------- settings ---------------- */
export function SettingsDialog() {
  const { s, set, t } = useStore();
  const app = useApp();
  const ui = useUI();
  const { open, d, close } = useDialog("settings");
  const [tab, setTab] = useState<"general" | "account" | "data">("general");
  const [prof, setProf] = useState({ name: "", email: "" });
  const [pw, setPw] = useState({ cur: "", nw: "", cf: "" });
  const [err, setErr] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!open) return;
    setTab(d?.tab ?? "general");
    const a = s.auth?.type === "user" ? s.auth : null;
    setProf({ name: a?.name ?? "", email: a?.email ?? "" });
    setPw({ cur: "", nw: "", cf: "" });
    setErr({});
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const user = s.auth?.type === "user" ? s.auth : null;
  const tabs: ["general" | "account" | "data", string][] = [
    ["general", "gear"],
    ["account", "user"],
    ["data", "db"],
  ];

  const saveProfile = (e: FormEvent) => {
    e.preventDefault();
    if (!EMAIL.test(prof.email)) return setErr({ email: t.needEmail });
    setErr({});
    set((x) => void (x.auth = { type: "user", email: prof.email.trim(), name: prof.name.trim() || undefined }));
    ui.toast(t.savedCh);
  };
  const savePw = (e: FormEvent) => {
    e.preventDefault();
    const er: Record<string, string> = {};
    if (!pw.cur) er.cur = t.needPw;
    else if (pw.nw.length < 8) er.nw = t.pwShort;
    else if (pw.nw !== pw.cf) er.cf = t.pwMismatch;
    setErr(er);
    if (Object.keys(er).length) return;
    // UI only: sent to the account server once there is one; nothing is stored here
    setPw({ cur: "", nw: "", cf: "" });
    ui.toast(t.pwUpdated);
  };

  return (
    <Dialog open={open} onClose={close} title={t.settings} className="set">
      <div className="setB">
        <nav className="setN" role="tablist">
          {tabs.map(([k, i]) => (
            <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>
              <Icon name={i} />
              {t[k]}
            </button>
          ))}
        </nav>
        <div className="setC">
          <div key={tab}>
            {tab === "general" && (
              <div className="sr">
                <div>
                  <b>{t.language}</b>
                  <small>{t.languageS}</small>
                </div>
                <div className="seg" role="radiogroup">
                  <span className="pill" style={{ insetInlineStart: s.lang === "ar" ? 3 : 79, width: 76 }} />
                  {(["ar", "en"] as const).map((l) => (
                    <button key={l} role="radio" aria-checked={s.lang === l} className={s.lang === l ? "on" : ""} style={{ width: 76 }} onClick={() => set((x) => void (x.lang = l))}>
                      {l === "ar" ? "العربية" : "English"}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {tab === "account" &&
              (!user ? (
                <div className="gcard">
                  <Icon name="user" />
                  <b>{t.guestAcct}</b>
                  <span>{t.signInToManage}</span>
                  <button className="btn p" onClick={() => app.open({ kind: "auth", step: "signin" })}>{t.signin}</button>
                </div>
              ) : (
                <>
                  <div className="who">
                    <span className="ava">{(user.name || user.email)[0].toUpperCase()}</span>
                    <div>
                      <b>{user.name || user.email.split("@")[0]}</b>
                      <small>{user.email}</small>
                    </div>
                  </div>
                  <form className="sg" onSubmit={saveProfile} noValidate>
                    <h3>{t.profile}</h3>
                    <div className="two">
                      <Field label={t.name} name="name" value={prof.name} onChange={(v) => setProf({ ...prof, name: v })} auto="name" />
                      <Field label={t.email} name="email" type="email" value={prof.email} onChange={(v) => setProf({ ...prof, email: v })} error={err.email} auto="email" />
                    </div>
                    <div className="acts2"><button className="btn p sm">{t.saveCh}</button></div>
                  </form>
                  <form className="sg" onSubmit={savePw} noValidate>
                    <h3>{t.changePw}</h3>
                    <Field label={t.currentPw} name="cur" type="password" value={pw.cur} onChange={(v) => setPw({ ...pw, cur: v })} error={err.cur} auto="current-password" />
                    <div className="two">
                      <Field label={t.newPw} name="nw" type="password" value={pw.nw} onChange={(v) => setPw({ ...pw, nw: v })} error={err.nw} auto="new-password" placeholder={t.pwShort} />
                      <Field label={t.confirmPw} name="cf" type="password" value={pw.cf} onChange={(v) => setPw({ ...pw, cf: v })} error={err.cf} auto="new-password" />
                    </div>
                    <div className="acts2"><button className="btn p sm">{t.updatePw}</button></div>
                  </form>
                  <div className="sr">
                    <div>
                      <b>{t.signout}</b>
                      <small>{t.sessionsS}</small>
                    </div>
                    <button className="btn o sm" onClick={() => (set((x) => void (x.auth = null)), close())}>{t.signout}</button>
                  </div>
                  <div className="sr">
                    <div>
                      <b>{t.deleteAcct}</b>
                      <small>{t.deleteAcctS}</small>
                    </div>
                    <button
                      className="btn dgo sm"
                      onClick={async () => {
                        if (!(await ui.confirm({ title: t.deleteAcct, body: t.deleteAcctP }))) return;
                        await app.wipe(true);
                        close();
                      }}
                    >
                      {t.deleteAcct}
                    </button>
                  </div>
                </>
              ))}
            {tab === "data" && (
              <div className="sr">
                <div>
                  <b>{t.delAll}</b>
                  <small>{t.delAllS}</small>
                </div>
                <button
                  className="btn dgo sm"
                  onClick={async () => {
                    if (!(await ui.confirm({ title: t.delAll, body: t.delAllP }))) return;
                    await app.wipe(false);
                  }}
                >
                  {t.del}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </Dialog>
  );
}

/* ---------------- new / rename case ---------------- */
export function CaseDialog() {
  const { s, set, t } = useStore();
  const app = useApp();
  const { open, d, close } = useDialog("case");
  const [name, setName] = useState("");
  const [num, setNum] = useState("");
  const [err, setErr] = useState("");
  const existing = d?.id ? s.cases.find((c) => c.id === d.id) : undefined;
  useEffect(() => {
    if (!open) return;
    setName(existing?.name ?? "");
    setNum(existing?.number ?? "");
    setErr("");
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return setErr(t.caseName);
    if (existing) {
      set((x) => {
        const c = x.cases.find((c) => c.id === existing.id);
        if (c) Object.assign(c, { name: name.trim(), number: num.trim() || undefined });
      });
      return close();
    }
    const id = uid();
    set((x) => {
      x.cases.unshift({ id, name: name.trim(), number: num.trim() || undefined, createdAt: Date.now() });
      x.openCases[id] = true;
    });
    close();
    if (d?.then) d.then(id);
    else app.startNew(id);
  };

  return (
    <Dialog open={open} onClose={close} title={existing ? t.rename : t.newCase}>
      <form onSubmit={submit} noValidate>
        <div className="dlgB">
          <Field label={t.caseName} name="case" value={name} onChange={setName} placeholder={t.caseNamePh} error={err} />
          <Field label={t.caseNumber} name="num" value={num} onChange={setNum} />
        </div>
        <div className="dlgF">
          <button type="button" className="btn o" onClick={close}>{t.cancel}</button>
          <button className="btn p">{existing ? t.save : t.create}</button>
        </div>
      </form>
    </Dialog>
  );
}

/* ---------------- rename chat ---------------- */
export function RenameDialog() {
  const { s, set, t } = useStore();
  const { open, d, close } = useDialog("renameChat");
  const [v, setV] = useState("");
  useEffect(() => {
    if (open) setV(s.chats.find((c) => c.id === d?.id)?.title ?? "");
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Dialog open={open} onClose={close} title={t.rename}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!v.trim()) return;
          set((x) => {
            const c = x.chats.find((c) => c.id === d?.id);
            if (c) c.title = v.trim();
          });
          close();
        }}
      >
        <div className="dlgB">
          <Field label={t.rename} name="title" value={v} onChange={setV} />
        </div>
        <div className="dlgF">
          <button type="button" className="btn o" onClick={close}>{t.cancel}</button>
          <button className="btn p">{t.save}</button>
        </div>
      </form>
    </Dialog>
  );
}

/* ---------------- move chat to a case ---------------- */
export function MoveDialog() {
  const { s, set, t } = useStore();
  const app = useApp();
  const { open, d, close } = useDialog("move");
  const chat = s.chats.find((c) => c.id === d?.id);
  const move = (caseId: string | null) => {
    set((x) => {
      const c = x.chats.find((c) => c.id === d?.id);
      if (!c) return;
      c.caseId = caseId;
      x.files.forEach((f) => f.chatId === c.id && (f.caseId = caseId));
      if (caseId) x.openCases[caseId] = true;
    });
    close();
  };
  return (
    <Dialog open={open} onClose={close} title={t.moveTo}>
      <div className="dlgB" style={{ display: "flex", flexDirection: "column", gap: 2 }}>
        <button className={`it ${!chat?.caseId ? "row on" : "row"}`} onClick={() => move(null)}>
          <Icon name="msg" />
          <span className="lbl">{t.noCase}</span>
          {!chat?.caseId && <Icon name="check" />}
        </button>
        {s.cases.map((c) => (
          <button key={c.id} className={`it row ${chat?.caseId === c.id ? "on" : ""}`} onClick={() => move(c.id)}>
            <Icon name="folder" />
            <span className="lbl">{c.name}</span>
            {chat?.caseId === c.id && <Icon name="check" />}
          </button>
        ))}
        <button className="it row pri" onClick={() => app.open({ kind: "case", then: (id) => move(id) })}>
          <Icon name="folderPlus" />
          <span className="lbl">{t.newCase}</span>
        </button>
      </div>
    </Dialog>
  );
}

/* ---------------- file preview ---------------- */
export function PreviewDialog() {
  const { s, t } = useStore();
  const app = useApp();
  const { open, d, close } = useDialog("preview");
  const meta = s.files.find((f) => f.id === d?.id);
  const [url, setUrl] = useState<string | null>(null);
  const [txt, setTxt] = useState<string | null>(null);
  useEffect(() => {
    if (!open || !meta) return;
    let u: string | null = null;
    let live = true;
    getBlob(meta.id).then(async (b) => {
      if (!b || !live) return;
      if (kind(meta.name, meta.type) === "txt") setTxt(await b.text());
      else {
        u = URL.createObjectURL(b);
        setUrl(u);
      }
    });
    return () => {
      live = false;
      if (u) URL.revokeObjectURL(u);
      setUrl(null);
      setTxt(null);
    };
  }, [open, meta?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const k = meta ? kind(meta.name, meta.type) : "other";
  return (
    <Dialog
      open={open}
      onClose={close}
      className="pv"
      title={
        <>
          {meta?.name} <span className="meta">· {meta ? fmtSize(meta.size) : ""}</span>
        </>
      }
    >
      <div className="pvB">
        {k === "pdf" && url && <iframe src={url} title={meta?.name} />}
        {k === "img" && url && <img src={url} alt={meta?.name} />}
        {k === "txt" && txt !== null && <pre>{txt}</pre>}
        {(k === "doc" || k === "other") && (
          <div className="empty">
            <Icon name="files" />
            {t.noPreview}
            <button className="btn p sm" onClick={() => meta && app.download(meta.id)}>
              <Icon name="down" />
              {t.download}
            </button>
          </div>
        )}
      </div>
    </Dialog>
  );
}
