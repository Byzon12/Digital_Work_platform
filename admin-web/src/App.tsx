import { Component, useEffect, useMemo, useState } from 'react';
import {
  Activity, AlertCircle, ArrowDownLeft, ArrowUpRight, BarChart3, Bell, BriefcaseBusiness, Building2,
  CheckCircle2, ChevronDown, CircleDollarSign, ClipboardCheck, ClipboardList, FileClock, Filter, Globe2,
  LayoutDashboard, LockKeyhole, LogOut, Menu, Search, Settings, Shield, ShieldCheck, Sparkles, Users, Clock3,
  UserRound, XCircle,
} from 'lucide-react';
import SystemOperations, { RoleManagementPage } from './SystemOperations';
import ClientTelemetryPanel, { type ClientTelemetry } from './ClientTelemetryPanel';
import AdminAccountSettings, {accountRequest} from './AdminAccountSettings';
import {ThemeButton, setAppearance, type Appearance} from './theme';
import AccountManagementPage from './AccountManagement';
import { HumanResources, MyAttendancePage, MyPaymentsPage, QuickAttendance } from './HumanResources';
import './hr.css';
import { handleAdminUnauthorized } from './adminSession';
import './admin-notifications.css';
import { API } from './apiConfig';

type Admin = { id: number; username: string; display_name: string; email: string; role: string; groups: string[]; permissions: string[] };
type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };
type UserRow = { id: number; username: string; display_name: string; email: string; account_type: 'worker' | 'employer'; is_active: boolean; is_staff: boolean; is_superuser: boolean; date_joined: string; groups: string[] };
type OrgRow = { id: number; name: string; country_code: string; owner: string; is_verified: boolean; created_at: string };
type ListingRow = { id: number; title: string; organization_name: string; status: string; currency: string; compensation_minor: number; escrow_status: string | null; escrow_payment_mode: string | null; can_reopen: boolean; created_at: string };
type TaskRow = { id: number; status: string; updated_at: string; listing__title: string; worker__display_name: string };
type LedgerRow = { id: number; reference: string; kind: string; currency: string; memo: string; is_mock: boolean; owner: string; debit_minor: number; credit_minor: number; created_at: string };
type AuditRow = { id: number; actor_name: string; action: string; target_type: string; target_id: string; reason: string; previous_hash: string; event_hash: string; created_at: string };
type Overview = { totals: Record<string, number>; platform_fees: Record<string, number>; growth_30d: { date: string; workers: number; employers: number }[]; jobs_30d: { day: string; total: number }[]; attention: Record<string, number>; telemetry?: ClientTelemetry | { available: boolean; message: string } };
type Health = { services: { name: string; status: string; latency_ms: number | null }[]; client_telemetry?: ClientTelemetry; checked_at: string };

async function request<T>(path: string, token?: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set('Content-Type', 'application/json');
  if (token) headers.set('Authorization', `Bearer ${token}`);
  const response = await fetch(`${API}/admin${path}`, { ...init, headers });
  handleAdminUnauthorized(response);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body.detail ?? Object.values(body).flat().join(' ') ?? 'Request failed.';
    throw new Error(String(detail));
  }
  return response.json() as Promise<T>;
}
type NavEntry = { label: string; icon: typeof LayoutDashboard; children?: { label: string; page: string }[] };
const navGroups: { title: string; items: NavEntry[] }[] = [
  { title: 'Overview', items: [{ label: 'Dashboard', icon: LayoutDashboard }, { label: 'Analytics', icon: BarChart3 }, { label: 'Live monitoring', icon: Activity }] },
  { title: 'Management', items: [
    { label: 'Workers', icon: UserRound, children: [
      { label: 'All workers', page: 'Workers:all' }, { label: 'Active workers', page: 'Workers:active' },
      { label: 'Pending verification', page: 'Workers:pending-verification' }, { label: 'Suspended workers', page: 'Workers:suspended' },
      { label: 'Account management', page: 'Workers:account-management' },
    ] },
    { label: 'Employers', icon: Building2, children: [
      { label: 'All employers', page: 'Employers:all' }, { label: 'Active employers', page: 'Employers:active' },
      { label: 'Pending verification', page: 'Employers:pending-verification' }, { label: 'Suspended employers', page: 'Employers:suspended' },
      { label: 'Organizations', page: 'Employers:organizations' }, { label: 'Account management', page: 'Employers:account-management' },
    ] },
    { label: 'Jobs & projects', icon: BriefcaseBusiness }, { label: 'Tasks', icon: ClipboardList }, { label: 'Quality assurance', icon: ClipboardCheck },
  ] },
  { title: 'Finance', items: [
    { label: 'Transactions', icon: ArrowDownLeft }, { label: 'Withdrawals', icon: ArrowUpRight },
    { label: 'Revenue', icon: CircleDollarSign },
    { label: 'Human Resources', icon: Users, children: [
      { label: 'HR overview', page: 'Human Resources:overview' },
      { label: 'Staff management', page: 'Human Resources:staff' },
      { label: 'Attendance records', page: 'Human Resources:attendance' },
      { label: 'Pay rate configuration', page: 'Human Resources:pay-rates' },
      { label: 'Payroll management', page: 'Human Resources:payroll' },
      { label: 'Operational expenses', page: 'Human Resources:expenses' },
      { label: 'Payment history', page: 'Human Resources:payment-history' },
      { label: 'Financial reports', page: 'Human Resources:reports' },
    ] },
    { label: 'My attendance', icon: Clock3 }, { label: 'My payments', icon: CircleDollarSign },
  ] },
  { title: 'System', items: [{ label: 'Operations & Security', icon: Shield }, { label: 'Identity & access', icon: LockKeyhole }, { label: 'Disputes', icon: AlertCircle }, { label: 'Announcements', icon: Bell }, { label: 'System health', icon: Activity }, { label: 'Security', icon: Shield }, { label: 'Audit logs', icon: FileClock }, { label: 'Settings', icon: Settings }] },
];
const pagePermissions: Record<string, string[]> = {
  Dashboard: ['dashboard.view'], Analytics: ['analytics.view'], 'Live monitoring': ['live_monitoring.view'],
  Workers: ['workers.view'], Employers: ['employers.view', 'organizations.view'], 'Employers:organizations': ['organizations.view'], 'Jobs & projects': ['listings.view'],
  Tasks: ['tasks.view'], 'Quality assurance': ['tasks.view'], Disputes: ['disputes.view'],
  Transactions: ['transactions.view'], Withdrawals: ['payouts.view'], Revenue: ['revenue.view'],
  'Operations & Security': ['security_operations.view', 'infrastructure.view', 'database.view', 'backups.view'],
  'System health': ['system_health.view'], Security: ['security_operations.view'],
  'Audit logs': ['audit_logs.view'], 'Identity & access': ['role_management.view'],
  Announcements: ['system_settings.update'], Settings: ['account_settings.view'],
  'Human Resources': ['hr_staff.view'], 'Human Resources:overview': ['hr_staff.view'],
  'Human Resources:staff': ['hr_staff.view'], 'Human Resources:attendance': ['hr_attendance.view'],
  'Human Resources:pay-rates': ['pay_rates.view'], 'Human Resources:payroll': ['payroll.view'],
  'Human Resources:expenses': ['operational_expenses.view'],
  'Human Resources:payment-history': ['staff_payments.view'], 'Human Resources:reports': ['financial_reports.view'],
  'My attendance': ['my_attendance.view'], 'My payments': ['my_payments.view'],
};

