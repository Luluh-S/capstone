import type { Lang } from "@/lib/types";

/** The ع / EN segmented switch, shared by the app's top bar and the landing nav. */
export default function LangSwitch({ value, onChange }: { value: Lang; onChange: (l: Lang) => void }) {
  const opts: [Lang, string][] = [
    ["ar", "ع"],
    ["en", "EN"],
  ];
  const i = opts.findIndex((o) => o[0] === value);
  return (
    <div className="seg" role="radiogroup" aria-label="Language">
      <span className="pill" style={{ insetInlineStart: 3 + i * 40, width: 40 }} />
      {opts.map(([v, l]) => (
        <button key={v} role="radio" aria-checked={v === value} className={v === value ? "on" : ""} onClick={() => onChange(v)}>
          {l}
        </button>
      ))}
    </div>
  );
}
