import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Bell, BriefcaseBusiness, Check, CheckCircle2, CircleHelp, ClipboardList, Clock3, Eye, FileText, Home, LockKeyhole, LogOut, MessageCircle, Moon, Search, Settings, ShieldCheck, UserCircle, WalletCards, X, Users, FolderKanban, Banknote, Send, UserRoundPlus } from 'lucide-react';

const API = import.meta.env.VITE_API_URL ?? `${window.location.protocol}//${window.location.hostname}:8000/api/v1`;
type Page<T> = { results: T[]; count: number };
type Listing = { id: number; title: string; description: string; requirements: string; organization_name: string; compensation_minor: number; currency: string; status: string; escrow_status: string | null; escrow_payment_mode: string | null; deadline: string | null };
type Application = { id: number; listing: number; worker: number; status: string; created_at: string };
type Assignment = { id: number; listing: number; worker: number; status: string; payment_status: string; payment_reference: string; payment_mode: string | null; worker_amount_minor: number; platform_fee_minor: number; payout_phone: string; consent_status: string; active_time_seconds: number; return_reason: string; payment_updated_at: string | null; updated_at: string };
type TaskFile = { id: number; file_name: string; content_type: string; size_bytes: number; download_url: string };
type Submission = { id: number; assignment: number; worker: number; message: string; deliverable_url: string; revision_number: number; created_at: string; files: TaskFile[] };
type Wallet = { id: number; currency: string; balance_minor: number; organization: number | null };
type Membership = { id: number; organization: number; organization_name: string; role: string; is_active: boolean };
type LedgerEntry = { id: number; kind: string; currency: string; memo: string; is_mock: boolean; debit_minor: number; credit_minor: number; organization_id?: number | null; created_at: string };
type User = { id: number; display_name: string; username: string };
type Props = { token: string; user: User | null; initialRole: 'worker' | 'employer'; onBack: () => void; onPost: () => void; onLogout: () => void; onOpenTasking: (id: number) => void; onNotice: (message: string) => void };

let refreshInFlight: Promise<string | null> | null = null;
async function refreshWorkspaceAccessToken() {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const refreshToken = localStorage.getItem('dwp.refresh');
      if (!refreshToken) return null;
      const response = await fetch(`${API}/auth/token/refresh/`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh: refreshToken }) });
      if (!response.ok) return null;
      const pair = await response.json() as { access: string; refresh?: string };
      localStorage.setItem('dwp.access', pair.access);
      if (pair.refresh) localStorage.setItem('dwp.refresh', pair.refresh);
      return pair.access;
    })().finally(() => { refreshInFlight = null; });
  }
  return refreshInFlight;
}
async function authorizedFetch(path: string, token: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  headers.set('Authorization', `Bearer ${localStorage.getItem('dwp.access') || token}`);
  let response = await fetch(`${API}${path}`, { ...init, headers });
  if (response.status === 401) {
    const accessToken = await refreshWorkspaceAccessToken();
    if (accessToken) {
      headers.set('Authorization', `Bearer ${accessToken}`);
      response = await fetch(`${API}${path}`, { ...init, headers });
    }
  }
  return response;
}
async function get<T>(path: string, token: string): Promise<T> {
  const response = await authorizedFetch(path, token);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = payload.detail ?? payload.message ?? `${response.status} ${response.statusText}`;
    throw new Error(`${path}: ${typeof detail === 'string' ? detail : JSON.stringify(detail)}`);
  }
  return response.json() as Promise<T>;
}
async function tryGet<T>(path: string, token: string): Promise<{ value?: T; error?: string }> {
  try { return { value: await get<T>(path, token) }; }
  catch (e) { return { error: e instanceof Error ? e.message : `${path}: request failed` }; }
}
async function post<T>(path: string, token: string, body: object): Promise<T> {
  const response = await authorizedFetch(path, token, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!response.ok) { const result = await response.json().catch(() => ({})); throw new Error(result.detail ?? 'That action could not be completed.'); }
  return response.json() as Promise<T>;
}
async function patch<T>(path: string, token: string, body: object): Promise<T> {
  const response = await authorizedFetch(path, token, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!response.ok) { const result = await response.json().catch(() => ({})); throw new Error(result.detail ?? Object.values(result).flat().join(' ') ?? 'Your settings could not be saved.'); }
  return response.json() as Promise<T>;
}
function amount(value: number, currency: string) {
  const digits = new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits ?? 2;
  return new Intl.NumberFormat('en-KE', { style: 'currency', currency, maximumFractionDigits: digits }).format(value / (10 ** digits));
}

async function downloadTaskFile(token: string, file: TaskFile) {
  const response = await authorizedFetch(`/tasking-attachments/${file.id}/download/`, token);
  if (!response.ok) throw new Error('This task file could not be downloaded.');
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = file.file_name;
  anchor.click();
  URL.revokeObjectURL(url);
}

