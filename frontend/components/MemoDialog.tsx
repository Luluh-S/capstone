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

function In({ label, value, onChange, type = "text", error, wide, placeholder }: {
  label: string; value: string; onChange: (v: string) => void; type?: string; error?: string; wide?: boolean; placeholder?: string;
}) {
  return (
    <label className={`fld ${error ? "bad" : ""} ${wide ? "wide" : ""}`}>
      <span>{label}</span>
      <input type={type} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
      {error && <i className="er">{error}</i>}
    </label>
  );
}

function Area({ label, value, onChange, placeholder, error }: { label: string; value: string; onChange: (v: string) => void; placeholder?: string; error?: string }) {
  return (
    <label className={`fld wide ${error ? "bad" : ""}`}>
      <span>{label}</span>
      <textarea rows={5} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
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

function download(d: MemoDraft) {
  const bytes = Uint8Array.from(atob(d.docx), (c) => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = `${d.name}.docx`;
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

  const up = (k: keyof typeof f) => (v: string | boolean) => setF((x) => ({ ...x, [k]: v }));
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
    if (f.facts.trim().length < 20) bad.facts = t.m_factsShort;
    setErr(bad);
    if (Object.keys(bad).length) return;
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
            <button type="button" className="btn p" onClick={() => download(draft)}>{t.m_download}</button>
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
              <In label={t.m_caseNo} value={f.case_number} onChange={up("case_number")} />
            </Group>
            <Group title={t.m_us}>
              <In label={t.m_role} value={f.usRole} onChange={up("usRole")} />
              <In label={t.m_name} value={f.usName} onChange={up("usName")} error={err.usName} />
              <In label={t.m_id} value={f.usId} onChange={up("usId")} />
              <In label={t.m_agent} value={f.usAgent} onChange={up("usAgent")} />
            </Group>
            <Group title={t.m_them}>
              <In label={t.m_role} value={f.themRole} onChange={up("themRole")} />
              <In label={t.m_name} value={f.themName} onChange={up("themName")} />
              <In label={t.m_id} value={f.themId} onChange={up("themId")} />
            </Group>
            {type?.judgment && (
              <Group title={t.m_judgment}>
                <In label={t.m_jNo} value={f.jNo} onChange={up("jNo")} />
                <In label={t.m_jDate} value={f.jDate} onChange={up("jDate")} placeholder="1447/06/01" />
                <In label={t.m_jCourt} value={f.jCourt} onChange={up("jCourt")} wide />
              </Group>
            )}
            {type?.joinder && <In label={t.m_joinder} value={f.joinder} onChange={up("joinder")} wide />}
            {type?.deadline && <In label={t.m_delivered} type="date" value={f.delivered} onChange={up("delivered")} wide />}
            <label className="chk">
              <input type="checkbox" checked={f.commercial} onChange={(e) => up("commercial")(e.target.checked)} />
              <span>{t.m_commercial}</span>
            </label>
            <Area label={t.m_facts} value={f.facts} onChange={up("facts")} placeholder={t.m_factsPh} error={err.facts} />
            <Area label={t.m_points} value={f.points} onChange={up("points")} placeholder={t.m_pointsPh} />
            <In label={t.m_lawyer} value={f.lawyer} onChange={up("lawyer")} wide />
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
