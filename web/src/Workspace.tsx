import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Bell, BriefcaseBusiness, Check, CheckCircle2, CircleHelp, ClipboardList, Clock3, Eye, FileText, Home, LockKeyhole, LogOut, MessageCircle, Moon, Search, Settings, ShieldCheck, UserCircle, WalletCards, X, Users, FolderKanban, Banknote, Send, UserRoundPlus } from 'lucide-react';
import { API } from './apiConfig';

type Page<T> = { results: T[]; count: number };
type DeviceRequirements = { mandatory: string[]; alternatives: string[][]; optional: string[] };
type Listing = { id: number; title: string; description: string; requirements: string; task_guidelines: string; organization_name: string; compensation_minor: number; per_worker_budget_minor: number | null; performance_bonus_budget_minor: number; currency: string; required_workers: number; max_applicants: number | null; application_count: number; remaining_applicant_slots: number | null; device_requirements: DeviceRequirements; status: string; close_reason: string; escrow_status: string | null; escrow_payment_mode: string | null; deadline: string | null };
type Application = { id: number; listing: number; worker: number; available_devices: string[]; status: string; created_at: string };
type ReturnWorkEvent = { id: number; actor: number | null; action: string; message: string; created_at: string };
type ReturnWorkCase = { id: number; assignment: number; reason: string; status: string; employer_notes: string; events: ReturnWorkEvent[]; saved_progress?: Record<string, unknown>; updated_at: string };
type QualityReview = { id: number; submission: number; assignment: number; classification: string; quality_score: number; decision: string; feedback: string; created_at: string; bonus_payment: { gross_amount_minor: number; platform_fee_minor: number; worker_amount_minor: number; status: string; payment_reference: string } | null };
import { currentLocation } from './location'
import { ThemeButton, setAppearance, useAppearanceChange } from './theme'

import {Travel,type Site} from './Sites'
type Assignment = { travel_state:string; work_mode:string; attendance:{id:number;started_at:string;ended_at:string|null}[]; id: number; listing: number; worker: number; status: string; payment_status: string; payment_reference: string; payment_mode: string | null; worker_amount_minor: number; platform_fee_minor: number; payout_phone: string; consent_status: string; active_time_seconds: number; return_reason: string; return_case: ReturnWorkCase | null; terms_snapshot: Record<string, unknown>; payment_updated_at: string | null; updated_at: string };
type TaskFile = { id: number; file_name: string; content_type: string; size_bytes: number; download_url: string };
type Submission = { id: number; assignment: number; worker: number; message: string; deliverable_url: string; revision_number: number; created_at: string; files: TaskFile[]; review: QualityReview | null };
type WorkerPerformance = { quality_rating: number | null; reviewed_tasks: number; revision_count: number; revision_rate: number; rejection_count: number; rejection_rate: number; bonuses_earned_minor: number; bonus_count: number };
type ReviewPayload = { submission_id: number; decision: 'approve' | 'revision' | 'reject'; classification: string; quality_score?: number; feedback: string; bonus_amount_minor: number };
type InAppNotification = { id: number; category: string; title: string; message: string; is_read: boolean; read_at: string | null; created_at: string };
type Wallet = { id: number; currency: string; balance_minor: number; organization: number | null };
type Membership = { id: number; organization: number; organization_name: string; role: string; is_active: boolean };
type LedgerEntry = { id: number; kind: string; currency: string; memo: string; is_mock: boolean; debit_minor: number; credit_minor: number; organization_id?: number | null; created_at: string };
type User = { id: number; display_name: string; username: string };
type Props = { hyperlocal: React.ReactNode; token: string; user: User | null; initialRole: 'worker' | 'employer'; onBack: () => void; onPost: () => void; onLogout: () => void; onOpenTasking: (id: number) => void; onNotice: (message: string) => void };

const equipmentLabels: Record<string, string> = { desktop: 'Desktop', laptop: 'Laptop', android_phone: 'Android phone', iphone: 'iPhone', tablet: 'Tablet', webcam: 'Webcam', microphone: 'Microphone', headphones: 'Headphones', external_monitor: 'External monitor', stable_internet: 'Stable internet' };
function requirementLabels(requirements?: Partial<DeviceRequirements> | null) {
  const mandatory = Array.isArray(requirements?.mandatory) ? requirements.mandatory.filter((id): id is string => typeof id === 'string') : [];
  const alternatives = Array.isArray(requirements?.alternatives)
    ? requirements.alternatives.filter(Array.isArray).map(group => group.filter((id): id is string => typeof id === 'string')).filter(group => group.length > 0)
    : [];
  return [...mandatory.map(id => `${equipmentLabels[id] ?? id} required`), ...alternatives.map(group => `${group.map(id => equipmentLabels[id] ?? id).join(' or ')} required`)];
}

