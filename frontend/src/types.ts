// 백엔드 WS payload 계약 (api/server.py 스키마와 1:1)

export interface RulInfo {
  hi: number;
  hi_threshold: number;
  health: number;
  drift: number;
  rul: number;
  rul_lower: number;
  rul_upper: number;
  failed: boolean;
  fail_step: number;
}

export interface TwinPayload {
  ts: number;
  source: string;
  rpm: number;
  fs: number;
  fault_true: string;
  diagnosis: string;
  correct: boolean;
  confidence: number;
  scores: Record<string, number>;
  features: Record<string, number>;
  char_freqs: Record<string, number>;
  waveform: number[];
  // degradation 시나리오에서만
  unit?: number;
  unit_step?: number;
  severity?: number;
  rul?: RulInfo;
}

export interface Control {
  source: string;
  scenario: string;
  model: string;
  running?: boolean;
}

export interface Options {
  sources: string[];
  scenarios: string[];
  models: string[];
  current: Control;
}

// WS는 첫 메시지로 {meta, control} 를 보낼 수 있음
export interface MetaMessage {
  meta: string;
  control: Control;
}
export interface ErrorMessage {
  error: string;
}
export type WsMessage = TwinPayload | MetaMessage | ErrorMessage;
