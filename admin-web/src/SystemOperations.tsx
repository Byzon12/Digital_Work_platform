import { useCallback, useEffect, useState } from 'react';
import {
  Activity, AlertTriangle, Clock3,
  Database, HardDrive, LockKeyhole, RefreshCw, Server, ShieldAlert, ShieldCheck,
  UsersRound, Wifi, type LucideIcon,
} from 'lucide-react';

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';
type Service = { name: string; status: string; latency_ms: number | null };
type AuthEvent = { id: number; identifier_hint: string; outcome: 'success' | 'failed'; reason: string; created_at: string; actor_name: string | null };
type AuditEvent = { id: number; action: string; target_type: string; target_id: string; reason: string; created_at: string; actor_name: string | null };
type Operations = {
  checked_at: string;
  services: Service[];
  runtime: { scope: string; memory: Metric; disk: Metric; network: { available: boolean; received_bytes: number | null; sent_bytes: number | null }; cpu: { available: boolean; note: string } };
  database: { status: string; engine: string; size_bytes: number | null; active_connections: number | null; max_connections: number | null; backup_status: string; version?: string };
  cache: { status: string; memory_bytes: number | null; connected_clients: number | null; persistence: string };
  security: { failed_admin_signins_24h: number; successful_admin_signins_24h: number; recent_authentication: AuthEvent[]; threat_feed: string; firewall_events: string };
  access: { active_staff: number; active_super_admins: number };
  recent_audit: AuditEvent[];
  capabilities: { client_telemetry: string; host_metrics: string; backup_provider: string; database_changes: string };
};
type Metric = { available: boolean; used_bytes: number | null; limit_bytes?: number | null; total_bytes?: number | null; percent: number | null };

const tabs = ['Overview', 'Infrastructure', 'Security', 'Database', 'Access & audit', 'Backups & config'] as const;
type Tab = (typeof tabs)[number];

function bytes(value: number | null) {
  if (value == null) return 'Not reported';
  if (value < 1024) return `${value} B`;
  const units = ['KB', 'MB', 'GB', 'TB'];
  let size = value / 1024; let unit = units[0];
  for (let index = 1; size >= 1024 && index < units.length; index += 1) { size /= 1024; unit = units[index]; }
  return `${size.toFixed(size < 10 ? 1 : 0)} ${unit}`;
}
function timestamp(value: string) { return new Date(value).toLocaleString(); }

export default function SystemOperations({ token }: { token: string }) {
  const [data, setData] = useState<Operations | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [tab, setTab] = useState<Tab>('Overview');

  const load = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true); else setLoading(true);
    setError('');
    try {
      const response = await fetch(`${API}/admin/system-operations/`, { headers: { Authorization: `Bearer ${token}` } });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? `System operations request failed (${response.status}).`);
      }
      setData(await response.json() as Operations);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'System operations could not be loaded.');
    } finally { setLoading(false); setRefreshing(false); }
  }, [token]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 15_000);
    return () => window.clearInterval(timer);
  }, [load]);

  return <div className="operations-page">
    <header className="operations-heading">
      <div><p className="operations-eyebrow">CENTRAL PLATFORM CONTROL</p><h1>System Operations &amp; Security Center</h1><p>Infrastructure health, security activity, database status and privileged access.</p></div>
      <div className="operations-heading-actions"><span className="super-only"><LockKeyhole size={14}/> SUPER ADMIN</span><button className="operations-refresh" onClick={() => void load(true)} disabled={refreshing}><RefreshCw size={15} className={refreshing ? 'spin' : ''}/>{refreshing ? 'Refreshing' : 'Refresh'}</button></div>
    </header>
    <div className="operations-notice"><ShieldCheck size={17}/><span><b>Read-only operational view.</b> Production changes, recovery actions and secret access require separate approval workflows.</span></div>
    <nav className="operations-tabs" aria-label="System operations sections">{tabs.map(item => <button key={item} className={tab === item ? 'selected' : ''} onClick={() => setTab(item)}>{item}</button>)}</nav>
    {error && <div className="operations-error"><AlertTriangle size={16}/>{error}<button onClick={() => void load(true)}>Retry</button></div>}
    {loading && !data ? <div className="operations-loading"><Activity size={18}/> Checking DWP services and operations data…</div> : data && <>
      {tab === 'Overview' && <Overview data={data} setTab={setTab}/>}
      {tab === 'Infrastructure' && <Infrastructure data={data}/>}
      {tab === 'Security' && <Security data={data}/>}
      {tab === 'Database' && <DatabasePanel data={data}/>}
      {tab === 'Access & audit' && <AccessAudit data={data}/>}
      {tab === 'Backups & config' && <BackupConfig data={data}/>}
      <p className="operations-updated"><Clock3 size={13}/> Last checked {timestamp(data.checked_at)} · refreshes every 15 seconds</p>
    </>}
  </div>;
}