function WorkerAssignmentCard({ job, title, organization, submission, onOpenTasking }: { job: Assignment; title: string; organization: string; submission?: Submission; onOpenTasking: (id: number) => void }) {
  const canOpen = ['active', 'revision'].includes(job.status);
  const payment = job.payment_status === 'pending' ? `M-Pesa processing · worker share ${amount(job.worker_amount_minor, 'KES')}` : job.payment_status === 'failed' ? 'Payout failed; reconciliation required' : job.payment_status === 'paid' ? (job.payment_mode === 'mock' ? 'Mock payout recorded; no money sent' : `Paid · ${job.payment_reference}`) : 'Not due';
  return <article className="worker-opportunity worker-task-card"><span className="worker-opportunity-icon"><ClipboardList size={17}/></span><span className="worker-opportunity-copy"><b>{title}</b><small>{organization}</small></span><b className={`worker-opportunity-pay task-status-${job.status}`}>{job.status.replace('_', ' ')}</b><p className="task-brief">Active time recorded: {Math.floor(job.active_time_seconds / 3600).toString().padStart(2, '0')}:{Math.floor((job.active_time_seconds % 3600) / 60).toString().padStart(2, '0')}:{(job.active_time_seconds % 60).toString().padStart(2, '0')} · Payment: {payment}</p>{job.status === 'returned' && job.return_reason && <p className="task-return-notice"><b>Returned to employer:</b> {job.return_reason}</p>}{submission && <div className="task-submission"><b>Latest submission</b><p>{submission.message}</p>{submission.deliverable_url && <a href={submission.deliverable_url} target="_blank" rel="noreferrer">Open deliverable</a>}{submission.files?.length ? <ul>{submission.files.map(file => <li key={file.id}><a href={file.download_url} target="_blank" rel="noreferrer">{file.file_name}</a></li>)}</ul> : null}</div>}{canOpen && <button className="task-open-button" onClick={() => onOpenTasking(job.id)}>{job.consent_status === 'accepted' ? 'Open tasking workspace' : 'Review consent and open task'}</button>}</article>;
}

type AccountPreferences = { theme: 'system' | 'light' | 'dark'; language: 'en' | 'sw'; timezone: 'Africa/Nairobi' | 'UTC'; profile_visibility: 'public' | 'platform' | 'private'; discoverable: boolean; notifications: { applications: boolean; assignments: boolean; messages: boolean; payments: boolean; product_updates: boolean } };
type AccountProfile = { username: string; email: string; first_name: string; last_name: string; display_name: string; phone_number: string; account_type: 'worker' | 'employer'; preferences: AccountPreferences };
const defaultAccountPreferences: AccountPreferences = { theme: 'system', language: 'en', timezone: 'Africa/Nairobi', profile_visibility: 'platform', discoverable: true, notifications: { applications: true, assignments: true, messages: true, payments: true, product_updates: false } };

