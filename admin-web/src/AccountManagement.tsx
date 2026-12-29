import { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft, Building2, ChevronDown, CircleAlert, Eye, FileClock,
  KeyRound, LockKeyhole, ShieldCheck, Trash2, UserRound, Users,
} from 'lucide-react';
import { handleAdminUnauthorized } from './adminSession';
import { API } from './apiConfig';
import './AccountManagement.css';


type Role = 'worker' | 'employer';
type Account = {
  id: number; username?: string; display_name: string; email: string; phone_number?: string;
  first_name?: string; last_name?: string; account_type: Role; is_active: boolean; is_verified: boolean;
  verified_at: string | null; date_joined: string; last_login: string | null;
};
type Page<T> = { count: number; results: T[] };
type Organization = { id: number; name: string; slug: string; country_code: string; owner: string | null; verified: boolean; is_verified?: boolean; created_at: string; members?: number; listings?: number };
type DeletionEligibility = { eligible: boolean; blockers: string[]; financial_records_preserved: number };
type Detail = {
  account: Account; organizations?: Organization[]; work_activity?: Record<string, number>;
  financial_activity?: { entry_count: number; by_currency: { transaction__currency: string; debits_minor: number; credits_minor: number; entries: number }[]; recent_entries: { reference: string; kind: string; currency: string; debit_minor: number; credit_minor: number; created_at: string }[] };
  audit_history?: { action: string; reason: string; created_at: string; event_hash: string; actor_name: string }[];
  deletion_eligibility?: DeletionEligibility;
};
type Security = {
  sessions: { id: number; created_at: string; expires_at: string; active: boolean; revoked: boolean }[];
  login_history: { account_type: Role; outcome: string; remote_address: string | null; user_agent: string; created_at: string }[];
};

async function api<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Authorization', `Bearer ${token}`);
  if (init.body) headers.set('Content-Type', 'application/json');
  const response = await fetch(`${API}/admin${path}`, { ...init, headers });
  handleAdminUnauthorized(response);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body.detail ?? Object.values(body).flat().join(' ') ?? `Request failed (${response.status}).`;
    throw new Error(String(detail));
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function useRequest<T>(token: string, path: string) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => {
    let alive = true;
    setLoading(true); setError('');
    api<T>(path, token).then(value => { if (alive) setData(value); })
      .catch(reason => { if (alive) setError(reason instanceof Error ? reason.message : 'Unable to load account data.'); })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [token, path]);
  return { data, loading, error, setData };
}

function date(value: string | null | undefined) { return value ? new Date(value).toLocaleString() : '—'; }
function money(minor: number, currency: string) {
  const decimals = new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits ?? 2;
  return new Intl.NumberFormat('en', { style: 'currency', currency }).format(minor / (10 ** decimals));
}

import {slug, updateQuery, useParam} from './navigation'

export default function AccountManagementPage({
  token, role, filter = 'all', canEdit, canExport, canVerify, canSecurityView, canSecurityManage,
  canDelete, canViewOrganizations, canManageOrganizations, canVerifyOrganizations, setError,
}: {
  token: string; role: Role; filter?: string; canEdit: boolean; canExport: boolean; canVerify: boolean;
  canSecurityView: boolean; canSecurityManage: boolean; canDelete: boolean;
  canViewOrganizations: boolean; canManageOrganizations: boolean; canVerifyOrganizations: boolean;
  setError: (message: string) => void;
}) {
  const [selected] = useParam('account')
  const selectedId = filter !== 'organizations' && /^[1-9]\d*$/.test(selected) && Number.isSafeInteger(Number(selected)) ? Number(selected) : null
  const setSelectedId = (id:number|null) => updateQuery({account:id ? String(id) : null,tab:null},false)
  const [detailKey, setDetailKey] = useState(0);
  const title = role === 'worker' ? 'Workers' : 'Employers';
  const organizationView = role === 'employer' && filter === 'organizations';
  if (selectedId !== null) return <AccountDetailPage
    key={`${selectedId}-${detailKey}`} token={token} id={selectedId} role={role} title={title}
    canEdit={canEdit} canVerify={canVerify} canSecurityView={canSecurityView}
    canSecurityManage={canSecurityManage} canDelete={canDelete} setError={setError}
    onBack={() => { setSelectedId(null); setDetailKey(value => value + 1); }}
  />;
  return organizationView
    ? <OrganizationDirectory token={token} filter={filter} canExport={canExport}
      canManage={canManageOrganizations} canVerify={canVerifyOrganizations} setError={setError}/>
    : <AccountDirectory token={token} role={role} filter={filter} canEdit={canEdit}
      canVerify={canVerify} canSecurityManage={canSecurityManage} canDelete={canDelete}
      canExport={canExport} setSelectedId={setSelectedId} setError={setError}/>;
}

