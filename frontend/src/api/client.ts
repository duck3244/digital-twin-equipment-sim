import type { Control, Options } from "../types";

export async function getOptions(): Promise<Options> {
  const r = await fetch("/api/options");
  if (!r.ok) throw new Error("options fetch failed");
  return r.json();
}

export async function postControl(c: Control): Promise<Control> {
  const r = await fetch("/api/control", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source: c.source, scenario: c.scenario, model: c.model }),
  });
  if (!r.ok) throw new Error("control failed");
  const data = await r.json();
  return data.applied as Control;
}

export async function postToggle(running: boolean): Promise<Control> {
  const r = await fetch("/api/toggle", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ running }),
  });
  if (!r.ok) throw new Error("toggle failed");
  const data = await r.json();
  return data.applied as Control;
}
