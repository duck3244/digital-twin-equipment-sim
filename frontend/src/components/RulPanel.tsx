import type { TwinPayload } from "../types";

export function RulPanel({ payload }: { payload: TwinPayload | null }) {
  const r = payload?.rul;
  if (!r) return null;
  const hp = Math.round(r.health * 100);

  return (
    <div className="rounded-lg border border-line bg-ink/60 p-3 space-y-2">
      <div className="text-xs text-sub">잔존수명 (Wiener-process)</div>
      <p className="text-sm">RUL ≈ <span className="text-3xl font-bold">
        {r.failed ? "고장" : r.rul.toFixed(0)}</span> <span className="text-xs text-sub">스텝</span></p>
      <p className="text-xs text-sub">
        90% 구간 [{r.rul_lower.toFixed(0)}, {r.rul_upper.toFixed(0)}] ·
        유닛 #{payload?.unit} step {payload?.unit_step} · sev {payload?.severity?.toFixed(2)}
      </p>
      <div className="text-xs">잔존 건강 {hp}%</div>
      <div className="h-2.5 bg-line rounded overflow-hidden">
        <div className="h-full rounded"
          style={{ width: `${hp}%`,
            background: "linear-gradient(90deg,#5ed18a,#f0c451,#ef6b6b)" }} />
      </div>
    </div>
  );
}
