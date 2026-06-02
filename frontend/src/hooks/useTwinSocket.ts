import { useEffect, useRef, useState } from "react";
import type { Control, TwinPayload, WsMessage } from "../types";

export interface HiPoint { step: number; hi: number; }

export interface TwinState {
  connected: boolean;
  last: TwinPayload | null;
  control: Control | null;
  error: string | null;
  acc: { total: number; correct: number };
  hiHistory: HiPoint[];   // degradation 시 HI 추이 (유닛 변경 시 리셋)
}

function isPayload(m: WsMessage): m is TwinPayload {
  return (m as TwinPayload).waveform !== undefined;
}

export function useTwinSocket(): TwinState {
  const [state, setState] = useState<TwinState>({
    connected: false, last: null, control: null, error: null,
    acc: { total: 0, correct: 0 }, hiHistory: [],
  });
  const unitRef = useRef<number | null>(null);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let retry: number | null = null;
    let closed = false;

    const connect = () => {
      ws = new WebSocket(`ws://${location.host}/ws`);
      ws.onopen = () => setState((s) => ({ ...s, connected: true, error: null }));
      ws.onclose = () => {
        setState((s) => ({ ...s, connected: false }));
        if (!closed) retry = window.setTimeout(connect, 1500);
      };
      ws.onmessage = (e) => {
        const m: WsMessage = JSON.parse(e.data);
        if ("error" in m) { setState((s) => ({ ...s, error: m.error })); return; }
        if ("meta" in m) { setState((s) => ({ ...s, control: m.control })); return; }
        if (!isPayload(m)) return;

        setState((s) => {
          const acc = {
            total: s.acc.total + 1,
            correct: s.acc.correct + (m.correct ? 1 : 0),
          };
          let hist = s.hiHistory;
          if (m.rul && m.unit !== undefined) {
            if (unitRef.current !== m.unit) { unitRef.current = m.unit; hist = []; }
            hist = [...hist, { step: m.unit_step ?? hist.length, hi: m.rul.hi }];
          }
          return { ...s, last: m, acc, hiHistory: hist };
        });
      };
    };
    connect();
    return () => {
      closed = true;
      if (retry) clearTimeout(retry);
      ws?.close();
    };
  }, []);

  return state;
}