function AccountSettings({ token, accountType, onLogout, onNotice }: { token: string; accountType: 'worker' | 'employer'; onLogout: () => void; onNotice: (message: string) => void }) {
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [preferences, setPreferences] = useState<AccountPreferences>(defaultAccountPreferences);
  const [busy, setBusy] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  useEffect(() => { let active = true; get<AccountProfile>('/me/', token).then(account => { if (active) { setProfile(account); setPreferences({ ...defaultAccountPreferences, ...account.preferences, notifications: { ...defaultAccountPreferences.notifications, ...account.preferences?.notifications } }); } }).catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Account details could not be loaded.'); }); return () => { active = false; }; }, [token]);
  async function saveProfile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!profile) return; setBusy('profile'); setError(''); setMessage('');
    try { const saved = await patch<AccountProfile>('/me/', token, { display_name: profile.display_name, first_name: profile.first_name, last_name: profile.last_name, email: profile.email, phone_number: profile.phone_number }); setProfile(saved); setMessage('Profile details saved.'); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Profile details could not be saved.'); }
    finally { setBusy(''); }
  }
  async function savePreferences(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy('preferences'); setError(''); setMessage('');
    try { const saved = await patch<AccountProfile>('/me/', token, { preferences }); setPreferences({ ...defaultAccountPreferences, ...saved.preferences, notifications: { ...defaultAccountPreferences.notifications, ...saved.preferences.notifications } }); setMessage('Preferences saved to your account.'); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Preferences could not be saved.'); }
    finally { setBusy(''); }
  }
  async function changePassword(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy('password'); setError(''); setMessage('');
    try { await post('/account/password/', token, { current_password: currentPassword, new_password: newPassword, confirm_password: confirmPassword }); onNotice('Password changed. Sign in again on this and your other devices.'); onLogout(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Password could not be changed.'); }
    finally { setBusy(''); }
  }
  const updateProfile = (field: keyof Pick<AccountProfile, 'display_name' | 'first_name' | 'last_name' | 'email' | 'phone_number'>, value: string) => setProfile(current => current ? { ...current, [field]: value } : current);
  const toggleNotification = (key: keyof AccountPreferences['notifications']) => setPreferences(current => ({ ...current, notifications: { ...current.notifications, [key]: !current.notifications[key] } }));
  return <section className="worker-section account-settings"><div className="account-settings-heading"><div><h2>Account settings</h2><p>Manage your {accountType} account details, privacy, notifications, and sign-in security.</p></div><span className="account-role-pill">{accountType}</span></div>
    {message && <div className="account-settings-notice success"><CheckCircle2 size={16}/>{message}</div>}{error && <div className="account-settings-notice error">{error}</div>}
    {!profile ? <div className="worker-empty">Loading account settings…</div> : <>
      <form className="account-settings-card" onSubmit={saveProfile}><header><UserCircle size={18}/><div><h3>Personal information</h3><p>Only you can change your account details. Your portal role is fixed.</p></div></header><div className="account-settings-grid"><label>Display name<input required maxLength={160} value={profile.display_name} onChange={event => updateProfile('display_name', event.target.value)}/></label><label>Email address<input required type="email" value={profile.email} onChange={event => updateProfile('email', event.target.value)}/></label><label>First name<input value={profile.first_name} onChange={event => updateProfile('first_name', event.target.value)}/></label><label>Last name<input value={profile.last_name} onChange={event => updateProfile('last_name', event.target.value)}/></label><label>Phone number<input type="tel" value={profile.phone_number} onChange={event => updateProfile('phone_number', event.target.value)} placeholder="+254 7…"/></label><label>Username<input value={profile.username} readOnly/></label></div><button className="account-settings-save" disabled={busy === 'profile'}>{busy === 'profile' ? 'Saving…' : 'Save profile'}</button></form>
      <form className="account-settings-card" onSubmit={savePreferences}><header><Bell size={18}/><div><h3>Notifications and preferences</h3><p>Choose which account updates you want to receive. Delivery depends on notification channels being available.</p></div></header><div className="account-settings-grid"><label>Appearance<select value={preferences.theme} onChange={event => setPreferences(current => ({ ...current, theme: event.target.value as AccountPreferences['theme'] }))}><option value="system">Use device setting</option><option value="light">Light</option><option value="dark">Dark</option></select></label><label>Language<select value={preferences.language} onChange={event => setPreferences(current => ({ ...current, language: event.target.value as AccountPreferences['language'] }))}><option value="en">English</option><option value="sw">Kiswahili</option></select></label><label>Time zone<select value={preferences.timezone} onChange={event => setPreferences(current => ({ ...current, timezone: event.target.value as AccountPreferences['timezone'] }))}><option value="Africa/Nairobi">East Africa Time</option><option value="UTC">UTC</option></select></label><label>Profile visibility<select value={preferences.profile_visibility} onChange={event => setPreferences(current => ({ ...current, profile_visibility: event.target.value as AccountPreferences['profile_visibility'] }))}><option value="platform">DWP members</option><option value="public">Public</option><option value="private">Private</option></select></label></div><label className="account-settings-toggle"><span><b>Discoverable to matching opportunities</b><small>Allow your account to appear in relevant talent searches.</small></span><input type="checkbox" checked={preferences.discoverable} onChange={event => setPreferences(current => ({ ...current, discoverable: event.target.checked }))}/></label><div className="account-notification-list">{([["applications", "Application updates"], ["assignments", "Task and project updates"], ["messages", "Messages"], ["payments", "Payment updates"], ["product_updates", "Product news"]] as const).map(([key, label]) => <label key={key}><span>{label}</span><input type="checkbox" checked={preferences.notifications[key]} onChange={() => toggleNotification(key)}/></label>)}</div><button className="account-settings-save" disabled={busy === 'preferences'}>{busy === 'preferences' ? 'Saving…' : 'Save preferences'}</button></form>
      <form className="account-settings-card" onSubmit={changePassword}><header><LockKeyhole size={18}/><div><h3>Password and sign-in</h3><p>Changing your password signs out all active refresh sessions.</p></div></header><div className="account-settings-grid"><label>Current password<input required type="password" autoComplete="current-password" value={currentPassword} onChange={event => setCurrentPassword(event.target.value)}/></label><label>New password<input required minLength={10} type="password" autoComplete="new-password" value={newPassword} onChange={event => setNewPassword(event.target.value)}/></label><label>Confirm new password<input required minLength={10} type="password" autoComplete="new-password" value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)}/></label></div><small className="account-settings-help">Use at least 10 characters. Your current password is required to make this change.</small><button className="account-settings-save" disabled={busy === 'password'}>{busy === 'password' ? 'Updating…' : 'Change password'}</button></form>
      <section className="account-settings-card account-security-card"><header><ShieldCheck size={18}/><div><h3>Account protection</h3><p>Portal role: <b>{profile.account_type}</b>. Role changes are managed by platform administrators.</p></div></header><div className="account-security-line"><Eye size={16}/><span>Profile visibility: <b>{preferences.profile_visibility}</b></span></div><div className="account-security-line"><Moon size={16}/><span>Appearance preference: <b>{preferences.theme}</b></span></div></section>
    </>}
  </section>;
}

function WorkerDashboard({ token, user, listings, assignments, applications, submissions, wallets, ledger, onBack, onLogout, onOpenTasking, onNotice }: { token: string; user: User | null; listings: Listing[]; assignments: Assignment[]; applications: Application[]; submissions: Submission[]; wallets: Wallet[]; ledger: LedgerEntry[]; onBack: () => void; onLogout: () => void; onOpenTasking: (id: number) => void; onNotice: (message: string) => void }) {
  const [section, setSection] = useState('Overview');
  const openListings = listings.filter(x => x.status === 'open').slice(0, 3);
  const ownWallets = wallets.filter(x => x.organization == null);
  const earnings = ownWallets.map(w => amount(w.balance_minor, w.currency)).join(' · ') || 'No wallet yet';
  const activeAssignments = assignments.filter(x => x.worker === user?.id && ['active', 'revision'].includes(x.status));
  const ownApplications = applications.filter(x => x.worker === user?.id);
  const ownAssignments = assignments.filter(x => x.worker === user?.id);
  const chartCurrency = ownWallets[0]?.currency ?? ledger.find(e => e.kind === 'work_payment')?.currency ?? 'KES';
  const bars = Array.from({ length: 7 }, (_, offset) => {
    const day = new Date(); day.setHours(0, 0, 0, 0); day.setDate(day.getDate() - (6 - offset));
    const next = new Date(day); next.setDate(day.getDate() + 1);
    const cents = ledger.filter(e => e.kind === 'work_payment' && e.currency === chartCurrency && e.credit_minor > 0 && new Date(e.created_at) >= day && new Date(e.created_at) < next).reduce((sum, e) => sum + e.credit_minor, 0);
    return { label: day.toLocaleDateString(undefined, { weekday: 'short' }), cents };
  });
  const maxBar = Math.max(...bars.map(x => x.cents));
  const navigation = [
    { label: 'Overview', icon: Home }, { label: 'Find work', icon: Search }, { label: 'My tasks', icon: ClipboardList },
    { label: 'Applications', icon: FileText }, { label: 'Earnings', icon: WalletCards }, { label: 'Messages', icon: MessageCircle },
    { label: 'Profile', icon: UserCircle }, { label: 'Settings', icon: Settings }, { label: 'Log out', icon: LogOut },
  ];
  function navTo(label: string) { if (label === 'Find work') onBack(); else if (label === 'Log out') onLogout(); else setSection(label); }
  const listingMap = new Map(listings.map(x => [x.id, x]));
  const activeContent = section === 'Overview' ? <>
    <div className="worker-welcome"><h2>Welcome back!</h2><p>Discover your next opportunity.</p></div>
    <div className="worker-metrics"><article><span>{ledger.some(e => e.is_mock) ? 'Simulated earnings' : 'Earnings'}</span><b>{earnings}</b></article><article><span>Active tasks</span><b>{activeAssignments.length}</b></article><article title="The current API does not provide a scored accuracy metric."><span>Accuracy</span><b>Not rated</b></article></div>
    <section className="worker-section"><h2>Recommended opportunities</h2>{openListings.length ? openListings.map(item => <button className="worker-opportunity" key={item.id} onClick={onBack}><span className="worker-opportunity-icon"><BriefcaseBusiness size={17}/></span><span className="worker-opportunity-copy"><b>{item.title}</b><small>{item.organization_name}</small></span><b className="worker-opportunity-pay">{amount(item.compensation_minor, item.currency)}</b></button>) : <div className="worker-empty">No open opportunities right now. Check again soon.</div>}</section>
    <EarningsChart bars={bars} maxBar={maxBar} currency={chartCurrency}/>
  </> : section === 'My tasks' ? <section className="worker-section"><h2>My tasks</h2>{ownAssignments.length ? ownAssignments.map(job => <WorkerAssignmentCard key={job.id} job={job} title={listingMap.get(job.listing)?.title ?? `Assignment #${job.id}`} organization={listingMap.get(job.listing)?.organization_name ?? 'Organization'} submission={submissions.filter(item => item.assignment === job.id).sort((a, b) => b.revision_number - a.revision_number)[0]} onOpenTasking={onOpenTasking}/>) : <div className="worker-empty">Your assigned work will appear here.</div>}</section> : section === 'Applications' ? <section className="worker-section"><h2>Applications</h2>{ownApplications.length ? ownApplications.map(app => { const assignment = ownAssignments.find(job => job.listing === app.listing); return <div className="worker-opportunity" key={app.id}><span className="worker-opportunity-icon"><FileText size={17}/></span><span className="worker-opportunity-copy"><b>{listingMap.get(app.listing)?.title ?? `Opportunity #${app.listing}`}</b><small>Applied {new Date(app.created_at).toLocaleDateString()}</small></span><b className="worker-opportunity-pay">{assignment?.status === 'returned' ? 'Returned' : app.status}</b>{assignment && ['active', 'revision'].includes(assignment.status) && <button className="task-open-button" onClick={() => onOpenTasking(assignment.id)}>Open tasking workspace</button>}</div>; }) : <div className="worker-empty">Your submitted applications will appear here.</div>}</section> : section === 'Earnings' ? <><div className="worker-metrics worker-metrics-single"><article><span>{ledger.some(e => e.is_mock) ? 'Simulated balance' : 'Available balance'}</span><b>{earnings}</b></article></div><section className="worker-section"><h2>Payment tracking</h2>{ownAssignments.filter(job => job.payment_status !== 'not_due').map(job => <p key={job.id}>{listingMap.get(job.listing)?.title ?? `Assignment #${job.id}`}: {job.payment_status === 'paid' ? (job.payment_mode === 'mock' ? 'Mock payout recorded; no money sent' : `Recorded paid (${job.payment_reference})`) : 'M-Pesa payout processing or reconciliation'}</p>)}</section><EarningsChart bars={bars} maxBar={maxBar} currency={chartCurrency}/></> : section === 'Profile' || section === 'Settings' ? <AccountSettings token={token} accountType="worker" onLogout={onLogout} onNotice={onNotice}/> : section === 'Messages' ? <section className="worker-section"><h2>Messages</h2><div className="worker-empty">Worker conversations will appear here when messaging is available.</div></section> : <section className="worker-section"><h2>Find work</h2>{openListings.length ? openListings.map(item => <button className="worker-opportunity" key={item.id} onClick={onBack}><span className="worker-opportunity-icon"><BriefcaseBusiness size={17}/></span><span className="worker-opportunity-copy"><b>{item.title}</b><small>{item.organization_name}</small></span><b className="worker-opportunity-pay">{amount(item.compensation_minor, item.currency)}</b></button>) : <div className="worker-empty">No open opportunities right now.</div>}</section>;
  const mobileNavigation = navigation.filter(item => ['Overview', 'My tasks', 'Applications', 'Earnings', 'Settings'].includes(item.label));
  return <main className="worker-dashboard"><aside className="worker-sidebar"><button className="worker-brand" onClick={onBack}><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span className="workspace-dwp-name">Worker Portal</span></button><nav>{navigation.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => navTo(label)}><Icon size={16}/>{label}</button>)}</nav><div className="worker-sidebar-user"><CircleHelp size={16}/><span>{user?.display_name || user?.username || 'Worker'}</span></div></aside><div className="worker-main"><header className="worker-topbar"><button className="worker-mobile-brand" onClick={onBack}><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span>DWP</span></button><span>Worker dashboard</span><div><button aria-label="Notifications" onClick={() => setSection('Messages')}><Bell size={16}/></button><button aria-label="Profile" onClick={() => setSection('Profile')}><UserCircle size={17}/></button></div></header><div className="worker-content">{activeContent}</div><nav className="worker-mobile-nav">{mobileNavigation.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => navTo(label)}><Icon size={17}/><span>{label === 'My tasks' ? 'Tasks' : label}</span></button>)}</nav></div></main>;
}

