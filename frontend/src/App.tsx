import { useEffect, useState } from "react";
import { getOptions, postControl, postToggle } from "./api/client";
import { useTwinSocket } from "./hooks/useTwinSocket";
import type { Control, Options } from "./types";
import { StatusBar } from "./components/StatusBar";
import { SourceControls } from "./components/SourceControls";
import { WaveformChart, ScoreBars, RulChart } from "./components/Charts";
import { DiagnosisCard } from "./components/DiagnosisCard";
import { RulPanel } from "./components/RulPanel";

export default function App() {
  const twin = useTwinSocket();
  const [options, setOptions] = useState<Options | null>(null);
  const [busy, setBusy] = useState(false);
  const [toggleBusy, setToggleBusy] = useState(false);

  useEffect(() => { getOptions().then(setOptions).catch(() => {}); }, []);

  const control = twin.control ?? options?.current ?? null;
  const running = control?.running ?? true;

  const apply = async (c: Control) => {
    setBusy(true);
    try { await postControl(c); } finally { setBusy(false); }
  };

  const toggle = async () => {
    setToggleBusy(true);
    try { await postToggle(!running); } finally { setToggleBusy(false); }
  };

  return (
    <div className="min-h-full">
      <header className="px-5 py-3 bg-panel border-b border-line flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-lg font-semibold">🔧 Digital Twin — 베어링 설비 실시간 모니터링 + RUL</h1>
          <p className="text-xs text-sub">물리/실데이터/FMU → 진단 → 잔존수명 예측 (단일 사용자 MVP)</p>
        </div>
        <StatusBar connected={twin.connected} control={control} running={running} />
      </header>

      <div className="p-4 space-y-4">
        <div className="bg-panel border border-line rounded-lg p-3">
          <SourceControls options={options} current={control} onApply={apply} busy={busy}
            running={running} onToggle={toggle} toggleBusy={toggleBusy} />
          {twin.error && <p className="text-danger text-xs mt-2">오류: {twin.error}</p>}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div className="lg:col-span-2 bg-panel border border-line rounded-lg p-3 space-y-3">
            <WaveformChart payload={twin.last} />
            <ScoreBars payload={twin.last} />
            <RulChart payload={twin.last} history={twin.hiHistory} />
          </div>
          <div className="bg-panel border border-line rounded-lg p-3 space-y-3">
            <DiagnosisCard payload={twin.last} acc={twin.acc} />
            <RulPanel payload={twin.last} />
            <table className="w-full text-xs border-collapse">
              <tbody>
                {twin.last && Object.entries(twin.last.char_freqs).map(([k, v]) => (
                  <tr key={k} className="border-b border-line">
                    <td className="py-1 text-sub">{k}</td>
                    <td className="py-1 text-right">{v} Hz</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