function Overview({ data, setTab }: { data: Operations; setTab: (tab: Tab) => void }) {
  const memory = data.runtime.memory;
  const disk = data.runtime.disk;
  return <>
    <section className="operations-stat-grid">
      <Stat icon={Server} label="Services operational" value={`${data.services.filter(item => item.status === 'operational').length} / ${data.services.length}`} detail="API and dependencies" tone="blue"/>
      <Stat icon={Database} label="PostgreSQL" value={bytes(data.database.size_bytes)} detail={`${data.database.active_connections ?? '—'} / ${data.database.max_connections ?? '—'} connections`} tone={data.database.status}/>
      <Stat icon={HardDrive} label="Container memory" value={memory.available ? `${memory.percent}%` : 'Not reported'} detail={memory.available ? `${bytes(memory.used_bytes)} of ${bytes(memory.limit_bytes ?? null)}` : 'cgroup memory limit unavailable'} tone="blue"/>
      <Stat icon={ShieldAlert} label="Failed admin sign-ins" value={String(data.security.failed_admin_signins_24h)} detail="Last 24 hours" tone={data.security.failed_admin_signins_24h ? 'warning' : 'green'}/>
    </section>
    <div className="operations-two-col">
      <section className="operations-card"><CardHeading icon={Activity} title="Service health" subtitle="Current dependency checks"/><div className="service-list">{data.services.map(service => <div className="service-row" key={service.name}><span className={`service-dot ${service.status}`}/><b>{service.name}</b><span className="service-latency">{service.latency_ms == null ? 'No latency sample' : `${service.latency_ms} ms`}</span><State value={service.status}/></div>)}</div><button className="operations-link" onClick={() => setTab('Infrastructure')}>View infrastructure details →</button></section>
      <section className="operations-card"><CardHeading icon={Wifi} title="Runtime and network" subtitle={`Observed inside the ${data.runtime.scope}`}/><MetricRow label="Container disk" value={disk.available ? `${disk.percent}% used · ${bytes(disk.used_bytes)} of ${bytes(disk.total_bytes ?? null)}` : 'Not reported'}/><MetricRow label="Network bytes received" value={bytes(data.runtime.network.received_bytes)}/><MetricRow label="Network bytes sent" value={bytes(data.runtime.network.sent_bytes)}/><MetricRow label="CPU usage" value="Not instrumented"/><p className="operations-card-note">Network values are cumulative since this container started. Host and multi-container metrics need Prometheus / node-exporter or a container metrics collector.</p></section>
    </div>
    <div className="operations-two-col">
      <section className="operations-card"><CardHeading icon={ShieldAlert} title="Security activity" subtitle="Admin authentication and recorded actions"/><div className="security-summary"><div><small>Successful sign-ins</small><b>{data.security.successful_admin_signins_24h}</b></div><div><small>Failed sign-ins</small><b className={data.security.failed_admin_signins_24h ? 'risk-number' : ''}>{data.security.failed_admin_signins_24h}</b></div><div><small>Active Super Admins</small><b>{data.access.active_super_admins}</b></div></div><p className="operations-card-note">Threat-intelligence feeds, firewall signals and non-admin authentication logs are not connected.</p><button className="operations-link" onClick={() => setTab('Security')}>Review security events →</button></section>
      <section className="operations-card"><CardHeading icon={Database} title="Database protection" subtitle="Read-only production visibility"/><MetricRow label="Database" value={data.database.status === 'operational' ? 'PostgreSQL healthy' : 'PostgreSQL unavailable'}/><MetricRow label="Backups" value="Provider not configured"/><MetricRow label="Database writes" value="Disabled in this console"/><button className="operations-link" onClick={() => setTab('Database')}>Open database status →</button></section>
    </div>
  </>;
}