function EmployerDashboard({ token, user, listings, assignments, applications, submissions, wallets, ledger, memberships, onPost, onFund, onDecide, onReview, onLogout, onNotice, busy }: { token: string; user: User | null; listings: Listing[]; assignments: Assignment[]; applications: Application[]; submissions: Submission[]; wallets: Wallet[]; ledger: LedgerEntry[]; memberships: Membership[]; onPost: () => void; onFund: (listing: Listing) => void; onDecide: (app: Application, decision: 'accepted' | 'declined') => void; onReview: (job: Assignment, decision: 'approve' | 'revision') => void; onLogout: () => void; onNotice: (message: string) => void; busy: number | null }) {
  const [section, setSection] = useState('Overview');
  const orgIds = new Set(memberships.filter(m => m.is_active && ['owner', 'manager'].includes(m.role)).map(m => m.organization));
  const hasEmployerOrganization = orgIds.size > 0;
  const orgNames = memberships.filter(m => m.is_active && ['owner', 'manager'].includes(m.role)).map(m => m.organization_name);
  const jobs = listings.filter(l => orgNames.includes(l.organization_name));
  const jobMap = new Map(jobs.map(l => [l.id, l]));
  const apps = applications.filter(a => jobMap.has(a.listing));
  const work = assignments.filter(a => jobMap.has(a.listing));
  const pending = apps.filter(a => a.status === 'pending');
  const submitted = work.filter(a => a.status === 'submitted');
  const returnedAssignments = work.filter(a => a.status === 'returned');
  const orgWallets = wallets.filter(w => w.organization != null && orgIds.has(w.organization));
  const orgLedger = ledger.filter(e => e.organization_id != null && orgIds.has(e.organization_id));
  const uniquePeople = new Set([...apps.map(a => a.worker), ...work.map(a => a.worker)]);
  const nav = [
    { label: 'Overview', icon: Home }, { label: 'Post work', icon: Send }, { label: 'Projects', icon: FolderKanban },
    { label: 'Talent', icon: UserRoundPlus }, { label: 'Applications', icon: FileText }, { label: 'Submissions', icon: ClipboardList },
    { label: 'Workforce', icon: Users }, { label: 'Finance', icon: Banknote }, { label: 'Messages', icon: MessageCircle }, { label: 'Settings', icon: Settings }, { label: 'Log out', icon: LogOut },
  ];
  const card = (title: string, subtitle: string, status: string, icon = BriefcaseBusiness, actions?: import('react').ReactNode) => <div className="employer-row" key={`${title}-${subtitle}`}><span className="employer-row-icon">{(() => { const Icon = icon; return <Icon size={17}/>; })()}</span><div className="employer-row-copy"><b>{title}</b><small>{subtitle}</small></div><span className="status-pill">{status}</span>{actions}</div>;
  const jobCards = jobs.length ? jobs.map(l => {
    const canFund = l.status === 'draft' && (l.escrow_status == null || l.escrow_status === 'funding_failed');
    const actions = canFund ? <div className="workspace-actions"><button disabled={busy === l.id} onClick={() => onFund(l)}><Banknote size={15}/>{busy === l.id ? 'Starting…' : 'Fund & submit for admin review'}</button></div> : undefined;
    return card(l.title, `${l.organization_name} · Budget ${l.escrow_status ?? 'not funded'}${l.escrow_payment_mode === 'mock' ? ' · MOCK, no money moved' : ''}`, l.status, BriefcaseBusiness, actions);
  }) : <div className="worker-empty">Your organization’s work will appear here after you post it.</div>;
  let content: React.ReactNode;
  if (section === 'Overview') content = <>
    <div className="worker-welcome"><h2>Welcome back{user?.display_name ? `, ${user.display_name}` : ''}!</h2><p>Here’s your organization’s work at a glance.</p></div>
    {returnedAssignments.length > 0 && <section className="worker-section employer-return-notice"><h2>Assignments returned by workers</h2>{returnedAssignments.map(job => <div className="employer-return-item" key={job.id}><b>{jobMap.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>Worker #{job.worker} · This assignment was returned.</span><p>{job.return_reason || 'The worker returned the assignment without an additional note.'}</p></div>)}</section>}
    {!hasEmployerOrganization && <section className="worker-section employer-setup"><h2>Set up your employer workspace</h2><p>Create your first work post to register your organization and open the employer tools.</p><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Create organization and post work</button></section>}
    <div className="worker-metrics employer-metrics"><article><span>Open work</span><b>{jobs.filter(l => l.status === 'open').length}</b></article><article><span>Pending applications</span><b>{pending.length}</b></article><article><span>Awaiting review</span><b>{submitted.length}</b></article></div>
    <section className="worker-section"><h2>Quick actions</h2><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Post work</button></section>
    <section className="worker-section"><h2>Applications to review</h2>{pending.length ? pending.slice(0, 5).map(a => card(jobMap.get(a.listing)?.title ?? `Work #${a.listing}`, `Worker #${a.worker} · Applied ${new Date(a.created_at).toLocaleDateString()}`, a.status, Users, <div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onDecide(a, 'accepted')}><Check size={15}/> Accept</button><button disabled={busy === a.id} onClick={() => onDecide(a, 'declined')}><X size={15}/> Decline</button></div>)) : <div className="worker-empty">No applications need a decision right now.</div>}</section>
  </>;
  else if (section === 'Post work') content = <section className="worker-section"><h2>Create jobs and tasks</h2><p className="employer-help">Publish a work opportunity for your organization and manage it from Projects.</p><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Create a work post</button></section>;
  else if (section === 'Projects') content = <section className="worker-section"><h2>Projects and milestones</h2>{jobCards}<div className="employer-note">Project milestones will be shown with their work listing as project tracking becomes available.</div></section>;
  else if (section === 'Talent') { const people = [...new Set([...apps.map(a => a.worker), ...work.map(a => a.worker)])]; content = <section className="worker-section"><h2>Discover and hire workers</h2>{people.length ? people.map(id => card(`Worker #${id}`, `${apps.filter(a => a.worker === id).length} applications · ${work.filter(a => a.worker === id).length} assignments`, 'Talent', Users)) : <div className="worker-empty">Workers will appear here when they apply or join your projects.</div>}</section>; }
  else if (section === 'Applications') content = <section className="worker-section"><h2>Applications</h2>{apps.length ? apps.map(a => card(jobMap.get(a.listing)?.title ?? `Work #${a.listing}`, `Worker #${a.worker} · Applied ${new Date(a.created_at).toLocaleDateString()}`, a.status, Users, a.status === 'pending' ? <div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onDecide(a, 'accepted')}><Check size={15}/> Accept</button><button disabled={busy === a.id} onClick={() => onDecide(a, 'declined')}><X size={15}/> Decline</button></div> : undefined)) : <div className="worker-empty">Applications for your work will appear here.</div>}</section>;
  else if (section === 'Submissions') content = <section className="worker-section"><h2>Completed work for review</h2>{submitted.length ? submitted.map(a => { const latest = submissions.filter(item => item.assignment === a.id).sort((x, y) => y.revision_number - x.revision_number)[0]; return <div className="workspace-panel" key={a.id}><h3>{jobMap.get(a.listing)?.title ?? `Assignment #${a.id}`}</h3><p>Worker #{a.worker} · Submission {latest?.revision_number ?? 1} · Verified active time {Math.floor(a.active_time_seconds / 60)} min</p><p>{latest?.message ?? 'Submission details are unavailable.'}</p>{latest?.deliverable_url && <p><a href={latest.deliverable_url} target="_blank" rel="noreferrer">Open deliverable link</a></p>}{latest?.files?.length ? <div className="employer-submission-files"><b>Uploaded deliverables</b>{latest.files.map(file => <button key={file.id} onClick={() => void downloadTaskFile(token, file)}><FileText size={14}/>{file.file_name}</button>)}</div> : null}<div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onReview(a, 'approve')}><Check size={15}/> Approve</button><button disabled={busy === a.id} onClick={() => onReview(a, 'revision')}>Request revision</button></div></div>; }) : <div className="worker-empty">No submitted work is waiting for review.</div>}</section>;
  else if (section === 'Workforce') content = <section className="worker-section"><h2>Manage teams</h2>{memberships.filter(m => m.is_active && orgIds.has(m.organization)).map(m => card(m.organization_name, `Membership role: ${m.role}`, 'Active', Users))}</section>;
  else if (section === 'Finance') content = <><section className="worker-section"><h2>{orgLedger.some(e => e.is_mock) ? 'Simulated organization balance' : 'Organization balance'}</h2>{orgWallets.length ? orgWallets.map(w => card(w.currency, orgNames.join(', '), amount(w.balance_minor, w.currency), Banknote)) : <div className="worker-empty">Organization wallets will appear here when finance accounts are set up.</div>}</section><section className="worker-section"><h2>Work payments</h2><p>Approved submissions record the 75% worker share and 25% DWP fee. Mock mode is simulated and sends no money; live mode waits for Daraja confirmation.</p>{work.filter(job => job.payment_status !== 'not_due').length ? work.filter(job => job.payment_status !== 'not_due').map(job => <div className="workspace-row" key={job.id}><div className="workspace-row-main"><b>{jobMap.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>Worker #{job.worker}{job.payment_reference ? ` · ${job.payment_reference}` : ''}</span></div><span className={`status-pill status-${job.payment_status}`}>{job.payment_status === 'pending' ? 'M-Pesa processing' : job.payment_status === 'failed' ? 'Payout failed' : job.payment_reference.startsWith('MOCK-') ? 'Mock recorded; no money sent' : 'Paid'}</span></div>) : <div className="worker-empty">Approved work awaiting payment will appear here.</div>}</section><section className="worker-section"><h2>Recent ledger transactions</h2>{orgLedger.length ? orgLedger.slice(0, 12).map(e => card(e.memo || e.kind, new Date(e.created_at).toLocaleDateString(), amount(e.credit_minor - e.debit_minor, e.currency), Banknote)) : <div className="worker-empty">No ledger transactions recorded yet.</div>}</section></>;
  else if (section === 'Settings') content = <AccountSettings token={token} accountType="employer" onLogout={onLogout} onNotice={onNotice}/>;
  else content = <section className="worker-section"><h2>Messages</h2><div className="worker-empty">Worker conversations will appear here when messaging is available.</div></section>;
  const mobileNavigation = nav.filter(item => ['Overview', 'Projects', 'Applications', 'Finance', 'Settings'].includes(item.label));
  return <main className="worker-dashboard employer-dashboard"><aside className="worker-sidebar"><div className="worker-brand"><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span className="workspace-dwp-name">Employer Portal</span></div><nav>{nav.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => label === 'Post work' ? onPost() : label === 'Log out' ? onLogout() : setSection(label)}><Icon size={16}/>{label}</button>)}</nav><div className="worker-sidebar-user"><CircleHelp size={16}/><span>{orgNames.join(', ') || user?.display_name || 'Employer'}</span></div></aside><div className="worker-main"><header className="worker-topbar"><span className="employer-mobile-brand"><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span>DWP</span></span><span>{section === 'Post work' ? 'Employer workspace' : `Employer · ${section}`}</span><div><button aria-label="Messages" onClick={() => setSection('Messages')}><MessageCircle size={16}/></button><button aria-label="Workforce" onClick={() => setSection('Workforce')}><Users size={17}/></button></div></header><div className="worker-content">{content}</div><nav className="worker-mobile-nav employer-mobile-nav">{mobileNavigation.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => setSection(label)}><Icon size={17}/><span>{label}</span></button>)}</nav></div></main>;
}

function EarningsChart({ bars, maxBar, currency }: { bars: { label: string; cents: number }[]; maxBar: number; currency: string }) {
  return <section className="worker-section worker-earnings"><h2>Earnings overview</h2>{maxBar > 0 ? <div className="worker-chart" role="img" aria-label={`Daily ${currency} earnings for the last seven days`}>{bars.map((bar, index) => <div key={bar.label + index} className="worker-chart-col" title={`${bar.label}: ${amount(bar.cents, currency)}`}><div className={index === bars.length - 1 ? 'worker-chart-bar current' : 'worker-chart-bar'} style={{ height: `${Math.max(4, (bar.cents / maxBar) * 100)}%` }}/><small>{bar.label}</small></div>)}</div> : <div className="worker-chart-empty">Earnings activity will appear here after a work payment is recorded.</div>}</section>;
}

export default function Workspace({ token, user, initialRole, onBack, onPost, onLogout, onOpenTasking, onNotice }: Props) {
  const [listings, setListings] = useState<Listing[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [wallets, setWallets] = useState<Wallet[]>([]);
  const [ledger, setLedger] = useState<LedgerEntry[]>([]);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const role = initialRole;
  const [loading, setLoading] = useState(true);
  const [loadErrors, setLoadErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const managers = memberships.filter(m => m.is_active && ['owner', 'manager'].includes(m.role));
  const listingById = useMemo(() => new Map(listings.map(x => [x.id, x])), [listings]);
  const managedNames = new Set(managers.map(m => m.organization_name));
  const managedListings = listings.filter(l => managedNames.has(l.organization_name));

  async function refresh(showLoading = true) {
    if (showLoading) setLoading(true);
    const membersRequest: Promise<{ value?: Page<Membership>; error?: string }> = role === 'employer'
      ? tryGet<Page<Membership>>('/memberships/', token)
      : Promise.resolve({ value: { results: [], count: 0 }, error: undefined });
    const [ls, apps, jobs, submitted, wallet, members, history] = await Promise.all([
      tryGet<Page<Listing>>('/listings/', token),
      tryGet<Page<Application>>('/applications/', token),
      tryGet<Page<Assignment>>('/assignments/', token),
      tryGet<Page<Submission>>('/submissions/', token),
      tryGet<Wallet[]>('/wallet/', token),
      membersRequest,
      tryGet<Page<LedgerEntry>>(role === 'worker' ? '/ledger/?scope=personal' : '/ledger/?scope=organization', token),
    ]);
    if (ls.value) setListings(ls.value.results);
    if (apps.value) setApplications(apps.value.results);
    if (jobs.value) setAssignments(jobs.value.results);
    if (submitted.value) setSubmissions(submitted.value.results);
    if (wallet.value) setWallets(wallet.value);
    if (members.value) setMemberships(members.value.results);
    if (history.value) setLedger(history.value.results);
    setLoadErrors([ls, apps, jobs, submitted, wallet, members, history].flatMap(result => result.error ? [result.error] : []));
    if (showLoading) setLoading(false);
  }
  useEffect(() => { void refresh(); const timer = window.setInterval(() => { void refresh(false); }, 60_000); return () => window.clearInterval(timer); }, [token]);

  async function decide(application: Application, decision: 'accepted' | 'declined') {
    setBusy(application.id);
    try { await post(`/applications/${application.id}/decision/`, token, { decision }); await refresh(); onNotice(decision === 'accepted' ? 'Application accepted and assignment created.' : 'Application declined.'); }
    catch (e) { onNotice(e instanceof Error ? e.message : 'Could not update the application.'); }
    finally { setBusy(null); }
  }
  async function review(assignment: Assignment, decision: 'approve' | 'revision') {
    setBusy(assignment.id);
    try { const result = await post<{ payout_started?: boolean; payout_message?: string }>(`/assignments/${assignment.id}/review/`, token, { decision, note: decision === 'approve' ? 'Approved.' : 'Please make the requested changes and resubmit.' }); await refresh(); onNotice(decision === 'approve' ? `Work approved. ${result.payout_message ?? 'M-Pesa payout status is being updated.'}` : 'Revision requested.'); }
    catch (e) { onNotice(e instanceof Error ? e.message : 'Could not review the work.'); }
    finally { setBusy(null); }
  }
  async function fundListing(listing: Listing) {
    const phoneNumber = window.prompt('Enter the Kenyan M-Pesa number (leave blank in mock mode):');
    if (phoneNumber === null) return;
    setBusy(listing.id);
    try {
      const result = await post<{ detail?: string }>(`/listings/${listing.id}/fund/`, token, { phone_number: phoneNumber });
      await refresh();
      onNotice(result.detail ?? 'M-Pesa prompt sent. Admin review follows successful funding.');
    } catch (e) { onNotice(e instanceof Error ? e.message : 'Could not start M-Pesa funding.'); }
    finally { setBusy(null); }
  }
  const workerAssignments = assignments.filter(x => x.worker === user?.id);
  const employerAssignments = assignments.filter(x => x.worker !== user?.id && managedNames.has(listingById.get(x.listing)?.organization_name ?? ''));
  const workerApps = applications.filter(x => x.worker === user?.id);
  const employerApps = applications.filter(x => x.worker !== user?.id && managedNames.has(listingById.get(x.listing)?.organization_name ?? ''));
  const workerWallets = wallets.filter(x => x.organization == null);

  const loadNotice = loadErrors.length > 0 && <div className="workspace-load-notice" role="alert"><div><b>Some workspace data could not be loaded.</b><ul>{loadErrors.map(message => <li key={message}>{message}</li>)}</ul></div><button className="secondary-button" onClick={() => void refresh()}>Try again</button></div>;
  if (!loading && role === 'worker') return <>{loadNotice}<WorkerDashboard token={token} user={user} listings={listings} assignments={workerAssignments} applications={workerApps} submissions={submissions.filter(item => item.worker === user?.id)} wallets={workerWallets} ledger={ledger} onBack={onBack} onLogout={onLogout} onOpenTasking={onOpenTasking} onNotice={onNotice}/></>;
  if (!loading && role === 'employer') return <>{loadNotice}<EmployerDashboard token={token} user={user} listings={listings} assignments={employerAssignments} applications={employerApps} submissions={submissions.filter(item => employerAssignments.some(job => job.id === item.assignment))} wallets={wallets} ledger={ledger} memberships={memberships} onPost={onPost} onFund={fundListing} onDecide={decide} onReview={review} onLogout={onLogout} onNotice={onNotice} busy={busy}/></>;

  return <main className="workspace-page">
    <header className="workspace-header"><button className="workspace-back" onClick={onBack}><ArrowLeft size={17}/> Marketplace</button><span className="workspace-brand"><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span>DWP workspace</span></span><span className="workspace-user">{user?.display_name || user?.username}</span></header>
    <div className="workspace-wrap">
      <div className="workspace-title"><div><span className="workspace-kicker">YOUR WORK, IN ONE PLACE</span><h1>Workspace</h1><p>Applications, assignments, and organization activity.</p></div>{role === 'employer' && <button className="primary-button" onClick={onPost}>+ Post work</button>}</div>
      {loading ? <div className="workspace-empty">Loading your workspace…</div> : loadErrors.length > 0 ? <div className="workspace-empty"><p>Some workspace data could not be loaded:</p><ul>{loadErrors.map(message => <li key={message}>{message}</li>)}</ul><button className="secondary-button" onClick={() => void refresh()}>Try again</button></div> : role === 'worker' ? <>
        <div className="workspace-metrics"><article><WalletCards/><span>{ledger.some(e => e.is_mock) ? 'Simulated balance' : 'Available balance'}</span><b>{workerWallets.length ? workerWallets.map(w => amount(w.balance_minor, w.currency)).join(' · ') : 'No wallet yet'}</b></article><article><BriefcaseBusiness/><span>Active tasks</span><b>{workerAssignments.filter(x => ['active', 'revision'].includes(x.status)).length}</b></article><article><Clock3/><span>Applications</span><b>{workerApps.length}</b></article></div>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">YOUR CURRENT WORK</span><h2>Assignments</h2></div></div>{workerAssignments.length ? workerAssignments.map(job => <div className="workspace-row" key={job.id}><div className="work-row-icon"><BriefcaseBusiness size={18}/></div><div className="workspace-row-main"><b>{listingById.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>{listingById.get(job.listing)?.organization_name ?? 'Organization'} · Updated {new Date(job.updated_at).toLocaleDateString()}</span></div><span className={`status-pill status-${job.status}`}>{job.status}</span></div>) : <div className="workspace-empty"><h3>Your next project starts here.</h3><p>You don’t have an assignment yet. Explore open work and apply to opportunities that fit your skills.</p><button className="primary-button" onClick={onBack}>Explore opportunities</button></div>}</section>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">APPLICATION TRACKER</span><h2>Applications</h2></div></div>{workerApps.length ? workerApps.map(app => <div className="workspace-row" key={app.id}><div className="workspace-row-main"><b>{listingById.get(app.listing)?.title ?? `Opportunity #${app.listing}`}</b><span>Applied {new Date(app.created_at).toLocaleDateString()}</span></div><span className={`status-pill status-${app.status}`}>{app.status}</span></div>) : <p className="workspace-empty">Your submitted applications will appear here.</p>}</section>
      </> : <>
        <div className="workspace-org">Managing {managers.map(m => m.organization_name).join(', ')}</div>
        <div className="workspace-metrics"><article><BriefcaseBusiness/><span>Open listings</span><b>{managedListings.filter(l => l.status === 'open').length}</b></article><article><Clock3/><span>Applications</span><b>{employerApps.filter(a => a.status === 'pending').length} pending</b></article><article><Check/><span>Assignments</span><b>{employerAssignments.length}</b></article></div>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">NEEDS YOUR ATTENTION</span><h2>Applications</h2></div></div>{employerApps.filter(a => a.status === 'pending').length ? employerApps.filter(a => a.status === 'pending').map(app => <div className="workspace-row" key={app.id}><div className="workspace-row-main"><b>{listingById.get(app.listing)?.title ?? `Opportunity #${app.listing}`}</b><span>Worker #{app.worker} · Applied {new Date(app.created_at).toLocaleDateString()}</span></div><div className="workspace-actions"><button disabled={busy === app.id} onClick={() => void decide(app, 'accepted')} aria-label="Accept application"><Check size={16}/> Accept</button><button disabled={busy === app.id} onClick={() => void decide(app, 'declined')} aria-label="Decline application"><X size={16}/> Decline</button></div></div>) : <p className="workspace-empty">No applications need a decision right now.</p>}</section>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">WORK IN PROGRESS</span><h2>Assignments</h2></div></div>{employerAssignments.length ? employerAssignments.map(job => <div className="workspace-row" key={job.id}><div className="workspace-row-main"><b>{listingById.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>Worker #{job.worker}{job.status === 'returned' && job.return_reason ? ` · Return reason: ${job.return_reason}` : ''}</span></div><span className={`status-pill status-${job.status}`}>{job.status}</span>{job.status === 'submitted' && <div className="workspace-actions"><button disabled={busy === job.id} onClick={() => void review(job, 'approve')}><Check size={16}/> Approve</button><button disabled={busy === job.id} onClick={() => void review(job, 'revision')}>Request revision</button></div>}</div>) : <p className="workspace-empty">Assignments created for your organization will appear here.</p>}</section>
      </>}
    </div>
  </main>;
}