function can(admin: Admin, resource: string, action: string = 'view') { return admin.permissions.includes(`${resource}.${action}`); }
function canAny(admin: Admin, permissionKeys: string[]) { return permissionKeys.some(key => admin.permissions.includes(key)); }
function canOpenPage(admin: Admin, page: string) {
  if (page.startsWith('Employers:') && page !== 'Employers:organizations') return can(admin, 'employers')
  if (page === 'Employers:organizations') return can(admin, 'organizations', 'view');
  if (pagePermissions[page]) return canAny(admin, pagePermissions[page]);
  const base = page.split(':')[0];
  return canAny(admin, pagePermissions[base] ?? []);
}

function fmtNumber(value: number) { return new Intl.NumberFormat('en').format(value); }
function fmtDate(value: string) { return new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }); }
function money(minor: number, currency: string) {
  const digits = new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits ?? 2;
  return new Intl.NumberFormat('en', { style: 'currency', currency, maximumFractionDigits: digits }).format(minor / 10 ** digits);
}

import {useLayoutEffect} from 'react'
import {useRoute, useParam, slug, destination, navigateRoute, forgetRoute, rememberRoute} from './navigation'
const routes = new Map(navGroups.flatMap(group => group.items.flatMap(item =>
  (item.children?.map(child => child.page) ?? [item.label]).map(label =>
    ['/admin/' + slug(label), label] as const))))
