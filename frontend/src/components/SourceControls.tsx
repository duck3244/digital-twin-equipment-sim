import { useEffect, useState } from "react";
import type { Control, Options } from "../types";

function Select({ label, value, opts, onChange }: {
  label: string; value: string; opts: string[]; onChange: (v: string) => void;
}) {
  return (
    <label className="flex flex-col gap-1 text-xs text-sub">
      {label}
      <select
        className="bg-ink border border-line rounded px-2 py-1 text-sm text-gray-100"
        value={value} onChange={(e) => onChange(e.target.value)}>
        {opts.map((o) => <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  );
}

export function SourceControls({ options, current, onApply, busy, running, onToggle, toggleBusy }: {
  options: Options | null;
  current: Control | null;
  onApply: (c: Control) => void;
  busy: boolean;
  running: boolean;
  onToggle: () => void;
  toggleBusy: boolean;
}) {
  const [sel, setSel] = useState<Control>({ source: "sim", scenario: "cycle", model: "envelope" });

  useEffect(() => { if (current) setSel(current); }, [current]);
  if (!options) return null;

  return (
    <div className="flex flex-wrap items-end gap-3">
      <button
        className={`px-3 py-1.5 rounded text-sm border disabled:opacity-50 font-medium ${
          running
            ? "bg-danger/15 text-danger border-danger/40 hover:bg-danger/25"
            : "bg-good/15 text-good border-good/40 hover:bg-good/25"}`}
        disabled={toggleBusy} onClick={onToggle}
        title={running ? "스트림 정지" : "스트림 시작"}>
        {running ? "⏸ 정지" : "▶ 시작"}
      </button>
      <Select label="데이터소스" value={sel.source} opts={options.sources}
        onChange={(v) => setSel({ ...sel, source: v })} />
      <Select label="시나리오" value={sel.scenario} opts={options.scenarios}
        onChange={(v) => setSel({ ...sel, scenario: v })} />
      <Select label="진단모델" value={sel.model} opts={options.models}
        onChange={(v) => setSel({ ...sel, model: v })} />
      <button
        className="px-3 py-1.5 rounded bg-accent/20 text-accent border border-accent/40
                   hover:bg-accent/30 disabled:opacity-50 text-sm"
        disabled={busy} onClick={() => onApply(sel)}>
        {busy ? "적용 중…" : "적용"}
      </button>
    </div>
  );
}
