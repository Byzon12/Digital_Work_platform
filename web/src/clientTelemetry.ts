export type ClientTelemetryReport = {
  session_id: string;
  platform: 'web';
  app_version: string;
  event_type: 'heartbeat' | 'error' | 'crash';
  uptime_seconds: number;
  api_latency_ms: number | null;
  error_type?: string;
};

export function startClientTelemetry(
  appVersion: string,
  report: (payload: ClientTelemetryReport) => Promise<unknown>,
) {
  const sessionKey = 'dwp.client-telemetry.session';
  const startedKey = 'dwp.client-telemetry.started';
  let sessionId: string;
  let startedAt: number;
  try {
    sessionId = sessionStorage.getItem(sessionKey) || crypto.randomUUID();
    startedAt = Number(sessionStorage.getItem(startedKey)) || Date.now();
    sessionStorage.setItem(sessionKey, sessionId);
    sessionStorage.setItem(startedKey, String(startedAt));
  } catch {
    sessionId = crypto.randomUUID();
    startedAt = Date.now();
  }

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
    void report(payload).then(() => {
      lastApiLatencyMs = Math.round(performance.now() - startedRequest);
    }).catch(() => undefined);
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
