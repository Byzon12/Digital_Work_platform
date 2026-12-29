import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeft, Check, CheckCircle2, Clock3, FileUp, Pause, Play, Save, ShieldCheck, Upload, X } from 'lucide-react';
import { API } from './apiConfig';

const HEARTBEAT_MS = 15_000;
const MAX_FILE_BYTES = 25 * 1024 * 1024;

type Attachment = { id: number; file_name: string; content_type: string; size_bytes: number; created_at: string; download_url: string };
type Assignment = { id: number; listing: number; worker: number; status: string; payment_mode: string | null; payout_phone: string; worker_amount_minor: number; payment_status: string; active_time_seconds: number; consent_status: string; return_reason: string };
type DeviceRequirements = { mandatory: string[]; alternatives: string[][]; optional: string[] };
type Listing = { id: number; title: string; description: string; requirements: string; task_guidelines: string; category: string; category_slug: string; organization: string; compensation_minor: number; currency: string; deadline: string | null; work_mode: string; payment_model: 'hourly'|'fixed'; hourly_rate_minor: number|null; estimated_duration_hours: string|null; max_payable_hours: string|null; tracking_method: 'active_time'|'agreed_duration'; allow_copy: boolean; allow_paste: boolean; required_workers: number; device_requirements: DeviceRequirements; worker_devices: string[]; terms_snapshot: Record<string, unknown> };
type TaskDraft = { response: string; annotation_label: string; annotation_notes: string; structured_data: string; attachment_ids: number[]; deliverable_url: string };
type TaskingData = { assignment: Assignment; listing: Listing; workspace: { consent_status: string; consent_version: string; consent_at: string | null; draft: Partial<TaskDraft>; active_time_seconds: number; tracking_state: 'stopped' | 'paused' | 'running'; session_id: string | null; return_reason: string; returned_at: string | null; attachments: Attachment[] }; latest_submission: { id: number; message: string; files: Attachment[] } | null };

const emptyDraft: TaskDraft = { response: '', annotation_label: '', annotation_notes: '', structured_data: '', attachment_ids: [], deliverable_url: '' };

import {ThemeButton} from './theme'

import {authorizedFetch} from './authorizedFetch'
async function request<T>(path: string, token: string, method = 'GET', body?: object): Promise<T> {
  const response = await authorizedFetch(path, token, { method, ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }) });
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    const detail = result.detail ?? result.message ?? `${response.status} ${response.statusText}`;
    throw Object.assign(new Error(typeof detail === 'string' ? detail : JSON.stringify(detail)), {status: response.status});
  }
  return response.json() as Promise<T>;
}

function formatDuration(seconds: number) {
  const safe = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(safe / 3600).toString().padStart(2, '0');
  const minutes = Math.floor((safe % 3600) / 60).toString().padStart(2, '0');
  const remaining = (safe % 60).toString().padStart(2, '0');
  return `${hours}:${minutes}:${remaining}`;
}

function money(minor: number, currency: string) {
  const digits = new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits ?? 2;
  return new Intl.NumberFormat('en-KE', { style: 'currency', currency, minimumFractionDigits: 0, maximumFractionDigits: digits }).format(minor / (10 ** digits));
}

const deviceNames: Record<string, string> = { desktop: 'Desktop computer', laptop: 'Laptop', android_phone: 'Android smartphone', iphone: 'iPhone', tablet: 'Tablet', webcam: 'Webcam', microphone: 'Microphone', headphones: 'Headphones', external_monitor: 'External monitor', stable_internet: 'Stable internet connection' };
function deviceRequirementLines(requirements?: Partial<DeviceRequirements> | null) {
  const mandatory = Array.isArray(requirements?.mandatory) ? requirements.mandatory.filter((id): id is string => typeof id === 'string') : [];
  const alternatives = Array.isArray(requirements?.alternatives)
    ? requirements.alternatives.filter(Array.isArray).map(group => group.filter((id): id is string => typeof id === 'string')).filter(group => group.length > 0)
    : [];
  return [...mandatory.map(id => `${deviceNames[id] ?? id} (mandatory)`), ...alternatives.map(group => `One of: ${group.map(id => deviceNames[id] ?? id).join(' or ')}`)];
}

function taskMode(slug: string): 'annotation' | 'transcription' | 'writing' | 'structured' | 'survey' | 'general' {
  const value = slug.toLowerCase().replace(/_/g, '-');
  if (value.includes('annotat') || value.includes('label')) return 'annotation';
  if (value.includes('transcri') || value.includes('audio')) return 'transcription';
  if (value.includes('survey') || value.includes('questionnaire')) return 'survey';
  if (value.includes('data-entry') || value.includes('spreadsheet')) return 'structured';
  if (value.includes('writing') || value.includes('content') || value.includes('copy')) return 'writing';
  return 'general';
}

function fileSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function TaskContent({ text }: { text: string }) {
  const parts = text.split(/(https?:\/\/[^\s]+)/g);
  return <div className="tasking-content">{parts.map((part, index) => {
    if (!/^https?:\/\//i.test(part)) return <Fragment key={index}>{part}</Fragment>;
    const urlText = part.replace(/[),.;!?]+$/, '');
    const trailing = part.slice(urlText.length);
    let url: URL;
    try { url = new URL(urlText); } catch { return <Fragment key={index}>{part}</Fragment>; }
    const extension = url.pathname.split('.').pop()?.toLowerCase() ?? '';
    if (['jpg', 'jpeg', 'png', 'webp'].includes(extension)) return <figure className="tasking-source-media" key={index}><img src={url.href} alt="Task source image" loading="lazy"/><figcaption>Task source image</figcaption></figure>;
    if (['mp3', 'wav'].includes(extension)) return <figure className="tasking-source-media" key={index}><audio controls preload="metadata" src={url.href}/><figcaption>Task audio source</figcaption></figure>;
    if (['mp4', 'webm'].includes(extension)) return <figure className="tasking-source-media" key={index}><video controls preload="metadata" src={url.href}/><figcaption>Task video source</figcaption></figure>;
    return <Fragment key={index}><a href={url.href} target="_blank" rel="noreferrer">{urlText}</a>{trailing}</Fragment>;
  })}</div>;
}