import {authorizedFetch} from './authorizedFetch'
import {useParam, useSection} from './navigation'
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
function apiFailureMessage(payload: unknown, response: Response, action: string) {
  if (payload && typeof payload === 'object' && !Array.isArray(payload)) {
    const values = Object.entries(payload as Record<string, unknown>);
    const detail = values.find(([key, value]) => ['detail', 'message'].includes(key) && typeof value === 'string')?.[1];
    if (typeof detail === 'string' && detail.trim()) return detail;
    const fields = values.map(([key, value]) => {
      const text = Array.isArray(value) ? value.map(item => String(item)).join(' ') : typeof value === 'string' ? value : JSON.stringify(value);
      return text ? `${key}: ${text}` : '';
    }).filter(Boolean).join(' ');
    if (fields) return fields;
  }
  return `${action} (${response.status}). Please refresh and try again.`;
}
async function post<T>(path: string, token: string, body: object): Promise<T> {
  const response = await authorizedFetch(path, token, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!response.ok) { const result = await response.json().catch(() => null); throw new Error(apiFailureMessage(result, response, path)); }
  return response.json() as Promise<T>;
}
async function patch<T>(path: string, token: string, body: object): Promise<T> {
  const response = await authorizedFetch(path, token, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!response.ok) { const result = await response.json().catch(() => null); throw new Error(apiFailureMessage(result, response, `${path}: settings could not be saved`)); }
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

function AttendanceLog({job}:{job:Assignment}) {
  return <div className="task-submission"><b>On-site / {(job.active_time_seconds / 3600).toFixed(2)} completed hours</b>
    {job.attendance.map(s => <p key={s.id}>{new Date(s.started_at).toLocaleString()} to {s.ended_at ? new Date(s.ended_at).toLocaleString() : 'Checked in'}</p>)}
  </div>
}

function SiteActions({job,token}:{job:Assignment;token:string}) {
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const terms = job.terms_snapshot
  const open = job.attendance.find(s => !s.ended_at)
  async function send(report?:FormData) {
    setBusy(true)
    try {
      if (report) await post('/submissions/', token, {assignment:job.id,message:report.get('message'),payout_phone:report.get('phone') || ''})
      else await post('/assignments/'+job.id+'/attendance/', token, {...await currentLocation(),action:open?'out':'in',session:open?.id})
    } catch(e) { setError((e as Error).message) }
    finally { setBusy(false); window.dispatchEvent(new Event('dwp-work-change')) }
  }
  return <div className="task-submission">
    <p>{String(terms.description || '')}</p>
    <p>{String(terms.requirements || '')} {String(terms.task_guidelines || '')}</p>
    {['active','revision'].includes(job.status) && <Travel token={token} id={job.id} site={terms as unknown as Site} state={job.travel_state||'assigned'}/>}
    <p>{terms.latitude!=null && <>Workplace {String(terms.latitude)}, {String(terms.longitude)} / </>} {terms.payment_model==='hourly'
      ? amount(Number(terms.hourly_rate_minor),'KES')+' per hour, up to '+terms.max_payable_hours+' hours'
      : amount(Number(terms.fixed_budget_minor),'KES')+' fixed'} before platform fees</p>
    <button className="task-open-button" disabled={busy} onClick={()=>send()}>{open?'Check out':'Accept terms and check in'}</button>
    {!open && job.active_time_seconds>0 && <form className="workspace-actions" onSubmit={e=>{e.preventDefault();void send(new FormData(e.currentTarget))}}>
      <textarea name="message" required placeholder="Describe completed work"/>
      {job.payment_mode==='daraja' && <input name="phone" type="tel" required defaultValue={job.payout_phone} placeholder="M-Pesa number"/>}
      <button disabled={busy}>Submit for review</button>
    </form>}
    {error && <p role="alert">{error}</p>}
  </div>
}

function WorkerAssignmentCard({ token, job, title, organization, submission, onOpenTasking, onReturnResponse }: { token: string; job: Assignment; title: string; organization: string; submission?: Submission; onOpenTasking: (id: number) => void; onReturnResponse: (caseId: number, decision: 'accept' | 'decline') => void }) {
  const canOpen = ['active', 'revision'].includes(job.status);
  const payment = job.payment_status === 'pending' ? `M-Pesa processing · worker share ${amount(job.worker_amount_minor, 'KES')}` : job.payment_status === 'failed' ? 'Payout failed; reconciliation required' : job.payment_status === 'paid' ? (job.payment_mode === 'mock' ? 'Mock payout recorded; no money sent' : `Paid · ${job.payment_reference}`) : 'Not due';
  return <article className="worker-opportunity worker-task-card"><span className="worker-opportunity-icon"><ClipboardList size={17}/></span><span className="worker-opportunity-copy"><b>{title}</b><small>{organization}</small></span><b className={`worker-opportunity-pay task-status-${job.status}`}>{job.status.replace('_', ' ')}</b><p className="task-brief">Active time recorded: {Math.floor(job.active_time_seconds / 3600).toString().padStart(2, '0')}:{Math.floor((job.active_time_seconds % 3600) / 60).toString().padStart(2, '0')}:{(job.active_time_seconds % 60).toString().padStart(2, '0')} · Payment: {payment}</p>{job.status === 'returned' && job.return_reason && <p className="task-return-notice"><b>Returned to employer:</b> {job.return_reason}</p>}{job.return_case?.events?.length ? <div className="task-submission"><b>Return case · {job.return_case.status.replace('_', ' ')}</b>{job.return_case.events.slice(-3).map(event => <p key={event.id}><small>{event.action.replace('_', ' ')} · {new Date(event.created_at).toLocaleString()}</small><br/>{event.message}</p>)}</div> : null}{job.return_case?.status === 'offered' && <div className="workspace-actions"><button onClick={() => onReturnResponse(job.return_case!.id, 'accept')}>Accept offer and resume</button><button onClick={() => onReturnResponse(job.return_case!.id, 'decline')}>Decline offer</button></div>}{submission && <div className="task-submission"><b>Submission {submission.revision_number}</b><p>{submission.message}</p>{submission.deliverable_url && <a href={submission.deliverable_url} target="_blank" rel="noreferrer">Open deliverable</a>}{submission.files?.length ? <ul>{submission.files.map(file => <li key={file.id}><button className="link-button" onClick={() => void downloadTaskFile(token, file)}>{file.file_name}</button></li>)}</ul> : null}{submission.review && <p className="quality-review-result"><b>Review: {submission.review.quality_score}% · {submission.review.classification.replace('_', ' ')}</b><br/>{submission.review.feedback}</p>}</div>}{job.work_mode==='onsite' && <AttendanceLog job={job}/>}{canOpen && job.work_mode==='onsite' && <SiteActions token={token} job={job}/>}{canOpen && job.work_mode!=='onsite' && <button className="task-open-button" onClick={() => onOpenTasking(job.id)}>{job.consent_status === 'accepted' ? 'Open tasking workspace' : 'Review consent and open task'}</button>}</article>;
}

type AccountPreferences = { theme: 'system' | 'light' | 'dark'; language: 'en' | 'sw'; timezone: 'Africa/Nairobi' | 'UTC'; profile_visibility: 'public' | 'platform' | 'private'; discoverable: boolean; notifications: { applications: boolean; assignments: boolean; messages: boolean; payments: boolean; product_updates: boolean } };
type AccountProfile = { username: string; email: string; first_name: string; last_name: string; display_name: string; phone_number: string; account_type: 'worker' | 'employer'; preferences: AccountPreferences };
const defaultAccountPreferences: AccountPreferences = { theme: 'system', language: 'en', timezone: 'Africa/Nairobi', profile_visibility: 'platform', discoverable: true, notifications: { applications: true, assignments: true, messages: true, payments: true, product_updates: false } };

function AccountSettings({ token, accountType, onLogout, onNotice }: { token: string; accountType: 'worker' | 'employer'; onLogout: () => void; onNotice: (message: string) => void }) {
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [preferences, setPreferences] = useState<AccountPreferences>(defaultAccountPreferences);
  useAppearanceChange(theme => setPreferences(prev => ({...prev, theme})))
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
    try { const saved = await patch<AccountProfile>('/me/', token, { preferences }); setAppearance(saved.preferences.theme); setPreferences({ ...defaultAccountPreferences, ...saved.preferences, notifications: { ...defaultAccountPreferences.notifications, ...saved.preferences.notifications } }); setMessage('Preferences saved to your account.'); }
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

function NotificationsCenter({ token }: { token: string }) {
  const [items, setItems] = useState<InAppNotification[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  async function refresh() {
    try {
      const page = await get<Page<InAppNotification>>('/notifications/', token);
      setItems(page.results);
      setError('');
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Notifications could not be loaded.');
    } finally { setLoading(false); }
  }
  useEffect(() => { void refresh(); const timer = window.setInterval(() => { void refresh(); }, 30_000); return () => window.clearInterval(timer); }, [token]);
  async function markRead(item: InAppNotification) {
    if (item.is_read) return;
    try {
      const saved = await post<InAppNotification>(`/notifications/${item.id}/read/`, token, {});
      setItems(current => current.map(value => value.id === saved.id ? saved : value));
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Notification could not be marked as read.'); }
  }
  return <section className="worker-section notification-center"><div className="account-settings-heading"><div><h2>Notifications</h2><p>Updates about applications, assignments, reviews, returns, and payments.</p></div><button className="secondary-button" onClick={() => void refresh()}>Refresh</button></div>{error && <div className="workspace-load-notice" role="alert">{error}</div>}{loading ? <div className="worker-empty">Loading notifications…</div> : items.length ? items.map(item => <button key={item.id} className={`notification-item${item.is_read ? '' : ' unread'}`} onClick={() => void markRead(item)}><span className="notification-category">{item.category}</span><span className="notification-copy"><b>{item.title}</b><span>{item.message}</span><small>{new Date(item.created_at).toLocaleString()}</small></span><span className="notification-read-state">{item.is_read ? 'Read' : 'Mark read'}</span></button>) : <div className="worker-empty">You’re all caught up.</div>}</section>;
}

const filters:Record<string,string[]> = {
  'All Tasks':[], 'Active Tasks':['active','revision'], 'Pending Tasks':['pending'],
  'Under Review':['submitted','disputed'], 'Completed Tasks':['approved'],
  'Hidden Tasks':[], 'Cancelled Tasks':['cancelled','returned','rejected']
}
type Visibility = {hidden:number[];hide_completed:boolean}
function TaskList({token,jobs,card}:{token:string;jobs:Assignment[];card:(job:Assignment)=>React.ReactNode}) {
  const [selection,select] = useParam('filter','All Tasks',true)
  const filter = Object.prototype.hasOwnProperty.call(filters,selection)?selection:'All Tasks'
  const [state,setState] = useState<Visibility>()
  const [error,setError] = useState('')
  const [saving,setSaving] = useState(false)
  const path = '/assignments/visibility/'
  useEffect(()=>{
    let active=true
    const refresh=()=>get<Visibility>(path,token).then(data=>{if(active){setState(data);setError('')}})
      .catch(reason=>{if(active)setError(reason.message)})
    if(!saving) void refresh()
    const timer=setInterval(()=>{if(!saving && !document.hidden)void refresh()},30000)
    return ()=>{active=false;clearInterval(timer)}
  },[token,saving])
  async function save(body:object){
    setSaving(true)
    try{setState(await post<Visibility>(path,token,body));setError('')}
    catch(reason){setError((reason as Error).message)}
    finally{setSaving(false)}
  }
  const visible = jobs.filter(job=>{
    const hidden=job.status==='approved' && state?.hidden.includes(job.id)
    if(filter==='Hidden Tasks')return hidden
    if(hidden)return false
    if(filter==='Pending Tasks')return job.status==='active' && job.consent_status==='pending'
    return !filters[filter].length || filters[filter].includes(job.status)
  })
  return <><select aria-label="Filter tasks" value={filter} onChange={e=>select(e.target.value)}>
    {Object.keys(filters).map(f=><option key={f}>{f}</option>)}</select>
    <label><input type="checkbox" checked={!!state?.hide_completed} disabled={!state||saving}
      onChange={e=>void save({hide_completed:e.target.checked})}/> Hide Completed Tasks</label>
    {error && <p role="alert">{error}</p>}
    {!state ? !error && <p>Loading tasks...</p> : !visible.length ? <p>No tasks in this view.</p> :
      visible.map(job=><div key={job.id}>{job.status==='approved'?<>
        <details><summary>View Task Details - {String(job.terms_snapshot.title || job.id)}</summary>{card(job)}</details>
        {job.payment_status!=='not_due' && <details><summary>View Payment Details</summary>
          {job.payment_status} {job.payment_reference} {amount(job.worker_amount_minor,String(job.terms_snapshot.currency || 'KES'))}</details>}
        <button className="secondary-button" disabled={saving} onClick={()=>void save({assignment:job.id,hidden:filter!=='Hidden Tasks'})}>
        {filter==='Hidden Tasks'?'Restore Task':'Hide Completed Task'}</button></>:card(job)}</div>)}</>
}

function Inbox({token,assignments}:{token:string;assignments:Assignment[]}){
  const [id,select]=useParam('assignment','',true)
  const jobs=assignments.filter(job=>job.worker)
  return <section className="worker-section"><h2>Messages</h2>
    {!jobs.length?<p>No assigned work yet.</p>:<select aria-label="Conversation" value={id} onChange={e=>select(e.target.value)}>
      <option value="">Choose an assignment</option>
      {jobs.map(job=><option key={job.id} value={job.id}>#{job.id} {String(job.terms_snapshot?.title||'')}</option>)}</select>}
    {jobs.some(job=>String(job.id)===id)&&<Thread key={id} id={id} token={token}/>}
  </section>
}
type Message={id:number;body:string;mine:boolean;created_at:string}
function Thread({token,id}:{token:string;id:string}){
  const path='/assignments/'+id+'/messages/'
  const [rows,show]=useState<Message[]>()
  const [error,fail]=useState('')
  const [body,write]=useState('')
  const [busy,lock]=useState(false)
  useEffect(()=>{
    let alive=true
    const read=()=>get<{results:Message[]}>(path,token).then(page=>{if(alive)show(page.results)})
      .catch(e=>{if(alive){show(undefined);fail(e.message)}})
    if(!busy)void read()
    const timer=setInterval(()=>{if(!document.hidden&&!busy)void read()},15000)
    return ()=>{alive=false;clearInterval(timer)}
  },[path,token,busy])
  return <form className="workspace-actions" onSubmit={async e=>{
    e.preventDefault()
    lock(true);fail('')
    try{await post(path,token,{body});write('')}catch(e){fail((e as Error).message)}finally{lock(false)}
  }}>
    <div>{rows?.map(row=><p key={row.id}><b>{row.mine?'You':'Other party'}</b> {new Date(row.created_at).toLocaleString()}<br/>{row.body}</p>)}
    {!rows?.length&&!error&&<p>{rows?'No messages yet.':'Loading messages...'}</p>}</div>
    {error&&<p role="alert">{error}</p>}
    <textarea required aria-label="Message" value={body} maxLength={2000} disabled={busy} onChange={e=>write(e.target.value)}/>
    <button className="task-open-button" disabled={busy||!body.trim()}>Send</button>
  </form>
}

function WorkerDashboard({ hyperlocal, token, user, listings, assignments, applications, submissions, wallets, ledger, performance, onBack, onLogout, onOpenTasking, onReturnResponse, onNotice }: { hyperlocal: React.ReactNode; token: string; user: User | null; listings: Listing[]; assignments: Assignment[]; applications: Application[]; submissions: Submission[]; wallets: Wallet[]; ledger: LedgerEntry[]; performance: WorkerPerformance | null; onBack: () => void; onLogout: () => void; onOpenTasking: (id: number) => void; onReturnResponse: (caseId: number, decision: 'accept' | 'decline') => void; onNotice: (message: string) => void }) {
  const [section, setSection] = useSection('worker');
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
    { label: 'Applications', icon: FileText }, { label: 'Earnings', icon: WalletCards }, { label: 'Notifications', icon: Bell }, { label: 'Messages', icon: MessageCircle },
    { label: 'Profile', icon: UserCircle }, { label: 'Settings', icon: Settings }, { label: 'Log out', icon: LogOut },
  ];
  function navTo(label: string) { if (label === 'Find work') onBack(); else if (label === 'Log out') onLogout(); else setSection(label); }
  const listingMap = new Map(listings.map(x => [x.id, x]));
  const activeContent = section === 'Notifications' ? <NotificationsCenter token={token}/> : section === 'Overview' ? <>
    <div className="worker-welcome"><h2>Welcome back!</h2><p>Discover your next opportunity.</p></div>
    {hyperlocal}
    <div className="worker-metrics"><article><span>{ledger.some(e => e.is_mock) ? 'Simulated earnings' : 'Earnings'}</span><b>{earnings}</b></article><article><span>Active tasks</span><b>{activeAssignments.length}</b></article><article><span>Quality rating</span><b>{performance?.quality_rating == null ? 'Not rated' : `${performance.quality_rating}%`}</b><small>{performance?.reviewed_tasks ?? 0} finalized reviews</small></article></div>
    <section className="worker-section"><h2>Recommended opportunities</h2>{openListings.length ? openListings.map(item => <button className="worker-opportunity" key={item.id} onClick={onBack}><span className="worker-opportunity-icon"><BriefcaseBusiness size={17}/></span><span className="worker-opportunity-copy"><b>{item.title}</b><small>{item.organization_name} · {item.required_workers} worker{item.required_workers === 1 ? "" : "s"} requested</small>{requirementLabels(item.device_requirements).map(rule => <small className="device-requirement-chip" key={rule}>{rule}</small>)}</span><b className="worker-opportunity-pay">{amount(item.compensation_minor, item.currency)}</b></button>) : <div className="worker-empty">No open opportunities right now. Check again soon.</div>}</section>
    <EarningsChart bars={bars} maxBar={maxBar} currency={chartCurrency}/>
  </> : section === 'My tasks' ? <section className="worker-section"><h2>My tasks</h2><TaskList token={token} jobs={ownAssignments} card={job => <WorkerAssignmentCard key={job.id} token={token} job={job} title={listingMap.get(job.listing)?.title ?? `Assignment #${job.id}`} organization={listingMap.get(job.listing)?.organization_name ?? 'Organization'} submission={submissions.filter(item => item.assignment === job.id).sort((a, b) => b.revision_number - a.revision_number)[0]} onOpenTasking={onOpenTasking} onReturnResponse={onReturnResponse}/>}/></section> : section === 'Applications' ? <section className="worker-section"><h2>Applications</h2>{ownApplications.length ? ownApplications.map(app => { const assignment = ownAssignments.find(job => job.listing === app.listing); return <div className="worker-opportunity" key={app.id}><span className="worker-opportunity-icon"><FileText size={17}/></span><span className="worker-opportunity-copy"><b>{listingMap.get(app.listing)?.title ?? `Opportunity #${app.listing}`}</b><small>Applied {new Date(app.created_at).toLocaleDateString()}</small></span><b className="worker-opportunity-pay">{assignment?.status === 'returned' ? 'Returned' : app.status}</b>{assignment && assignment.work_mode !== 'onsite' && ['active', 'revision'].includes(assignment.status) && <button className="task-open-button" onClick={() => onOpenTasking(assignment.id)}>Open tasking workspace</button>}</div>; }) : <div className="worker-empty">Your submitted applications will appear here.</div>}</section> : section === 'Earnings' ? <><div className="worker-metrics worker-metrics-single"><article><span>{ledger.some(e => e.is_mock) ? 'Simulated balance' : 'Available balance'}</span><b>{earnings}</b></article></div><section className="worker-section"><h2>Payment tracking</h2>{ownAssignments.filter(job => job.payment_status !== 'not_due').map(job => <p key={job.id}>{listingMap.get(job.listing)?.title ?? `Assignment #${job.id}`}: {job.payment_status === 'paid' ? (job.payment_mode === 'mock' ? 'Mock payout recorded; no money sent' : `Recorded paid (${job.payment_reference})`) : 'M-Pesa payout processing or reconciliation'}</p>)}</section><EarningsChart bars={bars} maxBar={maxBar} currency={chartCurrency}/><section className="worker-section"><h2>Performance and quality</h2><div className="worker-metrics"><article><span>Finalized quality rating</span><b>{performance?.quality_rating == null ? 'Not rated' : `${performance.quality_rating}%`}</b></article><article><span>Reviewed tasks</span><b>{performance?.reviewed_tasks ?? 0}</b></article><article><span>Bonuses received</span><b>{amount(performance?.bonuses_earned_minor ?? 0, 'KES')}</b></article></div><p>{performance?.revision_count ?? 0} revision requests · {performance?.rejection_count ?? 0} rejected submissions. Returned incomplete assignments are not scored as failed work.</p></section></> : section === 'Profile' || section === 'Settings' ? <AccountSettings token={token} accountType="worker" onLogout={onLogout} onNotice={onNotice}/> : section === 'Messages' ? <Inbox token={token} assignments={assignments}/> : <section className="worker-section"><h2>Find work</h2>{openListings.length ? openListings.map(item => <button className="worker-opportunity" key={item.id} onClick={onBack}><span className="worker-opportunity-icon"><BriefcaseBusiness size={17}/></span><span className="worker-opportunity-copy"><b>{item.title}</b><small>{item.organization_name} · {item.required_workers} worker{item.required_workers === 1 ? "" : "s"} requested</small>{requirementLabels(item.device_requirements).map(rule => <small className="device-requirement-chip" key={rule}>{rule}</small>)}</span><b className="worker-opportunity-pay">{amount(item.compensation_minor, item.currency)}</b></button>) : <div className="worker-empty">No open opportunities right now.</div>}</section>;
  const mobileNavigation = navigation.filter(item => ['Overview', 'My tasks', 'Applications', 'Earnings', 'Notifications', 'Settings'].includes(item.label));
  return <main className="worker-dashboard"><aside className="worker-sidebar"><button className="worker-brand" onClick={onBack}><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span className="workspace-dwp-name">Worker Portal</span></button><nav>{navigation.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => navTo(label)}><Icon size={16}/>{label}</button>)}</nav><div className="worker-sidebar-user"><CircleHelp size={16}/><span>{user?.display_name || user?.username || 'Worker'}</span></div></aside><div className="worker-main"><header className="worker-topbar"><button className="worker-mobile-brand" onClick={onBack}><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span>DWP</span></button><span>Worker dashboard</span><div><ThemeButton save={theme => patch('/me/', token, {preferences:{theme}})}/><button aria-label="Notifications" onClick={() => setSection('Notifications')}><Bell size={16}/></button><button aria-label="Profile" onClick={() => setSection('Profile')}><UserCircle size={17}/></button></div></header><div className="worker-content">{activeContent}</div><nav className="worker-mobile-nav">{mobileNavigation.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => navTo(label)}><Icon size={17}/><span>{label === 'My tasks' ? 'Tasks' : label}</span></button>)}</nav></div></main>;
}

function ApplicantCap({listing, busy, save}: {
  listing: Listing
  busy: boolean
  save: (listing: Listing, cap: number | null) => Promise<Listing>
}) {
  const [draft, setDraft] = useState<string | undefined>()
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const value = draft ?? String(listing.max_applicants ?? '')
  const minimum = Math.max(listing.required_workers, listing.application_count)
  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (busy || saving) return
    const cap = value.trim() ? Number(value) : null
    setFeedback('')
    setError('')
    if (cap !== null && (!/^\d+$/.test(value.trim()) || !Number.isSafeInteger(cap) || cap < minimum)) {
      setError('Enter a whole number of at least ' + minimum + ' or leave blank for no cap.')
      return
    }
    if (cap === listing.max_applicants) {
      setDraft(undefined)
      setFeedback(cap === null ? 'Already saved without a cap.' : 'Already saved at ' + cap + '.')
      return
    }
    setSaving(true)
    try {
      const saved = await save(listing, cap)
      setDraft(undefined)
      const status = saved.status === listing.status ? '' : saved.status === 'open' ? ' Recruitment reopened.' : ' Recruitment closed.'
      setFeedback((saved.max_applicants === null ? 'Cap removed.' : 'Saved cap of ' + saved.max_applicants + '.') + status)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not save the cap. Try again.')
    } finally {
      setSaving(false)
    }
  }
  return <form className="applicant-cap" onSubmit={submit}>
    <label>Applicant cap<input type="text" inputMode="numeric" value={value}
      aria-label={'Applicant cap for ' + listing.title} aria-invalid={!!error}
      disabled={saving} placeholder="No cap"
      onChange={e => {setDraft(e.currentTarget.value); setError(''); setFeedback('')}}/></label>
    <button type="submit" disabled={busy || saving}>{saving ? 'Saving...' : 'Save'}</button>
    {error && <small role="alert">{error}</small>}
    {feedback && <small role="status">{feedback}</small>}
  </form>
}

function EmployerDashboard({ hyperlocal, token, user, listings, assignments, applications, submissions, wallets, ledger, memberships, onPost, onFund, onCapacityChange, onDecide, onReview, onReturnedAction, onLogout, onNotice, busy }: { hyperlocal: React.ReactNode; token: string; user: User | null; listings: Listing[]; assignments: Assignment[]; applications: Application[]; submissions: Submission[]; wallets: Wallet[]; ledger: LedgerEntry[]; memberships: Membership[]; onPost: () => void; onFund: (listing: Listing) => void; onCapacityChange: (listing: Listing, capacity: number | null) => Promise<Listing>; onDecide: (app: Application, decision: 'accepted' | 'declined') => void; onReview: (job: Assignment, payload: ReviewPayload) => void; onReturnedAction: (caseId: number, action: 'message' | 'resolve' | 'offer_back' | 'reassign' | 'escalate', message: string, applicationId?: number) => void; onLogout: () => void; onNotice: (message: string) => void; busy: number | null }) {
  const [section, setSection] = useSection('employer');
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
    { label: 'Talent', icon: UserRoundPlus }, { label: 'Applications', icon: FileText }, { label: 'Submissions', icon: ClipboardList }, { label: 'Returned work', icon: CircleHelp },
    { label: 'Workforce', icon: Users }, { label: 'Finance', icon: Banknote }, { label: 'Notifications', icon: Bell }, { label: 'Messages', icon: MessageCircle }, { label: 'Settings', icon: Settings }, { label: 'Log out', icon: LogOut },
  ];
  const card = (title: string, subtitle: string, status: string, icon = BriefcaseBusiness, actions?: import('react').ReactNode, id?: number) => <div className="employer-row" key={id ?? `${title}-${subtitle}`}><span className="employer-row-icon">{(() => { const Icon = icon; return <Icon size={17}/>; })()}</span><div className="employer-row-copy"><b>{title}</b><small>{subtitle}</small></div><span className="status-pill">{status}</span>{actions}</div>;
  const jobCards = jobs.length ? jobs.map(l => {
    const canFund = l.status === 'draft' && (l.escrow_status == null || l.escrow_status === 'funding_failed');
    const applicationsReceived = l.application_count;
    const workersAssigned = work.filter(job => job.listing === l.id && !['returned', 'cancelled'].includes(job.status)).length;
    const actions = <div className="workspace-actions employer-capacity-actions">{canFund && <button disabled={busy === l.id} onClick={() => onFund(l)}><Banknote size={15}/>{busy === l.id ? 'Starting…' : 'Fund & submit for admin review'}</button>}<ApplicantCap listing={l} busy={busy === l.id} save={onCapacityChange}/></div>;
    return card(l.title, `${l.organization_name} · ${applicationsReceived}${l.max_applicants === null ? '' : ` / ${l.max_applicants}`} applicants · ${workersAssigned}/${l.required_workers} workers assigned · Budget ${l.escrow_status ?? 'not funded'}${l.escrow_payment_mode === 'mock' ? ' · MOCK, no money moved' : ''}`, l.status, BriefcaseBusiness, actions, l.id);
  }) : <div className="worker-empty">Your organization’s work will appear here after you post it.</div>;
  let content: React.ReactNode;
  if (section === 'Overview') content = <>
    <div className="worker-welcome"><h2>Welcome back{user?.display_name ? `, ${user.display_name}` : ''}!</h2><p>Here’s your organization’s work at a glance.</p></div>
    {hyperlocal}
    {returnedAssignments.length > 0 && <section className="worker-section employer-return-notice"><h2>Assignments returned by workers</h2>{returnedAssignments.map(job => <div className="employer-return-item" key={job.id}><b>{jobMap.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>Worker #{job.worker} · This assignment was returned.</span><p>{job.return_reason || 'The worker returned the assignment without an additional note.'}</p></div>)}</section>}
    {!hasEmployerOrganization && <section className="worker-section employer-setup"><h2>Set up your employer workspace</h2><p>Create your first work post to register your organization and open the employer tools.</p><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Create organization and post work</button></section>}
    <div className="worker-metrics employer-metrics"><article><span>Open work</span><b>{jobs.filter(l => l.status === 'open').length}</b></article><article><span>Pending applications</span><b>{pending.length}</b></article><article><span>Awaiting review</span><b>{submitted.length}</b></article></div>
    <section className="worker-section"><h2>Quick actions</h2><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Post work</button></section>
    <section className="worker-section"><h2>Applications to review</h2>{pending.length ? pending.slice(0, 5).map(a => card(jobMap.get(a.listing)?.title ?? `Work #${a.listing}`, `Worker #${a.worker} · Applied ${new Date(a.created_at).toLocaleDateString()}`, a.status, Users, <div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onDecide(a, 'accepted')}><Check size={15}/> Accept</button><button disabled={busy === a.id} onClick={() => onDecide(a, 'declined')}><X size={15}/> Decline</button></div>)) : <div className="worker-empty">No applications need a decision right now.</div>}</section>
  </>;
  else if (section === 'Post work') content = <>{hyperlocal}<section className="worker-section"><h2>Create jobs and tasks</h2><p className="employer-help">Publish a work opportunity for your organization and manage it from Projects.</p><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Create a work post</button></section></>;
  else if (section === 'Projects') content = <section className="worker-section"><h2>Projects and milestones</h2>{jobCards}<div className="employer-note">Project milestones will be shown with their work listing as project tracking becomes available.</div></section>;
  else if (section === 'Talent') { const people = [...new Set([...apps.map(a => a.worker), ...work.map(a => a.worker)])]; content = <section className="worker-section"><h2>Discover and hire workers</h2>{people.length ? people.map(id => card(`Worker #${id}`, `${apps.filter(a => a.worker === id).length} applications · ${work.filter(a => a.worker === id).length} assignments`, 'Talent', Users)) : <div className="worker-empty">Workers will appear here when they apply or join your projects.</div>}</section>; }
  else if (section === 'Applications') content = <section className="worker-section"><h2>Applications</h2>{apps.length ? apps.map(a => card(jobMap.get(a.listing)?.title ?? `Work #${a.listing}`, `Worker #${a.worker} · Applied ${new Date(a.created_at).toLocaleDateString()}`, a.status, Users, a.status === 'pending' ? <div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onDecide(a, 'accepted')}><Check size={15}/> Accept</button><button disabled={busy === a.id} onClick={() => onDecide(a, 'declined')}><X size={15}/> Decline</button></div> : undefined)) : <div className="worker-empty">Applications for your work will appear here.</div>}</section>;
  else if (section === 'Submissions' || section === 'Returned work') content = <SubmissionsCenter key={section} token={token} assignments={work} listings={jobs} submissions={submissions} applications={apps} busy={busy} onReview={onReview} onReturnedAction={onReturnedAction} defaultReturned={section === 'Returned work'}/>;
  else if (section === 'Workforce') content = <section className="worker-section"><h2>Manage teams</h2>{memberships.filter(m => m.is_active && orgIds.has(m.organization)).map(m => card(m.organization_name, `Membership role: ${m.role}`, 'Active', Users))}</section>;
  else if (section === 'Finance') content = <><section className="worker-section"><h2>{orgLedger.some(e => e.is_mock) ? 'Simulated organization balance' : 'Organization balance'}</h2>{orgWallets.length ? orgWallets.map(w => card(w.currency, orgNames.join(', '), amount(w.balance_minor, w.currency), Banknote)) : <div className="worker-empty">Organization wallets will appear here when finance accounts are set up.</div>}</section><section className="worker-section"><h2>Work payments</h2><p>Approved submissions record the 75% worker share and 25% DWP fee. Mock mode is simulated and sends no money; live mode waits for Daraja confirmation.</p>{work.filter(job => job.payment_status !== 'not_due').length ? work.filter(job => job.payment_status !== 'not_due').map(job => <div className="workspace-row" key={job.id}><div className="workspace-row-main"><b>{jobMap.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>Worker #{job.worker}{job.payment_reference ? ` · ${job.payment_reference}` : ''}</span></div><span className={`status-pill status-${job.payment_status}`}>{job.payment_status === 'pending' ? 'M-Pesa processing' : job.payment_status === 'failed' ? 'Payout failed' : job.payment_reference.startsWith('MOCK-') ? 'Mock recorded; no money sent' : 'Paid'}</span></div>) : <div className="worker-empty">Approved work awaiting payment will appear here.</div>}</section><section className="worker-section"><h2>Recent ledger transactions</h2>{orgLedger.length ? orgLedger.slice(0, 12).map(e => card(e.memo || e.kind, new Date(e.created_at).toLocaleDateString(), amount(e.credit_minor - e.debit_minor, e.currency), Banknote)) : <div className="worker-empty">No ledger transactions recorded yet.</div>}</section></>;
  else if (section === 'Settings') content = <AccountSettings token={token} accountType="employer" onLogout={onLogout} onNotice={onNotice}/>;
  else if (section === 'Notifications') content = <NotificationsCenter token={token}/>;
  else content = <Inbox token={token} assignments={assignments}/>;
  const mobileNavigation = nav.filter(item => ['Overview', 'Projects', 'Applications', 'Submissions', 'Returned work', 'Finance', 'Notifications', 'Settings'].includes(item.label));
  return <main className="worker-dashboard employer-dashboard"><aside className="worker-sidebar"><div className="worker-brand"><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span className="workspace-dwp-name">Employer Portal</span></div><nav>{nav.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => label === 'Post work' ? onPost() : label === 'Log out' ? onLogout() : setSection(label)}><Icon size={16}/>{label}</button>)}</nav><div className="worker-sidebar-user"><CircleHelp size={16}/><span>{orgNames.join(', ') || user?.display_name || 'Employer'}</span></div></aside><div className="worker-main"><header className="worker-topbar"><span className="employer-mobile-brand"><img className="workspace-dwp-mark" src="/dwp-mark.png" alt="DWP"/><span>DWP</span></span><span>{section === 'Post work' ? 'Employer workspace' : `Employer · ${section}`}</span><div><ThemeButton save={theme => patch('/me/', token, {preferences:{theme}})}/><button aria-label="Messages" onClick={() => setSection('Messages')}><MessageCircle size={16}/></button><button aria-label="Workforce" onClick={() => setSection('Workforce')}><Users size={17}/></button></div></header><div className="worker-content">{content}</div><nav className="worker-mobile-nav employer-mobile-nav">{mobileNavigation.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => setSection(label)}><Icon size={17}/><span>{label}</span></button>)}</nav></div></main>;
}

function EarningsChart({ bars, maxBar, currency }: { bars: { label: string; cents: number }[]; maxBar: number; currency: string }) {
  return <section className="worker-section worker-earnings"><h2>Earnings overview</h2>{maxBar > 0 ? <div className="worker-chart" role="img" aria-label={`Daily ${currency} earnings for the last seven days`}>{bars.map((bar, index) => <div key={bar.label + index} className="worker-chart-col" title={`${bar.label}: ${amount(bar.cents, currency)}`}><div className={index === bars.length - 1 ? 'worker-chart-bar current' : 'worker-chart-bar'} style={{ height: `${Math.max(4, (bar.cents / maxBar) * 100)}%` }}/><small>{bar.label}</small></div>)}</div> : <div className="worker-chart-empty">Earnings activity will appear here after a work payment is recorded.</div>}</section>;
}

const qualityLabels: Record<string, string> = {
  no_errors: 'No errors · 100%', human_error: 'Human errors · 90–99%', minor: 'Minor errors · 75%',
  simple: 'Simple errors · 65%', moderate: 'Moderate errors · 40%', major: 'Major errors · below 20%',
};
function SubmissionReviewCard({ token, assignment, listing, submission, busy, onReview }: {
  token: string; assignment: Assignment; listing?: Listing; submission?: Submission; busy: boolean;
  onReview: (assignment: Assignment, payload: ReviewPayload) => void;
}) {
  const [classification, setClassification] = useState('no_errors');
  const [decision, setDecision] = useState<ReviewPayload['decision']>('approve');
  const [score, setScore] = useState('95');
  const [feedback, setFeedback] = useState('');
  const [bonusKes, setBonusKes] = useState('0');
  const [performance, setPerformance] = useState<WorkerPerformance | null>(null);
  const [performanceError, setPerformanceError] = useState('');
  useEffect(() => {
    let active = true;
    get<WorkerPerformance>(`/workers/${assignment.worker}/performance/`, token)
      .then(value => { if (active) setPerformance(value); })
      .catch(error => { if (active) setPerformanceError(error instanceof Error ? error.message : 'Worker performance is unavailable.'); });
    return () => { active = false; };
  }, [assignment.worker, token]);
  const bonusCap = Math.max(0, Number(assignment.terms_snapshot.performance_bonus_budget_minor ?? listing?.performance_bonus_budget_minor ?? 0));
  const scoreValue = classification === 'no_errors' ? 100 : classification === 'minor' ? 75 : classification === 'simple' ? 65 : classification === 'moderate' ? 40 : Number(score);
  const bonusValue = Number(bonusKes || 0);
  function submitReview(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onReview(assignment, { submission_id: submission?.id ?? 0, decision, classification, quality_score: scoreValue, feedback: feedback.trim(), bonus_amount_minor: decision === 'approve' && classification === 'no_errors' ? bonusValue * 100 : 0 });
  }
  return <article className="employer-review-card">
    {assignment.work_mode==='onsite' && <AttendanceLog job={assignment}/>}<header className="employer-review-heading"><div><span className="workspace-kicker">ASSIGNMENT #{assignment.id}</span><h3>{listing?.title ?? `Assignment #${assignment.id}`}</h3><p>Worker #{assignment.worker} · Submitted {submission ? new Date(submission.created_at).toLocaleString() : 'submission details unavailable'}</p></div><span className={`status-pill status-${assignment.status}`}>{assignment.status.replace('_', ' ')}</span></header>
    <div className="employer-review-context"><section><h4>Original work and requirements</h4><p>{listing?.description || 'Work description unavailable.'}</p><b>Requirements</b><p>{listing?.requirements || 'No additional requirements.'}</p><b>Agreed task guidelines</b><p>{listing?.task_guidelines || 'No separate guidelines were supplied.'}</p></section><section><h4>Worker performance</h4>{performance ? <><b>{performance.quality_rating == null ? 'Not rated yet' : `${performance.quality_rating}% quality rating`}</b><p>{performance.reviewed_tasks} finalized review{performance.reviewed_tasks === 1 ? '' : 's'} · {performance.revision_count} revision{performance.revision_count === 1 ? '' : 's'} · {performance.rejection_count} rejection{performance.rejection_count === 1 ? '' : 's'}</p><p>Bonuses recorded: {amount(performance.bonuses_earned_minor, 'KES')}</p></> : <p>{performanceError ? 'Performance history is not available for this worker.' : 'Loading performance history…'}</p>}<b>Agreed compensation</b><p>{amount(assignment.worker_amount_minor || Number(assignment.terms_snapshot.funded_budget_minor ?? listing?.per_worker_budget_minor ?? listing?.compensation_minor ?? 0), 'KES')} · {Math.floor(assignment.active_time_seconds / 60)} active minutes</p><p>Deadline: {listing?.deadline ? new Date(listing.deadline).toLocaleString() : 'No deadline set'}</p></section></div>
    <section className="employer-submitted-work"><h4>Submitted work · revision {submission?.revision_number ?? '—'}</h4><p className="submitted-response">{submission?.message || 'Submission response is unavailable.'}</p>{submission?.deliverable_url && <p><a href={submission.deliverable_url} target="_blank" rel="noreferrer">Open submitted deliverable</a></p>}{submission?.files?.length ? <div className="employer-submission-files"><b>Submitted files</b>{submission.files.map(file => <button key={file.id} onClick={() => void downloadTaskFile(token, file)}><FileText size={14}/>{file.file_name}</button>)}</div> : <p>No files attached.</p>}{submission?.review && <div className="quality-review-result"><b>Recorded review: {qualityLabels[submission.review.classification] ?? submission.review.classification} · {submission.review.quality_score}%</b><p>{submission.review.feedback}</p></div>}</section>
    {assignment.status === 'submitted' && submission && !submission.review && <form className="employer-review-form" onSubmit={submitReview}><h4>Quality assessment and decision</h4><label>Error classification<select value={classification} onChange={event => { const value = event.target.value; setClassification(value); if (value === 'human_error') setScore('95'); if (value === 'major') setScore('19'); }}>{Object.entries(qualityLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>{['human_error', 'major'].includes(classification) && <label>Quality score (%)<input type="number" min={classification === 'human_error' ? 90 : 0} max={classification === 'human_error' ? 99 : 19} step="1" value={score} onChange={event => setScore(event.target.value)}/></label>}<label>Review decision<select value={decision} onChange={event => setDecision(event.target.value as ReviewPayload['decision'])}><option value="approve">Approve and settle agreed earnings</option><option value="revision">Request a revision</option><option value="reject">Reject invalid work</option></select></label><label>Feedback<textarea required minLength={3} maxLength={4000} value={feedback} onChange={event => setFeedback(event.target.value)} placeholder="Explain findings and give the worker actionable feedback."/></label>{decision === 'approve' && classification === 'no_errors' && bonusCap > 0 && <label>Optional funded performance bonus (KES)<input type="number" min="0" max={Math.floor(bonusCap / 100)} step="1" value={bonusKes} onChange={event => setBonusKes(event.target.value)}/><small>Available reserve: {amount(bonusCap, 'KES')}. The bonus is separate from agreed earnings and only pays after a 100% error-free approval.</small></label>}<p className="employer-review-policy">Quality scores are recorded for performance. They do not reduce the agreed payment.</p><button className="employer-post-cta" disabled={busy || feedback.trim().length < 3 || (classification === 'human_error' && (!Number.isInteger(Number(score)) || Number(score) < 90 || Number(score) > 99)) || (classification === 'major' && (!Number.isInteger(Number(score)) || Number(score) < 0 || Number(score) > 19)) || (decision === 'approve' && classification === 'no_errors' && (!Number.isInteger(bonusValue) || bonusValue < 0 || bonusValue * 100 > bonusCap))}>{busy ? 'Saving review…' : 'Save final review'}</button></form>}
  </article>;
}

function ReturnedWorkCard({ token, assignment, listing, applications, busy, onAction }: {
  token: string; assignment: Assignment; listing?: Listing; applications: Application[]; busy: boolean;
  onAction: (caseId: number, action: 'message' | 'resolve' | 'offer_back' | 'reassign' | 'escalate', message: string, applicationId?: number) => void;
}) {
  const [message, setMessage] = useState('');
  const [applicationId, setApplicationId] = useState('');
  const returnCase = assignment.return_case;
  if (!returnCase) return null;
  const pending = applications.filter(app => app.listing === assignment.listing && app.status === 'pending' && app.worker !== assignment.worker);
  function act(action: 'message' | 'resolve' | 'offer_back' | 'reassign' | 'escalate') {
    if (message.trim().length < 3) return;
    onAction(returnCase!.id, action, message.trim(), action === 'reassign' ? Number(applicationId) : undefined);
    setMessage('');
  }
  return <article className="returned-work-card"><header><div><span className="workspace-kicker">RETURNED ASSIGNMENT #{assignment.id}</span><h3>{listing?.title ?? `Assignment #${assignment.id}`}</h3><p>Worker #{assignment.worker} · {Math.floor(assignment.active_time_seconds / 60)} active minutes recorded</p></div><span className={`status-pill status-${returnCase.status}`}>{returnCase.status.replace('_', ' ')}</span></header><div className="returned-work-reason"><b>Worker’s reason</b><p>{returnCase.reason || assignment.return_reason || 'No reason supplied.'}</p></div>{returnCase.employer_notes && <div className="returned-work-reason"><b>Employer resolution notes</b><p>{returnCase.employer_notes}</p></div>}{returnCase.saved_progress && Object.keys(returnCase.saved_progress).length > 0 && <details className="returned-work-progress"><summary>Saved task progress</summary><pre>{JSON.stringify(returnCase.saved_progress, null, 2)}</pre></details>}<div className="returned-work-timeline">{returnCase.events.map(event => <div key={event.id}><b>{event.action.replace('_', ' ')}</b><small>{new Date(event.created_at).toLocaleString()}</small><p>{event.message || '—'}</p></div>)}</div><label>Message or resolution note<textarea value={message} maxLength={4000} onChange={event => setMessage(event.target.value)} placeholder="Document the issue, response, or next step."/></label><div className="returned-work-actions"><button disabled={busy || message.trim().length < 3} onClick={() => act('message')}>Message worker</button><button disabled={busy || message.trim().length < 3} onClick={() => act('offer_back')}>Offer assignment back</button><button disabled={busy || message.trim().length < 3} onClick={() => act('resolve')}>Resolve</button><button disabled={busy || message.trim().length < 3} onClick={() => act('escalate')}>Escalate dispute</button></div><div className="returned-work-reassign"><select aria-label="Pending applicant for reassignment" value={applicationId} onChange={event => setApplicationId(event.target.value)}><option value="">Select a pending applicant</option>{pending.map(app => <option key={app.id} value={app.id}>Worker #{app.worker} · applied {new Date(app.created_at).toLocaleDateString()}</option>)}</select><button disabled={busy || !applicationId || message.trim().length < 3} onClick={() => act('reassign')}>Reassign remaining work</button></div></article>;
}

function SubmissionsCenter({ token, assignments, listings, submissions, applications, busy, onReview, onReturnedAction, defaultReturned = false }: {
  token: string; assignments: Assignment[]; listings: Listing[]; submissions: Submission[]; applications: Application[]; busy: number | null;
  onReview: (assignment: Assignment, payload: ReviewPayload) => void;
  onReturnedAction: (caseId: number, action: 'message' | 'resolve' | 'offer_back' | 'reassign' | 'escalate', message: string, applicationId?: number) => void;
  defaultReturned?: boolean;
}) {
  const [review, setTab] = useParam('tab','pending',true)
  const tab = ['approved','revisions','rejected','history'].includes(review) ? review : 'pending'
  const [view, setView] = useParam('view',defaultReturned ? 'returned' : 'reviews',true)
  const returnedOnly = view === 'returned'
  const listingMap = new Map(listings.map(item => [item.id, item]));
  const latestSubmission = (assignment: Assignment) => submissions.filter(item => item.assignment === assignment.id).sort((a, b) => b.revision_number - a.revision_number)[0];
  const returned = assignments.filter(item => item.status === 'returned' && item.return_case);
  const reviewHistory = submissions.filter(item => item.review);
  const filteredAssignments = assignments.filter(item => tab === 'pending' ? item.status === 'submitted' : tab === 'approved' ? item.status === 'approved' : tab === 'revisions' ? item.status === 'revision' : tab === 'rejected' ? item.status === 'rejected' : reviewHistory.some(submission => submission.assignment === item.id));
  return <section className="worker-section employer-review-center"><div className="employer-review-center-heading"><div><span className="workspace-kicker">QUALITY ASSURANCE</span><h2>{returnedOnly ? 'Returned Work Center' : 'Work Review Center'}</h2><p>Inspect submissions, record a standardized quality rating, and keep return cases moving.</p></div><button className="secondary-button" onClick={() => setView(returnedOnly ? 'reviews' : 'returned')}>{returnedOnly ? 'Back to reviews' : `Returned work (${returned.length})`}</button></div>{returnedOnly ? returned.length ? returned.map(assignment => <ReturnedWorkCard key={assignment.id} token={token} assignment={assignment} listing={listingMap.get(assignment.listing)} applications={applications} busy={busy === assignment.id} onAction={onReturnedAction}/>) : <div className="worker-empty">No voluntarily returned assignments need attention.</div> : <><div className="employer-review-tabs">{([['pending', 'Pending review'], ['approved', 'Approved'], ['revisions', 'Revisions'], ['rejected', 'Rejected'], ['history', 'Review history']] as const).map(([value, label]) => <button key={value} className={tab === value ? 'active' : ''} onClick={() => setTab(value)}>{label}</button>)}</div>{tab === 'history' ? reviewHistory.length ? reviewHistory.map(submission => { const assignment = assignments.find(item => item.id === submission.assignment); if (!assignment) return null; return <SubmissionReviewCard key={`${assignment.id}-${submission.id}`} token={token} assignment={assignment} listing={listingMap.get(assignment.listing)} submission={submission} busy={busy === assignment.id} onReview={onReview}/>; }) : <div className="worker-empty">No finalized review history is available.</div> : filteredAssignments.length ? filteredAssignments.map(assignment => <SubmissionReviewCard key={assignment.id} token={token} assignment={assignment} listing={listingMap.get(assignment.listing)} submission={latestSubmission(assignment)} busy={busy === assignment.id} onReview={onReview}/>) : <div className="worker-empty">{tab === 'pending' ? 'No submissions are waiting for review.' : `No ${tab} work to show.`}</div>}</>}</section>;
}

export default function Workspace({ hyperlocal, token, user, initialRole, onBack, onPost, onLogout, onOpenTasking, onNotice }: Props) {
  const [listings, setListings] = useState<Listing[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [wallets, setWallets] = useState<Wallet[]>([]);
  const [ledger, setLedger] = useState<LedgerEntry[]>([]);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [performance, setPerformance] = useState<WorkerPerformance | null>(null);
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
    const performanceRequest: Promise<{ value?: WorkerPerformance; error?: string }> = role === 'worker'
      ? tryGet<WorkerPerformance>('/workers/me/performance/', token)
      : Promise.resolve({ value: undefined, error: undefined });
    const [ls, apps, jobs, submitted, wallet, members, history, workerPerformance] = await Promise.all([
      tryGet<Page<Listing>>('/listings/', token),
      tryGet<Page<Application>>('/applications/', token),
      tryGet<Page<Assignment>>('/assignments/', token),
      tryGet<Page<Submission>>('/submissions/', token),
      tryGet<Wallet[]>('/wallet/', token),
      membersRequest,
      tryGet<Page<LedgerEntry>>(role === 'worker' ? '/ledger/?scope=personal' : '/ledger/?scope=organization', token),
      performanceRequest,
    ]);
    if (ls.value) setListings(ls.value.results);
    if (apps.value) setApplications(apps.value.results);
    if (jobs.value) setAssignments(jobs.value.results);
    if (submitted.value) setSubmissions(submitted.value.results);
    if (wallet.value) setWallets(wallet.value);
    if (members.value) setMemberships(members.value.results);
    if (history.value) setLedger(history.value.results);
    if (workerPerformance.value) setPerformance(workerPerformance.value);
    setLoadErrors([ls, apps, jobs, submitted, wallet, members, history, workerPerformance].flatMap(result => result.error ? [result.error] : []));
    if (showLoading) setLoading(false);
  }
  useEffect(() => {
    void refresh()
    const sync = () => void refresh(false)
    const timer = window.setInterval(sync, 30000)
    window.addEventListener('focus', sync)
    window.addEventListener('dwp-work-change', sync)
    return () => {
      window.clearInterval(timer)
      window.removeEventListener('focus', sync)
      window.removeEventListener('dwp-work-change', sync)
    }
  }, [token])

  async function decide(application: Application, decision: 'accepted' | 'declined') {
    setBusy(application.id);
    try { await post(`/applications/${application.id}/decision/`, token, { decision }); await refresh(); onNotice(decision === 'accepted' ? 'Application accepted and assignment created.' : 'Application declined.'); }
    catch (e) { onNotice(e instanceof Error ? e.message : 'Could not update the application.'); }
    finally { setBusy(null); }
  }
  async function review(assignment: Assignment, payload: ReviewPayload) {
    setBusy(assignment.id);
    try { const result = await post<{ payout_message?: string; bonus_started?: boolean; bonus_message?: string }>(`/assignments/${assignment.id}/review/`, token, payload); await refresh(); onNotice(`${payload.decision === 'approve' ? 'Work approved.' : payload.decision === 'revision' ? 'Revision requested.' : 'Work rejected.'} ${payload.decision === 'approve' ? result.payout_message ?? '' : ''} ${result.bonus_message ?? ''}`.trim()); }
    catch (e) { onNotice(e instanceof Error ? e.message : 'Could not review the work.'); }
    finally { setBusy(null); }
  }
  async function returnedAction(caseId: number, action: 'message' | 'resolve' | 'offer_back' | 'reassign' | 'escalate', message: string, applicationId?: number) {
    const assignment = assignments.find(item => item.return_case?.id === caseId);
    setBusy(assignment?.id ?? caseId);
    try {
      await post(`/returned-work/${caseId}/action/`, token, { action, message, application_id: applicationId });
      await refresh(false);
      onNotice(action === 'offer_back' ? 'The assignment was offered back to its original worker.' : action === 'reassign' ? 'The remaining work was assigned to the selected applicant.' : action === 'escalate' ? 'The return case was escalated.' : action === 'resolve' ? 'The return case was marked resolved.' : 'Message recorded and shared with the worker.');
    } catch (error) { onNotice(error instanceof Error ? error.message : 'Returned work could not be updated.'); }
    finally { setBusy(null); }
  }
  async function respondToReturn(caseId: number, decision: 'accept' | 'decline') {
    setBusy(caseId);
    try {
      await post(`/returned-work/${caseId}/respond/`, token, { decision });
      await refresh(false);
      onNotice(decision === 'accept' ? 'Assignment resumed. Review and accept its task consent before working.' : 'Offer declined. The employer has been notified.');
    } catch (error) { onNotice(error instanceof Error ? error.message : 'Your response could not be recorded.'); }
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
  async function changeCapacity(listing: Listing, capacity: number | null) {
    const saved = await patch<Listing>(`/listings/${listing.id}/`, token, { max_applicants: capacity })
    setListings(current => current.map(item => item.id === saved.id ? saved : item))
    return saved
  }
  const workerAssignments = assignments.filter(x => x.worker === user?.id);
  const employerAssignments = assignments.filter(x => x.worker !== user?.id && managedNames.has(listingById.get(x.listing)?.organization_name ?? ''));
  const workerApps = applications.filter(x => x.worker === user?.id);
  const employerApps = applications.filter(x => x.worker !== user?.id && managedNames.has(listingById.get(x.listing)?.organization_name ?? ''));
  const workerWallets = wallets.filter(x => x.organization == null);

  const loadNotice = loadErrors.length > 0 && <div className="workspace-load-notice" role="alert"><div><b>Some workspace data could not be loaded.</b><ul>{loadErrors.map(message => <li key={message}>{message}</li>)}</ul></div><button className="secondary-button" onClick={() => void refresh()}>Try again</button></div>;
  if (!loading && role === 'worker') return <>{loadNotice}<WorkerDashboard hyperlocal={hyperlocal} token={token} user={user} listings={listings} assignments={workerAssignments} applications={workerApps} submissions={submissions.filter(item => item.worker === user?.id)} wallets={workerWallets} ledger={ledger} performance={performance} onBack={onBack} onLogout={onLogout} onOpenTasking={onOpenTasking} onReturnResponse={respondToReturn} onNotice={onNotice}/></>;
  if (!loading && role === 'employer') return <>{loadNotice}<EmployerDashboard hyperlocal={hyperlocal} token={token} user={user} listings={listings} assignments={employerAssignments} applications={employerApps} submissions={submissions.filter(item => employerAssignments.some(job => job.id === item.assignment))} wallets={wallets} ledger={ledger} memberships={memberships} onPost={onPost} onFund={fundListing} onCapacityChange={changeCapacity} onDecide={decide} onReview={review} onReturnedAction={returnedAction} onLogout={onLogout} onNotice={onNotice} busy={busy}/></>;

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
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">WORK IN PROGRESS</span><h2>Assignments</h2></div></div>{employerAssignments.length ? employerAssignments.map(job => <div className="workspace-row" key={job.id}><div className="workspace-row-main"><b>{listingById.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>Worker #{job.worker}{job.status === 'returned' && job.return_reason ? ` · Return reason: ${job.return_reason}` : ''}</span></div><span className={`status-pill status-${job.status}`}>{job.status}</span>{job.status === 'submitted' && <span>Open the Work Review Center to assess this submission.</span>}</div>) : <p className="workspace-empty">Assignments created for your organization will appear here.</p>}</section>
      </>}
    </div>
  </main>;
}
