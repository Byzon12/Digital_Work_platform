export type ClientTelemetryReport = {
  session_id: string;
  platform: 'web';
  app_version: string;
  event_type: 'heartbeat' | 'error' | 'crash';
  uptime_seconds: number;
  api_latency_ms: number | null;
  error_type?: string;
};

function newSessionId() {
  const secureCrypto = globalThis.crypto;
  if (typeof secureCrypto?.randomUUID === 'function') return secureCrypto.randomUUID();

  // randomUUID is unavailable on some phones when the site is opened over local HTTP.
  const bytes = new Uint8Array(16);
  try {
    if (typeof secureCrypto?.getRandomValues === 'function') secureCrypto.getRandomValues(bytes);
    else for (let index = 0; index < bytes.length; index += 1) bytes[index] = Math.floor(Math.random() * 256);
  } catch {
    for (let index = 0; index < bytes.length; index += 1) bytes[index] = Math.floor(Math.random() * 256);
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function startClientTelemetry(
  appVersion: string,
  report: (payload: ClientTelemetryReport) => Promise<unknown>,
) {
  const sessionKey = 'dwp.client-telemetry.session';
  const startedKey = 'dwp.client-telemetry.started';
  let sessionId: string;
  let startedAt: number;
  sessionId = newSessionId();
  startedAt = Date.now();
  try {
    sessionId = sessionStorage.getItem(sessionKey) || sessionId;
    startedAt = Number(sessionStorage.getItem(startedKey)) || Date.now();
    sessionStorage.setItem(sessionKey, sessionId);
    sessionStorage.setItem(startedKey, String(startedAt));
  } catch { /* Telemetry still runs when browser storage is unavailable. */ }

  let active = true;
  let lastApiLatencyMs: number | null = null;
  const send = (eventType: ClientTelemetryReport['event_type'] = 'heartbeat', errorType?: string) => {
    if (!active) return;
    const startedRequest = performance.now();
    const payload: ClientTelemetryReport = {
      session_id: sessionId,
      platform: 'web',
      app_version: appVersion,
      event_type: eventType,
      uptime_seconds: Math.min(2_678_400, Math.max(0, Math.floor((Date.now() - startedAt) / 1000))),
      api_latency_ms: lastApiLatencyMs,
      ...(errorType ? { error_type: errorType.replace(/[^A-Za-z0-9_.-]/g, '').slice(0, 100) || 'ClientError' } : {}),
    };
    try {
      void Promise.resolve(report(payload)).then(() => {
        lastApiLatencyMs = Math.round(performance.now() - startedRequest);
      }).catch(() => undefined);
    } catch { /* A telemetry failure must never interrupt the application UI. */ }
  };
  const onError = (event: ErrorEvent) => send('crash', event.error instanceof Error ? event.error.name : 'WindowError');
  const onRejection = (event: PromiseRejectionEvent) => send('error', event.reason instanceof Error ? event.reason.name : 'UnhandledRejection');
  window.addEventListener('error', onError);
  window.addEventListener('unhandledrejection', onRejection);
  send();
  const timer = window.setInterval(() => send(), 60_000);
  return () => {
    active = false;
    window.clearInterval(timer);
    window.removeEventListener('error', onError);
    window.removeEventListener('unhandledrejection', onRejection);
  };
}