export default function TaskingWorkspacePage({ accountId, assignmentId, token, onExit, onNotice }: { accountId:number; assignmentId: number; token: string; onExit: () => void; onNotice: (message: string) => void }) {
  const [data, setData] = useState<TaskingData | null>(null);
  const [draft, setDraft] = useState<TaskDraft>(emptyDraft);
  const [loaded, setLoaded] = useState(false);
  const [consentChecked, setConsentChecked] = useState(false);
  const [declineReason, setDeclineReason] = useState('');
  const [payoutPhone, setPayoutPhone] = useState('');
  const [busy, setBusy] = useState('load');
  const [error, setError] = useState('');
  const [saveLabel, setSaveLabel] = useState('Draft saved');
  const [activeDisplay, setActiveDisplay] = useState(0);
  const [clockPulse, setClockPulse] = useState(0);
  const activityPending = useRef(false);
  const activitySeconds = useRef(0);
  const lastActivityAt = useRef<number | null>(null);
  const sessionRef = useRef<string | null>(null);
  const sessionInitialized = useRef(false);
  const saveTimer = useRef<number | null>(null);
  const alive = useRef(true);
  const mode = useMemo(() => taskMode(data?.listing.category_slug ?? ''), [data?.listing.category_slug]);
  const sessionStorageKey = `dwp.tasking.session.${accountId}.${assignmentId}`;

  const draftKey = 'dwp.tasking.draft.'+accountId+'.'+assignmentId
  const dirty = useRef(false)
  const load = useCallback(async () => {
    setBusy('load');
    setError('');
    try {
      const result = await request<TaskingData>(`/assignments/${assignmentId}/tasking/`, token);
      if (!alive.current) return;
      setData(result);
      const serverDraft = { ...emptyDraft, ...result.workspace.draft, attachment_ids: result.workspace.draft.attachment_ids ?? [] }
      let pending: TaskDraft | null = null
      if (result.workspace.consent_status === 'accepted' && ['active','revision'].includes(result.assignment.status)) {
        try { pending = JSON.parse(sessionStorage.getItem(draftKey) ?? 'null') }
        catch { sessionStorage.removeItem(draftKey) }
      } else sessionStorage.removeItem(draftKey)
      dirty.current = !!pending
      setDraft(pending ?? serverDraft)
      setPayoutPhone(result.assignment.payout_phone ?? '');
      setActiveDisplay(result.workspace.active_time_seconds);
      setLoaded(true);
    } catch (reason) {
      if (alive.current && reason instanceof Error && 'status' in reason && (reason.status === 403 || reason.status === 404)) {
        onNotice('This assignment is no longer available to your account.');
        onExit();
        return;
      }
      if (alive.current) setError(reason instanceof Error ? reason.message : 'Task details could not be loaded.');
    } finally {
      if (alive.current) setBusy('');
    }
  }, [assignmentId, token, draftKey]);

  useEffect(() => {
    alive.current = true;
    void load();
    return () => { alive.current = false; if (saveTimer.current) window.clearTimeout(saveTimer.current); };
  }, [load]);

  const setDraftValue = useCallback(<K extends keyof TaskDraft>(key: K, value: TaskDraft[K]) => {
    const now = Date.now();
    const previous = lastActivityAt.current;
    const gap = previous === null ? 0 : (now - previous) / 1000;
    activitySeconds.current += previous === null || gap > 2 ? 1 : Math.max(0, gap);
    lastActivityAt.current = now;
    activityPending.current = true;
    dirty.current = true;
    setDraft(current => ({ ...current, [key]: value }));
  }, []);

  const consumeTaskActivity = () => {
    const activeSeconds = Math.min(30, Math.max(0, Math.round(activitySeconds.current)));
    activityPending.current = false;
    activitySeconds.current = 0;
    lastActivityAt.current = null;
    return activeSeconds;
  };

  useEffect(() => {
    if (!dirty.current || !loaded || !data || data.workspace.consent_status !== 'accepted' || !['active', 'revision'].includes(data.assignment.status)) return;
    const serialized = JSON.stringify(draft)
    try { sessionStorage.setItem(draftKey, serialized) } catch { /* The API still saves the draft. */ }
    if (saveTimer.current) window.clearTimeout(saveTimer.current);
    setSaveLabel('Saving draft…');
    saveTimer.current = window.setTimeout(() => {
      void request<{ saved: boolean }>(`/assignments/${assignmentId}/tasking/draft/`, token, 'PATCH', { draft })
        .then(() => {
          if (sessionStorage.getItem(draftKey) === serialized) {
            sessionStorage.removeItem(draftKey)
            dirty.current = false
            if (alive.current) setSaveLabel('Draft saved')
          }
        })
        .catch(reason => { if (alive.current) { setSaveLabel('Draft not saved'); setError(reason instanceof Error ? reason.message : 'Draft could not be saved.'); } });
    }, 800);
    return () => { if (saveTimer.current) window.clearTimeout(saveTimer.current); };
  }, [assignmentId, data?.workspace.consent_status, data?.assignment.status, draft, draftKey, loaded, token]);

  const startSession = useCallback(async (action: 'start' | 'resume') => {
    setError('');
    const previous = sessionStorage.getItem(sessionStorageKey);
    try {
      const result = await request<{ tracking_state: 'running' | 'paused' | 'stopped'; active_time_seconds: number; session_id: string | null }>(
        `/assignments/${assignmentId}/tasking/session/`, token, 'POST', {
          action,
          session_id: previous ?? '',
          page_visible: document.visibilityState === 'visible',
          page_focused: document.hasFocus(),
        },
      );
      consumeTaskActivity();
      sessionRef.current = result.session_id;
      if (result.session_id) sessionStorage.setItem(sessionStorageKey, result.session_id);
      else sessionStorage.removeItem(sessionStorageKey);
      setActiveDisplay(result.active_time_seconds);
      setData(current => current ? { ...current, workspace: { ...current.workspace, tracking_state: result.tracking_state, session_id: result.session_id, active_time_seconds: result.active_time_seconds } } : current);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Time tracking could not be started.');
    }
  }, [assignmentId, sessionStorageKey, token]);

  useEffect(() => {
    if (!data || data.workspace.consent_status !== 'accepted' || !['active', 'revision'].includes(data.assignment.status)) return;
    if (sessionInitialized.current) return;
    sessionInitialized.current = true;
    if (data.workspace.tracking_state === 'paused') return;
    void startSession('start');
  }, [data?.assignment.status, data?.workspace.consent_status, data?.workspace.tracking_state, startSession]);

  const sendHeartbeat = useCallback(async (visible = document.visibilityState === 'visible', focused = document.hasFocus()) => {
    const sessionId = sessionRef.current;
    if (!sessionId) return;
    const activeSeconds = consumeTaskActivity();
    const meaningful = activeSeconds > 0;
    try {
      const result = await request<{ tracking_state: 'running' | 'paused' | 'stopped'; active_time_seconds: number; session_id: string | null }>(
        `/assignments/${assignmentId}/tasking/session/`, token, 'POST', {
          action: 'heartbeat', session_id: sessionId, page_visible: visible,
          page_focused: focused, meaningful_activity: meaningful, active_seconds: activeSeconds,
        },
      );
      if (!alive.current) return;
      setActiveDisplay(result.active_time_seconds);
      setData(current => current ? { ...current, workspace: { ...current.workspace, active_time_seconds: result.active_time_seconds, tracking_state: result.tracking_state } } : current);
    } catch (reason) {
      if (alive.current) {
        consumeTaskActivity();
        setError(reason instanceof Error ? reason.message : 'Time tracking paused. Resume the task to continue.');
        sessionRef.current = null;
        sessionStorage.removeItem(sessionStorageKey);
        setData(current => current ? { ...current, workspace: { ...current.workspace, tracking_state: 'paused', session_id: null } } : current);
      }
    }
  }, [assignmentId, sessionStorageKey, token]);

  useEffect(() => {
    if (data?.workspace.tracking_state !== 'running') return;
    const interval = window.setInterval(() => { void sendHeartbeat(); }, HEARTBEAT_MS);
    const onVisibility = () => { if (document.visibilityState !== 'visible') void sendHeartbeat(false, false); };
    const onBlur = () => { void sendHeartbeat(document.visibilityState === 'visible', false); };
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('blur', onBlur);
    const pulse = window.setInterval(() => setClockPulse(value => value + 1), 1000);
    return () => {
      window.clearInterval(interval);
      window.clearInterval(pulse);
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('blur', onBlur);
    };
  }, [data?.workspace.tracking_state, sendHeartbeat]);

  const pauseSession = async (): Promise<boolean> => {
    const sessionId = sessionRef.current ?? sessionStorage.getItem(sessionStorageKey);
    if (!sessionId) { setData(current => current ? { ...current, workspace: { ...current.workspace, tracking_state: 'paused' } } : current); return true; }
    setBusy('pause');
    try {
      const activeSeconds = consumeTaskActivity();
      const result = await request<{ tracking_state: 'paused'; active_time_seconds: number }>(`/assignments/${assignmentId}/tasking/session/`, token, 'POST', { action: 'pause', session_id: sessionId, page_visible: document.visibilityState === 'visible', page_focused: document.hasFocus(), meaningful_activity: activeSeconds > 0, active_seconds: activeSeconds });
      sessionRef.current = null;
      sessionStorage.removeItem(sessionStorageKey);
      setActiveDisplay(result.active_time_seconds);
      setData(current => current ? { ...current, workspace: { ...current.workspace, tracking_state: result.tracking_state, session_id: null, active_time_seconds: result.active_time_seconds } } : current);
      return true;
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Task timer could not be paused.'); return false; }
    finally { setBusy(''); }
  };

  const recordConsent = async (decision: 'accept' | 'decline') => {
    if (decision === 'accept' && !consentChecked) return;
    if (decision === 'decline' && declineReason.trim().length < 3) { setError('Please explain why you are returning this task.'); return; }
    setBusy(decision);
    setError('');
    try {
      await request(`/assignments/${assignmentId}/tasking/consent/`, token, 'POST', { decision, reason: declineReason.trim() });
      if (decision === 'decline') { onNotice('Task returned to the employer with your reason.'); onExit(); return; }
      await load();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Task consent could not be saved.'); }
    finally { setBusy(''); }
  };

  const uploadFile = async (file?: File) => {
    if (!file || !data) return;
    if (file.size > MAX_FILE_BYTES) { setError('Each file must be 25 MB or smaller.'); return; }
    const body = new FormData();
    body.set('file', file);
    setBusy(`upload:${file.name}`);
    setError('');
    try {
      const response = await authorizedFetch(`/assignments/${assignmentId}/tasking/attachments/`, token, { method: 'POST', body });
      if (!response.ok) { const result = await response.json().catch(() => ({})); throw new Error(result.detail ?? 'File upload failed.'); }
      const attachment = await response.json() as Attachment;
      setData(current => current ? { ...current, workspace: { ...current.workspace, attachments: [...current.workspace.attachments, attachment] } } : current);
      if (lastActivityAt.current === null) activitySeconds.current += 1;
      else {
        const gap = (Date.now() - lastActivityAt.current) / 1000;
        activitySeconds.current += gap <= 2 ? Math.max(0, gap) : 1;
      }
      lastActivityAt.current = Date.now();
      activityPending.current = true;
      dirty.current = true;
      setDraft(current => ({ ...current, attachment_ids: current.attachment_ids.includes(attachment.id) ? current.attachment_ids : [...current.attachment_ids, attachment.id] }));
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'File upload failed.'); }
    finally { setBusy(''); }
  };

  const downloadFile = async (attachment: Attachment) => {
    try {
      const response = await authorizedFetch(`/tasking-attachments/${attachment.id}/download/`, token);
      if (!response.ok) throw new Error('This file could not be downloaded.');
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = attachment.file_name;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'This file could not be downloaded.'); }
  };

  const message = mode === 'annotation'
    ? JSON.stringify({ label: draft.annotation_label, notes: draft.annotation_notes })
    : mode === 'structured' ? draft.structured_data.trim() : draft.response.trim();
  let structuredValid = true;
  if (mode === 'structured' && draft.structured_data.trim()) {
    try { JSON.parse(draft.structured_data); } catch { structuredValid = false; }
  }
  const hasResponse = mode === 'annotation' ? Boolean(draft.annotation_label.trim() || draft.annotation_notes.trim()) : Boolean(mode === 'structured' ? draft.structured_data.trim() : draft.response.trim());
  const progress = data?.assignment.status === 'submitted' || data?.assignment.status === 'approved' ? 100 : hasResponse ? 67 : data?.workspace.consent_status === 'accepted' ? 34 : 0;
  const pendingSeconds = data?.workspace.tracking_state === 'running' && document.visibilityState === 'visible' && document.hasFocus() && activityPending.current
    ? Math.min(HEARTBEAT_MS / 1000, Math.round(activitySeconds.current))
    : 0;
  const liveSeconds = activeDisplay + pendingSeconds;

  const submitWork = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!data || !hasResponse) { setError('Complete a task response before submitting.'); return; }
    if (!structuredValid) { setError('Enter valid JSON for this structured data task.'); return; }
    if (data.assignment.payment_mode === 'daraja' && !payoutPhone.trim()) { setError('Add the M-Pesa number needed for payout after approval.'); return; }
    if (data.workspace.tracking_state === 'running' && !(await pauseSession())) return;
    setBusy('submit');
    setError('');
    try {
      await request('/assignments/' + assignmentId + '/tasking/draft/', token, 'PATCH', { draft });
      await request('/submissions/', token, 'POST', {
        assignment: assignmentId,
        message,
        deliverable_url: draft.deliverable_url.trim(),
        payout_phone: payoutPhone.trim(),
        attachment_ids: draft.attachment_ids,
      });
      sessionRef.current = null;
      sessionStorage.removeItem(draftKey);
      sessionStorage.removeItem(sessionStorageKey);
      onNotice('Work submitted for employer review.');
      onExit();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Work could not be submitted.'); }
    finally { setBusy(''); }
  };

  const returnTask = async () => {
    if (declineReason.trim().length < 3) { setError('Give the employer a reason of at least 3 characters.'); return; }
    setBusy('return');
    setError('');
    try {
      await request(`/assignments/${assignmentId}/tasking/return/`, token, 'POST', { reason: declineReason.trim() });
      sessionRef.current = null;
      sessionStorage.removeItem(draftKey);
      sessionStorage.removeItem(sessionStorageKey);
      onNotice('Task returned to the employer with your reason.');
      onExit();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'Task could not be returned.'); }
    finally { setBusy(''); }
  };

  if (!data && busy === 'load') return <main className="tasking-page"><div className="tasking-loading"><span className="spinner"/>Loading assignment…</div></main>;
  if (!data) return <main className="tasking-page"><button className="tasking-back" onClick={onExit}><ArrowLeft size={17}/> Worker workspace</button><section className="tasking-card tasking-error"><h1>Task unavailable</h1><p>{error || 'This assignment could not be opened.'}</p><button className="tasking-primary" onClick={() => void load()}>Try again</button></section></main>;

  const isWritable = ['active', 'revision'].includes(data.assignment.status);
  const hasConsent = data.workspace.consent_status === 'accepted';
  const isSubmitted = ['submitted', 'approved'].includes(data.assignment.status);
  const dateLabel = data.listing.deadline ? new Date(data.listing.deadline).toLocaleString() : 'No deadline set';
  const estimatedGrossMinor = data.listing.payment_model === 'fixed'
    ? Number(data.listing.terms_snapshot.fixed_budget_minor ?? data.listing.compensation_minor)
    : Math.round(Number(data.listing.hourly_rate_minor ?? 0) * Number(data.listing.estimated_duration_hours ?? 0));
  const estimatedWorkerShareMinor = Math.max(0, estimatedGrossMinor - Math.round((estimatedGrossMinor * 0.25) / 100) * 100);
  const workerShareMinor = data.assignment.worker_amount_minor || estimatedWorkerShareMinor;
  const blockCopy = (event: React.ClipboardEvent) => {
    if (!data.listing.allow_copy) { event.preventDefault(); onNotice('The employer disabled copying task content for this assignment.'); }
  };
  const blockPaste = (event: React.ClipboardEvent) => {
    if (!data.listing.allow_paste) { event.preventDefault(); onNotice('The employer disabled pasting into task response fields.'); }
  };

  return <main className="tasking-page">
    <header className="tasking-topbar">
      <button className="tasking-brand" onClick={() => { void pauseSession().then(paused => { if (paused) onExit(); }); }}><img src="/dwp-mark.png" alt="DWP"/><span><b>DWP Tasking</b><small>Worker workspace</small></span></button>
      <button className="tasking-back" onClick={() => { void pauseSession().then(paused => { if (paused) onExit(); }); }}><ArrowLeft size={16}/> Worker workspace</button>
      <div className="tasking-top-status"><ThemeButton save={theme => request('/me/',token,'PATCH',{preferences:{theme}})}/><span className={`tasking-state tasking-${data.assignment.status}`}>{data.assignment.status.replace('_', ' ')}</span><span className="tasking-time" data-clock-pulse={clockPulse}><Clock3 size={16}/><b>{formatDuration(liveSeconds)}</b><small>active working time</small></span></div>
    </header>
    <div className="tasking-shell">
      <section className="tasking-heading"><div><span className="workspace-kicker">ASSIGNMENT #{data.assignment.id}</span><h1>{data.listing.title}</h1><p>{data.listing.organization} · {data.listing.category}</p></div><div className="tasking-heading-right"><span className="tasking-budget">Estimated worker earnings <b>{money(workerShareMinor, data.listing.currency)}</b></span>{hasConsent && isWritable && <button className="tasking-secondary" disabled={busy === 'pause'} onClick={() => data.workspace.tracking_state === 'running' ? void pauseSession() : void startSession('resume')}>{data.workspace.tracking_state === 'running' ? <><Pause size={15}/> Pause timer</> : <><Play size={15}/> Resume timer</>}</button>}</div></section>
      {error && <div className="tasking-alert" role="alert"><span>{error}</span><button aria-label="Dismiss" onClick={() => setError('')}><X size={16}/></button></div>}

      {!hasConsent && data.workspace.consent_status === 'pending' && isWritable && <section className="tasking-consent tasking-card">
        <header><div className="tasking-card-title"><ShieldCheck size={19}/><h2>Review task consent</h2></div><span className="tasking-state tasking-pending">Consent required</span></header>
        <h3>{data.listing.title}</h3><p className="tasking-muted">Assigned by {data.listing.organization}</p>
        <div className="tasking-facts"><div><span>Payment model</span><b>{data.listing.payment_model==='hourly'?`Hourly · ${money(data.listing.hourly_rate_minor??0,data.listing.currency)}/hr`:'Fixed price'}</b></div><div><span>Estimated worker earnings</span><b>{money(workerShareMinor, data.listing.currency)}{data.listing.payment_model==='hourly'?' at estimated duration':''}</b></div><div><span>Estimated duration</span><b>{data.listing.estimated_duration_hours ?? '—'} hours</b></div><div><span>Completion deadline</span><b>{dateLabel}</b></div><div><span>Time tracking</span><b>{data.listing.tracking_method==='active_time'?'DWP active-time tracking':'Agreed task duration'}</b></div><div><span>Maximum payable hours</span><b>{data.listing.max_payable_hours ?? '—'}</b></div><div><span>Worker headcount</span><b>{data.listing.required_workers}</b></div></div>
        {deviceRequirementLines(data.listing.device_requirements).length > 0 && <div className="tasking-guidelines"><h3>Device eligibility</h3><p>You declared: {(data.listing.worker_devices ?? []).map(id => deviceNames[id] ?? id).join(', ') || 'No devices'}</p><ul>{deviceRequirementLines(data.listing.device_requirements).map(line => <li key={line}>{line}</li>)}</ul></div>}
        <div className="tasking-guidelines"><h3>Working conditions</h3><ul><li>Follow the task instructions and submit work you completed yourself.</li><li>{data.listing.tracking_method==='active_time'?'Only verified active work while this page is visible and focused is payable, up to the maximum payable hours.':'Hourly work uses the agreed task duration; time is still recorded for monitoring.'}</li><li>DWP records interaction signals and time intervals; it does not record raw keystrokes.</li><li>Your response and uploaded deliverables will be available to the employer for review.</li><li>You can return an incomplete assignment with a reason. The employer will see the status and reason.</li><li>Copying task content is {data.listing.allow_copy?'allowed':'disabled'}; pasting into response fields is {data.listing.allow_paste?'allowed':'disabled'}.</li><li>Approved work follows the assignment’s recorded payment model, fee and review process.</li></ul></div>
        <label className="tasking-consent-check"><input type="checkbox" checked={consentChecked} onChange={event => setConsentChecked(event.target.checked)}/><span>I have reviewed the task instructions and agree to these working conditions.</span></label>
        <label className="tasking-reason-label">If declining, tell the employer why<textarea rows={2} maxLength={2000} value={declineReason} onChange={event => setDeclineReason(event.target.value)} placeholder="Reason for returning this assignment"/></label>
        <div className="tasking-consent-actions"><button className="tasking-danger-outline" disabled={busy !== ''} onClick={() => void recordConsent('decline')}>Decline and return</button><button className="tasking-primary" disabled={!consentChecked || busy !== ''} onClick={() => void recordConsent('accept')}>{busy === 'accept' ? 'Saving consent…' : 'Accept and open task'}</button></div>
      </section>}

      {data.workspace.consent_status === 'declined' || data.assignment.status === 'returned' ? <section className="tasking-card tasking-returned"><h2>Assignment returned to employer</h2><p>Your reason was recorded and shared with the employer.</p><blockquote>{data.workspace.return_reason || data.assignment.return_reason}</blockquote><button className="tasking-primary" onClick={onExit}>Return to worker workspace</button></section> : null}

      {hasConsent && isWritable && <>
        <div className="tasking-progress"><div><span>Task progress</span><b>{progress}%</b></div><div className="tasking-progress-track"><span style={{ width: `${progress}%` }}/></div><div className="tasking-progress-steps"><span className="complete"><Check size={13}/> Consent accepted</span><span className={hasResponse ? 'complete' : ''}>{hasResponse && <Check size={13}/>} Response {hasResponse ? 'ready' : 'in progress'}</span><span>Employer review</span></div></div>
        <div className="tasking-layout">
          <aside className="tasking-card tasking-guide"><div className="tasking-card-title"><FileUp size={17}/><h2>Guidelines</h2></div><h3>Task instructions</h3><div className="tasking-copy" onCopyCapture={blockCopy}>{data.listing.description}</div>{data.listing.requirements && <><hr/><h3>Quality requirements</h3><div className="tasking-copy" onCopyCapture={blockCopy}>{data.listing.requirements}</div></>}{data.listing.task_guidelines&&<><hr/><h3>Employer task guidelines</h3><div className="tasking-copy" onCopyCapture={blockCopy}>{data.listing.task_guidelines}</div></>}{deviceRequirementLines(data.listing.device_requirements).length > 0 && <><hr/><h3>Device requirements</h3><ul>{deviceRequirementLines(data.listing.device_requirements).map(line => <li key={line}>{line}</li>)}</ul></>}<hr/><div className="tasking-timing"><span>Deadline</span><b>{dateLabel}</b></div><div className="tasking-timing"><span>Time method</span><b>{data.listing.tracking_method==='active_time'?'DWP active-time':'Agreed task duration'}</b></div><div className="tasking-timing"><span>Timer status</span><b>{data.workspace.tracking_state === 'running' ? 'Running' : data.workspace.tracking_state === 'paused' ? 'Paused' : 'Stopped'}</b></div></aside>
          <form className="tasking-card tasking-work" onSubmit={submitWork}>
            <header><div><span className="workspace-kicker">TASK CONTENT</span><h2>{data.listing.title}</h2></div><span className="tasking-save"><Save size={14}/>{saveLabel}</span></header>
            <div onCopyCapture={blockCopy}><TaskContent text={data.listing.description}/></div>
            <div className="tasking-editor" onPasteCapture={blockPaste}>
              {mode === 'annotation' ? <>
                <label>Annotation label<input value={draft.annotation_label} onChange={event => setDraftValue('annotation_label', event.target.value)} placeholder="Enter the label required by the instructions"/></label>
                <label>Annotation notes<textarea rows={7} value={draft.annotation_notes} onChange={event => setDraftValue('annotation_notes', event.target.value)} placeholder="Explain the annotation where needed"/></label>
              </> : mode === 'structured' ? <label>Structured task response<textarea rows={14} spellCheck={false} value={draft.structured_data} onChange={event => setDraftValue('structured_data', event.target.value)} placeholder={'Enter the requested fields as JSON, for example:\n{\n  "field": "value"\n}'}/><small>{structuredValid ? 'Use valid JSON that follows the field requirements in the task instructions.' : 'This JSON is not valid yet.'}</small></label> : <label>{mode === 'transcription' ? 'Transcript' : mode === 'survey' ? 'Survey answers' : mode === 'writing' ? 'Written response' : 'Your response'}<textarea rows={14} value={draft.response} onChange={event => setDraftValue('response', event.target.value)} placeholder={mode === 'transcription' ? 'Enter the transcript required by the task instructions.' : mode === 'survey' ? 'Enter your answers in the order given in the task instructions.' : 'Write your task response here.'}/></label>}
            </div>
            <div className="tasking-upload"><div><h3>Deliverable files</h3><p>Upload files the employer should review with your response. Maximum 25 MB per file.</p></div><label className="tasking-upload-button"><Upload size={15}/> Add files<input type="file" multiple accept=".csv,.docx,.jpeg,.jpg,.json,.mp3,.mp4,.pdf,.png,.txt,.wav,.webp,.xlsx" disabled={busy.startsWith('upload:')} onChange={event => { for (const file of Array.from(event.target.files ?? [])) void uploadFile(file); event.target.value = ''; }}/></label></div>
            {data.workspace.attachments.length > 0 && <div className="tasking-files">{data.workspace.attachments.map(file => { const selected = draft.attachment_ids.includes(file.id); return <div className={selected ? 'tasking-file selected' : 'tasking-file'} key={file.id}><FileUp size={15}/><button type="button" className="tasking-file-name" onClick={() => void downloadFile(file)}>{file.file_name}</button><small>{fileSize(file.size_bytes)}</small><button type="button" className="tasking-file-toggle" onClick={() => setDraftValue('attachment_ids', selected ? draft.attachment_ids.filter(id => id !== file.id) : [...draft.attachment_ids, file.id])}>{selected ? 'Attached' : 'Attach to submission'}</button></div>; })}</div>}
            <label className="tasking-url-label">Reference or deliverable link (optional)<input type="url" value={draft.deliverable_url} onChange={event => setDraftValue('deliverable_url', event.target.value)} placeholder="https://…"/></label>
            {data.assignment.payment_mode === 'daraja' && <label className="tasking-url-label">M-Pesa number for payout after approval<input type="tel" value={payoutPhone} onChange={event => setPayoutPhone(event.target.value)} placeholder="0712345678 or +254712345678" required/></label>}
            {data.assignment.payment_mode === 'mock' && <p className="tasking-payment-note">Mock payment mode: submitting records the work for review; no money is sent.</p>}
            <footer className="tasking-work-footer"><span>{mode === 'structured' ? (structuredValid ? 'Structured response is valid JSON' : 'Fix the JSON format before submitting') : `${message.length.toLocaleString()} response characters`}</span><div><button type="button" className="tasking-danger-outline" disabled={busy !== ''} onClick={async () => { setError(''); if (data.workspace.tracking_state === 'running' && !(await pauseSession())) return; document.querySelector<HTMLDialogElement>('#tasking-return-dialog')?.showModal(); }}>Return task</button><button className="tasking-primary" disabled={busy !== '' || !hasResponse || !structuredValid}>{busy === 'submit' ? 'Submitting…' : data.assignment.status === 'revision' ? 'Resubmit for review' : 'Submit completed work'}</button></div></footer>
          </form>
        </div>
        <dialog id="tasking-return-dialog" className="tasking-dialog"><form method="dialog" onSubmit={event => { event.preventDefault(); void returnTask(); }}><button type="button" className="tasking-dialog-close" aria-label="Close" onClick={() => document.querySelector<HTMLDialogElement>('#tasking-return-dialog')?.close()}><X size={17}/></button><h2>Return this assignment?</h2><p>The timer will stop and the employer will receive the assignment status and your reason.</p><label>Reason for return<textarea autoFocus rows={4} minLength={3} maxLength={2000} value={declineReason} onChange={event => setDeclineReason(event.target.value)} required placeholder="Explain why you cannot complete this assignment"/></label><div className="tasking-dialog-actions"><button type="button" className="tasking-secondary" onClick={() => document.querySelector<HTMLDialogElement>('#tasking-return-dialog')?.close()}>Keep working</button><button className="tasking-danger" disabled={busy === 'return'}>{busy === 'return' ? 'Returning…' : 'Confirm return'}</button></div></form></dialog>
      </>}

      {isSubmitted && <section className="tasking-card tasking-submitted"><CheckCircle2 size={24}/><div><h2>{data.assignment.status === 'approved' ? 'Work approved' : 'Work submitted for review'}</h2><p>Your task response is saved. The employer can review it from their workspace.</p>{data.latest_submission && <pre>{data.latest_submission.message}</pre>}</div><button className="tasking-primary" onClick={onExit}>Return to worker workspace</button></section>}
    </div>
  </main>;
}
