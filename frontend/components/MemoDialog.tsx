"use client";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ApiError, DEMO, draftMemo, memoTypes, type MemoDraft, type MemoType } from "@/lib/api";
import { useStore } from "@/lib/store";
import { useApp } from "./MueenApp";
import { Dialog, useUI } from "./ui";

/** Who files the memo and who it is against, by memo type (editable in the form). */
const ROLES: Record<string, [string, string]> = {
  statement_of_claim: ["المدعي", "المدعى عليه"],
  defense_memo: ["المدعى عليه", "المدعي"],
  appeal: ["المعترض", "المعترض ضده"],
  cassation: ["المعترض", "المعترض ضده"],
  criminal_appeal: ["المعترض", "المعترض ضده"],
  criminal_cassation: ["المعترض", "المعترض ضده"],
  appeal_reply: ["المستأنف ضده", "المستأنف"],
  cassation_reply: ["المعترض ضده", "المعترض"],
  review_petition: ["الملتمس", "الملتمس ضده"],
  intervention: ["المتدخل", "المدعي"],
  legal_opinion: ["الموكل", "الطرف الآخر"],
  legal_notice: ["المنذِر", "المنذَر إليه"],
};
const rolesOf = (key: string): [string, string] => ROLES[key] ?? ["المدعي", "المدعى عليه"];

/** Arabic or Persian digits become 0-9, then only digits (and "/" when allowed) are kept. */
const toDigits = (v: string, slash = false) =>
  v.replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660)).replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x6f0))
    .replace(slash ? /[^0-9/]/g : /[^0-9]/g, "");
const ID_RE = /^\d{10}$/;                       // national ID, iqama or commercial register: 10 digits
const HIJRI_RE = /^(1[34]\d\d)\/(0?[1-9]|1[0-2])\/(0?[1-9]|[12]\d|30)$/;
const NAME_RE = /^[^0-9٠-٩<>{}[\]@#$%^*=+|\\~`]+$/;   // a name has no digits or symbols

function In({ label, value, onChange, type = "text", error, wide, placeholder, max = 200, numeric, max_date }: {
  label: string; value: string; onChange: (v: string) => void; type?: string; error?: string; wide?: boolean; placeholder?: string;
  max?: number; numeric?: boolean; max_date?: string;
}) {
  return (
    <label className={`fld ${error ? "bad" : ""} ${wide ? "wide" : ""}`}>
      <span>{label}</span>
      <input type={type} value={value} placeholder={placeholder} maxLength={max} max={max_date} aria-invalid={!!error}
        inputMode={numeric ? "numeric" : undefined} dir={numeric ? "ltr" : undefined} onChange={(e) => onChange(e.target.value)} />
      {error && <i className="er">{error}</i>}
    </label>
  );
}

function Area({ label, value, onChange, placeholder, error, max }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string; error?: string; max: number }) {
  return (
    <label className={`fld wide ${error ? "bad" : ""}`}>
      <span>{label}</span>
      <textarea rows={5} value={value} placeholder={placeholder} maxLength={max} aria-invalid={!!error} onChange={(e) => onChange(e.target.value)} />
      <small className="cnt">{value.length} / {max}</small>
      {error && <i className="er">{error}</i>}
    </label>
  );
}

const Group = ({ title, children }: { title: string; children: ReactNode }) => (
  <fieldset className="mg">
    <legend>{title}</legend>
    <div className="mgrid">{children}</div>
  </fieldset>
);

const FILES = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
} as const;

