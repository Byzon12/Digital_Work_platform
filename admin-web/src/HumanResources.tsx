import { useCallback, useEffect, useState } from 'react';
import { Activity, Banknote, BriefcaseBusiness, CheckCircle2, Clock3, Coffee, Users } from 'lucide-react';
import { handleAdminUnauthorized } from './adminSession';
import { API } from './apiConfig';
import './hr-attendance.css';

type Admin = { id: number; username: string; display_name: string; role: string; permissions: string[] };
type Session = { id: number; user: number; staff_name: string; role: string; clocked_in_at: string; clocked_out_at: string | null; status: string; payable_seconds: number; hourly_rate: string | null; estimated_pay_minor: number | null; currency: string; earnings_status: string; breaks: { id: number; started_at: string; ended_at: string | null }[]; adjustments: { id: number; requested_by: number; seconds_delta: number; reason: string; status: string; created_at: string; decided_by: number | null }[] };
type Staff = { id: number; name: string; username: string; email: string; role: string; phone: string; hourly_rate: string | null; rate_effective_from: string | null; attendance_status: string };
type Rate = { id: number; user: number; staff_name: string; hourly_rate: string; currency: string; effective_from: string; reason: string; created_by: number; approved_by: number | null; status: string };
type PayrollItem = { id: number; user_id: number; name: string; username: string; role: string; hourly_rate_snapshot: string; payable_seconds: number; base_amount_minor: number; bonus_amount_minor: number; adjustment_amount_minor: number; gross_amount_minor: number; currency: string; status: string; approved_by: number | null; approved_at: string | null; approval_reason?: string; payments: { id: number; attempt: number; status: string; payment_reference: string; last_error: string }[] };
type Bonus = { id: number; user: number; staff_name: string; amount_minor: number; reason: string; status: string; created_by: number; approved_by: number | null };
type Period = { id: number; start_date: string; end_date: string; status: string; created_by: number; created_by_name: string; approved_by: number | null; total_amount_minor: number; item_count: number; items: PayrollItem[]; bonuses: Bonus[] };
type PaymentRow = { id: number; user_id: number; name: string; role: string; period_start: string; period_end: string; payable_seconds: number; base_amount_minor: number; bonus_amount_minor: number; gross_amount_minor: number; currency: string; status: string; payments: { id: number; status: string; payment_reference: string; last_error: string; created_at: string }[] };
type Overview = { total_staff: number; clocked_in: number; pending_attendance: number; pending_adjustments: number; outstanding_payroll_minor: number; outstanding_payroll_by_currency?: Record<string, number>; financial_totals: Record<string, Record<string, { credits: number; debits: number }>>; payroll_trend: { start_date: string; end_date: string; amount_minor: number; status: string }[] };
type ApiPage<T> = { count: number; results: T[]; payment_mode?: string };
type AccruedStaff = { user_id: number; staff_name?: string; name?: string; username: string; role: string; sessions: number; payable_seconds: number; amounts_by_currency: Record<string, number> };
type PayrollData = ApiPage<Period> & { unbatched_attendance: AccruedStaff[]; unbatched_attendance_by_currency: Record<string, number> };

async function api<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Authorization', `Bearer ${token}`);
  if (init.body) headers.set('Content-Type', 'application/json');
  const response = await fetch(`${API}/admin${path}`, { ...init, headers });
  handleAdminUnauthorized(response);
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    const detail = result.detail ?? Object.values(result).flat().join(' ') ?? 'The request failed.';
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return response.json() as Promise<T>;
}

function can(admin: Admin, resource: string, action: string) { return admin.permissions.includes(`${resource}.${action}`); }
function mfaPayload(reason: string) {
  const password = window.prompt('Re-enter your current administrator password for this financial action.');
  if (password === null) return null;
  const mfa_code = window.prompt('Enter your current six-digit authenticator code.');
  if (mfa_code === null) return null;
  return { password, mfa_code, reason };
}

