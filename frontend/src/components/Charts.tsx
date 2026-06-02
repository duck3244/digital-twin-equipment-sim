import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine,
  ResponsiveContainer, XAxis, YAxis,
} from "recharts";
import type { TwinPayload } from "../types";

const GRID = "#232734";

export function WaveformChart({ payload }: { payload: TwinPayload | null }) {
  const data = (payload?.waveform ?? []).map((y, i) => ({ i, y }));
  return (
    <div>
      <h3 className="text-xs text-sub mb-1">진동 파형</h3>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 5, right: 8, left: -10, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="i" tick={false} axisLine={{ stroke: GRID }} />
          <YAxis tick={{ fill: "#8b95a7", fontSize: 11 }} axisLine={{ stroke: GRID }} />
          <Line type="monotone" dataKey="y" stroke="#57c4e0" dot={false} isAnimationActive={false} strokeWidth={1} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function ScoreBars({ payload }: { payload: TwinPayload | null }) {
  const keys = ["BPFO", "BPFI", "BSF"];
  const data = keys.map((k) => ({ name: k, v: payload?.scores?.[k] ?? 0 }));
  return (
    <div>
      <h3 className="text-xs text-sub mb-1">엔벨로프 고장 스코어</h3>
      <ResponsiveContainer width="100%" height={170}>
        <BarChart data={data} margin={{ top: 5, right: 8, left: -10, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="name" tick={{ fill: "#8b95a7", fontSize: 12 }} axisLine={{ stroke: GRID }} />
          <YAxis tick={{ fill: "#8b95a7", fontSize: 11 }} axisLine={{ stroke: GRID }} />
          <Bar dataKey="v" fill="#f0c451" isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function RulChart({ payload, history }:
  { payload: TwinPayload | null; history: { step: number; hi: number }[] }) {
  const rul = payload?.rul;
  if (!rul) return (
    <div className="text-sub text-sm py-8 text-center">
      degradation 시나리오에서 HI 열화·RUL 예측선이 표시됩니다.
    </div>
  );
  const step = payload?.unit_step ?? history.length;
  const proj = (!rul.failed && rul.rul < 900)
    ? [{ x: step, y: rul.hi }, { x: rul.fail_step, y: rul.hi_threshold }] : [];
  const hi = history.map((p) => ({ x: p.step, y: p.hi }));

  return (
    <div>
      <h3 className="text-xs text-sub mb-1">건강지표(HI) 열화 + RUL 예측선</h3>
      <ResponsiveContainer width="100%" height={210}>
        <LineChart margin={{ top: 5, right: 8, left: -6, bottom: 0 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="x" type="number" tick={{ fill: "#8b95a7", fontSize: 11 }}
            axisLine={{ stroke: GRID }} domain={[0, "dataMax"]} allowDuplicatedCategory={false} />
          <YAxis tick={{ fill: "#8b95a7", fontSize: 11 }} axisLine={{ stroke: GRID }}
            domain={[0, rul.hi_threshold * 1.15]} />
          <ReferenceLine y={rul.hi_threshold} stroke="#ef6b6b" strokeDasharray="4 3" />
          <Line data={hi} dataKey="y" stroke="#f0c451" dot={false} isAnimationActive={false} name="HI" />
          <Line data={proj} dataKey="y" stroke="#ef6b6b" strokeDasharray="6 4"
            dot={false} isAnimationActive={false} name="RUL 예측" />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
