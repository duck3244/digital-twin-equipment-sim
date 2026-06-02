import type { Control } from "../types";

export function StatusBar({ connected, control, running }: {
  connected: boolean; control: Control | null; running: boolean;
}) {
  return (
    <div className="flex items-center gap-3 text-sm">
      <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full ${
        connected ? "bg-good/15 text-good" : "bg-danger/15 text-danger"}`}>
        <span className={`w-2 h-2 rounded-full ${connected ? "bg-good" : "bg-danger"}`} />
        {connected ? "연결됨" : "연결 끊김"}
      </span>
      <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full ${
        running ? "bg-accent/15 text-accent" : "bg-sub/15 text-sub"}`}>
        {running ? "▶ 스트리밍" : "⏸ 정지됨"}
      </span>
      {control && (
        <span className="text-sub">
          source <b className="text-accent">{control.source}</b> ·
          scenario <b className="text-accent">{control.scenario}</b> ·
          model <b className="text-accent">{control.model}</b>
        </span>
      )}
    </div>
  );
}