function ExportCsv({ token, resource, setError }: { token: string; resource: string; setError: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  async function download() {
    setBusy(true);
    try {
      const response = await fetch(`${API}/admin/exports/${resource}/`, { headers: { Authorization: `Bearer ${token}` } });
      handleAdminUnauthorized(response);
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? 'Export was not allowed.');
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a'); link.href = url; link.download = `dwp-${resource}.csv`; link.click();
      URL.revokeObjectURL(url);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Export failed.'); }
    finally { setBusy(false); }
  }
  return <button className="text-link" disabled={busy} onClick={() => void download()}>{busy ? 'Preparing export…' : 'Export CSV'}</button>;
}

function currency(minor: number, code = 'KES') {
  const digits = new Intl.NumberFormat('en', { style: 'currency', currency: code }).resolvedOptions().maximumFractionDigits ?? 2;
  return new Intl.NumberFormat('en-KE', { style: 'currency', currency: code, maximumFractionDigits: digits }).format(minor / 10 ** digits);
}
function dateLabel(value: string | null) { return value ? new Date(value).toLocaleString() : '—'; }
function duration(seconds: number) { const hours = Math.floor(seconds / 3600).toString().padStart(2, '0'); const minutes = Math.floor(seconds % 3600 / 60).toString().padStart(2, '0'); const rest = Math.floor(seconds % 60).toString().padStart(2, '0'); return `${hours}:${minutes}:${rest}`; }
function Status({ value }: { value: string }) { return <span className={`status-tag ${value.toLowerCase().replaceAll('_', '-')}`}>{value.replaceAll('_', ' ')}</span>; }
function Heading({ title, description, action }: { title: string; description: string; action?: React.ReactNode }) { return <div className="page-heading"><div><div className="page-eyebrow">FINANCE · HUMAN RESOURCES</div><h1>{title}</h1><p>{description}</p></div>{action}</div>; }
function Panel({ title, subtitle, action, children }: { title: string; subtitle?: string; action?: React.ReactNode; children: React.ReactNode }) { return <section className="panel hr-panel"><header className="panel-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>{children}</section>; }
function ErrorLine({ error }: { error: string }) { return error ? <div className="health-error-message" role="alert">{error}</div> : null; }

export function QuickAttendance({ token, canAct, onOpen }: { token: string; canAct: boolean; onOpen: () => void }) {
  const [session, setSession] = useState<Session | null>(null);
  const [completed, setCompleted] = useState<Session | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [syncedAt, setSyncedAt] = useState(Date.now());
  const [clockNow, setClockNow] = useState(Date.now());
  const refresh = useCallback(() => api<{ current: Session | null; results: Session[] }>('/hr/my-attendance/', token).then(value => {
    setSession(value.current); setSyncedAt(Date.now());
    setCompleted(value.current ? null : value.results.find(item => item.clocked_out_at) ?? null);
    setError('');
  }).catch(cause => setError(cause instanceof Error ? cause.message : 'Attendance is unavailable.')), [token]);
  useEffect(() => { void refresh(); const timer = window.setInterval(() => void refresh(), 30_000); return () => window.clearInterval(timer); }, [refresh]);
  useEffect(() => { const timer = window.setInterval(() => setClockNow(Date.now()), 1000); return () => window.clearInterval(timer); }, []);
  async function act(action: string) {
    setBusy(true); setError('');
    try {
      const value = await api<Session>('/hr/my-attendance/action/', token, { method: 'POST', body: JSON.stringify({ action }) });
      setSyncedAt(Date.now());
      if (value.clocked_out_at) { setSession(null); setCompleted(value); }
      else { setSession(value); if (action === 'clock_in') setCompleted(null); }
    }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Attendance action failed.'); }
    finally { setBusy(false); }
  }
  const onBreak = !!session?.breaks.some(item => !item.ended_at);
  const activeSeconds = session
    ? session.payable_seconds + (onBreak ? 0 : Math.max(0, Math.floor((clockNow - syncedAt) / 1000)))
    : completed?.payable_seconds ?? 0;
  const shown = session ?? completed;
  return <section className={`hr-sidebar-attendance ${session ? 'is-clocked-in' : ''}`} aria-label="Staff attendance">
    <div className="hr-sidebar-attendance-top"><span className={`hr-clock-dot ${session ? 'active' : ''}`}/><button className="hr-sidebar-attendance-label" onClick={onOpen}>{session ? 'Clocked in' : 'Staff attendance'}</button><b className="hr-sidebar-timer">{duration(activeSeconds)}</b></div>
    <div className="hr-sidebar-pay">{shown?.estimated_pay_minor !== null && shown?.estimated_pay_minor !== undefined ? <><b>{currency(shown.estimated_pay_minor, shown.currency)}</b><span>{session ? 'estimated so far' : 'last session estimate'}</span></> : <span>{shown?.earnings_status === 'rate_not_set' ? 'Pay rate not set' : 'No completed session yet'}</span>}</div>
    {canAct && <div className="hr-sidebar-actions"><button className="hr-sidebar-action primary" disabled={busy} onClick={() => void act(session ? 'clock_out' : 'clock_in')}>{busy ? 'Saving…' : session ? 'Clock out' : 'Clock in'}</button>{session && <button className="hr-sidebar-action" disabled={busy} onClick={() => void act(onBreak ? 'break_end' : 'break_start')}>{onBreak ? 'End break' : 'Break'}</button>}</div>}
    {completed && !session && <small className="hr-sidebar-attendance-note">{completed.earnings_status === 'approved_attendance' ? 'Attendance approved' : 'Pending attendance approval'}</small>}
    {error && <button className="hr-sidebar-attendance-error" onClick={onOpen}>{error}</button>}
  </section>;
}

export function HumanResources({ token, admin, section, setError }: { token: string; admin: Admin; section: string; setError: (error: string) => void }) {
  if (section === 'staff') return <StaffPage token={token} canExport={can(admin, 'hr_staff', 'export')} setError={setError}/>;
  if (section === 'attendance') return <AttendancePage token={token} adminId={admin.id} canApprove={can(admin, 'hr_attendance', 'approve')} canExport={can(admin, 'hr_attendance', 'export')} setError={setError}/>;
  if (section === 'pay-rates') return <PayRatesPage token={token} admin={admin} canCreate={can(admin, 'pay_rates', 'create')} canApprove={can(admin, 'pay_rates', 'approve')} canExport={can(admin, 'pay_rates', 'export')} setError={setError}/>;
  if (section === 'payroll') return <PayrollPage token={token} admin={admin} canCreate={can(admin, 'payroll', 'create')} canApprove={can(admin, 'payroll', 'approve')} canProcess={can(admin, 'staff_payments', 'create') && can(admin, 'staff_payments', 'approve')} canExport={can(admin, 'payroll', 'export')} setError={setError}/>;
  if (section === 'expenses') return <ExpensesPage token={token} admin={admin} canCreate={can(admin, 'operational_expenses', 'create')} canApprove={can(admin, 'operational_expenses', 'approve')} canExport={can(admin, 'operational_expenses', 'export')} setError={setError}/>;
  if (section === 'payment-history') return <PaymentHistoryPage token={token} canExport={can(admin, 'staff_payments', 'export')} setError={setError}/>;
  if (section === 'reports') return <ReportsPage token={token} canExport={can(admin, 'financial_reports', 'export')} setError={setError}/>;
  return <OverviewPage token={token} canExport={can(admin, 'hr_staff', 'export')} setError={setError}/>;
}

function useAdminLoad<T>(token: string, path: string) {
  const [data, setData] = useState<T | null>(null); const [loading, setLoading] = useState(true); const [error, setError] = useState(''); const [version, setVersion] = useState(0);
  const reload = useCallback(() => setVersion(value => value + 1), []);
  useEffect(() => { let alive = true; setLoading(true); api<T>(path, token).then(result => { if (alive) { setData(result); setError(''); } }).catch(cause => { if (alive) setError(cause instanceof Error ? cause.message : 'Data could not be loaded.'); }).finally(() => { if (alive) setLoading(false); }); return () => { alive = false; }; }, [path, token, version]);
  return { data, loading, error, reload };
}

function OverviewPage({ token, canExport, setError }: { token: string; canExport: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<Overview>(token, '/hr/overview/');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  const data = result.data;
  const totals = data?.financial_totals ?? {};
  const sumKind = (kind: string) => Object.values(totals[kind] ?? {}).reduce((sum, amount) => sum + amount.credits, 0);
  const cards = data ? [
    { title: 'Administrative staff', value: String(data.total_staff), icon: Users },
    { title: 'Currently clocked in', value: String(data.clocked_in), icon: Clock3 },
    { title: 'Attendance awaiting approval', value: String(data.pending_attendance + data.pending_adjustments), icon: CheckCircle2 },
    { title: 'Payroll awaiting settlement', value: Object.entries(data.outstanding_payroll_by_currency ?? { KES: data.outstanding_payroll_minor }).map(([code, amount]) => currency(amount, code)).join(' · ') || currency(0), icon: Banknote },
    { title: 'Worker payments', value: currency(sumKind('work_payment')), icon: BriefcaseBusiness },
    { title: 'Employer deposits', value: currency(sumKind('deposit')), icon: Banknote },
    { title: 'DWP revenue', value: currency(sumKind('platform_fee')), icon: Activity },
    { title: 'Staff payroll recorded', value: currency(sumKind('staff_payroll')), icon: Users },
  ] : [];
  return <div className="page-content"><Heading title="Human Resources & Finance" description="Administrative attendance, staff payroll and platform ledger oversight." action={canExport ? <ExportCsv token={token} resource="hr_staff" setError={setError}/> : undefined}/><ErrorLine error={result.error}/>
    {result.loading ? <div className="loading-card">Loading HR and finance data…</div> : data && <>
      <div className="stat-grid hr-stat-grid">{cards.map(card => <article className="stat-card" key={card.title}><div className="stat-icon blue"><card.icon size={17}/></div><span>{card.title}</span><b>{card.value}</b></article>)}</div>
      <div className="dashboard-grid"><Panel title="Payroll periods" subtitle="Calculated values from approved attendance"><div className="hr-period-trend">{data.payroll_trend.length ? data.payroll_trend.map(period => <div key={period.start_date}><span>{period.start_date} — {period.end_date}</span><b>{currency(period.amount_minor)}</b><Status value={period.status}/></div>) : <p>No payroll periods have been created.</p>}</div></Panel>
        <Panel title="Ledger coverage" subtitle="Platform activity totals from immutable ledger entries"><div className="hr-summary-list">{Object.entries(totals).map(([kind, currencies]) => <div key={kind}><span>{kind.replaceAll('_', ' ')}</span><b>{Object.entries(currencies).map(([code, value]) => currency(value.credits, code)).join(' · ') || '—'}</b></div>)}</div></Panel></div>
    </>}
  </div>;
}

function StaffPage({ token, canExport, setError }: { token: string; canExport: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<ApiPage<Staff>>(token, '/hr/staff/');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  return <div className="page-content"><Heading title="Administrative staff" description={`${result.data?.count ?? '—'} staff accounts with platform administrator roles.`} action={canExport ? <ExportCsv token={token} resource="hr_staff" setError={setError}/> : undefined}/><ErrorLine error={result.error}/><Panel title="Staff management" subtitle="Directory, current approved pay rate and live attendance state"><div className="table-wrap"><table><thead><tr><th>Staff member</th><th>Role</th><th>Pay rate</th><th>Attendance</th><th>Contact</th></tr></thead><tbody>{result.data?.results.map(person => <tr key={person.id}><td><b>{person.name}</b><small className="cell-sub">{person.email}</small></td><td><Status value={person.role}/></td><td>{person.hourly_rate ? `${person.hourly_rate} KES/hr` : 'No approved rate'}{person.rate_effective_from && <small className="cell-sub">Effective {person.rate_effective_from}</small>}</td><td><Status value={person.attendance_status}/></td><td>{person.phone}</td></tr>)}</tbody></table>{!result.loading && !result.data?.results.length && <div className="loading-card">No active administrator staff accounts were found.</div>}</div></Panel></div>;
}

function attendanceDecision(token: string, session: Session, decision: 'approve' | 'reject', setError: (error: string) => void, reload: () => void) {
  const reason = window.prompt(`Reason to ${decision} attendance for ${session.staff_name}:`)?.trim(); if (!reason) return;
  api(`/hr/attendance/${session.id}/decision/`, token, { method: 'POST', body: JSON.stringify({ decision, reason }) }).then(reload).catch(cause => setError(cause instanceof Error ? cause.message : 'Attendance decision failed.'));
}
function adjustmentDecision(token: string, id: number, decision: 'approve' | 'reject', setError: (error: string) => void, reload: () => void) {
  const reason = window.prompt(`Reason to ${decision} this time adjustment:`)?.trim(); if (!reason) return;
  api(`/hr/attendance/adjustments/${id}/decision/`, token, { method: 'POST', body: JSON.stringify({ decision, reason }) }).then(reload).catch(cause => setError(cause instanceof Error ? cause.message : 'Adjustment decision failed.'));
}
function AttendancePage({ token, adminId, canApprove, canExport, setError }: { token: string; adminId: number; canApprove: boolean; canExport: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<ApiPage<Session>>(token, '/hr/attendance/');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  return <div className="page-content"><Heading title="Attendance records" description="Review clock-in, clock-out, breaks and submitted time adjustments." action={canExport ? <ExportCsv token={token} resource="hr_attendance" setError={setError}/> : undefined}/><ErrorLine error={result.error}/><Panel title="Administrative attendance" subtitle={`${result.data?.count ?? '—'} sessions · payable time excludes recorded breaks`}><div className="table-wrap"><table><thead><tr><th>Staff</th><th>Clock in</th><th>Clock out</th><th>Breaks</th><th>Payable time</th><th>Status{canApprove ? ' and actions' : ''}</th></tr></thead><tbody>{result.data?.results.map(session => <tr key={session.id}><td><b>{session.staff_name}</b><small className="cell-sub">{session.role}</small></td><td>{dateLabel(session.clocked_in_at)}</td><td>{dateLabel(session.clocked_out_at)}</td><td>{session.breaks.length} · {duration(session.breaks.reduce((total, item) => total + (item.ended_at ? (new Date(item.ended_at).getTime() - new Date(item.started_at).getTime()) / 1000 : 0), 0))}</td><td><b>{duration(session.payable_seconds)}</b></td><td><Status value={session.status}/>{canApprove && session.status === 'pending' && (session.user === adminId ? <small className="cell-sub">Awaiting another administrator’s review</small> : <div className="row-actions"><button className="action-link" onClick={() => attendanceDecision(token, session, 'approve', setError, result.reload)}>Approve</button><button className="action-link danger" onClick={() => attendanceDecision(token, session, 'reject', setError, result.reload)}>Reject</button></div>)}</td></tr>)}</tbody></table></div></Panel>
    {canApprove && <Panel title="Attendance adjustments" subtitle="A second Finance Admin or Super Admin must approve each request"><div className="hr-adjustment-list">{result.data?.results.flatMap(session => session.adjustments.filter(item => item.status === 'pending').map(item => <div key={item.id}><div><b>{session.staff_name}</b><span>{item.seconds_delta > 0 ? '+' : ''}{duration(Math.abs(item.seconds_delta))} · {item.reason}</span></div>{item.requested_by === adminId ? <small className="cell-sub">Awaiting another administrator’s review</small> : <><button className="action-link" onClick={() => adjustmentDecision(token, item.id, 'approve', setError, result.reload)}>Approve</button><button className="action-link danger" onClick={() => adjustmentDecision(token, item.id, 'reject', setError, result.reload)}>Reject</button></>}</div>))}</div></Panel>}</div>;
}

function PayRatesPage({ token, admin, canCreate, canApprove, canExport, setError }: { token: string; admin: Admin; canCreate: boolean; canApprove: boolean; canExport: boolean; setError: (error: string) => void }) {
  const rates = useAdminLoad<ApiPage<Rate>>(token, '/hr/pay-rates/');
  const staff = useAdminLoad<ApiPage<Staff>>(token, '/hr/staff/');
  const [user, setUser] = useState(''); const [hourly, setHourly] = useState(''); const [effective, setEffective] = useState(new Date().toISOString().slice(0, 10)); const [reason, setReason] = useState(''); const [busy, setBusy] = useState(false);
  useEffect(() => { if (rates.error) setError(rates.error); if (staff.error) setError(staff.error); }, [rates.error, staff.error, setError]);
  async function createRate(event: React.FormEvent) {
    event.preventDefault(); const why = reason.trim(); if (!why) return;
    setBusy(true);
    try { await api('/hr/pay-rates/', token, { method: 'POST', body: JSON.stringify({ reason: why, user_id: Number(user), hourly_rate: hourly, effective_from: effective }) }); setReason(''); setHourly(''); rates.reload(); staff.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'The pay-rate change failed.'); }
    finally { setBusy(false); }
  }
  async function approve(rate: Rate) {
    if (rate.created_by === admin.id) { setError('A different administrator must approve this pay-rate change.'); return; }
    const why = window.prompt(`Approve ${rate.staff_name}'s KES ${rate.hourly_rate}/hr rate? Reason:`)?.trim(); if (!why) return;
    try { await api(`/hr/pay-rates/${rate.id}/approve/`, token, { method: 'POST', body: JSON.stringify({ reason: why }) }); rates.reload(); staff.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Pay-rate approval failed.'); }
  }
  return <div className="page-content"><Heading title="Pay rate configuration" description="Finance Admins and Super Admins can save a rate directly. Each change is dated, versioned and audit logged; payroll payments retain their separate approval controls." action={canExport ? <ExportCsv token={token} resource="pay_rates" setError={setError}/> : undefined}/>{canCreate && <Panel title="Add an hourly rate" subtitle="The rate is active immediately from its effective date. Prior rate records and payroll snapshots remain unchanged."><form className="hr-form-grid" onSubmit={event => void createRate(event)}><label>Staff member<select required value={user} onChange={event => setUser(event.target.value)}><option value="">Select staff</option>{staff.data?.results.map(person => <option key={person.id} value={person.id}>{person.name} · {person.role}</option>)}</select></label><label>Hourly rate (KES)<input required type="number" min="0.01" step="0.01" value={hourly} onChange={event => setHourly(event.target.value)}/></label><label>Effective from<input required type="date" value={effective} onChange={event => setEffective(event.target.value)}/></label><label className="hr-wide">Reason<textarea required value={reason} onChange={event => setReason(event.target.value)} rows={2}/></label><button className="refresh-button" disabled={busy || !user}>{busy ? 'Saving…' : 'Save pay rate'}</button></form></Panel>}
    <Panel title="Pay-rate history" subtitle={`${rates.data?.count ?? '—'} immutable rate records; the latest record for an effective date is used`}><div className="table-wrap"><table><thead><tr><th>Staff member</th><th>Hourly rate</th><th>Effective date</th><th>Reason</th><th>Status</th><th>Action</th></tr></thead><tbody>{rates.data?.results.map(rate => <tr key={rate.id}><td>{rate.staff_name}</td><td>{rate.currency} {rate.hourly_rate}/hr</td><td>{rate.effective_from}</td><td>{rate.reason}</td><td><Status value={rate.status}/></td><td>{canApprove && rate.status === 'pending' && rate.created_by !== admin.id && <button className="action-link" onClick={() => void approve(rate)}>Activate legacy rate</button>}</td></tr>)}</tbody></table></div></Panel></div>;
}

function PayrollPage({ token, admin, canCreate, canApprove, canProcess, canExport, setError }: { token: string; admin: Admin; canCreate: boolean; canApprove: boolean; canProcess: boolean; canExport: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<PayrollData>(token, '/hr/payroll/periods/');
  const staff = useAdminLoad<ApiPage<Staff>>(token, '/hr/staff/');
  const [start, setStart] = useState(''); const [end, setEnd] = useState(''); const [bonusUser, setBonusUser] = useState(''); const [bonusPeriod, setBonusPeriod] = useState(''); const [bonusAmount, setBonusAmount] = useState(''); const [bonusReason, setBonusReason] = useState(''); const [busy, setBusy] = useState('');
  useEffect(() => { if (result.error) setError(result.error); if (staff.error) setError(staff.error); }, [result.error, staff.error, setError]);
  async function run(path: string, payload: Record<string, unknown>, label: string) {
    const enteredReason = window.prompt(`Reason for ${label.toLowerCase()}:`, String(payload.reason ?? '').trim())?.trim();
    if (!enteredReason) return;
    setBusy(path);
    try { await api(path, token, { method: 'POST', body: JSON.stringify({ ...payload, reason: enteredReason }) }); result.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : `${label} failed.`); }
    finally { setBusy(''); }
  }
  async function createPeriod(event: React.FormEvent) {
    event.preventDefault(); const reason = window.prompt('Reason for creating this payroll period:')?.trim(); if (!reason) return;
    try { await api('/hr/payroll/periods/', token, { method: 'POST', body: JSON.stringify({ start_date: start, end_date: end, reason }) }); setStart(''); setEnd(''); result.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not create payroll period.'); }
  }
  async function createBonus(event: React.FormEvent) {
    event.preventDefault();
    try { await api('/hr/payroll/bonuses/', token, { method: 'POST', body: JSON.stringify({ period_id: Number(bonusPeriod), user_id: Number(bonusUser), amount_kes: bonusAmount, reason: bonusReason }) }); setBonusReason(''); setBonusAmount(''); result.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not submit staff bonus.'); }
  }
  const accruedByCurrency = result.data?.unbatched_attendance_by_currency ?? {};
  return <div className="page-content"><Heading title="Payroll management" description="Approved attendance accrues here automatically. Calculate it into a period, then require an independent item review before Pay Now or Bulk Payment." action={canExport ? <ExportCsv token={token} resource="payroll" setError={setError}/> : undefined}/>
    {result.data?.payment_mode === 'mock' && <div className="table-notice"><CheckCircle2 size={15}/>Payroll is in mock mode. Settlement and ledger entries are simulations; no money is transferred.</div>}
    <Panel title="Approved attendance awaiting payroll" subtitle="Live approved hours not yet included in a payroll period; these amounts are also included in each staff member's My Payments balance."><div className="hr-summary-list"><div><span>Unbatched earnings</span><b>{Object.entries(accruedByCurrency).map(([code, amount]) => currency(amount, code)).join(' · ') || currency(0)}</b></div><div><span>Staff with approved hours</span><b>{result.data?.unbatched_attendance.length ?? 0}</b></div></div>{(result.data?.unbatched_attendance.length ?? 0) > 0 && <div className="table-wrap"><table><thead><tr><th>Staff member</th><th>Approved hours</th><th>Sessions</th><th>Accrued amount</th></tr></thead><tbody>{result.data?.unbatched_attendance.map(person => <tr key={person.user_id}><td><b>{person.staff_name ?? person.name}</b><small className="cell-sub">{person.role}</small></td><td>{(person.payable_seconds / 3600).toFixed(2)}</td><td>{person.sessions}</td><td>{Object.entries(person.amounts_by_currency).map(([code, amount]) => currency(amount, code)).join(' · ')}</td></tr>)}</tbody></table></div>}</Panel>
    {canCreate && <Panel title="Create payment period" subtitle="Periods cannot overlap; all eligible clocked-out attendance must be reviewed before calculation."><form className="hr-form-grid" onSubmit={event => void createPeriod(event)}><label>Period start<input required type="date" value={start} onChange={event => setStart(event.target.value)}/></label><label>Period end<input required type="date" value={end} onChange={event => setEnd(event.target.value)}/></label><button className="refresh-button" disabled={!start || !end}>Create draft period</button></form></Panel>}
    {canCreate && <Panel title="Add a funded staff bonus" subtitle="Bonuses need independent approval and are included in the period calculation."><form className="hr-form-grid" onSubmit={event => void createBonus(event)}><label>Draft period<select required value={bonusPeriod} onChange={event => setBonusPeriod(event.target.value)}><option value="">Select draft period</option>{result.data?.results.filter(period => period.status === 'draft').map(period => <option key={period.id} value={period.id}>{period.start_date} — {period.end_date}</option>)}</select></label><label>Staff member<select required value={bonusUser} onChange={event => setBonusUser(event.target.value)}><option value="">Select staff</option>{staff.data?.results.map(person => <option key={person.id} value={person.id}>{person.name}</option>)}</select></label><label>Bonus (KES)<input required type="number" min="0.01" step="0.01" value={bonusAmount} onChange={event => setBonusAmount(event.target.value)}/></label><label>Reason<input required value={bonusReason} onChange={event => setBonusReason(event.target.value)}/></label><button className="refresh-button">Request bonus</button></form></Panel>}
    <ErrorLine error={result.error}/>
    {result.data?.results.map(period => <Panel key={period.id} title={`Payroll · ${period.start_date} to ${period.end_date}`} subtitle={`${period.item_count} staff items · ${currency(period.total_amount_minor)} · created by ${period.created_by_name}`} action={<Status value={period.status}/> }>
      <div className="hr-period-actions">{canCreate && period.status === 'draft' && <button className="refresh-button" disabled={busy !== ''} onClick={() => void run(`/hr/payroll/periods/${period.id}/calculate/`, {}, 'Calculate payroll')}>Calculate from approved attendance</button>}{canApprove && period.status === 'pending_approval' && period.created_by !== admin.id && <button className="refresh-button" disabled={busy !== ''} onClick={() => void run(`/hr/payroll/periods/${period.id}/approve/`, { reason: 'Independent payroll review' }, 'Approve eligible staff payments')}>Review and approve eligible payments</button>}{canProcess && ['approved', 'processing', 'partial'].includes(period.status) && period.items.some(item => ['ready', 'failed'].includes(item.status) && item.approved_by !== null && item.approved_by !== admin.id) && <button className="refresh-button" disabled={busy !== ''} onClick={() => void run(`/hr/payroll/periods/${period.id}/process/`, { reason: 'Initiate approved payroll batch' }, 'Bulk Payment')}>{busy.includes(`/hr/payroll/periods/${period.id}/process/`) ? 'Sending…' : 'Bulk Payment'}</button>}</div>
      {period.bonuses.length > 0 && <div className="hr-bonus-list"><b>Bonus requests</b>{period.bonuses.map(bonus => <div key={bonus.id}><span>{bonus.staff_name} · {currency(bonus.amount_minor)} · {bonus.reason}</span><Status value={bonus.status}/>{canApprove && bonus.status === 'pending' && bonus.created_by !== admin.id && period.status === 'draft' && <button className="action-link" onClick={() => void run(`/hr/payroll/bonuses/${bonus.id}/decision/`, { decision: 'approve', reason: 'Approve staff bonus' }, 'Approve bonus')}>Approve bonus</button>}</div>)}</div>}
      <div className="table-wrap"><table><thead><tr><th>Staff</th><th>Approved hours</th><th>Rate snapshot</th><th>Base</th><th>Bonus / adjustment</th><th>Total</th><th>Independent review / payment</th></tr></thead><tbody>{period.items.map(item => <tr key={item.id}><td><b>{item.name}</b><small className="cell-sub">{item.role}</small></td><td>{(item.payable_seconds / 3600).toFixed(2)}</td><td>{item.hourly_rate_snapshot} KES/hr</td><td>{currency(item.base_amount_minor, item.currency)}</td><td>{currency(item.bonus_amount_minor + item.adjustment_amount_minor, item.currency)}</td><td><b>{currency(item.gross_amount_minor, item.currency)}</b></td><td><Status value={item.status}/>{item.approved_by && <small className="cell-sub">Reviewed by admin #{item.approved_by}</small>}{canApprove && ['approved', 'processing', 'partial'].includes(period.status) && ['ready', 'failed'].includes(item.status) && !item.approved_by && item.user_id !== admin.id && <button className="action-link" disabled={busy !== ''} onClick={() => void run(`/hr/payroll/periods/${period.id}/approve-item/`, { item_id: item.id, reason: 'Independent staff payment review' }, 'Approve payment')}>Approve payment</button>}{canApprove && item.user_id === admin.id && item.status !== 'paid' && <small className="cell-sub">Your payment requires another administrator’s review</small>}{canProcess && ['approved', 'processing', 'partial'].includes(period.status) && ['ready', 'failed'].includes(item.status) && item.approved_by !== null && item.approved_by !== admin.id && <button className="action-link" disabled={busy !== ''} onClick={() => void run(`/hr/payroll/periods/${period.id}/process/`, { item_id: item.id, reason: 'Initiate independently approved staff payment' }, 'Pay Now')}>{busy.includes(`/hr/payroll/periods/${period.id}/process/`) ? 'Sending…' : 'Pay Now'}</button>}{item.approved_by === admin.id && item.status !== 'paid' && <small className="cell-sub">Reviewer cannot initiate this payment</small>}</td></tr>)}</tbody></table>{period.items.length === 0 && <div className="loading-card">Calculate this period after confirming approved attendance and rates.</div>}</div>
    </Panel>)}
  </div>;
}

type Expense = { id: number; category: string; vendor: string; description: string; external_reference: string; amount_minor: number; currency: string; status: string; created_by: number; created_by_name: string; approved_by: number | null; ledger_reference: string };
function ExpensesPage({ token, admin, canCreate, canApprove, canExport, setError }: { token: string; admin: Admin; canCreate: boolean; canApprove: boolean; canExport: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<ApiPage<Expense>>(token, '/hr/operational-expenses/');
  const [category, setCategory] = useState(''); const [vendor, setVendor] = useState(''); const [description, setDescription] = useState(''); const [reference, setReference] = useState(''); const [amount, setAmount] = useState(''); const [busy, setBusy] = useState(false);
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  async function createExpense(event: React.FormEvent) {
    event.preventDefault();
    const reason = description.trim(); const auth = mfaPayload(reason); if (!auth) return;
    setBusy(true);
    try { await api('/hr/operational-expenses/', token, { method: 'POST', body: JSON.stringify({ ...auth, category, vendor, description, external_reference: reference, amount, currency: 'KES' }) }); setCategory(''); setVendor(''); setDescription(''); setReference(''); setAmount(''); result.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Could not record the expense.'); }
    finally { setBusy(false); }
  }
  async function decide(expense: Expense, decision: 'approve' | 'reject') {
    if (expense.created_by === admin.id) { setError('A different administrator must approve this expense.'); return; }
    const reason = window.prompt(`Reason to ${decision} this expense:`)?.trim(); if (!reason) return;
    const auth = mfaPayload(reason); if (!auth) return;
    try { await api(`/hr/operational-expenses/${expense.id}/decision/`, token, { method: 'POST', body: JSON.stringify({ ...auth, decision }) }); result.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'The expense decision failed.'); }
  }
  return <div className="page-content"><Heading title="Operational expenses" description="Approved expense records post balanced, immutable entries to the shared DWP ledger." action={canExport ? <ExportCsv token={token} resource="operational_expenses" setError={setError}/> : undefined}/><ErrorLine error={result.error}/>{canCreate && <Panel title="Record an expense" subtitle="Enter the external receipt or provider reference. A separate Finance Admin or Super Admin approves ledger posting."><form className="hr-form-grid" onSubmit={event => void createExpense(event)}><label>Category<input required value={category} onChange={event => setCategory(event.target.value)} placeholder="Hosting, software, travel…"/></label><label>Vendor<input value={vendor} onChange={event => setVendor(event.target.value)}/></label><label>Amount (KES)<input required type="number" min="0.01" step="0.01" value={amount} onChange={event => setAmount(event.target.value)}/></label><label>Receipt / external reference<input required value={reference} onChange={event => setReference(event.target.value)}/></label><label className="hr-wide">Description<textarea required rows={2} value={description} onChange={event => setDescription(event.target.value)}/></label><button className="refresh-button" disabled={busy}>{busy ? 'Saving…' : 'Submit for ledger approval'}</button></form></Panel>}<Panel title="Expense records" subtitle={`${result.data?.count ?? '—'} recorded expense requests`}><div className="table-wrap"><table><thead><tr><th>Expense</th><th>Vendor / reference</th><th>Amount</th><th>Prepared by</th><th>Status</th><th>Ledger / action</th></tr></thead><tbody>{result.data?.results.map(expense => <tr key={expense.id}><td><b>{expense.category}</b><small className="cell-sub">{expense.description}</small></td><td>{expense.vendor || '—'}<small className="cell-sub">{expense.external_reference}</small></td><td>{currency(expense.amount_minor, expense.currency)}</td><td>{expense.created_by_name}</td><td><Status value={expense.status}/></td><td>{expense.ledger_reference ? <code>{expense.ledger_reference}</code> : canApprove && expense.status === 'pending' && expense.created_by !== admin.id ? <div className="row-actions"><button className="action-link" onClick={() => void decide(expense, 'approve')}>Approve</button><button className="action-link danger" onClick={() => void decide(expense, 'reject')}>Reject</button></div> : 'Awaiting independent review'}</td></tr>)}</tbody></table></div></Panel></div>;
}

function PaymentHistoryPage({ token, canExport, setError }: { token: string; canExport: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<ApiPage<PaymentRow>>(token, '/hr/staff-payments/');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  const items = result.data?.results ?? [];
  return <div className="page-content"><Heading title="Staff payment history" description="Historical payroll snapshots and provider settlement state from the DWP ledger." action={canExport ? <ExportCsv token={token} resource="staff_payments" setError={setError}/> : undefined}/><ErrorLine error={result.error}/>{result.data?.payment_mode === 'mock' && <div className="table-notice"><CheckCircle2 size={15}/>Payroll is in mock mode. Settlement and ledger entries are simulations; no money is transferred.</div>}<Panel title="Administrative payroll payments" subtitle={`${items.length} payroll line items`}><div className="table-wrap"><table><thead><tr><th>Staff member</th><th>Period</th><th>Base</th><th>Bonus</th><th>Total</th><th>Settlement</th><th>Provider reference</th></tr></thead><tbody>{items.map(item => <tr key={item.id}><td><b>{item.name}</b><small className="cell-sub">{item.role}</small></td><td>{item.period_start} — {item.period_end}</td><td>{currency(item.base_amount_minor, item.currency)}</td><td>{currency(item.bonus_amount_minor, item.currency)}</td><td>{currency(item.gross_amount_minor, item.currency)}</td><td><Status value={item.status}/></td><td>{item.payments.map(payment => payment.payment_reference || payment.last_error || payment.status).join(' · ') || 'Not initiated'}</td></tr>)}</tbody></table>{!result.loading && !items.length && <div className="loading-card">Payroll payment history will appear after a period is calculated.</div>}</div></Panel></div>;
}

function ReportsPage({ token, canExport, setError }: { token: string; canExport: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<{ financial_totals: Overview['financial_totals'] }>(token, '/hr/financial-reports/');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  return <div className="page-content"><Heading title="Financial reports" description="Worker payouts, employer transactions, DWP revenue and staff payroll share the immutable finance ledger." action={canExport ? <ExportCsv token={token} resource="financial_reports" setError={setError}/> : undefined}/><ErrorLine error={result.error}/><Panel title="Ledger reconciliation totals" subtitle="Totals are grouped by currency and transaction category from posted journal entries."><div className="table-wrap"><table><thead><tr><th>Ledger category</th><th>Currency</th><th>Debits</th><th>Credits</th><th>Net</th></tr></thead><tbody>{Object.entries(result.data?.financial_totals ?? {}).flatMap(([kind, currencies]) => Object.entries(currencies).map(([code, totals]) => <tr key={`${kind}-${code}`}><td>{kind.replaceAll('_', ' ')}</td><td>{code}</td><td>{currency(totals.debits, code)}</td><td>{currency(totals.credits, code)}</td><td>{currency(totals.credits - totals.debits, code)}</td></tr>))}</tbody></table></div></Panel></div>;
}

export function MyAttendancePage({ token, canAct, setError }: { token: string; canAct: boolean; setError: (error: string) => void }) {
  const result = useAdminLoad<{ current: Session | null; results: Session[] }>(token, '/hr/my-attendance/');
  const [busy, setBusy] = useState(false); const [session, setSession] = useState(''); const [minutes, setMinutes] = useState(''); const [reason, setReason] = useState(''); const [notice, setNotice] = useState('');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  async function action(actionName: string) {
    setBusy(true); setNotice('');
    try { await api('/hr/my-attendance/action/', token, { method: 'POST', body: JSON.stringify({ action: actionName }) }); result.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Attendance action failed.'); }
    finally { setBusy(false); }
  }
  async function requestAdjustment(event: React.FormEvent) {
    event.preventDefault();
    try { await api('/hr/attendance/adjustments/', token, { method: 'POST', body: JSON.stringify({ session_id: Number(session), seconds_delta: Math.round(Number(minutes) * 60), reason }) }); setNotice('Attendance adjustment sent for independent approval.'); setReason(''); setMinutes(''); result.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Adjustment request failed.'); }
  }
  const current = result.data?.current;
  return <div className="page-content"><Heading title="My attendance" description="Server-calculated payable hours and estimated earnings. Attendance approval is required before payroll can settle the amount."/><ErrorLine error={result.error}/><Panel title="Current attendance" subtitle={current ? `Clocked in ${dateLabel(current.clocked_in_at)}` : 'No active attendance session'}><div className="hr-attendance-clock"><div><span>Payable time so far</span><b>{duration(current?.payable_seconds ?? 0)}</b>{current?.estimated_pay_minor !== null && current?.estimated_pay_minor !== undefined ? <small>Estimated earnings: <strong>{currency(current.estimated_pay_minor, current.currency)}</strong> · pending until attendance approval</small> : current?.earnings_status === 'rate_not_set' ? <small>No approved hourly rate is configured for this session.</small> : null}</div><div className="hr-clock-actions">{canAct && <><button className="refresh-button" disabled={busy || !!current} onClick={() => void action('clock_in')}>Clock in</button><button className="refresh-button" disabled={busy || !current} onClick={() => void action('clock_out')}>Clock out</button>{current && <button className="refresh-button" disabled={busy} onClick={() => void action(current.breaks.some(item => !item.ended_at) ? 'break_end' : 'break_start')}><Coffee size={14}/>{current.breaks.some(item => !item.ended_at) ? 'End break' : 'Start break'}</button>}</>}</div></div></Panel>
    <Panel title="Attendance history" subtitle="Estimated earnings use the applicable rate and server-recorded payable time. Approved attendance is included in payroll."><div className="table-wrap"><table><thead><tr><th>Clock in</th><th>Clock out</th><th>Breaks</th><th>Payable time</th><th>Estimated earnings</th><th>Status</th></tr></thead><tbody>{result.data?.results.map(item => <tr key={item.id}><td>{dateLabel(item.clocked_in_at)}</td><td>{dateLabel(item.clocked_out_at)}</td><td>{item.breaks.length}</td><td>{duration(item.payable_seconds)}</td><td>{item.estimated_pay_minor !== null ? <><b>{currency(item.estimated_pay_minor, item.currency)}</b><small className="cell-sub">{item.earnings_status === 'approved_attendance' ? 'Attendance approved' : 'Pending attendance approval'}</small></> : 'Rate not configured'}</td><td><Status value={item.status}/></td></tr>)}</tbody></table></div></Panel>
    {canAct && <Panel title="Request a missed-time correction" subtitle="Explain the change; another administrator must approve it before payroll uses it."><form className="hr-form-grid" onSubmit={event => void requestAdjustment(event)}><label>Clocked-out session<select required value={session} onChange={event => setSession(event.target.value)}><option value="">Select session</option>{result.data?.results.filter(item => item.clocked_out_at).map(item => <option key={item.id} value={item.id}>{new Date(item.clocked_in_at).toLocaleString()} · {duration(item.payable_seconds)}</option>)}</select></label><label>Adjustment in minutes<input required type="number" step="1" value={minutes} onChange={event => setMinutes(event.target.value)} placeholder="Use a negative value to remove time"/></label><label className="hr-wide">Reason<textarea required value={reason} onChange={event => setReason(event.target.value)} rows={2}/></label><button className="refresh-button" disabled={!session || !minutes || !reason.trim()}>Request correction</button></form>{notice && <div className="table-notice"><CheckCircle2 size={15}/>{notice}</div>}</Panel>}</div>;
}

export function MyPaymentsPage({ token, setError }: { token: string; setError: (error: string) => void }) {
  const result = useAdminLoad<{ count: number; payment_mode: string; summary: { total_clocked_seconds: number; approved_working_seconds: number; hourly_rate: string | null; hourly_rate_currency: string; pending_earnings_minor: number; paid_earnings_minor: number; pending_earnings_by_currency: Record<string, number>; paid_earnings_by_currency: Record<string, number> }; results: { id: number | string; source: string; period_start: string; period_end: string; payable_seconds: number; base_amount_minor: number; bonus_amount_minor: number; adjustment_amount_minor: number; gross_amount_minor: number; currency: string; status: string; payments: { status: string; payment_reference: string; last_error: string; created_at: string }[] }[] }>(token, '/hr/my-payments/');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  useEffect(() => { const refresh = window.setInterval(result.reload, 30000); return () => window.clearInterval(refresh); }, [result.reload]);
  const summary = result.data?.summary;
  const amountList = (amounts: Record<string, number> | undefined) => Object.entries(amounts ?? {}).map(([code, amount]) => currency(amount, code)).join(' · ') || currency(0);
  return <div className="page-content"><Heading title="My payments" description="Approved clocked hours, your effective pay rate, accrued earnings and confirmed payment history."/><ErrorLine error={result.error}/>{result.data?.payment_mode === 'mock' && <div className="table-notice"><CheckCircle2 size={15}/>Payroll is in mock mode. Settlement and ledger entries are simulations; no money is transferred.</div>}{summary && <div className="stat-grid hr-stat-grid"><article className="stat-card"><div className="stat-icon blue"><Clock3 size={17}/></div><span>Total clocked hours</span><b>{(summary.total_clocked_seconds / 3600).toFixed(2)}</b><small>{duration(summary.total_clocked_seconds)}</small></article><article className="stat-card"><div className="stat-icon blue"><Banknote size={17}/></div><span>Current hourly rate</span><b>{summary.hourly_rate ? `${summary.hourly_rate} ${summary.hourly_rate_currency}/hr` : 'Not configured'}</b><small>Effective approved HR rate</small></article><article className="stat-card"><div className="stat-icon blue"><Activity size={17}/></div><span>Pending earnings</span><b>{amountList(summary.pending_earnings_by_currency)}</b><small>Approved attendance and unpaid payroll items</small></article><article className="stat-card"><div className="stat-icon blue"><CheckCircle2 size={17}/></div><span>Paid earnings</span><b>{amountList(summary.paid_earnings_by_currency)}</b><small>Confirmed provider or mock settlements</small></article></div>}<Panel title="Payment and attendance history" subtitle="Approved sessions appear here immediately, then remain represented by their payroll statement after a period is calculated."><div className="table-wrap"><table><thead><tr><th>Source / period</th><th>Approved hours</th><th>Base pay</th><th>Bonus</th><th>Total</th><th>Status / provider reference</th></tr></thead><tbody>{result.data?.results.map(item => <tr key={`${item.source}-${item.id}`}><td><b>{item.source === 'approved_attendance' ? 'Approved attendance' : 'Payroll period'}</b><small className="cell-sub">{item.period_start} — {item.period_end}</small></td><td>{(item.payable_seconds / 3600).toFixed(2)}</td><td>{currency(item.base_amount_minor, item.currency)}</td><td>{currency(item.bonus_amount_minor, item.currency)}</td><td><b>{currency(item.gross_amount_minor, item.currency)}</b></td><td><Status value={item.source === 'approved_attendance' ? 'pending' : item.status}/>{item.source === 'approved_attendance' && <small className="cell-sub">Awaiting payroll period</small>}{item.payments.map(payment => <small className="cell-sub" key={`${payment.created_at}-${payment.status}`}>{payment.payment_reference || payment.last_error || payment.status}</small>)}</td></tr>)}</tbody></table>{!result.loading && !result.data?.results.length && <div className="loading-card">No approved attendance or payroll statements are available yet.</div>}</div></Panel></div>;
}
