import { useEffect, useState } from 'react';
import { Bell, CheckCircle2, LockKeyhole, ShieldCheck, UserRound } from 'lucide-react';
import { handleAdminUnauthorized } from './adminSession';

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';
type Preferences = { theme: 'system' | 'light' | 'dark'; language: 'en' | 'sw'; timezone: 'Africa/Nairobi' | 'UTC'; profile_visibility: 'public' | 'platform' | 'private'; discoverable: boolean; notifications: { applications: boolean; assignments: boolean; messages: boolean; payments: boolean; product_updates: boolean } };
type Account = { username: string; email: string; first_name: string; last_name: string; display_name: string; phone_number: string; preferences: Preferences };
const defaults: Preferences = { theme: 'system', language: 'en', timezone: 'Africa/Nairobi', profile_visibility: 'platform', discoverable: true, notifications: { applications: true, assignments: true, messages: true, payments: true, product_updates: false } };

async function accountRequest<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Authorization', `Bearer ${token}`);
  if (init.body) headers.set('Content-Type', 'application/json');
  const response = await fetch(`${API}${path}`, { ...init, headers });
  handleAdminUnauthorized(response);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail ?? Object.values(body).flat().join(' ') ?? 'The request could not be completed.');
  return body as T;
}

export default function AdminAccountSettings({ token, role, onLogout }: { token: string; role: string; onLogout: () => void }) {
  const [account, setAccount] = useState<Account | null>(null);
  const [preferences, setPreferences] = useState<Preferences>(defaults);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [otp, setOtp] = useState('');
  useEffect(() => {
    let active = true;
    accountRequest<Account>('/me/', token).then(value => {
      if (!active) return;
      setAccount(value);
      setPreferences({ ...defaults, ...value.preferences, notifications: { ...defaults.notifications, ...value.preferences?.notifications } });
    }).catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Could not load account details.'); });
    return () => { active = false; };
  }, [token]);
  async function saveProfile(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!account) return; setBusy('profile'); setNotice(''); setError('');
    try { setAccount(await accountRequest<Account>('/me/', token, { method: 'PATCH', body: JSON.stringify({ email: account.email, display_name: account.display_name, first_name: account.first_name, last_name: account.last_name, phone_number: account.phone_number }) })); setNotice('Administrator profile saved.'); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Profile could not be saved.'); }
    finally { setBusy(''); }
  }
  async function savePreferences(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy('preferences'); setNotice(''); setError('');
    try { const saved = await accountRequest<Account>('/me/', token, { method: 'PATCH', body: JSON.stringify({ preferences }) }); setPreferences({ ...defaults, ...saved.preferences, notifications: { ...defaults.notifications, ...saved.preferences.notifications } }); setNotice('Account preferences saved.'); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Preferences could not be saved.'); }
    finally { setBusy(''); }
  }
  async function changePassword(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy('password'); setNotice(''); setError('');
    try { await accountRequest('/account/password/', token, { method: 'POST', body: JSON.stringify({ current_password: currentPassword, new_password: newPassword, confirm_password: confirmPassword, otp }) }); onLogout(); }
    catch (reason) { setError(reason instanceof Error ? reason.message : 'Password could not be changed.'); }
    finally { setBusy(''); }
  }
  const change = (field: keyof Pick<Account, 'email' | 'display_name' | 'first_name' | 'last_name' | 'phone_number'>, value: string) => setAccount(previous => previous ? { ...previous, [field]: value } : previous);
  function toggle(key: keyof Preferences['notifications']) { setPreferences(value => ({ ...value, notifications: { ...value.notifications, [key]: !value.notifications[key] } })); }
  return <div className="page-content admin-account-settings"><div className="page-heading"><div><div className="page-eyebrow">ADMINISTRATOR ACCOUNT</div><h1>Account settings</h1><p>Manage your personal details, sign-in security, and workspace preferences.</p></div></div>
    {notice && <div className="admin-settings-notice success"><CheckCircle2 size={15}/>{notice}</div>}{error && <div className="admin-settings-notice error">{error}</div>}
    {!account ? <div className="loading-card">Loading account settings…</div> : <>
      <form className="admin-settings-card" onSubmit={saveProfile}><header><UserRound size={17}/><div><h2>Personal information</h2><p>Profile details for this administrator account.</p></div></header><div className="admin-settings-grid"><label>Display name<input required maxLength={160} value={account.display_name} onChange={event => change('display_name', event.target.value)}/></label><label>Email address<input required type="email" value={account.email} onChange={event => change('email', event.target.value)}/></label><label>First name<input value={account.first_name} onChange={event => change('first_name', event.target.value)}/></label><label>Last name<input value={account.last_name} onChange={event => change('last_name', event.target.value)}/></label><label>Phone number<input type="tel" value={account.phone_number} onChange={event => change('phone_number', event.target.value)} placeholder="+254 7…"/></label><label>Username<input value={account.username} readOnly/></label></div><button className="primary-button" disabled={busy === 'profile'}>{busy === 'profile' ? 'Saving…' : 'Save profile'}</button></form>
      <form className="admin-settings-card" onSubmit={savePreferences}><header><Bell size={17}/><div><h2>Workspace preferences</h2><p>Preferences are stored with your account. Notification delivery requires configured channels.</p></div></header><div className="admin-settings-grid"><label>Appearance<select value={preferences.theme} onChange={event => setPreferences(value => ({ ...value, theme: event.target.value as Preferences['theme'] }))}><option value="system">Use device setting</option><option value="light">Light</option><option value="dark">Dark</option></select></label><label>Language<select value={preferences.language} onChange={event => setPreferences(value => ({ ...value, language: event.target.value as Preferences['language'] }))}><option value="en">English</option><option value="sw">Kiswahili</option></select></label><label>Time zone<select value={preferences.timezone} onChange={event => setPreferences(value => ({ ...value, timezone: event.target.value as Preferences['timezone'] }))}><option value="Africa/Nairobi">East Africa Time</option><option value="UTC">UTC</option></select></label></div>{([["applications", "Application updates"], ["assignments", "Work and review updates"], ["messages", "Messages"], ["payments", "Payment updates"], ["product_updates", "Product news"]] as const).map(([key, label]) => <label className="admin-settings-toggle" key={key}><span>{label}</span><input type="checkbox" checked={preferences.notifications[key]} onChange={() => toggle(key)}/></label>)}<button className="primary-button" disabled={busy === 'preferences'}>{busy === 'preferences' ? 'Saving…' : 'Save preferences'}</button></form>
      <form className="admin-settings-card" onSubmit={changePassword}><header><LockKeyhole size={17}/><div><h2>Password and administrator security</h2><p>Changing your password revokes active refresh tokens and signs you out. Enter your current MFA code to confirm.</p></div></header><div className="admin-settings-grid"><label>Current password<input required type="password" autoComplete="current-password" value={currentPassword} onChange={event => setCurrentPassword(event.target.value)}/></label><label>New password<input required minLength={10} type="password" autoComplete="new-password" value={newPassword} onChange={event => setNewPassword(event.target.value)}/></label><label>Confirm new password<input required minLength={10} type="password" autoComplete="new-password" value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)}/></label><label>Authenticator code<input required inputMode="numeric" pattern="[0-9]{6}" maxLength={6} value={otp} onChange={event => setOtp(event.target.value.replace(/\D/g, '').slice(0, 6))}/></label></div><p className="admin-mfa-enforced"><ShieldCheck size={16}/> Multi-factor authentication remains required for your {role.replaceAll('_', ' ')} account.</p><button className="primary-button" disabled={busy === 'password'}>{busy === 'password' ? 'Updating…' : 'Change password'}</button></form>
    </>}
  </div>;
}
