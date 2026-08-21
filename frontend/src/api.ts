export const BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

export async function post<T = any>(path: string, body?: unknown): Promise<T> {
  const r = await fetch(`${BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`);
  return r.json();
}

export async function get<T = any>(path: string): Promise<T> {
  const r = await fetch(`${BASE}${path}`);
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`);
  return r.json();
}

export interface PipelineEvent {
  type: string;
  agent: string | null;
  payload: any;
  ts: number;
  seq: number;
}

const EVENT_TYPES = [
  "pipeline_started", "agent_started", "agent_completed", "pipeline_paused",
  "pipeline_resumed", "pipeline_completed", "pipeline_failed",
  "intake_completed", "stream_end",
];

export function openEvents(
  claimId: string,
  onEvent: (ev: PipelineEvent) => void,
  onEnd?: () => void,
): () => void {
  const es = new EventSource(`${BASE}/api/claims/${claimId}/events`);
  for (const t of EVENT_TYPES) {
    es.addEventListener(t, (e) => {
      if (t === "stream_end") {
        es.close();
        onEnd?.();
        return;
      }
      onEvent(JSON.parse((e as MessageEvent).data));
    });
  }
  es.onerror = () => { /* EventSource auto-reconnects */ };
  return () => es.close();
}
