import type { TwinPayload } from "../types";

const FEAT = ["rms", "peak", "kurtosis", "crest_factor", "impulse_factor"];

export function DiagnosisCard({ payload, acc }: {
  payload: TwinPayload | null;
  acc: { total: number; correct: number };
}) {
  const p = payload;
  const isFault = p && p.diagnosis !== "normal";
  const accPct = acc.total ? Math.round((100 * acc.correct) / acc.total) : 0;

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <span className="text-sm">진단</span>
        <span className={`px-2.5 py-0.5 rounded-full font-semibold text-sm ${
          isFault ? "bg-warn/15 text-warn" : "bg-accent/15 text-accent"}`}>
          {p?.diagnosis ?? "--"}
        </span>
        {p && (
          <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
            p.correct ? "bg-good/15 text-good" : "bg-danger/15 text-danger"}`}>
            {p.correct ? "정확 ✓" : "오진 ✗"}
          </span>
        )}
      </div>
      <p className="text-sm text-sub">실제 고장(시뮬): <b className="text-gray-100">{p?.fault_true ?? "--"}</b></p>
      <p className="text-sm">신뢰도 <span className="text-3xl font-bold">
        {p ? Math.round(p.confidence * 100) : "--"}%</span></p>

      <table className="w-full text-xs border-collapse">
        <tbody>
          {FEAT.map((k) => (
            <tr key={k} className="border-b border-line">
              <td className="py-1 text-sub">{k}</td>
              <td className="py-1 text-right">{p?.features?.[k]?.toFixed?.(4) ?? "--"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-xs text-sub">누적 진단 정확도: {acc.correct}/{acc.total} ({accPct}%)</p>
    </div>
  );
}
