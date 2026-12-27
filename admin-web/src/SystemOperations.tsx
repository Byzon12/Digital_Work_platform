import { useCallback, useEffect, useState, type ReactNode } from 'react';
import {
  Activity, AlertTriangle, Clock3,
  Database, HardDrive, LockKeyhole, RefreshCw, Server, ShieldAlert, ShieldCheck,
  UsersRound, Wifi, type LucideIcon,
} from 'lucide-react';
import ClientTelemetryPanel, { type ClientTelemetry } from './ClientTelemetryPanel';
import { handleAdminUnauthorized } from './adminSession';

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';
type Service = { name: string; status: string; latency_ms: number | null };
type AuthEvent = { id: number; identifier_hint: string; outcome: 'success' | 'failed'; reason: string; created_at: string; actor_name: string | null };
type AuditEvent = { id: number; action: string; target_type: string; target_id: string; reason: string; previous_hash: string; event_hash: string; created_at: string; actor_name: string | null };
type Operations = {
  checked_at: string;
  services: Service[];
  runtime?: { scope: string; memory: Metric; disk: Metric; network: { available: boolean; received_bytes: number | null; sent_bytes: number | null }; cpu: { available: boolean; note: string } };
  database?: { status: string; engine: string; size_bytes: number | null; active_connections: number | null; max_connections: number | null; backup_status: string; version?: string };
  cache?: { status: string; memory_bytes: number | null; connected_clients: number | null; persistence: string };
  security?: { failed_admin_signins_24h: number; successful_admin_signins_24h: number; recent_authentication?: AuthEvent[]; threat_feed: string; firewall_events: string };
  access?: { active_staff: number; active_super_admins: number };
  recent_audit?: AuditEvent[];
  audit_integrity?: { valid: boolean; checked_events: number; invalid_event_id: number | string | null };
  client_telemetry?: ClientTelemetry;
  capabilities: { client_telemetry?: string; host_metrics?: string; backup_provider?: string; database_changes?: string };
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

export default function SystemOperations({ token, role = 'super_admin', permissions = [], defaultTab = 'Overview' }: { token: string; role?: string; permissions?: string[]; defaultTab?: Tab }) {
  const [data, setData] = useState<Operations | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [tab, setTab] = useState<Tab>(defaultTab);
  const can = (key: string) => permissions.includes(key);
  const visibleTabs = tabs.filter(item => item === 'Overview'
    ? can('system_health.view')
    : item === 'Infrastructure' ? can('infrastructure.view')
      : item === 'Security' ? can('security_operations.view')
        : item === 'Database' ? can('database.view')
          : item === 'Access & audit' ? can('security_operations.view') || can('audit_logs.view')
            : can('backups.view') || can('system_settings.view'));
  const activeTab = visibleTabs.includes(tab) ? tab : (visibleTabs[0] ?? 'Overview');

  const load = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true); else setLoading(true);
    setError('');
    try {
      const response = await fetch(`${API}/admin/system-operations/`, { headers: { Authorization: `Bearer ${token}` } });
      handleAdminUnauthorized(response);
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
      <div className="operations-heading-actions"><span className="super-only"><LockKeyhole size={14}/> {roleLabels[role as IamRole] ?? 'ADMIN'}</span><button className="operations-refresh" onClick={() => void load(true)} disabled={refreshing}><RefreshCw size={15} className={refreshing ? 'spin' : ''}/>{refreshing ? 'Refreshing' : 'Refresh'}</button></div>
    </header>
    <div className="operations-notice"><ShieldCheck size={17}/><span><b>Read-only operational view.</b> Production changes, recovery actions and secret access require separate approval workflows.</span></div>
    <nav className="operations-tabs" aria-label="System operations sections">{visibleTabs.map(item => <button key={item} className={activeTab === item ? 'selected' : ''} onClick={() => setTab(item)}>{item}</button>)}</nav>
    {error && <div className="operations-error"><AlertTriangle size={16}/>{error}<button onClick={() => void load(true)}>Retry</button></div>}
    {loading && !data ? <div className="operations-loading"><Activity size={18}/> Checking DWP services and operations data…</div> : data && <>
      {activeTab === 'Overview' && <Overview data={data} setTab={setTab}/>}
      {activeTab === 'Infrastructure' && can('infrastructure.view') && <Infrastructure data={data}/>}
      {activeTab === 'Security' && can('security_operations.view') && <Security data={data}/>}
      {activeTab === 'Database' && can('database.view') && <DatabasePanel data={data}/>}
      {activeTab === 'Access & audit' && (can('security_operations.view') || can('audit_logs.view')) && <AccessAudit data={data}/>}
      {activeTab === 'Backups & config' && (can('backups.view') || can('system_settings.view')) && <BackupConfig data={data}/>}
      <p className="operations-updated"><Clock3 size={13}/> Last checked {timestamp(data.checked_at)} · refreshes every 15 seconds</p>
    </>}
  </div>;
}

function Overview({ data, setTab }: { data: Operations; setTab: (tab: Tab) => void }) {
  const memory = data.runtime?.memory;
  const disk = data.runtime?.disk;
  return <>
    <section className="operations-stat-grid">
      <Stat icon={Server} label="Services operational" value={data.services.filter(item => item.status === 'operational').length + ' / ' + data.services.length} detail="API and dependencies" tone="blue"/>
      {data.database && <Stat icon={Database} label="PostgreSQL" value={bytes(data.database.size_bytes)} detail={data.database.active_connections + ' / ' + data.database.max_connections + ' connections'} tone={data.database.status}/>}
      {memory && <Stat icon={HardDrive} label="Container memory" value={memory.available ? memory.percent + '%' : 'Not reported'} detail={memory.available ? bytes(memory.used_bytes) + ' of ' + bytes(memory.limit_bytes ?? null) : 'cgroup memory limit unavailable'} tone="blue"/>}
      {data.security && <Stat icon={ShieldAlert} label="Failed admin sign-ins" value={String(data.security.failed_admin_signins_24h)} detail="Last 24 hours" tone={data.security.failed_admin_signins_24h ? 'warning' : 'green'}/>}
    </section>
    {data.client_telemetry && <ClientTelemetryPanel data={data.client_telemetry}/>}
    <div className="operations-two-col">
      <section className="operations-card"><CardHeading icon={Activity} title="Service health" subtitle="Current dependency checks"/><div className="service-list">{data.services.map(service => <div className="service-row" key={service.name}><span className={'service-dot ' + service.status}/><b>{service.name}</b><span className="service-latency">{service.latency_ms == null ? 'No latency sample' : service.latency_ms + ' ms'}</span><State value={service.status}/></div>)}</div>{data.runtime && <button className="operations-link" onClick={() => setTab('Infrastructure')}>View infrastructure details →</button>}</section>
      {data.runtime && <section className="operations-card"><CardHeading icon={Wifi} title="Runtime and network" subtitle={'Observed inside the ' + data.runtime.scope}/><MetricRow label="Container disk" value={disk?.available ? disk.percent + '% used · ' + bytes(disk.used_bytes) + ' of ' + bytes(disk.total_bytes ?? null) : 'Not reported'}/><MetricRow label="Network bytes received" value={bytes(data.runtime.network.received_bytes)}/><MetricRow label="Network bytes sent" value={bytes(data.runtime.network.sent_bytes)}/><MetricRow label="CPU usage" value="Not instrumented"/><p className="operations-card-note">Network values are cumulative since this container started. Host and multi-container metrics need Prometheus / node-exporter or a container metrics collector.</p></section>}
    </div>
    {(data.security || data.database) && <div className="operations-two-col">
      {data.security && <section className="operations-card"><CardHeading icon={ShieldAlert} title="Security activity" subtitle="Admin authentication and recorded actions"/><div className="security-summary"><div><small>Successful sign-ins</small><b>{data.security.successful_admin_signins_24h}</b></div><div><small>Failed sign-ins</small><b className={data.security.failed_admin_signins_24h ? 'risk-number' : ''}>{data.security.failed_admin_signins_24h}</b></div><div><small>Active Super Admins</small><b>{data.access?.active_super_admins ?? 'Restricted'}</b></div></div><p className="operations-card-note">Threat-intelligence feeds, firewall signals and non-admin authentication logs are not connected.</p><button className="operations-link" onClick={() => setTab('Security')}>Review security events →</button></section>}
      {data.database && <section className="operations-card"><CardHeading icon={Database} title="Database protection" subtitle="Read-only production visibility"/><MetricRow label="Database" value={data.database.status === 'operational' ? 'PostgreSQL healthy' : 'PostgreSQL unavailable'}/><MetricRow label="Backups" value={data.database.backup_status.replaceAll('_', ' ')}/><MetricRow label="Database writes" value="Disabled in this console"/><button className="operations-link" onClick={() => setTab('Database')}>Open database status →</button></section>}
    </div>}
  </>;
}
function Infrastructure({ data }: { data: Operations }) {
  if (!data.runtime) return null;
  const disk = data.runtime.disk; const memory = data.runtime.memory;
  return <>
    <section className="operations-card"><CardHeading icon={Server} title="DWP services" subtitle="Live checks from the Django administration API"/><div className="operations-service-grid">{data.services.map(item => <article className="operations-service-card" key={item.name}><div><span className={`service-dot ${item.status}`}/><b>{item.name}</b></div><State value={item.status}/><small>{item.latency_ms == null ? 'Availability check passed; latency is not sampled.' : `${item.latency_ms} ms probe`}</small></article>)}</div></section>
    <section className="operations-card"><CardHeading icon={Activity} title="Backend container metrics" subtitle="Container scope; not the physical host"/><div className="operations-metric-grid"><Gauge label="Memory" percent={memory.percent} detail={memory.available ? `${bytes(memory.used_bytes)} / ${bytes(memory.limit_bytes ?? null)}` : 'cgroup limit unavailable'}/><Gauge label="Disk" percent={disk.percent} detail={disk.available ? `${bytes(disk.used_bytes)} / ${bytes(disk.total_bytes ?? null)}` : 'Not reported'}/><Gauge label="CPU" percent={null} detail="CPU sampling is not configured"/></div><div className="operations-readings"><MetricRow label="Cumulative network received" value={bytes(data.runtime.network.received_bytes)}/><MetricRow label="Cumulative network sent" value={bytes(data.runtime.network.sent_bytes)}/></div></section>
    <section className="operations-card"><CardHeading icon={Activity} title="Monitoring integrations" subtitle="Connect these providers before relying on platform-wide metrics"/><Capability name="Host and container metrics" status={data.capabilities.host_metrics ?? 'not_configured'}/><Capability name="Worker / employer client telemetry" status={data.capabilities.client_telemetry ?? 'not_configured'}/><Capability name="API request volume, error rates and p95 latency" status="not_configured"/><Capability name="Centralized logs and distributed traces" status="not_configured"/></section>
  </>;
}

function Security({ data }: { data: Operations }) {
  const security = data.security;
  if (!security) return null;
  const events = security.recent_authentication ?? [];
  return <>
    <section className="operations-stat-grid security-stats"><Stat icon={ShieldAlert} label="Failed sign-ins" value={String(security.failed_admin_signins_24h)} detail="Admin portal · 24 hours" tone={security.failed_admin_signins_24h ? 'warning' : 'green'}/><Stat icon={ShieldCheck} label="Successful MFA sign-ins" value={String(security.successful_admin_signins_24h)} detail="Admin portal · 24 hours" tone="blue"/><Stat icon={AlertTriangle} label="Threat feed" value="Not connected" detail="No fabricated alert counts" tone="muted"/></section>
    <section className="operations-card"><CardHeading icon={ShieldAlert} title="Administrator authentication events" subtitle="Account hints are masked; passwords, MFA codes and full IP addresses are never stored here"/><EventTable events={events}/>{!events.length && <p className="operations-empty">No administrator authentication events in the last 24 hours.</p>}</section>
    <section className="operations-card"><CardHeading icon={LockKeyhole} title="Detection coverage" subtitle="Signals currently available to this portal"/><Capability name="Admin password and MFA outcomes" status="connected"/><Capability name="Worker and employer sign-in outcomes" status="not_configured"/><Capability name="API gateway and firewall alerts" status={security.firewall_events}/><Capability name="Unusual database query detection" status="not_configured"/><p className="operations-card-note warning-note">Automated signals are investigative leads. Do not suspend an account based only on approximate location or an automated alert.</p></section>
  </>;
}
function DatabasePanel({ data }: { data: Operations }) {
  if (!data.database || !data.cache) return null;
  return <>
    <section className="operations-card"><CardHeading icon={Database} title="Database inventory" subtitle="Live PostgreSQL and Redis checks"/><div className="database-table-wrap"><table className="operations-table"><thead><tr><th>Service</th><th>Health</th><th>Size / memory</th><th>Connections</th><th>Backup</th></tr></thead><tbody><tr><td><b>PostgreSQL primary</b><small>{data.database.version ?? 'Version not available'}</small></td><td><State value={data.database.status}/></td><td>{bytes(data.database.size_bytes)}</td><td>{data.database.active_connections ?? '—'} / {data.database.max_connections ?? '—'}</td><td><State value="not configured"/></td></tr><tr><td><b>Redis cache</b><small>Configured cache service</small></td><td><State value={data.cache.status}/></td><td>{bytes(data.cache.memory_bytes)}</td><td>{data.cache.connected_clients ?? '—'}</td><td><State value={data.cache.persistence}/></td></tr></tbody></table></div></section>
    <section className="operations-card"><CardHeading icon={LockKeyhole} title="Database guardrails" subtitle="Production-safe controls"/><Capability name="Query and schema browsing" status="not_configured"/><Capability name="Database write operations from this portal" status="disabled"/><Capability name="Migration execution history" status="not_configured"/><Capability name="Backup integrity verification" status={data.capabilities.backup_provider ?? 'not_configured'}/><p className="operations-card-note warning-note">Production is read-only here. Restore, export and destructive operations need step-up MFA, a reviewed change record, approval and tested rollback procedures.</p></section>
  </>;
}

function AccessAudit({ data }: { data: Operations }) {
  const events = data.recent_audit ?? [];
  return <>
    {data.access && <section className="operations-stat-grid"><Stat icon={UsersRound} label="Active staff accounts" value={String(data.access.active_staff)} detail="Can enter admin portal" tone="blue"/><Stat icon={ShieldCheck} label="Active Super Admins" value={String(data.access.active_super_admins)} detail="System operations access" tone={data.access.active_super_admins > 1 ? 'green' : 'warning'}/></section>}
    {data.audit_integrity && <section className="operations-card"><CardHeading icon={ShieldCheck} title="Audit chain integrity" subtitle="Each administrative event includes a digest linked to the previous event"/><div className="operations-audit-integrity"><State value={data.audit_integrity.valid ? 'verified' : 'tampered'}/><span>{data.audit_integrity.checked_events} events checked{data.audit_integrity.invalid_event_id == null ? '' : ' · invalid link ' + data.audit_integrity.invalid_event_id}</span></div></section>}
    <section className="operations-card"><CardHeading icon={Clock3} title="Privileged audit trail" subtitle="Append-only, hash-chained administrative actions"/><div className="database-table-wrap"><table className="operations-table"><thead><tr><th>UTC time</th><th>Administrator</th><th>Event</th><th>Target</th><th>Reason</th><th>Event digest</th></tr></thead><tbody>{events.map(event => <tr key={event.id}><td>{timestamp(event.created_at)}</td><td>{event.actor_name || 'Admin account'}</td><td><b>{event.action}</b></td><td>{event.target_type}{event.target_id ? ' #' + event.target_id : ''}</td><td>{event.reason || '—'}</td><td><code>{event.event_hash}</code></td></tr>)}</tbody></table></div>{!events.length && <p className="operations-empty">No administrative actions have been recorded.</p>}</section>
    <section className="operations-card"><CardHeading icon={LockKeyhole} title="Access safeguards" subtitle="Current boundaries and missing controls"/><Capability name="Server-side permission checks" status="connected"/><Capability name="MFA on Super Admin sign-in" status="connected"/><Capability name="Secondary approval for privileged role changes" status="connected"/><Capability name="Immediate administrator session revocation" status="connected"/><p className="operations-card-note">The application enforces append-only audit records and verifies a hash chain. Database-owner access remains outside this application boundary.</p></section>
  </>;
}
function BackupConfig({ data }: { data: Operations }) {
  return <>
    <section className="operations-card"><CardHeading icon={HardDrive} title="Backup and recovery" subtitle="No backup provider is connected to this DWP deployment"/><div className="operations-callout"><AlertTriangle size={19}/><div><b>Backup status cannot be verified</b><p>The current Docker setup does not define a backup schedule, external backup store, integrity check or restore test.</p></div></div><Capability name="Backup schedule" status={data.capabilities.backup_provider ?? 'not_configured'}/><Capability name="Backup integrity verification" status={data.capabilities.backup_provider ?? 'not_configured'}/><Capability name="Test restore history" status={data.capabilities.backup_provider ?? 'not_configured'}/><Capability name="Approved production restore" status="not_configured"/></section>
    <section className="operations-card"><CardHeading icon={Activity} title="Configuration and alerts" subtitle="Operational configuration is visible here but not editable"/><Capability name="Feature flags" status="not_configured"/><Capability name="System alert ownership and acknowledgement" status="not_configured"/><Capability name="Central log retention and export policy" status="not_configured"/><Capability name="Database changes" status={data.capabilities.database_changes ?? 'not_configured'}/><p className="operations-card-note">The current project includes no feature-flag service or centralized alert manager. Configuration changes need a reviewed and audited workflow before they are enabled.</p></section>
  </>;
}

function Stat({ icon: Icon, label, value, detail, tone }: { icon: LucideIcon; label: string; value: string; detail: string; tone: string }) {
  return <article className={`operations-stat ${tone}`}><div className="operations-stat-label"><Icon size={16}/><span>{label}</span></div><b>{value}</b><small>{detail}</small></article>;
}
function CardHeading({ icon: Icon, title, subtitle }: { icon: LucideIcon; title: string; subtitle: string }) {
  return <div className="operations-card-heading"><span><Icon size={17}/></span><div><h2>{title}</h2><p>{subtitle}</p></div></div>;
}
function State({ value }: { value: string }) {
  const normalized = value.toLowerCase(); const tone = ['operational', 'connected', 'success', 'enabled', 'healthy', 'verified'].includes(normalized) ? 'good' : ['degraded', 'failed', 'warning', 'tampered'].includes(normalized) ? 'bad' : 'neutral';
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

type IamRole = 'worker' | 'employer' | 'support_admin' | 'finance_admin' | 'security_admin' | 'system_admin' | 'super_admin';
type IamAccount = { id: number; display_name: string; email: string; account_type: 'worker' | 'employer'; is_active: boolean; is_staff: boolean; role: IamRole | 'unassigned_admin'; created_at: string };
const roleLabels: Record<IamRole, string> = { worker: 'Worker', employer: 'Employer', support_admin: 'Support Admin', finance_admin: 'Finance Admin', security_admin: 'Security Admin', system_admin: 'System Administrator', super_admin: 'Super Admin' };

type PermissionMatrix = { role: string; actions: string[]; resources: { key: string; label: string; permissions: Record<string, boolean> }[] };
type RoleChange = { id: number; target_name: string; target_email: string; requested_by_id: number; requested_by_name: string; previous_role: string; requested_role: IamRole; reason: string; created_at: string };

export function RoleManagementPage({ token, currentAdminId }: { token: string; currentAdminId: number }) {
  const [accounts, setAccounts] = useState<IamAccount[]>([]);
  const [search, setSearch] = useState('');
  const [drafts, setDrafts] = useState<Record<number, IamRole | 'unassigned_admin'>>({});
  const [selected, setSelected] = useState<IamAccount | null>(null);
  const [reason, setReason] = useState('');
  const [otp, setOtp] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [selectedRole, setSelectedRole] = useState('support_admin');
  const [matrix, setMatrix] = useState<PermissionMatrix | null>(null);
  const [permissionDraft, setPermissionDraft] = useState<Record<string, boolean>>({});
  const [permissionReason, setPermissionReason] = useState('');
  const [permissionOtp, setPermissionOtp] = useState('');
  const [pending, setPending] = useState<RoleChange[]>([]);
  const [decisionTarget, setDecisionTarget] = useState<{ request: RoleChange; decision: 'approve' | 'reject' } | null>(null);
  const [decisionReason, setDecisionReason] = useState('');
  const [decisionOtp, setDecisionOtp] = useState('');
  const [decisionBusy, setDecisionBusy] = useState(false);

  const loadAccounts = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch(API + '/admin/iam/accounts/?search=' + encodeURIComponent(search), { headers: { Authorization: 'Bearer ' + token } });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail ?? 'Accounts could not be loaded.');
      setAccounts(body.results as IamAccount[]);
      setError('');
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Accounts could not be loaded.'); }
    finally { setLoading(false); }
  }, [search, token]);

  const loadGovernance = useCallback(async () => {
    try {
      const [permissionResponse, requestResponse] = await Promise.all([
        fetch(API + '/admin/iam/permissions/?role=' + selectedRole, { headers: { Authorization: 'Bearer ' + token } }),
        fetch(API + '/admin/iam/role-changes/', { headers: { Authorization: 'Bearer ' + token } }),
      ]);
      handleAdminUnauthorized(permissionResponse);
      handleAdminUnauthorized(requestResponse);
      const [permissionBody, requestBody] = await Promise.all([
        permissionResponse.json().catch(() => ({})), requestResponse.json().catch(() => ({})),
      ]);
      if (!permissionResponse.ok) throw new Error(permissionBody.detail ?? 'Permission settings could not be loaded.');
      if (!requestResponse.ok) throw new Error(requestBody.detail ?? 'Pending role changes could not be loaded.');
      const next = permissionBody as PermissionMatrix;
      setMatrix(next);
      setPermissionDraft(Object.fromEntries(next.resources.flatMap(resource => next.actions.map(action => [resource.key + '.' + action, resource.permissions[action] ?? false]))));
      setPending(requestBody.results as RoleChange[]);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'IAM data could not be loaded.'); }
  }, [selectedRole, token]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadAccounts(), search ? 220 : 0);
    return () => window.clearTimeout(timer);
  }, [loadAccounts, search]);
  useEffect(() => { void loadGovernance(); }, [loadGovernance]);

  function beginChange(account: IamAccount) {
    const role = drafts[account.id] ?? account.role;
    if (role === account.role) return;
    setSelected(account); setReason(''); setOtp(''); setError(''); setNotice('');
  }

  async function saveRole(event: React.FormEvent) {
    event.preventDefault();
    if (!selected) return;
    const role = drafts[selected.id] ?? selected.role;
    if (role === 'unassigned_admin') { setError('Choose one of the available roles.'); return; }
    setSaving(true); setError('');
    try {
      const response = await fetch(API + '/admin/iam/accounts/' + selected.id + '/role/', {
        method: 'PATCH', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: JSON.stringify({ role, reason, otp }),
      });
      handleAdminUnauthorized(response);
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail ?? 'Role change was rejected.');
      if (response.status === 202) setNotice(body.detail ?? 'Role change is awaiting a second Super Admin approval.');
      else {
        setAccounts(current => current.map(account => account.id === selected.id ? body as IamAccount : account));
        setNotice(selected.display_name + ' is now assigned ' + roleLabels[role] + '.');
      }
      setSelected(null);
      await Promise.all([loadAccounts(), loadGovernance()]);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Role change was rejected.'); }
    finally { setSaving(false); }
  }

  async function savePermissions(event: React.FormEvent) {
    event.preventDefault();
    if (!matrix || matrix.role === 'super_admin') return;
    const changes = matrix.resources.flatMap(resource => matrix.actions.flatMap(action => {
      const current = resource.permissions[action] ?? false;
      const next = permissionDraft[resource.key + '.' + action] ?? false;
      return current === next ? [] : [{ resource: resource.key, action, granted: next }];
    }));
    if (!changes.length) { setError('Change at least one permission before saving.'); return; }
    setSaving(true); setError(''); setNotice('');
    try {
      const response = await fetch(API + '/admin/iam/permissions/', {
        method: 'PATCH', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: JSON.stringify({ role: selectedRole, changes, reason: permissionReason, otp: permissionOtp }),
      });
      handleAdminUnauthorized(response);
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail ?? 'Permissions could not be saved.');
      const next = body as PermissionMatrix;
      setMatrix(next);
      setPermissionDraft(Object.fromEntries(next.resources.flatMap(resource => next.actions.map(action => [resource.key + '.' + action, resource.permissions[action] ?? false]))));
      setPermissionReason(''); setPermissionOtp('');
      setNotice('Saved ' + changes.length + ' permission change(s). ' + (body.invalidated_sessions ?? 0) + ' affected administrator session(s) were revoked.');
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Permissions could not be saved.'); }
    finally { setSaving(false); }
  }

  async function decideRoleChange(event: React.FormEvent) {
    event.preventDefault();
    if (!decisionTarget) return;
    setDecisionBusy(true); setError(''); setNotice('');
    try {
      const response = await fetch(API + '/admin/iam/role-changes/' + decisionTarget.request.id + '/decision/', {
        method: 'POST', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision: decisionTarget.decision, reason: decisionReason, otp: decisionOtp }),
      });
      handleAdminUnauthorized(response);
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail ?? 'The role change could not be decided.');
      setNotice('Role change ' + body.status + '.');
      setDecisionTarget(null); setDecisionReason(''); setDecisionOtp('');
      await Promise.all([loadAccounts(), loadGovernance()]);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'The role change could not be decided.'); }
    finally { setDecisionBusy(false); }
  }

  const permissionChangesExist = matrix?.role !== 'super_admin' && matrix?.resources.some(resource =>
    matrix.actions.some(action => (permissionDraft[resource.key + '.' + action] ?? false) !== (resource.permissions[action] ?? false))
  );

  return <div className="page-content iam-page">
    <PageHeading eyebrow="SUPER ADMIN · IDENTITY & ACCESS" title="Role management" description="Assign administrative roles, tune per-action grants, and review sensitive changes in one place."/>
    <div className="iam-guardrail"><LockKeyhole size={17}/><span>Every role and permission change requires Super Admin MFA and a reason. Changes to Finance, Security, System Administrator and Super Admin access require approval by a different Super Admin. Approved changes revoke the target administrator’s active sessions.</span></div>
    {notice && <div className="table-notice"><ShieldCheck size={15}/>{notice}</div>}
    {error && <div className="global-error"><AlertTriangle size={16}/>{error}</div>}
    <IamPanel title="Pending sensitive role changes" subtitle="A different Super Admin must provide MFA before the requested role is applied.">
      {!pending.length ? <p className="iam-no-pending">There are no role changes waiting for approval.</p> : <div className="iam-pending-list">{pending.map(item => <article className="iam-pending-card" key={item.id}><div><b>{item.target_name}</b><small>{item.target_email}</small><p>{roleLabels[item.previous_role as IamRole] ?? item.previous_role} → {roleLabels[item.requested_role]} · requested by {item.requested_by_name}</p><small>{item.reason}</small></div><div className="iam-pending-actions"><button className="action-link" disabled={item.requested_by_id === currentAdminId} title={item.requested_by_id === currentAdminId ? 'A different Super Admin must decide this request.' : undefined} onClick={() => { setDecisionTarget({ request: item, decision: 'approve' }); setDecisionReason(''); setDecisionOtp(''); }}>Approve</button><button className="action-link danger" disabled={item.requested_by_id === currentAdminId} onClick={() => { setDecisionTarget({ request: item, decision: 'reject' }); setDecisionReason(''); setDecisionOtp(''); }}>Reject</button></div></article>)}</div>}
      {decisionTarget && <form className="iam-confirm iam-decision-form" onSubmit={decideRoleChange}><div className="iam-confirm-heading"><b>{decisionTarget.decision === 'approve' ? 'Approve' : 'Reject'} sensitive role change</b><small>{decisionTarget.request.target_name} → {roleLabels[decisionTarget.request.requested_role]}</small></div><label>Decision reason<textarea required minLength={8} value={decisionReason} onChange={event => setDecisionReason(event.target.value)} placeholder="Record the approval or rejection reason."/></label><label>Your Super Admin MFA code<input required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={decisionOtp} onChange={event => setDecisionOtp(event.target.value.replace(/\D/g, '').slice(0, 6))}/></label><button type="button" className="iam-close" onClick={() => setDecisionTarget(null)}>Cancel</button><button className="primary-button" disabled={decisionBusy || decisionReason.trim().length < 8 || decisionOtp.length !== 6}>{decisionBusy ? 'Saving…' : 'Confirm decision'}</button></form>}
    </IamPanel>
    <IamPanel title="Accounts & roles" subtitle="Roles are attached to existing worker or employer identities; account type remains unchanged.">
      <IamSearch search={search} setSearch={setSearch} placeholder="Search account name or email"/>
      <IamTable headers={["Account", "Platform type", "Current role", "Assign role", "Status", "Action"]} loading={loading} empty={!accounts.length}>
        {accounts.map(account => {
          const draft = drafts[account.id] ?? account.role;
          const options: IamRole[] = [account.account_type, 'support_admin', 'finance_admin', 'security_admin', 'system_admin', 'super_admin'];
          const self = account.id === currentAdminId;
          return <tr key={account.id}><td><b>{account.display_name}</b><small className="cell-sub">{account.email || ('Account #' + account.id)}</small></td><td>{account.account_type === 'worker' ? 'Worker' : 'Employer'}</td><td><span className="iam-current-role">{account.role === 'unassigned_admin' ? 'Unassigned Admin' : roleLabels[account.role]}</span></td><td><select className="iam-role-select" aria-label={'Role for ' + account.display_name} value={draft} onChange={event => setDrafts(current => ({ ...current, [account.id]: event.target.value as IamRole }))}>{account.role === 'unassigned_admin' && <option value="unassigned_admin">Unassigned Admin</option>}{options.map(option => <option key={option} value={option}>{roleLabels[option]}</option>)}</select></td><td><State value={account.is_active ? 'active' : 'suspended'}/></td><td><button className="action-link" disabled={self || draft === account.role || saving} title={self ? 'Use another Super Admin to change your own role.' : undefined} onClick={() => beginChange(account)}>{self ? 'Your account' : 'Review change'}</button></td></tr>;
        })}
      </IamTable>
      {selected && <form className="iam-confirm" onSubmit={saveRole}><div className="iam-confirm-heading"><div><b>Confirm role change</b><small>{selected.display_name}: {selected.role === 'unassigned_admin' ? 'Unassigned Admin' : roleLabels[selected.role]} → {roleLabels[drafts[selected.id] as IamRole]}</small></div><button type="button" className="iam-close" onClick={() => setSelected(null)}>Cancel</button></div><label>Reason for the change<textarea required minLength={8} value={reason} onChange={event => setReason(event.target.value)} placeholder="Explain the access change and business need."/></label><label>Current Super Admin MFA code<input required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={otp} onChange={event => setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))}/></label><p>Promoted administrators need MFA provisioned before they can sign in to the Admin Portal.</p><button className="primary-button" type="submit" disabled={saving || reason.trim().length < 8 || otp.length !== 6}>{saving ? 'Applying…' : 'Submit role change'}</button></form>}
    </IamPanel>
    <IamPanel title="Granular permission configuration" subtitle="Select a role to review the effective backend grants. Super Admin retains full platform authority.">
      <label className="iam-role-picker">Administrative role<select className="iam-role-select" value={selectedRole} onChange={event => setSelectedRole(event.target.value)}>{(['support_admin', 'finance_admin', 'security_admin', 'system_admin', 'super_admin'] as const).map(role => <option key={role} value={role}>{roleLabels[role]}</option>)}</select></label>
      {matrix && <form onSubmit={savePermissions}><div className="iam-permission-scroll"><table className="iam-permission-table"><thead><tr><th>Resource</th>{matrix.actions.map(action => <th key={action}>{action}</th>)}</tr></thead><tbody>{matrix.resources.map(resource => <tr key={resource.key}><th scope="row">{resource.label}</th>{matrix.actions.map(action => <td key={action}><input aria-label={roleLabels[matrix.role as IamRole] + ' ' + action + ' ' + resource.label} type="checkbox" checked={matrix.role === 'super_admin' || (permissionDraft[resource.key + '.' + action] ?? false)} disabled={matrix.role === 'super_admin' || saving} onChange={event => setPermissionDraft(current => ({ ...current, [resource.key + '.' + action]: event.target.checked }))}/></td>)}</tr>)}</tbody></table></div>{matrix.role !== 'super_admin' && <div className="iam-permission-save"><label>Reason for permission changes<textarea required minLength={8} value={permissionReason} onChange={event => setPermissionReason(event.target.value)} placeholder="Explain why the role needs this access."/></label><label>Current Super Admin MFA code<input required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={permissionOtp} onChange={event => setPermissionOtp(event.target.value.replace(/\D/g, '').slice(0, 6))}/></label><button className="primary-button" disabled={saving || !permissionChangesExist || permissionReason.trim().length < 8 || permissionOtp.length !== 6}>{saving ? 'Saving…' : 'Save permission changes'}</button></div>}</form>}
    </IamPanel>
    <IamPanel title="Role boundaries" subtitle="The same dashboard shell adapts its available modules and data to these grants.">
      <div className="iam-boundaries"><div><b>Support Admin</b><span>Worker and employer account support, organizations, listings and submitted work.</span></div><div><b>Finance Admin</b><span>Transaction, payout, revenue and reconciliation data.</span></div><div><b>Security Admin</b><span>Security operations, authentication history and audit review.</span></div><div><b>System Administrator</b><span>Infrastructure, health, database and backup visibility.</span></div><div><b>Super Admin</b><span>Full platform access, role assignment and permission configuration.</span></div></div>
    </IamPanel>
  </div>;
}
function PageHeading({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return <header className="page-heading"><div><span className="eyebrow">{eyebrow}</span><h1>{title}</h1><p>{description}</p></div></header>;
}

function IamPanel({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return <section className="panel iam-panel"><div className="panel-heading"><div><h2>{title}</h2><p>{subtitle}</p></div></div>{children}</section>;
}
function IamSearch({ search, setSearch, placeholder }: { search: string; setSearch: (value: string) => void; placeholder: string }) {
  return <div className="table-tools"><label className="table-search"><Activity size={15}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder={placeholder}/></label></div>;
}
function IamTable({ headers, loading, empty, children }: { headers: string[]; loading: boolean; empty: boolean; children: ReactNode }) {
  return <div className="table-scroll"><table className="data-table"><thead><tr>{headers.map(header => <th key={header}>{header}</th>)}</tr></thead><tbody>{loading ? <tr><td colSpan={headers.length} className="table-empty">Loading accounts…</td></tr> : empty ? <tr><td colSpan={headers.length} className="table-empty">No accounts matched.</td></tr> : children}</tbody></table></div>;
}