function permittedPage(admin: Admin, path: string) {
  const clean = path.split(/[?#]/)[0].replace(/\/$/, '')
  const label = routes.get(clean)
  if (!label || !canOpenPage(admin, label)) return ''
  return label
}

function useAdminPage(admin: Admin | null) {
  const route = useRoute()
  const [ready, setReady] = useState<number | null>(null)
  useLayoutEffect(() => {
    if (!admin) { setReady(null); return }
    const owner = 'admin:' + admin.id
    const fallback = [...routes.keys()].find(path => permittedPage(admin, path))
    const next = ready === admin.id ? route : destination(owner, fallback ?? '/')
    if (fallback) {
      const allowed = permittedPage(admin, next) && (!history.state?.owner || history.state.owner === owner)
      navigateRoute(allowed ? next : fallback, true)
      rememberRoute(owner)
    }
    setReady(admin.id)
  }, [route, admin, ready])
  return admin && ready === admin.id && history.state?.owner === 'admin:' + admin.id
    ? permittedPage(admin, route) : ''
}

export default function App() {
  const [token, setToken] = useState(sessionStorage.getItem('dwp.admin.access'));
  const [admin, setAdmin] = useState<Admin | null>(null);
  const page = useAdminPage(admin)
  const [sessionError, setSessionError] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState('');
  const [menuOpen, setMenuOpen] = useState(false);
  const [expandedMenus, setExpandedMenus] = useState<Record<string, boolean>>({ Workers: true, Employers: true, 'Human Resources': true });
  const [search, setSearch] = useState('');

  const [loginBusy, setLoginBusy] = useState(false);

  useEffect(() => {
    if (!token) return;
    let active = true
    accountRequest<{preferences?: {theme: Appearance}}>('/me/', token)
      .then(profile => { if (active) setAppearance(profile.preferences?.theme) })
      .catch(() => { /* Keep the last local appearance while offline. */ })
    request<Admin>('/me/', token).then(value => { if(active) setAdmin(value) }).catch(() => {
      if (!active) return
      if (sessionStorage.getItem('dwp.admin.access')) setSessionError(true)
      else { setToken(null); setAdmin(null) }
    });
    return () => {active = false}
  }, [token, attempt]);

  useEffect(() => {
    const revoked = () => { setToken(null); setAdmin(null); setError('This administrator session was revoked. Sign in again.'); };
    window.addEventListener('dwp-admin-session-revoked', revoked);
    return () => window.removeEventListener('dwp-admin-session-revoked', revoked);
  }, []);

  function logout() {
    forgetRoute()
    history.replaceState(null,'','/')
    setSearch('')
    setSessionError(false)
    sessionStorage.removeItem('dwp.admin.access'); setToken(null); setAdmin(null);
  }

  if (token && !admin) return <main className="loading-card">{sessionError
    ? <button onClick={()=>{setSessionError(false);setAttempt(n=>n+1)}}>Retry loading permissions</button>
    : 'Loading permissions...'}</main>
  if (!token || !admin) return <Login busy={loginBusy} setBusy={setLoginBusy} onSuccess={(access, profile) => {
    sessionStorage.setItem('dwp.admin.access', access); setToken(access); setAdmin(profile); setError('');
  }} />;

  function navigate(label: string) {
    const child = navGroups.flatMap(g => g.items).find(item => item.label === label)
      ?.children?.find(item => admin && canOpenPage(admin, item.page))
    const path = '/admin/' + slug(child?.page ?? label)
    if (admin && permittedPage(admin, path)) navigateRoute(path)
    setSearch('')
    setMenuOpen(false)
  }
  const adminRoleLabel = admin.role.split('_').map(part => part.charAt(0).toUpperCase() + part.slice(1)).join(' ');
  const currentPageLabel = page.includes(':') ? page.split(':')[1].split('-').map(word => word[0]?.toUpperCase() + word.slice(1)).join(' ') : page;
  return <div className="admin-app">
    <aside className={`admin-sidebar ${menuOpen ? 'open' : ''}`}>
      <div className="admin-brand"><img className="dwp-brand-mark" src="/dwp-mark.png" alt="DWP"/><span className="admin-brand-copy"><b>DWP</b><small>Digital Work Platform · {adminRoleLabel}</small></span><button className="sidebar-close" onClick={() => setMenuOpen(false)} aria-label="Close menu"><XCircle size={19}/></button></div>
      <div className="sidebar-search"><Search size={16}/><input placeholder="Search modules" value={search} onChange={event => setSearch(event.target.value)}/><kbd>/</kbd></div>
      <nav>{navGroups.map(group => {
        const items = group.items.filter(item => (item.children ? item.children.some(child=>canOpenPage(admin, child.page)) : canOpenPage(admin, item.label)) && (item.label.toLowerCase().includes(search.toLowerCase()) || item.children?.some(child => canOpenPage(admin, child.page) && child.label.toLowerCase().includes(search.toLowerCase()))));
        if (!items.length) return null;
        return <div className="nav-group" key={group.title}><div className="nav-caption">{group.title}</div>{items.map(({ label, icon: Icon, children }) => {
          const filteredChildren = children?.filter(child => canOpenPage(admin, child.page) && child.label.toLowerCase().includes(search.toLowerCase()));
          const expanded = expandedMenus[label] ?? false;
          return <div className="nav-expandable" key={label}>
            <div className={`nav-entry ${page === label || page.startsWith(label + ':') ? 'nav-active' : ''}`}><button onClick={() => navigate(filteredChildren?.[0]?.page ?? label)}><Icon size={16}/><span>{label}</span>{label === 'Dashboard' && <span className="nav-dot"/>}</button>{children && <button className="nav-expand-toggle" aria-label={`${expanded ? 'Collapse' : 'Expand'} ${label}`} aria-expanded={expanded} onClick={() => setExpandedMenus(previous => ({ ...previous, [label]: !expanded }))}><ChevronDown size={14}/></button>}</div>
            {children && expanded && <div className="nav-children">{filteredChildren?.map(child => <button key={child.page} className={page === child.page ? 'nav-child-active' : ''} onClick={() => navigate(child.page)}>{child.label}</button>)}</div>}
          </div>;
        })}</div>;
      })}</nav>
      <div className="sidebar-bottom"><div className="secure-label"><ShieldCheck size={16}/><span><b>Admin session</b><small>Protected workspace</small></span><span className="online-dot"/></div>{can(admin, 'my_attendance', 'view') && <QuickAttendance token={token} canAct={can(admin, 'my_attendance', 'create')} onOpen={() => navigate('My attendance')}/>}<button className="logout-button" onClick={logout}><LogOut size={16}/> Sign out</button></div>
    </aside>
    {menuOpen && <button className="mobile-scrim" aria-label="Close menu" onClick={() => setMenuOpen(false)}/>}
    <main className="admin-main">
      <header className="admin-topbar"><button className="mobile-menu" aria-label="Open navigation" onClick={() => setMenuOpen(true)}><Menu size={19}/></button><div className="breadcrumbs"><span>Admin</span><b>/</b><strong>{currentPageLabel}</strong></div><div className="topbar-right"><ThemeButton save={theme => accountRequest('/me/', token!, {method:'PATCH',body:JSON.stringify({preferences:{theme}})})}/>{(can(admin, 'system_health', 'view') || can(admin, 'live_monitoring', 'view')) && <AdminSystemStatus token={token} live={!can(admin, 'system_health', 'view')}/>}<AdminNotifications token={token} onNavigate={navigate}/><button className="admin-profile"><span className="profile-avatar">{admin.display_name.slice(0, 1).toUpperCase()}</span><span><b>{admin.display_name}</b><small>{adminRoleLabel}</small></span><ChevronDown size={15}/></button></div></header>
      {error && <div className="global-error"><AlertCircle size={17}/>{error}<button onClick={() => setError('')}><XCircle size={15}/></button></div>}
      {!canOpenPage(admin, page) && <div className="page-content"><Panel title="Access not granted" subtitle="Your current administrator permissions do not allow this module."><EmptyState title="Module access is restricted" body="Ask a Super Admin to review the role's resource permissions in Identity & access."/></Panel></div>}
      {page === 'Dashboard' && canOpenPage(admin, page) && <Dashboard token={token} permissions={admin.permissions} setPage={navigate} setError={setError}/>}
      {page === 'Analytics' && canOpenPage(admin, page) && <Dashboard token={token} permissions={admin.permissions} setPage={navigate} setError={setError} analytics/>}
      {page === 'Live monitoring' && canOpenPage(admin, page) && <AdminPageErrorBoundary key={page} title="Live monitoring"><HealthPage token={token} live setError={setError}/></AdminPageErrorBoundary>}
      {page === 'System health' && canOpenPage(admin, page) && <AdminPageErrorBoundary key={page} title="System health"><HealthPage token={token} setError={setError}/></AdminPageErrorBoundary>}
      {page === 'Operations & Security' && canOpenPage(admin, page) && <SystemOperations token={token} role={admin.role} permissions={admin.permissions}/>}
      {page === 'Security' && canOpenPage(admin, page) && <SystemOperations token={token} role={admin.role} permissions={admin.permissions} defaultTab="Security"/>}
      {page === 'Identity & access' && canOpenPage(admin, page) && <RoleManagementPage token={token} currentAdminId={admin.id}/>}
      {page.startsWith('Workers') && canOpenPage(admin, page) && <AccountManagementPage token={token} role="worker" filter={page.split(':')[1] ?? 'all'} canEdit={can(admin, 'workers', 'update') && can(admin, 'account_profiles', 'update')} canExport={can(admin, 'workers', 'export')} canVerify={can(admin, 'account_verification', 'approve')} canSecurityView={can(admin, 'account_security', 'view')} canSecurityManage={can(admin, 'account_security', 'update')} canDelete={admin.role === 'super_admin' && can(admin, 'workers', 'delete')} canViewOrganizations={can(admin, 'organizations', 'view')} canManageOrganizations={can(admin, 'organizations', 'update')} canVerifyOrganizations={can(admin, 'organizations', 'approve')} setError={setError}/>}
      {page.startsWith('Employers') && canOpenPage(admin, page) && <AccountManagementPage token={token} role="employer" filter={page.split(':')[1] ?? 'all'} canEdit={can(admin, 'employers', 'update') && can(admin, 'account_profiles', 'update')} canExport={page === 'Employers:organizations' ? can(admin, 'organizations', 'export') : can(admin, 'employers', 'export')} canVerify={can(admin, 'account_verification', 'approve')} canSecurityView={can(admin, 'account_security', 'view')} canSecurityManage={can(admin, 'account_security', 'update')} canDelete={admin.role === 'super_admin' && can(admin, 'employers', 'delete')} canViewOrganizations={can(admin, 'organizations', 'view')} canManageOrganizations={can(admin, 'organizations', 'update')} canVerifyOrganizations={can(admin, 'organizations', 'approve')} setError={setError}/>}
      {page === 'Jobs & projects' && canOpenPage(admin, page) && <ListingsPage token={token} canApprove={can(admin, 'listings', 'approve')} canUpdate={can(admin, 'listings', 'update')} canExport={can(admin, 'listings', 'export')} setError={setError}/>}
      {page === 'Tasks' && canOpenPage(admin, page) && <TasksPage token={token} canExport={can(admin, 'tasks', 'export')} setError={setError}/>}
      {page === 'Quality assurance' && canOpenPage(admin, page) && <TasksPage token={token} canExport={can(admin, 'tasks', 'export')} setError={setError} quality/>}
      {page === 'Transactions' && canOpenPage(admin, page) && <TransactionsPage token={token} resource="transactions" canExport={can(admin, 'transactions', 'export')} setError={setError}/>}
      {page === 'Revenue' && canOpenPage(admin, page) && <TransactionsPage token={token} resource="revenue" canExport={can(admin, 'revenue', 'export')} setError={setError} revenue/>}
      {page.startsWith('Human Resources') && canOpenPage(admin, page) && <HumanResources token={token} admin={admin} section={page.split(':')[1] ?? 'overview'} setError={setError}/>}
      {page === 'My attendance' && canOpenPage(admin, page) && <MyAttendancePage token={token} canAct={can(admin, 'my_attendance', 'create')} setError={setError}/>}
      {page === 'My payments' && canOpenPage(admin, page) && <MyPaymentsPage token={token} setError={setError}/>}
      {page === 'Settings' && canOpenPage(admin, page) && <AdminAccountSettings token={token} onLogout={logout}/>}
      {page === 'Disputes' && canOpenPage(admin, page) && <TasksPage key="disputes" token={token} canExport={false} setError={setError} disputes/>}
      {(page === 'Withdrawals' || page === 'Announcements') && canOpenPage(admin, page) && <RoadmapPage page={page} />}
      {page === 'Audit logs' && canOpenPage(admin, page) && <AuditPage token={token} canExport={can(admin, 'audit_logs', 'export')} setError={setError}/>}
    </main>
  </div>;
}

function Login({ onSuccess, busy, setBusy }: { onSuccess: (token: string, admin: Admin) => void; busy: boolean; setBusy: (busy: boolean) => void }) {
  const [email, setEmail] = useState(''); const [password, setPassword] = useState(''); const [error, setError] = useState('');
  async function submit(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError('');
    try {
      const pair = await request<{ access: string }>('/auth/token/', undefined, { method: 'POST', body: JSON.stringify({ username: email, password }) });
      const profile = await request<Admin>('/me/', pair.access);
      onSuccess(pair.access, profile);
    } catch (err) { setError(err instanceof Error ? err.message : 'Secure sign in failed.'); }
    finally { setBusy(false); }
  }
  return <main className="login-screen"><section className="login-card"><ThemeButton/><div className="login-logo"><img className="dwp-brand-mark" src="/dwp-mark.png" alt="DWP"/><span><b>DWP</b><small>Digital Work Platform · Super Admin</small></span></div><div className="login-lock"><LockKeyhole size={20}/><span>Authorized personnel only</span></div><h1>Admin sign in</h1><p>Sign in with your administrator username and password.</p><form onSubmit={submit}><label>Administrative email or username<input autoComplete="username" required value={email} onChange={event => setEmail(event.target.value)} placeholder="admin@example.com"/></label><label>Password<input autoComplete="current-password" required type="password" value={password} onChange={event => setPassword(event.target.value)} placeholder="Enter your password"/></label>{error && <div className="login-error"><AlertCircle size={15}/>{error}</div>}<button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'} <span>→</span></button></form><div className="mfa-note"><ShieldCheck size={16}/><span><b>Administrator access is audited</b><small>Only active, authorized staff can sign in.</small></span></div></section><div className="login-decoration"><div className="decor-orbit orbit-one"/><div className="decor-orbit orbit-two"/><div className="decor-core"><img className="dwp-login-emblem" src="/dwp-mark.png" alt="DWP"/></div><span>DIGITAL WORK PLATFORM</span></div></main>;
}

function PageHeading({ eyebrow, title, description, action }: { eyebrow?: string; title: string; description?: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div>{eyebrow && <div className="page-eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>;
}
function Panel({ title, subtitle, action, children, className = '' }: { title: string; subtitle?: string; action?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><header className="panel-heading"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</header>{children}</section>;
}
function EmptyState({ title, body }: { title: string; body: string }) { return <div className="empty-state"><div><Activity size={18}/></div><b>{title}</b><p>{body}</p></div>; }
function useLoad<T>(token: string, path: string) {
  const [data, setData] = useState<T | null>(null); const [loading, setLoading] = useState(true); const [error, setError] = useState('');
  useEffect(() => { let alive = true; setLoading(true); request<T>(path, token).then(value => { if (alive) setData(value); }).catch(err => { if (alive) setError(err.message); }).finally(() => { if (alive) setLoading(false); }); return () => { alive = false; }; }, [path, token]);
  return { data, loading, error };
}

function AdminSystemStatus({ token, live = false }: { token: string; live?: boolean }) {
  const { data, loading, error } = useLoad<Health>(token, live ? '/system-health/?live=1' : '/system-health/');
  const operational = !loading && !error && !!data?.services.length && data.services.every(service => service.status === 'operational');
  const label = loading ? 'Checking systems' : error ? 'Health unavailable' : operational ? 'All systems operational' : 'Service degraded';
  const tone = loading ? 'checking' : error ? 'unavailable' : operational ? 'operational' : 'degraded';
  return <span className="system-state" title="Based on the latest permitted backend health check"><i className={tone}/>{label}</span>;
}

type AdminNotification = { id: number; category: string; title: string; message: string; is_read: boolean; created_at: string };
function AdminNotifications({ token, onNavigate }: { token: string; onNavigate: (page: string) => void }) {
  const [notifications, setNotifications] = useState<AdminNotification[]>([]);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const response = await fetch(`${API}/notifications/`, { headers: { Authorization: `Bearer ${token}` } });
        handleAdminUnauthorized(response);
        if (!response.ok) return;
        const body = await response.json();
        if (active) setNotifications(Array.isArray(body) ? body : body.results ?? []);
      } catch { /* Notification polling must not block administrative work. */ }
    };
    void load();
    const timer = window.setInterval(() => void load(), 30000);
    return () => { active = false; window.clearInterval(timer); };
  }, [token]);
  async function openNotification(item: AdminNotification) {
    if (!item.is_read) {
      try {
        const response = await fetch(`${API}/notifications/${item.id}/read/`, {
          method: 'POST', headers: { Authorization: `Bearer ${token}` },
        });
        handleAdminUnauthorized(response);
        if (response.ok) setNotifications(previous => previous.map(row => row.id === item.id ? { ...row, is_read: true } : row));
      } catch { /* Keep the notification visible if marking it read fails. */ }
    }
    if (item.category === 'payments') onNavigate('My payments');
    setOpen(false);
  }
  const unread = notifications.filter(item => !item.is_read).length;
  return <div className="admin-notifications"><button className="top-icon admin-notification-trigger" aria-label={`Notifications${unread ? `, ${unread} unread` : ''}`} aria-expanded={open} onClick={() => setOpen(value => !value)}><Bell size={17}/>{unread > 0 && <i>{unread > 9 ? '9+' : unread}</i>}</button>{open && <><button className="admin-notifications-dismiss" aria-label="Close notifications" onClick={() => setOpen(false)}/><section className="admin-notifications-menu"><header><b>Notifications</b><span>{unread} unread</span></header>{notifications.length ? notifications.slice(0, 12).map(item => <button key={item.id} className={`admin-notification-row ${item.is_read ? '' : 'unread'}`} onClick={() => void openNotification(item)}><span className="notification-dot"/><span><b>{item.title}</b><small>{item.message}</small><time>{new Date(item.created_at).toLocaleString()}</time></span></button>) : <p className="admin-notifications-empty">No notifications yet.</p>}</section></>}</div>;
}

function Dashboard({ token, permissions, setPage, setError, analytics = false }: { token: string; permissions: string[]; setPage: (page: string) => void; setError: (message: string) => void; analytics?: boolean }) {
  const result = useLoad<Overview>(token, analytics ? '/overview/?mode=analytics' : '/overview/');
  useEffect(() => { if (result.error) setError(result.error); }, [result.error, setError]);
  const data = result.data;
  const telemetry = data?.telemetry && 'status' in data.telemetry ? data.telemetry : null;
  const cards = data ? [
    { visible: permissions.includes('workers.view') || permissions.includes('employers.view'), title: 'Total users', value: fmtNumber(data.totals.users ?? 0), detail: 'Worker and employer accounts', icon: Users, tone: 'blue' },
    { visible: permissions.includes('employers.view'), title: 'Active employers', value: fmtNumber(data.totals.employers ?? 0), detail: 'Active employer accounts', icon: Building2, tone: 'violet' },
    { visible: permissions.includes('listings.view'), title: 'Active jobs', value: fmtNumber(data.totals.active_jobs ?? 0), detail: 'Open work listings', icon: BriefcaseBusiness, tone: 'cyan' },
    { visible: permissions.includes('revenue.view') || permissions.includes('transactions.view'), title: 'Platform fees', value: Object.entries(data.platform_fees).map(([currency, value]) => money(value, currency)).join(' · ') || '—', detail: 'Recorded fee ledger credits', icon: CircleDollarSign, tone: 'green' },
  ].filter(card => card.visible) : [];
  const attentionRows = data ? [
    permissions.includes('organizations.view') && data.attention.unverified_organizations != null ? { label: 'Unverified organizations', value: data.attention.unverified_organizations, icon: Building2, page: 'Employers' } : null,
    permissions.includes('tasks.view') && data.attention.pending_applications != null ? { label: 'Pending applications', value: data.attention.pending_applications, icon: FileClock, page: 'Tasks' } : null,
    permissions.includes('tasks.view') && data.attention.submitted_work != null ? { label: 'Submitted work', value: data.attention.submitted_work, icon: ClipboardCheck, page: 'Quality assurance' } : null,
  ].filter(row => row !== null) : [];
  return <div className="page-content"><PageHeading eyebrow="PLATFORM OVERVIEW" title={analytics ? 'Analytics' : 'Dashboard'} description={analytics ? 'Actual account and work activity from the last 30 days.' : 'Central operations view for users, work, finance and platform activity.'} action={<select className="range-select" defaultValue="30 days"><option>30 days</option><option disabled>90 days · coming later</option></select>}/>
    {result.loading ? <div className="loading-card">Loading platform data…</div> : data && <>
      {cards.length > 0 && <div className="stat-grid">{cards.map(card => <article className="stat-card" key={card.title}><div className={'stat-icon ' + card.tone}><card.icon size={18}/></div><span>{card.title}</span><b>{card.value}</b><small>{card.detail}</small></article>)}</div>}
      {(data.growth_30d.length > 0 || attentionRows.length > 0) && <div className="dashboard-grid">
        {data.growth_30d.length > 0 && <Panel title={analytics ? 'Account growth' : 'Platform growth'} subtitle="New worker and employer accounts · last 30 days" className="growth-panel"><GrowthChart data={data.growth_30d}/><div className="chart-legend"><span><i className="worker-legend"/>Workers</span><span><i className="employer-legend"/>Employers</span><small>Daily registrations</small></div></Panel>}
        {attentionRows.length > 0 && <Panel title="Requires attention" subtitle="Live counts from records your role can review"><div className="attention-list">{attentionRows.map(row => row && <Attention key={row.label} label={row.label} value={row.value} icon={row.icon} onClick={() => setPage(row.page)}/>)}</div>{permissions.includes('audit_logs.view') && <div className="attention-foot"><ShieldCheck size={15}/> Administrative actions are recorded in the audit log.</div>}</Panel>}
      </div>}
      {(data.jobs_30d.length > 0 || telemetry) && <div className="dashboard-grid lower-grid">
        {data.jobs_30d.length > 0 && <Panel title="Recent jobs" subtitle="New listings across the platform" action={<button className="text-link" onClick={() => setPage('Jobs & projects')}>View all →</button>}><MiniJobChart data={data.jobs_30d}/></Panel>}
        {telemetry && <Panel title="Client application health" subtitle="Worker and employer web/mobile clients"><div className="telemetry-callout"><div><Activity size={17}/></div><b>{telemetry.status === 'connected' ? fmtNumber(telemetry.active_sessions) + ' active client sessions' : telemetry.status === 'stale' ? 'No clients active now' : 'No client reports received'}</b><p>{fmtNumber(telemetry.sessions_seen_24h)} sessions seen in 24 hours · {fmtNumber(telemetry.crash_reports_24h)} crashes · {fmtNumber(telemetry.errors_24h)} client errors</p>{permissions.includes('system_health.view') && <button className="text-link" onClick={() => setPage('System health')}>View system health →</button>}</div></Panel>}
      </div>}
      {!cards.length && !data.growth_30d.length && !data.jobs_30d.length && !telemetry && <EmptyState title="No dashboard metrics are assigned" body="Open a module in the sidebar to work with the data permitted for this administrator role."/>}
    </>}
  </div>;
}function Attention({ label, value, icon: Icon, onClick }: { label: string; value: number; icon: typeof Users; onClick: () => void }) { return <button className="attention-row" onClick={onClick}><span><Icon size={16}/></span><b>{label}</b><strong>{fmtNumber(value)}</strong><span className="attention-arrow">›</span></button>; }
function GrowthChart({ data }: { data: Overview['growth_30d'] }) {
  const points = useMemo(() => { let workers = 0; let employers = 0; return data.map((day, index) => { workers += day.workers; employers += day.employers; return { x: 38 + index * (520 / Math.max(1, data.length - 1)), workers, employers }; }); }, [data]);
  const max = Math.max(1, ...points.map(point => point.workers + point.employers));
  const line = (key: 'workers' | 'employers') => points.map(point => `${point.x},${150 - point[key] / max * 132}`).join(' ');
  return <div className="growth-chart"><svg viewBox="0 0 580 176" preserveAspectRatio="none" role="img" aria-label="Daily user registrations over the last 30 days"><path className="gridline" d="M38 18H558 M38 62H558 M38 106H558 M38 150H558"/><text x="3" y="21">Max</text><text x="12" y="65">2/3</text><text x="12" y="109">1/3</text><text x="28" y="153">0</text><polyline className="growth-workers" points={line('workers')}/><polyline className="growth-employers" points={line('employers')}/><text x="38" y="171">Day 1</text><text x="287" y="171">Day 15</text><text x="530" y="171">Day 30</text></svg></div>;
}
function MiniJobChart({ data }: { data: Overview['jobs_30d'] }) {
  const max = Math.max(1, ...data.map(item => item.total));
  return data.length ? <div className="mini-bars">{data.slice(-14).map(item => <div key={item.day} title={`${item.day}: ${item.total} new jobs`}><i style={{ height: `${Math.max(5, item.total / max * 100)}%` }}/></div>)}</div> : <EmptyState title="No recent listings" body="New job and project postings will appear here."/>;
}

function usePage<T>(token: string, path: string) {
  const [data, setData] = useState<Page<T> | null>(null); const [loading, setLoading] = useState(true); const [error, setError] = useState('');
  useEffect(() => { let active = true; setLoading(true); request<Page<T>>(path, token).then(value => { if (active) setData(value); }).catch(err => { if (active) setError(err.message); }).finally(() => { if (active) setLoading(false); }); return () => { active = false; }; }, [token, path]);
  return { data, loading, error };
}
function useAction(token: string, setError: (message: string) => void) {
  const [busy, setBusy] = useState<string | null>(null); const [notice, setNotice] = useState('');
  async function act(path: string, action: string) {
    if (!window.confirm(`Confirm ${action.replace('_', ' ')}?`)) return;
    const reason = window.prompt('Enter the administrative reason for this action:')?.trim();
    if (!reason) return;
    setBusy(path);
    try { await request(path, token, { method: 'POST', body: JSON.stringify({ action, reason }) }); setNotice(`Action recorded: ${action.replace('_', ' ')}.`); window.setTimeout(() => setNotice(''), 3500); }
    catch (error) { setError(error instanceof Error ? error.message : 'The action failed.'); }
    finally { setBusy(null); }
  }
  return { act, busy, notice };
}
function DataTable({ headers, children, empty, loading }: { headers: string[]; children: React.ReactNode; empty: boolean; loading: boolean }) {
  return <div className="table-wrap">{loading ? <div className="loading-card">Loading records…</div> : empty ? <EmptyState title="No records found" body="Try a different search or filter. When matching platform records exist, they will appear here."/> : <table><thead><tr>{headers.map(header => <th key={header}>{header}</th>)}</tr></thead><tbody>{children}</tbody></table>}</div>;
}
function TableTools({ search, setSearch, placeholder, filter, setFilter, options }: { search: string; setSearch: (value: string) => void; placeholder: string; filter?: string; setFilter?: (value: string) => void; options?: string[] }) {
  return <div className="table-tools"><label><Search size={15}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder={placeholder}/></label>{setFilter && <div className="filter-select"><Filter size={14}/><select value={filter} onChange={event => setFilter(event.target.value)}>{options?.map(option => <option key={option} value={option}>{option === 'all' ? 'All statuses' : option}</option>)}</select></div>}</div>;
}
function ExportButton({ token, resource, setError }: { token: string; resource: string; setError: (message: string) => void }) {
  const [busy, setBusy] = useState(false);
  async function download() {
    setBusy(true);
    try {
      const response = await fetch(API + '/admin/exports/' + resource + '/', { headers: { Authorization: 'Bearer ' + token } });
      handleAdminUnauthorized(response);
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail ?? 'Export was not allowed.');
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url; link.download = 'dwp-' + resource + '.csv'; link.click();
      URL.revokeObjectURL(url);
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Export failed.'); }
    finally { setBusy(false); }
  }
  return <button className="text-link" disabled={busy} onClick={() => void download()}>{busy ? 'Preparing export…' : 'Export CSV'}</button>;
}

function UsersPage({ token, role, canUpdate, canExport, setError }: { token: string; role: 'worker' | 'employer'; canUpdate: boolean; canExport: boolean; setError: (message: string) => void }) {
  const [search, setSearch] = useParam('search');
  const path = '/users/?role=' + role + '&search=' + encodeURIComponent(search);
  const { data, loading, error } = usePage<UserRow>(token, path);
  const action = useAction(token, setError);
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  const title = role === 'worker' ? 'Workers' : 'Employers';
  return <div className="page-content"><PageHeading eyebrow="USER MANAGEMENT" title={title} description="Search accounts and review their current access status."/><Panel title={title + ' directory'} subtitle={(data?.count ?? '—') + ' platform accounts'} action={canExport ? <ExportButton token={token} resource={role === 'worker' ? 'workers' : 'employers'} setError={setError}/> : undefined}><TableTools search={search} setSearch={setSearch} placeholder={'Search ' + title.toLowerCase() + ' by name or email'}/><DataTable headers={canUpdate ? ['Account', 'Email', 'Status', 'Joined', 'Actions'] : ['Account', 'Email', 'Status', 'Joined']} loading={loading} empty={!data?.results.length}>{data?.results.map(user => <tr key={user.id}><td><div className="table-person"><span className="small-avatar">{(user.display_name || user.username).slice(0, 1).toUpperCase()}</span><span><b>{user.display_name || user.username}</b><small>@{user.username}</small></span></div></td><td>{user.email}</td><td><Status value={user.is_active ? 'Active' : 'Suspended'}/></td><td>{fmtDate(user.date_joined)}</td>{canUpdate && <td><button disabled={action.busy === '/users/' + user.id + '/action/'} className={'action-link ' + (user.is_active ? 'danger' : '')} onClick={() => void action.act('/users/' + user.id + '/action/', user.is_active ? 'suspend' : 'reactivate')}>{user.is_active ? 'Suspend' : 'Reactivate'}</button></td>}</tr>)}</DataTable>{action.notice && <div className="table-notice"><CheckCircle2 size={15}/>{action.notice} Refresh this page to load updated values.</div>}</Panel></div>;
}

function OrganizationsPage({ token, canApprove, canUpdate, canExport, setError }: { token: string; canApprove: boolean; canUpdate: boolean; canExport: boolean; setError: (message: string) => void }) {
  const [search, setSearch] = useParam('search');
  const { data, loading, error } = usePage<OrgRow>(token, '/organizations/?search=' + encodeURIComponent(search));
  const action = useAction(token, setError);
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  const canAct = canApprove || canUpdate;
  return <div className="page-content"><PageHeading eyebrow="EMPLOYER MANAGEMENT" title="Employers" description="Organization directory and verification oversight."/><Panel title="Organizations" subtitle={(data?.count ?? '—') + ' organizations'} action={canExport ? <ExportButton token={token} resource="organizations" setError={setError}/> : undefined}><TableTools search={search} setSearch={setSearch} placeholder="Search organizations"/><DataTable headers={canAct ? ['Organization', 'Owner', 'Region', 'Verification', 'Created', 'Action'] : ['Organization', 'Owner', 'Region', 'Verification', 'Created']} loading={loading} empty={!data?.results.length}>{data?.results.map(org => { const allowed = org.is_verified ? canUpdate : canApprove; return <tr key={org.id}><td><b>{org.name}</b><small className="cell-sub">Organization #{org.id}</small></td><td>{org.owner || '—'}</td><td>{org.country_code}</td><td><Status value={org.is_verified ? 'Verified' : 'Pending'}/></td><td>{fmtDate(org.created_at)}</td>{canAct && <td>{allowed && <button className="action-link" disabled={action.busy === '/organizations/' + org.id + '/action/'} onClick={() => void action.act('/organizations/' + org.id + '/action/', org.is_verified ? 'unverify' : 'verify')}>{org.is_verified ? 'Remove verification' : 'Verify'}</button>}</td>}</tr>; })}</DataTable>{action.notice && <div className="table-notice"><CheckCircle2 size={15}/>{action.notice} Refresh this page to load updated values.</div>}</Panel></div>;
}

function ListingsPage({ token, canApprove, canUpdate, canExport, setError }: { token: string; canApprove: boolean; canUpdate: boolean; canExport: boolean; setError: (message: string) => void }) {
  const [search, setSearch] = useParam('search');
  const [filter, setFilter] = useParam('filter','all',true);
  const path = '/listings/?search=' + encodeURIComponent(search) + (filter === 'all' ? '' : '&status=' + filter);
  const { data, loading, error } = usePage<ListingRow>(token, path);
  const action = useAction(token, setError);
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  const canAct = canApprove || canUpdate;
  return <div className="page-content"><PageHeading eyebrow="WORK MODERATION" title="Jobs & projects" description="Review funded work before workers can discover or apply."/><Panel title="All listings" subtitle={(data?.count ?? '—') + ' listings'} action={canExport ? <ExportButton token={token} resource="listings" setError={setError}/> : undefined}><TableTools search={search} setSearch={setSearch} placeholder="Search jobs or organizations" filter={filter} setFilter={setFilter} options={['all', 'draft', 'pending_review', 'open', 'rejected', 'paused', 'closed']}/><DataTable headers={canAct ? ['Listing', 'Employer', 'Budget', 'Listing status', 'Funding escrow', 'Created', 'Actions'] : ['Listing', 'Employer', 'Budget', 'Listing status', 'Funding escrow', 'Created']} loading={loading} empty={!data?.results.length}>{data?.results.map(item => { const path = '/listings/' + item.id + '/action/'; return <tr key={item.id}><td><b>{item.title}</b><small className="cell-sub">Listing #{item.id}</small></td><td>{item.organization_name}</td><td>{money(item.compensation_minor, item.currency)}</td><td><Status value={item.status}/></td><td><Status value={item.escrow_status ?? 'not funded'}/>{item.escrow_payment_mode === 'mock' && <small className="cell-sub">Mock escrow is funded for review; no real payment moved</small>}</td><td>{fmtDate(item.created_at)}</td>{canAct && <td><div className="row-actions">{item.status === 'pending_review' ? canApprove && <><button className="action-link" disabled={action.busy === path} onClick={() => void action.act(path, 'approve')}>Approve</button><button className="action-link danger" disabled={action.busy === path} onClick={() => void action.act(path, 'reject')}>Reject & refund</button></> : <>{canUpdate && item.status === 'open' && <button className="action-link" disabled={action.busy === path} onClick={() => void action.act(path, 'pause')}>Pause</button>}{canUpdate && (item.status === 'paused' || item.can_reopen) && <button className="action-link" disabled={action.busy === path} onClick={() => void action.act(path, 'reopen')}>Reopen</button>}{canUpdate && !['closed', 'rejected'].includes(item.status) && <button className="action-link danger" disabled={action.busy === path} onClick={() => void action.act(path, 'close')}>Close</button>}</>}</div></td>}</tr>; })}</DataTable>{action.notice && <div className="table-notice"><CheckCircle2 size={15}/>{action.notice} Refresh this page to load updated values.</div>}</Panel></div>;
}

function TasksPage({ token, canExport, setError, quality = false, disputes = false }: { token: string; canExport: boolean; setError: (message: string) => void; quality?: boolean; disputes?:boolean }) {
  const { data, loading, error } = useLoad<{ results: TaskRow[] }>(token, disputes?'/disputes/':'/tasks/');
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  const rows = (data?.results ?? []).filter(task => !quality || ['submitted', 'revision', 'disputed'].includes(task.status));
  return <div className="page-content"><PageHeading eyebrow={quality ? 'QUALITY & REVIEW' : 'WORK MANAGEMENT'} title={disputes?'Disputes':quality ? 'Quality assurance' : 'Tasks'} description={disputes?'Most recently updated disputed assignments.':quality ? 'Submitted, disputed and revision work needs human review.' : 'Assignment progress and review state across the platform.'}/><Panel title={quality ? 'Review queue' : 'Assignments'} subtitle={rows.length + ' records in the current result set'} action={canExport ? <ExportButton token={token} resource="tasks" setError={setError}/> : undefined}><DataTable headers={['Work', 'Worker', 'Status', 'Updated']} loading={loading} empty={!rows.length}>{rows.map(task => <tr key={task.id}><td><b>{task.listing__title}</b><small className="cell-sub">Assignment #{task.id}</small></td><td>{task.worker__display_name || 'Worker'}</td><td><Status value={task.status}/></td><td>{fmtDate(task.updated_at)}</td></tr>)}</DataTable></Panel></div>;
}

function TransactionsPage({ token, resource, canExport, setError, revenue = false }: { token: string; resource: 'transactions' | 'revenue'; canExport: boolean; setError: (message: string) => void; revenue?: boolean }) {
  const path = revenue ? '/transactions/?transaction__kind=platform_fee&transaction__is_mock=false' : '/transactions/';
  const { data, loading, error } = usePage<LedgerRow>(token, path);
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  return <div className="page-content"><PageHeading eyebrow="FINANCE OVERSIGHT" title={revenue ? 'Revenue' : 'Transactions'} description={revenue ? 'Confirmed platform fee credits only; simulated fee entries are excluded.' : 'Read-only ledger history. Corrections use compensating entries; balances are never silently edited.'}/><Panel title={revenue ? 'Platform fee entries' : 'Ledger transactions'} subtitle={(data?.count ?? '—') + ' ledger entries'} action={canExport ? <ExportButton token={token} resource={resource} setError={setError}/> : undefined}><DataTable headers={['Reference', 'Type', 'Account', 'Memo', 'Debit', 'Credit', 'Date']} loading={loading} empty={!data?.results.length}>{data?.results.map(row => <tr key={row.id}><td><code>{row.reference}</code></td><td><Status value={row.kind.replace('_', ' ')}/></td><td>{row.owner || '—'}</td><td>{row.is_mock && <b>MOCK SIMULATION · </b>}{row.memo || '—'}</td><td>{row.debit_minor ? money(row.debit_minor, row.currency) : '—'}</td><td>{row.credit_minor ? money(row.credit_minor, row.currency) : '—'}</td><td>{fmtDate(row.created_at)}</td></tr>)}</DataTable></Panel></div>;
}

function AuditPage({ token, canExport, setError }: { token: string; canExport: boolean; setError: (message: string) => void }) {
  const [search, setSearch] = useParam('search');
  const { data, loading, error } = usePage<AuditRow>(token, '/audit-logs/?search=' + encodeURIComponent(search));
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  return <div className="page-content"><PageHeading eyebrow="GOVERNANCE" title="Audit logs" description="Append-only, hash-chained records of administrative interventions."/><Panel title="Administrative activity" subtitle={(data?.count ?? '—') + ' audit events'} action={canExport ? <ExportButton token={token} resource="audit_logs" setError={setError}/> : undefined}><TableTools search={search} setSearch={setSearch} placeholder="Search action, actor or reason"/><DataTable headers={['Administrator', 'Action', 'Target', 'Reason', 'Timestamp']} loading={loading} empty={!data?.results.length}>{data?.results.map(row => <tr key={row.id}><td>{row.actor_name}</td><td><b>{row.action}</b><small className="cell-sub">{row.event_hash}</small></td><td>{row.target_type} #{row.target_id}</td><td>{row.reason || '—'}</td><td>{new Date(row.created_at).toLocaleString()}</td></tr>)}</DataTable></Panel></div>;
}
class AdminPageErrorBoundary extends Component<{ title: string; children: React.ReactNode }, { error: Error | null }> {
  state = { error: null } as { error: Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  componentDidCatch(error: Error) { console.error(`Super Admin ${this.props.title} failed to render.`, error); }
  render() {
    if (this.state.error) return <div className="page-content"><PageHeading eyebrow="PLATFORM RELIABILITY" title={this.props.title} description="The monitoring view hit a display error."/><Panel title="This page could not be displayed"><p className="health-error-message">{this.state.error.message || 'An unexpected display error occurred.'}</p><button className="refresh-button" onClick={() => window.location.reload()}><Activity size={15}/> Reload page</button></Panel></div>;
    return this.props.children;
  }
}

function HealthPage({ token, setError, live = false }: { token: string; setError: (message: string) => void; live?: boolean }) {
  const { data, loading, error } = useLoad<Health>(token, live ? '/system-health/?live=1' : '/system-health/');
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  const services = Array.isArray(data?.services) ? data.services.filter(service => service && typeof service.name === 'string') : [];
  return <div className="page-content"><PageHeading eyebrow="PLATFORM RELIABILITY" title={live ? 'Live monitoring' : 'System health'} description="Current backend dependency checks and available application telemetry." action={<button className="refresh-button" onClick={() => window.location.reload()}><Activity size={15}/> Refresh</button>}/>
    {error && <div className="health-error-message" role="alert">System health request failed: {error} <button className="refresh-button" onClick={() => window.location.reload()}>Retry</button></div>}
    <div className="health-grid">{loading ? <div className="loading-card">Checking platform services…</div> : services.length ? services.map(service => <article className="health-card" key={service.name}><div><span className={`health-indicator ${typeof service.status === 'string' ? service.status : 'unknown'}`}/><b>{service.name}</b></div><Status value={typeof service.status === 'string' ? service.status : 'Unknown'}/><small>{service.latency_ms == null ? 'No latency sample' : `${service.latency_ms} ms current check`}</small></article>) : !error && <div className="loading-card">No platform service checks were returned.</div>}</div>
    {data?.client_telemetry ? <ClientTelemetryPanel data={data.client_telemetry}/> : <Panel title="Client application telemetry" subtitle="Worker and employer web/mobile clients"><EmptyState title={loading ? 'Connecting telemetry' : 'Telemetry data unavailable'} body="Client session reports will appear here after a worker or employer signs in."/></Panel>}
    {data?.checked_at && <p className="checked-at">Service checks ran {new Date(data.checked_at).toLocaleString()} · client telemetry: {data.client_telemetry?.status ?? 'not_reporting'}</p>}
  </div>;
}
function RoadmapPage({ page }: { page: string }) {
  const details: Record<string, [string, string]> = {
    Withdrawals: ['No withdrawal request workflow yet', 'The current finance app stores immutable ledger entries but has no payout request/provider state. This module will become actionable when withdrawal eligibility, provider callbacks and reconciliation records are implemented.'],

    Announcements: ['Announcement publishing is not configured', 'Platform-wide notices need a content model, audience controls, delivery status and an audit trail before they can be published here.'],
    Security: ['Security controls overview', 'Administrator access currently uses an active staff account and password. Role permissions, session revocation, and the audit trail are enforced by the platform.'],
    Settings: ['Platform settings are not exposed', 'Configuration changes need typed settings, change review and audit policies before administrators can edit them here.'],
  };
  const [title, body] = details[page];
  return <div className="page-content"><PageHeading eyebrow="PLATFORM GOVERNANCE" title={page} description="Administrative module status."/><Panel title={title}><EmptyState title="Foundation in place; workflow still required" body={body}/></Panel></div>;
}
function Status({ value }: { value: string }) { const key = value.toLowerCase().replaceAll(' ', '-'); return <span className={`status-tag ${key}`}>{value}</span>; }
