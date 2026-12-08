"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiError, DEMO, changePassword, resendConfirmation, saveName, sendPasswordReset, signIn, signUp, tokenUser } from "@/lib/api";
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
type AuthStep = "welcome" | "signin" | "signup" | "check" | "forgot" | "sent" | "newpw";

export function AuthDialog() {
  const { s, set, t } = useStore();
  const ui = useUI();
  const { open, d, close } = useDialog("auth");
  const [step, setStep] = useState<AuthStep>("welcome");
  const [f, setF] = useState({ name: "", email: "", pw: "", pw2: "" });
  const [err, setErr] = useState<Record<string, string>>({});
  const [unconfirmed, setUnconfirmed] = useState(false); // sign in refused: email not confirmed yet
  const [cooldown, setCooldown] = useState(0); // seconds before the email can be sent again
  const formRef = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (open) {
      setStep(d?.step ?? "welcome");
      setF({ name: "", email: "", pw: "", pw2: "" });
      setErr({});
      setUnconfirmed(false);
    }
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (cooldown <= 0) return;
    const id = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(id);
  }, [cooldown]);
  // the confirmation link was opened in another tab: this tab is signed in too now, nothing left to do here
  const signedIn = s.auth?.type === "user";
  useEffect(() => {
    if (open && signedIn && (step === "check" || step === "sent")) {
      close();
      ui.toast(t.confirmed);
    }
  }, [signedIn]); // eslint-disable-line react-hooks/exhaustive-deps
  // moving between steps: put the cursor in the first empty box
  useEffect(() => {
    if (!open || !["signin", "signup", "forgot", "newpw"].includes(step)) return;
    const id = setTimeout(() => {
      const boxes = [...(formRef.current?.querySelectorAll<HTMLInputElement>("input") ?? [])];
      (boxes.find((b) => !b.value) ?? boxes[0])?.focus();
    }, 80);
    return () => clearTimeout(id);
  }, [step, open]);
  const go = (next: AuthStep) => {
    setErr({});
    setUnconfirmed(false);
    setF((x) => ({ ...x, pw: "", pw2: "" }));
    setStep(next);
  };

  // closing without choosing = continue as guest
  const dismiss = () => {
    if (!s.auth) set((x) => void (x.auth = { type: "guest" }));
    close();
  };

  const errorText = (error: unknown) => {
    const msg = error instanceof ApiError ? error.message : "";
    const status = error instanceof ApiError ? error.status : undefined;
    return msg === "network" ? t.netErr
      : status === 429 || /rate limit|too many|seconds/i.test(msg) ? t.tooMany
      : /confirm/i.test(msg) ? t.notConfirmed
      : status === 409 || /already registered|already exists/i.test(msg) ? t.alreadyUser
      : /invalid login/i.test(msg) ? t.authFailed
      : status === 403 ? t.wrongPw
      : /different from the old|same password/i.test(msg) ? t.samePw
      : status && status >= 500 ? t.errServer
      : msg || t.authFailed;
  };

  const [busy, setBusy] = useState(false);
  const resend = async () => {
    if (cooldown > 0 || busy) return;
    setBusy(true);
    try {
      await resendConfirmation(f.email.trim());
      setCooldown(60);
      setErr({});
      ui.toast(t.resent);
    } catch (error) {
      setErr({ form: errorText(error) });
    } finally {
      setBusy(false);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const er: Record<string, string> = {};
    if (step !== "newpw" && !EMAIL.test(f.email.trim())) er.email = t.needEmail;
    if (step === "signin" && !f.pw) er.pw = t.needPw;
    if (step === "signup" || step === "newpw") {
      if (f.pw.length < 8) er.pw = t.pwShort;
      else if (step === "newpw" && f.pw !== f.pw2) er.pw2 = t.pwMismatch;
    }
    setErr(er);
    setUnconfirmed(false);
    if (Object.keys(er).length || busy) return;
    const email = f.email.trim();
    const name = f.name.trim() || undefined;
    if (DEMO) {
      // no backend connected: the account stays in this browser, and the password is never stored
      if (step === "signin" || step === "signup") set((x) => void (x.auth = { type: "user", email, name }));
      return close();
    }
    setBusy(true);
    try {
      if (step === "forgot") {
        await sendPasswordReset(email);
        setCooldown(60);
        return go("sent");
      }
      if (step === "newpw") {
        const token = s.auth?.type === "user" ? s.auth.token : undefined;
        if (!token) return go("forgot");
        await changePassword(token, f.pw);
        ui.toast(t.pwUpdated);
        return close();
      }
      const res = step === "signup" ? await signUp(email, f.pw, f.name.trim()) : await signIn(email, f.pw);
      if ("confirm_email" in res) {
        setCooldown(60);
        go("check"); // Supabase emailed a confirmation link: the link signs them in
        return;
      }
      const who = tokenUser(res.access_token);
      set((x) => void (x.auth = { type: "user", email, name: name || who.name, token: res.access_token, refresh: res.refresh_token, stashGuest: x.auth?.type !== "user" }));
      close();
    } catch (error) {
      const msg = error instanceof ApiError ? error.message : "";
      setUnconfirmed(step === "signin" && /confirm/i.test(msg));
      setErr({ form: errorText(error) });
    } finally {
      setBusy(false);
    }
  };
  const again = cooldown > 0 ? `${t.resend} (${cooldown})` : t.resend;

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
            <p className="sub">{d?.why === "ask" ? t.askNeedsLogin : t.welcomeSub}</p>
            <div className="stack">
              <button className="btn p w" onClick={() => go("signin")}>{t.signin}</button>
              <button className="btn o w" onClick={() => go("signup")}>{t.signup}</button>
              <button className="btn w" style={{ color: "var(--ink2)" }} onClick={dismiss}>{t.guest}</button>
            </div>
          </div>
        ) : step === "check" || step === "sent" ? (
          <div className="pane" key={step} style={{ textAlign: "center" }}>
            <h2>{t.checkTitle}</h2>
            <p className="sub">
              {step === "check" ? t.checkSub : t.resetSub} <b dir="ltr">{f.email}</b>
            </p>
            <p className="sub">{step === "check" ? t.checkHint : t.resetHint}</p>
            {err.form && <i className="er" role="alert" style={{ display: "block", textAlign: "center" }}>{err.form}</i>}
            <div className="stack">
              {step === "check" ? (
                <button className="btn o w" disabled={busy || cooldown > 0} onClick={resend}>{again}</button>
              ) : (
                <button className="btn o w" disabled={busy || cooldown > 0} onClick={() => go("forgot")}>{again}</button>
              )}
              <button className="btn w" style={{ color: "var(--ink2)" }} onClick={() => go("signin")}>{t.toSignin}</button>
              {step === "check" && <button className="btn w" style={{ color: "var(--ink2)" }} onClick={() => go("signup")}>{t.checkWrong}</button>}
            </div>
          </div>
        ) : (
          <form className="pane" key={step} ref={formRef} onSubmit={submit} noValidate>
            <h2 style={{ textAlign: "center" }}>
              {step === "signin" ? t.signin : step === "signup" ? t.signup : step === "forgot" ? t.forgotTitle : t.newPwTitle}
            </h2>
            <p className="sub" style={{ textAlign: "center" }}>
              {step === "forgot" ? t.forgotSub
                : step === "newpw" ? t.newPwSub
                : d?.why === "expired" ? t.expiredLogin : d?.why === "ask" ? t.askNeedsLogin : t.welcomeSub}
            </p>
            {step === "signup" && <Field label={t.name} name="name" value={f.name} onChange={(v) => setF({ ...f, name: v })} auto="name" />}
            {step !== "newpw" && (
              <Field label={t.email} name="email" type="email" value={f.email} onChange={(v) => setF({ ...f, email: v })} error={err.email} auto="email" />
            )}
            {step !== "forgot" && (
              <Field label={step === "newpw" ? t.newPw : t.password} name="pw" type="password" value={f.pw} onChange={(v) => setF({ ...f, pw: v })} error={err.pw}
                auto={step === "signin" ? "current-password" : "new-password"} placeholder={step === "signin" ? undefined : t.pwShort} />
            )}
            {step === "newpw" && (
              <Field label={t.confirmPw} name="pw2" type="password" value={f.pw2} onChange={(v) => setF({ ...f, pw2: v })} error={err.pw2} auto="new-password" />
            )}
            {step === "signin" && (
              <div className="switch" style={{ textAlign: "end", marginTop: -4 }}>
                <button type="button" onClick={() => go("forgot")}>{t.forgot}</button>
              </div>
            )}
            {err.form && <i className="er" role="alert" style={{ display: "block", textAlign: "center" }}>{err.form}</i>}
            {unconfirmed && (
              <button type="button" className="btn o w" disabled={busy || cooldown > 0} onClick={resend}>{again}</button>
            )}
            <button className="btn p w" style={{ marginTop: 6 }} disabled={busy} aria-busy={busy}>
              {busy ? t.wait : step === "signin" ? t.signin : step === "signup" ? t.signup : step === "forgot" ? t.sendLink : t.savePw}
            </button>
            {step !== "newpw" && (
              <div className="switch" style={{ textAlign: "center" }}>
                {step === "signup" ? t.haveAccount : step === "signin" ? t.noAccount : ""}{" "}
                {step !== "forgot" && (
                  <>
                    <button type="button" onClick={() => go(step === "signin" ? "signup" : "signin")}>{step === "signin" ? t.signup : t.signin}</button>
                    {" · "}
                  </>
                )}
                <button type="button" onClick={() => go(step === "forgot" ? "signin" : "welcome")}>{t.back}</button>
              </div>
            )}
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

  const [saving, setSaving] = useState<"" | "name" | "pw">("");
  const failText = (e: unknown) => {
    const status = e instanceof ApiError ? e.status : undefined;
    const msg = e instanceof ApiError ? e.message : "";
    return msg === "network" ? t.netErr
      : status === 403 ? t.wrongPw
      : status === 429 ? t.tooMany
      : /different from the old|same password/i.test(msg) ? t.samePw
      : t.errServer;
  };
  const saveProfile = async (e: FormEvent) => {
    e.preventDefault();
    const name = prof.name.trim();
    if (!name) return setErr({ name: t.needName });
    setErr({});
    if (!DEMO) {
      setSaving("name");
      try {
        await app.account.withToken((tk) => saveName(tk, name));
      } catch (error) {
        return setErr({ name: failText(error) });
      } finally {
        setSaving("");
      }
    }
    set((x) => void (x.auth?.type === "user" && (x.auth.name = name)));
    ui.toast(t.savedCh);
  };
  const savePw = async (e: FormEvent) => {
    e.preventDefault();
    const er: Record<string, string> = {};
    if (!pw.cur) er.cur = t.needPw;
    else if (pw.nw.length < 8) er.nw = t.pwShort;
    else if (pw.nw !== pw.cf) er.cf = t.pwMismatch;
    setErr(er);
    if (Object.keys(er).length) return;
    if (!DEMO) {
      setSaving("pw");
      try {
        await app.account.withToken((tk) => changePassword(tk, pw.nw, pw.cur));
      } catch (error) {
        const text = failText(error);
        return setErr(text === t.wrongPw ? { cur: text } : { nw: text });
      } finally {
        setSaving("");
      }
    }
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
                      <Field label={t.name} name="name" value={prof.name} onChange={(v) => setProf({ ...prof, name: v })} error={err.name} auto="name" />
                      <label className="fld">
                        <span>{t.email}</span>
                        <input name="email" type="email" value={prof.email} readOnly disabled dir="ltr" title={t.emailFixed} />
                      </label>
                    </div>
                    <div className="acts2"><button className="btn p sm" disabled={saving === "name"}>{saving === "name" ? t.wait : t.saveCh}</button></div>
                  </form>
                  <form className="sg" onSubmit={savePw} noValidate>
                    <h3>{t.changePw}</h3>
                    <Field label={t.currentPw} name="cur" type="password" value={pw.cur} onChange={(v) => setPw({ ...pw, cur: v })} error={err.cur} auto="current-password" />
                    <div className="two">
                      <Field label={t.newPw} name="nw" type="password" value={pw.nw} onChange={(v) => setPw({ ...pw, nw: v })} error={err.nw} auto="new-password" placeholder={t.pwShort} />
                      <Field label={t.confirmPw} name="cf" type="password" value={pw.cf} onChange={(v) => setPw({ ...pw, cf: v })} error={err.cf} auto="new-password" />
                    </div>
                    <div className="acts2"><button className="btn p sm" disabled={saving === "pw"}>{saving === "pw" ? t.wait : t.updatePw}</button></div>
                  </form>
                  <div className="sr">
                    <div>
                      <b>{t.signout}</b>
                      <small>{t.sessionsS}</small>
                    </div>
                    <button className="btn o sm" onClick={() => (app.logout(), close())}>{t.signout}</button>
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
      app.account.saveCase(existing.id, name.trim(), num.trim(), !!existing.synced);
      return close();
    }
    const id = uid();
    set((x) => {
      x.cases.unshift({ id, name: name.trim(), number: num.trim() || undefined, createdAt: Date.now() });
      x.openCases[id] = true;
    });
    app.account.saveCase(id, name.trim(), num.trim(), false);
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
  const app = useApp();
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
          const chat = s.chats.find((c) => c.id === d?.id);
          set((x) => {
            const c = x.chats.find((c) => c.id === d?.id);
            if (c) c.title = v.trim();
          });
          if (chat) app.account.saveChat(chat.id, { title: v.trim() }, !!chat.synced);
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
    if (chat) app.account.saveChat(chat.id, { case_id: caseId }, !!chat.synced);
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