function Infrastructure({ data }: { data: Operations }) {
  const disk = data.runtime.disk; const memory = data.runtime.memory;
  return <>
    <section className="operations-card"><CardHeading icon={Server} title="DWP services" subtitle="Live checks from the Django administration API"/><div className="operations-service-grid">{data.services.map(item => <article className="operations-service-card" key={item.name}><div><span className={`service-dot ${item.status}`}/><b>{item.name}</b></div><State value={item.status}/><small>{item.latency_ms == null ? 'Availability check passed; latency is not sampled.' : `${item.latency_ms} ms probe`}</small></article>)}</div></section>
    <section className="operations-card"><CardHeading icon={Activity} title="Backend container metrics" subtitle="Container scope; not the physical host"/><div className="operations-metric-grid"><Gauge label="Memory" percent={memory.percent} detail={memory.available ? `${bytes(memory.used_bytes)} / ${bytes(memory.limit_bytes ?? null)}` : 'cgroup limit unavailable'}/><Gauge label="Disk" percent={disk.percent} detail={disk.available ? `${bytes(disk.used_bytes)} / ${bytes(disk.total_bytes ?? null)}` : 'Not reported'}/><Gauge label="CPU" percent={null} detail="CPU sampling is not configured"/></div><div className="operations-readings"><MetricRow label="Cumulative network received" value={bytes(data.runtime.network.received_bytes)}/><MetricRow label="Cumulative network sent" value={bytes(data.runtime.network.sent_bytes)}/></div></section>
    <section className="operations-card"><CardHeading icon={Activity} title="Monitoring integrations" subtitle="Connect these providers before relying on platform-wide metrics"/><Capability name="Host and container metrics" status={data.capabilities.host_metrics}/><Capability name="Worker / employer client telemetry" status={data.capabilities.client_telemetry}/><Capability name="API request volume, error rates and p95 latency" status="not_configured"/><Capability name="Centralized logs and distributed traces" status="not_configured"/></section>
  </>;
}

function Security({ data }: { data: Operations }) {
  return <>
    <section className="operations-stat-grid security-stats"><Stat icon={ShieldAlert} label="Failed sign-ins" value={String(data.security.failed_admin_signins_24h)} detail="Admin portal · 24 hours" tone={data.security.failed_admin_signins_24h ? 'warning' : 'green'}/><Stat icon={ShieldCheck} label="Successful MFA sign-ins" value={String(data.security.successful_admin_signins_24h)} detail="Admin portal · 24 hours" tone="blue"/><Stat icon={AlertTriangle} label="Threat feed" value="Not connected" detail="No fabricated alert counts" tone="muted"/></section>
    <section className="operations-card"><CardHeading icon={ShieldAlert} title="Administrator authentication events" subtitle="Account hints are masked; passwords, MFA codes and full IP addresses are never stored here"/><EventTable events={data.security.recent_authentication}/>{!data.security.recent_authentication.length && <p className="operations-empty">No administrator authentication events in the last 24 hours.</p>}</section>
    <section className="operations-card"><CardHeading icon={LockKeyhole} title="Detection coverage" subtitle="Signals currently available to this portal"/><Capability name="Admin password and MFA outcomes" status="connected"/><Capability name="Worker and employer sign-in outcomes" status="not_configured"/><Capability name="API gateway and firewall alerts" status={data.security.firewall_events}/><Capability name="Unusual database query detection" status="not_configured"/><p className="operations-card-note warning-note">Automated signals are investigative leads. Do not suspend an account based only on approximate location or an automated alert.</p></section>
  </>;
}

function DatabasePanel({ data }: { data: Operations }) {
  return <>
    <section className="operations-card"><CardHeading icon={Database} title="Database inventory" subtitle="Live PostgreSQL and Redis checks"/><div className="database-table-wrap"><table className="operations-table"><thead><tr><th>Service</th><th>Health</th><th>Size / memory</th><th>Connections</th><th>Backup</th></tr></thead><tbody><tr><td><b>PostgreSQL primary</b><small>{data.database.version ?? 'Version not available'}</small></td><td><State value={data.database.status}/></td><td>{bytes(data.database.size_bytes)}</td><td>{data.database.active_connections ?? '—'} / {data.database.max_connections ?? '—'}</td><td><State value="not configured"/></td></tr><tr><td><b>Redis cache</b><small>Configured cache service</small></td><td><State value={data.cache.status}/></td><td>{bytes(data.cache.memory_bytes)}</td><td>{data.cache.connected_clients ?? '—'}</td><td><State value={data.cache.persistence}/></td></tr></tbody></table></div></section>
    <section className="operations-card"><CardHeading icon={LockKeyhole} title="Database guardrails" subtitle="Production-safe controls"/><Capability name="Query and schema browsing" status="not_configured"/><Capability name="Database write operations from this portal" status="disabled"/><Capability name="Migration execution history" status="not_configured"/><Capability name="Backup integrity verification" status={data.capabilities.backup_provider}/><p className="operations-card-note warning-note">Production is read-only here. Restore, export and destructive operations need step-up MFA, a reviewed change record, approval and tested rollback procedures.</p></section>
  </>;
}