function AccountDirectory({ token, role, filter, canEdit, canVerify, canSecurityManage, canDelete, canExport, setSelectedId, setError }: {
  token: string; role: Role; filter: string; canEdit: boolean; canVerify: boolean; canSecurityManage: boolean;
  canDelete: boolean; canExport: boolean; setSelectedId: (id: number) => void; setError: (message: string) => void;
}) {
  const [search, setSearch] = useParam('search');
  const query = useMemo(() => {
    const params = new URLSearchParams({ role, search });
    if (filter === 'active') params.set('active', 'true');
    if (filter === 'suspended') params.set('active', 'false');
    if (filter === 'pending-verification') params.set('verified', 'false');
    return `/users/?${params}`;
  }, [filter, role, search]);
  const { data, loading, error } = useRequest<Page<Account>>(token, query);
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  const title = role === 'worker' ? 'Workers' : 'Employer accounts';
  const columns = canEdit || canVerify || canSecurityManage || canDelete;
  async function quickAction(user: Account, action: 'suspend' | 'reactivate' | 'verify' | 'unverify' | 'delete') {
    if (action === 'delete') { setSelectedId(user.id); return; }
    const reason = window.prompt(`Reason for ${action.replace('_', ' ')}:`)?.trim();
    if (!reason) return;
    if (!window.confirm(`Confirm ${action.replace('_', ' ')} for ${user.display_name}?`)) return;
    try { await api(`/users/${user.id}/action/`, token, { method: 'POST', body: JSON.stringify({ action, reason }) }); window.location.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'The account action failed.'); }
  }
  return <div className="page-content account-management-page">
    <PageHeading eyebrow="ACCOUNT MANAGEMENT" title={title} description="Review account status, verification and individual account controls."/>
    <section className="panel">
      <header className="panel-heading"><div><h2>{title} directory</h2><p>{data?.count ?? '—'} accounts · account actions are permission controlled</p></div>
        {canExport && <button className="text-link" onClick={() => downloadCsv(token, role === 'worker' ? 'workers' : 'employers', setError)}>Export CSV</button>}
      </header>
      <div className="table-tools"><label><Users size={15}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder={`Search ${title.toLowerCase()} by name or email`}/></label>
        <span className="account-filter-label">{filter.replaceAll('-', ' ')}</span></div>
      <div className="table-wrap">{loading ? <div className="loading-card">Loading accounts…</div> : !data?.results.length ? <Empty title="No accounts found" detail="No accounts match this search and status filter."/> : <table>
        <thead><tr><th>Account</th><th>Email</th><th>Verification</th><th>Status</th><th>Joined</th>{columns && <th>Actions</th>}</tr></thead>
        <tbody>{data.results.map(user => <tr key={user.id}>
          <td><button className="account-open-link" onClick={() => setSelectedId(user.id)}><span className="small-avatar">{(user.display_name || '?').slice(0, 1).toUpperCase()}</span><span><b>{user.display_name}</b><small>Account #{user.id}</small></span></button></td>
          <td>{user.email}</td><td><span className={`status-tag ${user.is_verified ? 'verified' : 'pending'}`}>{user.is_verified ? 'Verified' : 'Pending'}</span></td>
          <td><span className={`status-tag ${user.is_active ? 'active' : 'suspended'}`}>{user.is_active ? 'Active' : 'Suspended'}</span></td><td>{date(user.date_joined)}</td>
          {columns && <td><details className="account-action-menu"><summary>Actions <ChevronDown size={12}/></summary><div className="account-action-items">
            <button onClick={() => setSelectedId(user.id)}><Eye size={13}/> View account</button>
            {canEdit && <button onClick={() => setSelectedId(user.id)}><UserRound size={13}/> Edit profile</button>}
            {canVerify && <button onClick={() => void quickAction(user, user.is_verified ? 'unverify' : 'verify')}><ShieldCheck size={13}/>{user.is_verified ? 'Remove verification' : 'Verify account'}</button>}
            {canSecurityManage && <button onClick={() => setSelectedId(user.id)}><KeyRound size={13}/> Security controls</button>}
            {(canEdit || canSecurityManage) && <button className={user.is_active ? 'danger' : ''} onClick={() => void quickAction(user, user.is_active ? 'suspend' : 'reactivate')}><LockKeyhole size={13}/>{user.is_active ? 'Suspend account' : 'Reactivate account'}</button>}
            {canDelete && <button className="danger" onClick={() => void quickAction(user, 'delete')}><Trash2 size={13}/> Permanently delete</button>}
          </div></details></td>}
        </tr>)}</tbody>
      </table>}</div>
    </section>
  </div>;
}

