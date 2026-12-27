import { Activity, AlertTriangle, Smartphone } from 'lucide-react';

export type ClientTelemetry = {
  status: string;
  active_sessions: number;
  sessions_seen_24h: number;
  crash_reports_24h: number;
  errors_24h: number;
  clients: {
    platform: string;
    account_type: string;
    app_version: string;
    sessions_seen_24h: number;
    active_sessions: number;
    average_api_latency_ms: number | null;
    average_uptime_seconds: number | null;
    last_seen_at: string;
  }[];
  recent_events: {
    id: number;
    platform: string;
    account_type: string;
    app_version: string;
    event_type: string;
    error_type: string;
    created_at: string;
  }[];
};

export const EMPTY_CLIENT_TELEMETRY: ClientTelemetry = {
  status: 'not_reporting',
  active_sessions: 0,
  sessions_seen_24h: 0,
  crash_reports_24h: 0,
  errors_24h: 0,
  clients: [],
  recent_events: [],
};

function uptime(seconds: number | null) {
  if (seconds == null) return 'No sample';
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${hours}h ${minutes}m` : `${minutes}m`;
}

export default function ClientTelemetryPanel({ data = EMPTY_CLIENT_TELEMETRY }: { data?: ClientTelemetry }) {
  return <section className="operations-card client-telemetry-panel">
    <div className="operations-card-heading"><span><Activity size={17}/></span><div><h2>Client application telemetry</h2><p>Worker and employer web/mobile clients · session window: 3 minutes · heartbeat round-trip sample every minute</p></div><div className={`operations-state ${data.status === 'connected' ? 'good' : 'neutral'}`}><i/>{data.status.replaceAll('_', ' ')}</div></div>
    <div className="client-telemetry-stats">
      <article><small>Active sessions</small><b>{data.active_sessions}</b></article>
      <article><small>Sessions seen · 24h</small><b>{data.sessions_seen_24h}</b></article>
      <article><small>Crash reports · 24h</small><b>{data.crash_reports_24h}</b></article>
      <article><small>Client errors · 24h</small><b>{data.errors_24h}</b></article>
    </div>
    {data.clients.length ? <div className="database-table-wrap"><table className="operations-table"><thead><tr><th>Client</th><th>Version</th><th>Active / seen</th><th>Avg heartbeat RTT</th><th>Avg uptime</th><th>Last report</th></tr></thead><tbody>{data.clients.map(client => <tr key={`${client.platform}-${client.account_type}-${client.app_version}`}><td><b><Smartphone size={13}/> {client.platform} · {client.account_type}</b></td><td>{client.app_version}</td><td>{client.active_sessions} / {client.sessions_seen_24h}</td><td>{client.average_api_latency_ms == null ? 'No sample' : `${client.average_api_latency_ms} ms`}</td><td>{uptime(client.average_uptime_seconds)}</td><td>{new Date(client.last_seen_at).toLocaleString()}</td></tr>)}</tbody></table></div> : <div className="telemetry-callout"><div><Activity size={16}/></div><b>{data.status === 'stale' ? 'No clients active now' : 'No client reports received'}</b><p>Worker and employer clients report while signed in. Active sessions appear after their first heartbeat.</p></div>}
    {data.recent_events.length > 0 && <div className="telemetry-recent-events"><h3><AlertTriangle size={14}/> Recent client errors</h3><div className="database-table-wrap"><table className="operations-table"><thead><tr><th>Time</th><th>Client</th><th>Version</th><th>Event</th><th>Error type</th></tr></thead><tbody>{data.recent_events.slice(0, 8).map(event => <tr key={event.id}><td>{new Date(event.created_at).toLocaleString()}</td><td>{event.platform} · {event.account_type}</td><td>{event.app_version}</td><td>{event.event_type}</td><td>{event.error_type}</td></tr>)}</tbody></table></div></div>}
    <p className="operations-card-note">Telemetry excludes user IDs, device IDs, request bodies, tokens, stack traces and error messages.</p>
  </section>;
}