function download(d: MemoDraft, kind: keyof typeof FILES) {
  const bytes = Uint8Array.from(atob(d[kind]), (c) => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], { type: FILES[kind] }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${d.name}.${kind}`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function MemoDialog() {
  const { s, t } = useStore();
  const app = useApp();
  const ui = useUI();
  const open = app.dialog?.kind === "memo";
  const close = () => app.open(null);
  const token = s.auth?.type === "user" ? s.auth.token : "";

  const [types, setTypes] = useState<MemoType[]>([]);
  const [key, setKey] = useState("appeal");
  const [f, setF] = useState({
    court: "", case_number: "", usRole: "", usName: "", usId: "", usAgent: "", themRole: "", themName: "", themId: "",
    jNo: "", jDate: "", jCourt: "", joinder: "", delivered: "", commercial: false, facts: "", points: "", lawyer: "",
  });
  const [err, setErr] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState<MemoDraft | null>(null);
  const loaded = useRef(false);

  const up = (k: keyof typeof f) => (v: string | boolean) => {
    setF((x) => ({ ...x, [k]: v }));
    setErr((e) => (e[k] ? { ...e, [k]: "" } : e));
  };
  const num = (k: keyof typeof f, slash = false) => (v: string | boolean) => up(k)(toDigits(String(v), slash));
  const today = new Date().toISOString().slice(0, 10);
  const type = types.find((x) => x.key === key);

  useEffect(() => {
    if (!open || loaded.current || DEMO) return;
    memoTypes(token)
      .then((list) => {
        loaded.current = true;
        setTypes(list);
      })
      .catch(() => ui.toast(t.m_failed));
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  // a new memo type brings its usual roles, unless the lawyer changed them
  useEffect(() => {
    const [us, them] = rolesOf(key);
    setF((x) => ({ ...x, usRole: us, themRole: them }));
  }, [key]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (DEMO) return ui.toast(t.m_demo);
    const bad: Record<string, string> = {};
    if (!f.usName.trim()) bad.usName = t.m_nameNeeded;
    for (const k of ["usName", "themName", "usAgent", "lawyer", "joinder"] as const)
      if (f[k].trim() && !NAME_RE.test(f[k].trim())) bad[k] = t.m_badName;
    for (const k of ["usRole", "themRole"] as const) if (!f[k].trim()) bad[k] = t.m_roleNeeded;
    for (const k of ["usId", "themId"] as const) if (f[k] && !ID_RE.test(f[k])) bad[k] = t.m_badId;
    if (f.themId && !f.themName.trim()) bad.themName = t.m_nameNeeded;
    if (type?.judgment && f.jDate && !HIJRI_RE.test(f.jDate)) bad.jDate = t.m_badDate;
    if (type?.deadline && f.delivered && f.delivered > today) bad.delivered = t.m_future;
    if (f.facts.trim().length < 20) bad.facts = t.m_factsShort;
    setErr(bad);
    if (Object.values(bad).some(Boolean)) {
      // show the first wrong field
      setTimeout(() => document.querySelector(".dlg.memo .fld.bad")?.scrollIntoView({ behavior: "smooth", block: "center" }), 0);
      return;
    }
    const parties = [{ role: f.usRole || rolesOf(key)[0], name: f.usName.trim(), id: f.usId.trim(), agent: f.usAgent.trim() }];
    if (f.themName.trim()) parties.push({ role: f.themRole || rolesOf(key)[1], name: f.themName.trim(), id: f.themId.trim(), agent: "" });
    setBusy(true);
    try {
      const d = await draftMemo(key, {
        court: f.court.trim(), case_number: f.case_number.trim(), parties,
        judgment: type?.judgment ? { number: f.jNo.trim(), date: f.jDate.trim(), court: f.jCourt.trim() } : {},
        joinder: type?.joinder && f.joinder.trim() ? { name: f.joinder.trim() } : null,
        facts: f.facts.trim(), points: f.points.trim(), lawyer: f.lawyer.trim() || (s.auth?.type === "user" ? s.auth.name ?? "" : ""),
        delivered_date: type?.deadline && f.delivered ? f.delivered : null, commercial: f.commercial,
      }, token);
      setDraft(d);
    } catch (error) {
      ui.toast(error instanceof ApiError && error.status === 422 ? `${t.m_failed}: ${error.message}` : t.m_failed);
    } finally {
      setBusy(false);
    }
  };

  const stages = [...new Set(types.map((x) => x.stage))];

  return (
    <Dialog open={open} onClose={close} title={draft ? draft.name : t.m_title} className="memo">
      {draft ? (
        <>
          <div className="dlgB">
            {draft.check.problems.length > 0 && (
              <div className="mchk bad">
                <b>{t.m_problems}</b>
                <ul>{draft.check.problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
              </div>
            )}
            {draft.check.problems.length === 0 && <div className="mchk good"><b>{t.m_ok}</b></div>}
            {draft.check.warnings.length > 0 && (
              <div className="mchk">
                <b>{t.m_warnings}</b>
                <ul>{draft.check.warnings.map((p, i) => <li key={i}>{p}</li>)}</ul>
              </div>
            )}
            <div className="mpaper" dir="rtl">
              {draft.sections.map((x, i) => (
                <section key={i}>
                  {x.title !== "رأس المذكرة" && <h4>{x.title}</h4>}
                  <p>{x.text}</p>
                  {!!x.sources?.length && <small>{t.m_sources}: {x.sources.join(" · ")}</small>}
                </section>
              ))}
            </div>
          </div>
          <div className="dlgF">
            <button type="button" className="btn o" onClick={() => setDraft(null)}>{t.m_edit}</button>
            <button type="button" className="btn o" onClick={() => download(draft, "pdf")}>{t.m_pdf}</button>
            <button type="button" className="btn p" onClick={() => download(draft, "docx")}>{t.m_download}</button>
          </div>
        </>
      ) : (
        <form onSubmit={submit} noValidate>
          <div className="dlgB">
            <label className="fld">
              <span>{t.m_type}</span>
              <select value={key} onChange={(e) => setKey(e.target.value)}>
                {stages.length ? stages.map((st) => (
                  <optgroup key={st} label={st}>
                    {types.filter((x) => x.stage === st).map((x) => <option key={x.key} value={x.key}>{x.name}</option>)}
                  </optgroup>
                )) : <option value="appeal">مذكرة اعتراض بطلب الاستئناف</option>}
              </select>
            </label>
            <Group title={t.m_court}>
              <In label={t.m_court} value={f.court} onChange={up("court")} />
              <In label={t.m_caseNo} value={f.case_number} onChange={num("case_number")} numeric max={20} />
            </Group>
            <Group title={t.m_us}>
              <In label={t.m_role} value={f.usRole} onChange={up("usRole")} error={err.usRole} max={60} />
              <In label={t.m_name} value={f.usName} onChange={up("usName")} error={err.usName} />
              <In label={t.m_id} value={f.usId} onChange={num("usId")} error={err.usId} numeric max={10} placeholder="1xxxxxxxxx" />
              <In label={t.m_agent} value={f.usAgent} onChange={up("usAgent")} error={err.usAgent} />
            </Group>
            <Group title={t.m_them}>
              <In label={t.m_role} value={f.themRole} onChange={up("themRole")} error={err.themRole} max={60} />
              <In label={t.m_name} value={f.themName} onChange={up("themName")} error={err.themName} />
              <In label={t.m_id} value={f.themId} onChange={num("themId")} error={err.themId} numeric max={10} placeholder="1xxxxxxxxx" />
            </Group>
            {type?.judgment && (
              <Group title={t.m_judgment}>
                <In label={t.m_jNo} value={f.jNo} onChange={num("jNo")} numeric max={20} />
                <In label={t.m_jDate} value={f.jDate} onChange={num("jDate", true)} error={err.jDate} numeric max={10} placeholder="1447/06/01" />
                <In label={t.m_jCourt} value={f.jCourt} onChange={up("jCourt")} wide />
              </Group>
            )}
            {type?.joinder && <In label={t.m_joinder} value={f.joinder} onChange={up("joinder")} error={err.joinder} wide />}
            {type?.deadline && <In label={t.m_delivered} type="date" value={f.delivered} onChange={up("delivered")} error={err.delivered} max_date={today} wide />}
            <label className="chk">
              <input type="checkbox" checked={f.commercial} onChange={(e) => up("commercial")(e.target.checked)} />
              <span>{t.m_commercial}</span>
            </label>
            <Area label={t.m_facts} value={f.facts} onChange={up("facts")} placeholder={t.m_factsPh} error={err.facts} max={8000} />
            <Area label={t.m_points} value={f.points} onChange={up("points")} placeholder={t.m_pointsPh} max={4000} />
            <In label={t.m_lawyer} value={f.lawyer} onChange={up("lawyer")} error={err.lawyer} wide />
            <p className="mnote">{t.m_privacy}</p>
          </div>
          <div className="dlgF">
            {busy && <span className="mbusy">{t.m_busy}</span>}
            <button type="button" className="btn o" onClick={close} disabled={busy}>{t.cancel}</button>
            <button className="btn p" disabled={busy}>{t.m_go}</button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