function AccountDetailPage({ token, id, role, title, canEdit, canVerify, canSecurityView, canSecurityManage, canDelete, setError, onBack }: {
  token: string; id: number; role: Role; title: string; canEdit: boolean; canVerify: boolean;
  canSecurityView: boolean; canSecurityManage: boolean; canDelete: boolean; setError: (message: string) => void;
  onBack: () => void;
}) {
  const { data, loading, error, setData } = useRequest<Detail>(token, `/users/${id}/`);
  const [requested, selectTab] = useParam('tab','overview',true)
  const setTab = (name:string) => selectTab(slug(name))
  const [saving, setSaving] = useState(false);
  const [showDelete, setShowDelete] = useState(false);
  const [form, setForm] = useState({ first_name: '', last_name: '', display_name: '', email: '', phone_number: '', reason: '' });
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  useEffect(() => { if (data?.account) setForm({ first_name: data.account.first_name ?? '', last_name: data.account.last_name ?? '', display_name: data.account.display_name ?? '', email: data.account.email ?? '', phone_number: data.account.phone_number ?? '', reason: '' }); }, [data]);
  const account = data?.account;
  const tabs = ['Overview', ...(canEdit ? ['Personal information'] : []), ...(canSecurityView ? ['Security'] : []), 'Verification', ...(data?.work_activity ? ['Work activity'] : []), ...(data?.financial_activity ? ['Financial activity'] : []), ...(data?.audit_history ? ['Audit history'] : []), 'Account controls'];
  async function saveProfile(event: React.FormEvent) {
    event.preventDefault(); setSaving(true);
    try { const result = await api<{ account: Account }>(`/users/${id}/`, token, { method: 'PATCH', body: JSON.stringify(form) }); setData(data ? { ...data, account: { ...data.account, ...result.account } } : null); setTab('Overview'); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Profile update failed.'); }
    finally { setSaving(false); }
  }
  const tab = tabs.find(name=>slug(name)===requested) ?? 'Overview'
  if (error || (account && account.account_type !== role)) return <div className="page-content"><button className="account-back" onClick={onBack}>Back to {title}</button> Account unavailable.</div>
  if (loading || !account) return <div className="page-content"><button className="account-back" onClick={onBack}><ArrowLeft size={15}/> Back to {title}</button><div className="loading-card">Loading account details…</div></div>;
  return <div className="page-content account-management-page">
    <button className="account-back" onClick={onBack}><ArrowLeft size={15}/> Back to {title}</button>
    <PageHeading eyebrow={`${title.toUpperCase()} · ACCOUNT ${id}`} title={account.display_name} description={account.email}/>
    <div className="account-detail-topline"><span className={`status-tag ${account.is_active ? 'active' : 'suspended'}`}>{account.is_active ? 'Active' : 'Suspended'}</span><span className={`status-tag ${account.is_verified ? 'verified' : 'pending'}`}>{account.is_verified ? 'Verified' : 'Verification pending'}</span></div>
    <nav className="account-tabs" aria-label="Account details">{tabs.map(item => <button key={item} className={tab === item ? 'selected' : ''} onClick={() => setTab(item)}>{item}</button>)}</nav>
    {tab === 'Overview' && <div className="account-detail-grid">
      <section className="panel"><header className="panel-heading"><div><h2>Account overview</h2><p>Current identity and account status</p></div></header><dl className="account-definition-list"><dt>Account ID</dt><dd>{account.id}</dd><dt>Account type</dt><dd>{account.account_type}</dd><dt>Name</dt><dd>{account.display_name}</dd><dt>Email</dt><dd>{account.email}</dd>{account.phone_number !== undefined && <><dt>Phone</dt><dd>{account.phone_number || '—'}</dd></>}<dt>Joined</dt><dd>{date(account.date_joined)}</dd><dt>Last sign in</dt><dd>{date(account.last_login)}</dd></dl></section>
      {data?.organizations && <section className="panel"><header className="panel-heading"><div><h2>Organizations</h2><p>Companies and organizations associated with this account</p></div></header>{data.organizations.length ? data.organizations.map(org => <div className="account-org-row" key={org.id}><Building2 size={16}/><div><b>{org.name}</b><small>{org.country_code} · {org.listings ?? 0} listings · {org.members ?? 0} members</small></div><span className={`status-tag ${(org.verified ?? org.is_verified) ? 'verified' : 'pending'}`}>{(org.verified ?? org.is_verified) ? 'Verified' : 'Pending'}</span></div>) : <Empty title="No organization records" detail="No organizations are associated with this account."/>}</section>}
      {data?.work_activity && <section className="panel"><header className="panel-heading"><div><h2>Work activity</h2><p>Related work records</p></div></header><div className="account-metric-grid">{Object.entries(data.work_activity).map(([key, value]) => <Metric key={key} label={key} value={value}/>)}</div></section>}
      {data?.financial_activity && <section className="panel"><header className="panel-heading"><div><h2>Financial activity</h2><p>Ledger records retained by the platform</p></div></header><p className="account-inline-note">{data.financial_activity.entry_count} ledger entries · immutable ledger data is restricted to finance permissions.</p></section>}
    </div>}
    {tab === 'Personal information' && <section className="panel"><header className="panel-heading"><div><h2>Edit account profile</h2><p>Changes are validated and recorded in the administrative audit log.</p></div></header><form className="account-profile-form" onSubmit={event => void saveProfile(event)}>{(['first_name', 'last_name', 'display_name', 'email', 'phone_number'] as const).map(field => <label key={field}>{field.replaceAll('_', ' ')}<input required={field === 'display_name' || field === 'email'} type={field === 'email' ? 'email' : 'text'} value={form[field]} onChange={event => setForm({ ...form, [field]: event.target.value })}/></label>)}<label className="wide">Administrative reason<textarea required value={form.reason} onChange={event => setForm({ ...form, reason: event.target.value })}/></label><button className="primary-button" disabled={saving}>{saving ? 'Saving…' : 'Save profile'}</button></form></section>}
    {tab === 'Security' && canSecurityView && <SecurityTab token={token} id={id} canManage={canSecurityManage} setError={setError}/>}
    {tab === 'Verification' && <section className="panel"><header className="panel-heading"><div><h2>Account verification</h2><p>Identity and account verification state</p></div></header><div className="verification-state"><ShieldCheck size={20}/><div><b>{account.is_verified ? 'Verified account' : 'Verification pending'}</b><small>{account.verified_at ? `Verified ${date(account.verified_at)}` : 'No verification decision has been recorded.'}</small></div>{canVerify && <button className="primary-button" onClick={() => void verifyAccount(token, account, setError, setData, data)}>{account.is_verified ? 'Remove verification' : 'Mark verified'}</button>}</div>{role === 'employer' && data?.organizations && <p className="account-inline-note">Organization verification is managed separately from this employer account and is shown in the Organizations section.</p>}</section>}
    {tab === 'Work activity' && data?.work_activity && <section className="panel"><header className="panel-heading"><div><h2>Work activity</h2><p>Applications, assignments and submissions</p></div></header><div className="account-metric-grid">{Object.entries(data.work_activity).map(([key, value]) => <Metric key={key} label={key} value={value}/>)}</div></section>}
    {tab === 'Financial activity' && data?.financial_activity && <section className="panel"><header className="panel-heading"><div><h2>Financial activity</h2><p>{data.financial_activity.entry_count} immutable ledger entries</p></div></header><div className="table-wrap"><table><thead><tr><th>Reference</th><th>Type</th><th>Debit</th><th>Credit</th><th>Date</th></tr></thead><tbody>{data.financial_activity.recent_entries.map(entry => <tr key={`${entry.reference}-${entry.created_at}`}><td><code>{entry.reference}</code></td><td>{entry.kind}</td><td>{entry.debit_minor ? money(entry.debit_minor, entry.currency) : '—'}</td><td>{entry.credit_minor ? money(entry.credit_minor, entry.currency) : '—'}</td><td>{date(entry.created_at)}</td></tr>)}</tbody></table></div></section>}
    {tab === 'Audit history' && data?.audit_history && <section className="panel"><header className="panel-heading"><div><h2>Administrative history</h2><p>Recorded account changes and security actions</p></div></header><div className="table-wrap"><table><thead><tr><th>Action</th><th>Administrator</th><th>Reason</th><th>Time</th></tr></thead><tbody>{data.audit_history.map((event, index) => <tr key={`${event.event_hash}-${index}`}><td>{event.action}</td><td>{event.actor_name}</td><td>{event.reason || '—'}</td><td>{date(event.created_at)}</td></tr>)}</tbody></table></div></section>}
    {tab === 'Account controls' && <AccountControls token={token} account={account} eligibility={data.deletion_eligibility} canDelete={canDelete} canSecurityManage={canSecurityManage} canVerify={canVerify} setError={setError} onDeleted={() => window.location.reload()} onRefresh={() => setData(null)} showDelete={showDelete} setShowDelete={setShowDelete}/>}
  </div>;
}

function SecurityTab({ token, id, canManage, setError }: { token: string; id: number; canManage: boolean; setError: (message: string) => void }) {
  const { data, loading, error } = useRequest<Security>(token, `/users/${id}/security/`);
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  async function securityAction(action: 'send_password_reset' | 'revoke_sessions') {
    const reason = window.prompt(`Reason for ${action.replaceAll('_', ' ')}:`)?.trim();
    if (!reason || !window.confirm(`Confirm ${action.replaceAll('_', ' ')}?`)) return;
    try { const result = await api<{ detail: string }>(`/users/${id}/security/`, token, { method: 'POST', body: JSON.stringify({ action, reason }) }); window.alert(result.detail); window.location.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Security action failed.'); }
  }
  return <div className="account-detail-grid"><section className="panel"><header className="panel-heading"><div><h2>Security controls</h2><p>Password recovery and active refresh sessions</p></div>{canManage && <div className="row-actions"><button className="text-link" onClick={() => void securityAction('send_password_reset')}>Send password reset</button><button className="action-link danger" onClick={() => void securityAction('revoke_sessions')}>Revoke all sessions</button></div>}</header>{loading ? <div className="loading-card">Loading security history…</div> : <><div className="account-session-list">{data?.sessions.length ? data.sessions.map(session => <div key={session.id}><LockKeyhole size={15}/><span><b>{session.active ? 'Active session' : session.revoked ? 'Revoked session' : 'Expired session'}</b><small>Created {date(session.created_at)} · expires {date(session.expires_at)}</small></span><span className={`status-tag ${session.active ? 'active' : 'suspended'}`}>{session.active ? 'Active' : session.revoked ? 'Revoked' : 'Expired'}</span></div>) : <Empty title="No refresh sessions recorded" detail="Sessions appear after an account signs in."/>}</div></>}</section>
    <section className="panel"><header className="panel-heading"><div><h2>Login history</h2><p>Successful account sign-ins recorded by the API</p></div></header>{loading ? <div className="loading-card">Loading login history…</div> : <div className="table-wrap"><table><thead><tr><th>Time</th><th>IP address</th><th>Client</th></tr></thead><tbody>{data?.login_history.map((event, index) => <tr key={`${event.created_at}-${index}`}><td>{date(event.created_at)}</td><td>{event.remote_address ?? 'Not recorded'}</td><td>{event.user_agent || 'Unknown client'}</td></tr>)}</tbody></table>{!data?.login_history.length && <Empty title="No successful sign-ins recorded" detail="Login history is collected when this account signs in after the account management update."/>}</div>}</section></div>;
}

function AccountControls({ token, account, eligibility, canDelete, canSecurityManage, canVerify, setError, onDeleted, onRefresh, showDelete, setShowDelete }: {
  token: string; account: Account; eligibility?: DeletionEligibility; canDelete: boolean; canSecurityManage: boolean; canVerify: boolean;
  setError: (message: string) => void; onDeleted: () => void; onRefresh: () => void; showDelete: boolean; setShowDelete: (value: boolean) => void;
}) {
  const [reason, setReason] = useState(''); const [password, setPassword] = useState(''); const [confirmation, setConfirmation] = useState(''); const [busy, setBusy] = useState(false);
  async function statusAction(action: 'suspend' | 'reactivate' | 'verify' | 'unverify') {
    const note = window.prompt(`Administrative reason for ${action.replaceAll('_', ' ')}:`)?.trim();
    if (!note || !window.confirm(`Confirm ${action.replaceAll('_', ' ')}?`)) return;
    try { await api(`/users/${account.id}/action/`, token, { method: 'POST', body: JSON.stringify({ action, reason: note }) }); onRefresh(); window.location.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'The account action failed.'); }
  }
  async function deleteAccount(event: React.FormEvent) {
    event.preventDefault(); setBusy(true);
    try { await api(`/users/${account.id}/action/`, token, { method: 'POST', body: JSON.stringify({ action: 'delete', current_password: password, confirmation, reason }) }); onDeleted(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Account deletion failed.'); }
    finally { setBusy(false); }
  }
  return <section className="panel account-danger-zone"><header className="panel-heading"><div><h2>Account controls</h2><p>Suspend, reactivate, verify or permanently remove this account.</p></div></header>
    <div className="control-row"><div><b>Account access</b><small>{account.is_active ? 'The account can sign in.' : 'The account is suspended and cannot sign in.'}</small></div>{canSecurityManage && <button className={account.is_active ? 'action-link danger' : 'action-link'} onClick={() => void statusAction(account.is_active ? 'suspend' : 'reactivate')}>{account.is_active ? 'Suspend account' : 'Reactivate account'}</button>}</div>
    <div className="control-row"><div><b>Account verification</b><small>{account.is_verified ? 'Verification has been approved.' : 'No verification decision has been recorded.'}</small></div>{canVerify && <button className="action-link" onClick={() => void statusAction(account.is_verified ? 'unverify' : 'verify')}>{account.is_verified ? 'Remove verification' : 'Verify account'}</button>}</div>
    {canDelete && <div className="delete-account-block"><div><b><CircleAlert size={15}/> Permanent account deletion</b><p>This removes the account and personal profile data. Ledger and completed work history are retained without the account identity. Unresolved work or payment obligations block deletion.</p></div>
      {eligibility && <div className={`deletion-eligibility ${eligibility.eligible ? 'eligible' : 'blocked'}`}><b>{eligibility.eligible ? 'Eligible for deletion' : 'Deletion blocked'}</b>{eligibility.blockers.length > 0 && <ul>{eligibility.blockers.map(item => <li key={item}>{item}</li>)}</ul>}<small>{eligibility.financial_records_preserved} financial ledger records will remain.</small></div>}
      {!showDelete ? <button className="danger-button" disabled={!eligibility?.eligible} onClick={() => setShowDelete(true)}><Trash2 size={14}/> Delete account permanently</button> : <form className="account-delete-form" onSubmit={event => void deleteAccount(event)}><p>Reauthenticate with your Super Admin password and type <code>DELETE {account.email}</code>.</p><label>Super Admin current password<input autoComplete="current-password" type="password" value={password} onChange={event => setPassword(event.target.value)} required/></label><label>Confirmation phrase<input value={confirmation} onChange={event => setConfirmation(event.target.value)} required/></label><label>Reason for deletion<textarea value={reason} onChange={event => setReason(event.target.value)} required/></label><div className="row-actions"><button type="button" className="secondary-button" onClick={() => setShowDelete(false)}>Cancel</button><button className="danger-button" disabled={busy || !eligibility?.eligible}>{busy ? 'Deleting…' : 'Confirm permanent deletion'}</button></div></form>}
    </div>}
  </section>;
}

function OrganizationDirectory({ token, filter, canExport, canManage, canVerify, setError }: { token: string; filter: string; canExport: boolean; canManage: boolean; canVerify: boolean; setError: (message: string) => void }) {
  const [search, setSearch] = useParam('search');
  const query = useMemo(() => `/organizations/?search=${encodeURIComponent(search)}${filter === 'pending-verification' ? '&verified=false' : filter === 'active' ? '&verified=true' : ''}`, [filter, search]);
  const { data, loading, error } = useRequest<Page<Organization>>(token, query);
  useEffect(() => { if (error) setError(error); }, [error, setError]);
  async function verify(org: Organization) {
    const reason = window.prompt(`Reason for ${org.is_verified ? 'removing verification' : 'verification'}:`)?.trim();
    if (!reason || !window.confirm(`Confirm organization ${org.is_verified ? 'unverification' : 'verification'}?`)) return;
    try { await api(`/organizations/${org.id}/action/`, token, { method: 'POST', body: JSON.stringify({ action: org.is_verified ? 'unverify' : 'verify', reason }) }); window.location.reload(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : 'Organization verification failed.'); }
  }
  return <div className="page-content account-management-page"><PageHeading eyebrow="EMPLOYER MANAGEMENT" title="Organizations" description="Company and organization records linked to employer accounts."/><section className="panel"><header className="panel-heading"><div><h2>Organization directory</h2><p>{data?.count ?? '—'} organizations</p></div>{canExport && <button className="text-link" onClick={() => downloadCsv(token, 'organizations', setError)}>Export CSV</button>}</header><div className="table-tools"><label><Building2 size={15}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Search organizations"/></label></div><div className="table-wrap">{loading ? <div className="loading-card">Loading organizations…</div> : !data?.results.length ? <Empty title="No organizations found" detail="No organizations match this search and verification filter."/> : <table><thead><tr><th>Organization</th><th>Owner</th><th>Region</th><th>Verification</th><th>Created</th>{canManage || canVerify ? <th>Actions</th> : null}</tr></thead><tbody>{data.results.map(org => <tr key={org.id}><td><b>{org.name}</b><small className="cell-sub">Organization #{org.id} · {org.slug}</small></td><td>{org.owner ?? 'Owner account deleted'}</td><td>{org.country_code}</td><td><span className={`status-tag ${org.is_verified ? 'verified' : 'pending'}`}>{org.is_verified ? 'Verified' : 'Pending'}</span></td><td>{date(org.created_at)}</td>{canManage || canVerify ? <td>{(org.is_verified ? canManage : canVerify) && <button className="action-link" onClick={() => void verify(org)}>{org.is_verified ? 'Remove verification' : 'Verify'}</button>}</td> : null}</tr>)}</tbody></table>}</div></section></div>;
}

function Metric({ label, value }: { label: string; value: number }) { return <div className="account-metric"><small>{label.replaceAll('_', ' ')}</small><b>{value.toLocaleString()}</b></div>; }
function Empty({ title, detail }: { title: string; detail: string }) { return <div className="empty-state"><div><FileClock size={16}/></div><b>{title}</b><p>{detail}</p></div>; }
function verifyAccount(token: string, account: Account, setError: (message: string) => void, setData: (value: Detail | null) => void, data: Detail | null) {
  const action = account.is_verified ? 'unverify' : 'verify';
  const reason = window.prompt(`Reason for ${action}:`)?.trim();
  if (!reason || !window.confirm(`Confirm ${action} for this account?`)) return;
  void api<Account>(`/users/${account.id}/action/`, token, { method: 'POST', body: JSON.stringify({ action, reason }) })
    .then(result => { if (data) setData({ ...data, account: { ...data.account, ...(result as Account) } }); })
    .catch(cause => setError(cause instanceof Error ? cause.message : 'Verification action failed.'));
}
async function downloadCsv(token: string, resource: string, setError: (message: string) => void) {
  try {
    const response = await fetch(`${API}/admin/exports/${resource}/`, { headers: { Authorization: `Bearer ${token}` } });
    handleAdminUnauthorized(response);
    if (!response.ok) { const body = await response.json().catch(() => ({})); throw new Error(body.detail ?? 'Export failed.'); }
    const url = URL.createObjectURL(await response.blob()); const link = document.createElement('a');
    link.href = url; link.download = `dwp-${resource}.csv`; link.click(); URL.revokeObjectURL(url);
  } catch (cause) { setError(cause instanceof Error ? cause.message : 'Export failed.'); }
}

function PageHeading({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) { return <div className="page-heading"><div><div className="page-eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div></div>; }