function AccessAudit({ data }: { data: Operations }) {
  return <>
    <section className="operations-stat-grid"><Stat icon={UsersRound} label="Active staff accounts" value={String(data.access.active_staff)} detail="Can enter admin portal" tone="blue"/><Stat icon={ShieldCheck} label="Active Super Admins" value={String(data.access.active_super_admins)} detail="System operations access" tone={data.access.active_super_admins > 1 ? 'green' : 'warning'}/></section>
    <section className="operations-card"><CardHeading icon={Clock3} title="Privileged audit trail" subtitle="Append-only administrative actions, newest first"/><div className="database-table-wrap"><table className="operations-table"><thead><tr><th>UTC time</th><th>Administrator</th><th>Event</th><th>Target</th><th>Reason</th></tr></thead><tbody>{data.recent_audit.map(event => <tr key={event.id}><td>{timestamp(event.created_at)}</td><td>{event.actor_name || 'Admin account'}</td><td><b>{event.action}</b></td><td>{event.target_type}{event.target_id ? ` #${event.target_id}` : ''}</td><td>{event.reason || '—'}</td></tr>)}</tbody></table></div>{!data.recent_audit.length && <p className="operations-empty">No administrative actions have been recorded.</p>}</section>
    <section className="operations-card"><CardHeading icon={LockKeyhole} title="Access safeguards" subtitle="Current boundaries and missing controls"/><Capability name="Server-side staff authorization" status="connected"/><Capability name="Super Admin-only operations endpoint" status="connected"/><Capability name="MFA on Super Admin sign-in" status="connected"/><Capability name="Secondary approval for elevated role changes" status="not_configured"/><Capability name="Session revocation and forced password reset" status="not_configured"/><p className="operations-card-note">The portal protects its audit records from application-level updates and deletes. Database-owner access remains outside this application boundary.</p></section>
  </>;
}

function BackupConfig({ data }: { data: Operations }) {
  return <>
    <section className="operations-card"><CardHeading icon={HardDrive} title="Backup and recovery" subtitle="No backup provider is connected to this DWP deployment"/><div className="operations-callout"><AlertTriangle size={19}/><div><b>Backup status cannot be verified</b><p>The current Docker setup does not define a backup schedule, external backup store, integrity check or restore test.</p></div></div><Capability name="Backup schedule" status={data.capabilities.backup_provider}/><Capability name="Backup integrity verification" status={data.capabilities.backup_provider}/><Capability name="Test restore history" status={data.capabilities.backup_provider}/><Capability name="Approved production restore" status="not_configured"/></section>
    <section className="operations-card"><CardHeading icon={Activity} title="Configuration and alerts" subtitle="Operational configuration is visible here but not editable"/><Capability name="Feature flags" status="not_configured"/><Capability name="System alert ownership and acknowledgement" status="not_configured"/><Capability name="Central log retention and export policy" status="not_configured"/><Capability name="Database changes" status={data.capabilities.database_changes}/><p className="operations-card-note">The current project includes no feature-flag service or centralized alert manager. Configuration changes need a reviewed and audited workflow before they are enabled.</p></section>
  </>;
}

function Stat({ icon: Icon, label, value, detail, tone }: { icon: LucideIcon; label: string; value: string; detail: string; tone: string }) {
  return <article className={`operations-stat ${tone}`}><div className="operations-stat-label"><Icon size={16}/><span>{label}</span></div><b>{value}</b><small>{detail}</small></article>;
}
function CardHeading({ icon: Icon, title, subtitle }: { icon: LucideIcon; title: string; subtitle: string }) {
  return <div className="operations-card-heading"><span><Icon size={17}/></span><div><h2>{title}</h2><p>{subtitle}</p></div></div>;
}
function State({ value }: { value: string }) {
  const normalized = value.toLowerCase(); const tone = ['operational', 'connected', 'success', 'enabled', 'healthy'].includes(normalized) ? 'good' : ['degraded', 'failed', 'warning'].includes(normalized) ? 'bad' : 'neutral';
  return <span className={`operations-state ${tone}`}><i/>{value.replaceAll('_', ' ')}</span>;
}
function MetricRow({ label, value }: { label: string; value: string }) { return <div className="operations-metric-row"><span>{label}</span><b>{value}</b></div>; }
function Capability({ name, status }: { name: string; status: string }) { return <div className="operations-capability"><span>{name}</span><State value={status}/></div>; }
function Gauge({ label, percent, detail }: { label: string; percent: number | null; detail: string }) {
  const width = percent == null ? 0 : Math.max(0, Math.min(percent, 100));
  return <div className="operations-gauge"><div><b>{label}</b><span>{percent == null ? '—' : `${percent}%`}</span></div><div className="gauge-track"><i style={{ width: `${width}%` }}/></div><small>{detail}</small></div>;
}
function EventTable({ events }: { events: AuthEvent[] }) {
  return <div className="database-table-wrap"><table className="operations-table"><thead><tr><th>Time</th><th>Account hint</th><th>Result</th><th>Reason</th></tr></thead><tbody>{events.map(event => <tr key={event.id}><td>{timestamp(event.created_at)}</td><td>{event.identifier_hint}</td><td><State value={event.outcome}/></td><td>{event.reason.replaceAll('_', ' ')}</td></tr>)}</tbody></table></div>;
}
