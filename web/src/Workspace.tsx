import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Bell, BriefcaseBusiness, Check, CircleHelp, ClipboardList, Clock3, FileText, Home, LogOut, MessageCircle, Search, Settings, UserCircle, WalletCards, X, Users, FolderKanban, Banknote, Send, UserRoundPlus } from 'lucide-react';

const API = import.meta.env.VITE_API_URL ?? `${window.location.protocol}//${window.location.hostname}:8000/api/v1`;
type Page<T> = { results: T[]; count: number };
type Listing = { id: number; title: string; organization_name: string; compensation_minor: number; currency: string; status: string; deadline: string | null };
type Application = { id: number; listing: number; worker: number; status: string; created_at: string };
type Assignment = { id: number; listing: number; worker: number; status: string; updated_at: string };
type Wallet = { id: number; currency: string; balance_minor: number; organization: number | null };
type Membership = { id: number; organization: number; organization_name: string; role: string; is_active: boolean };
type LedgerEntry = { id: number; kind: string; currency: string; memo: string; debit_minor: number; credit_minor: number; organization_id?: number | null; created_at: string };
type User = { id: number; display_name: string; username: string };
type Props = { token: string; user: User | null; initialRole: 'worker' | 'employer'; onRoleChange: (role: 'worker' | 'employer') => void; onBack: () => void; onPost: () => void; onNotice: (message: string) => void };

async function get<T>(path: string, token: string): Promise<T> {
  const response = await fetch(`${API}${path}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!response.ok) throw new Error('Workspace data could not be loaded. Please try again.');
  return response.json() as Promise<T>;
}
async function post<T>(path: string, token: string, body: object): Promise<T> {
  const response = await fetch(`${API}${path}`, { method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!response.ok) { const result = await response.json().catch(() => ({})); throw new Error(result.detail ?? 'That action could not be completed.'); }
  return response.json() as Promise<T>;
}
function amount(value: number, currency: string) {
  const digits = new Intl.NumberFormat('en', { style: 'currency', currency }).resolvedOptions().maximumFractionDigits ?? 2;
  return new Intl.NumberFormat('en-KE', { style: 'currency', currency, maximumFractionDigits: digits }).format(value / (10 ** digits));
}

function WorkerDashboard({ user, listings, assignments, applications, wallets, ledger, onBack, onEmployer }: { user: User | null; listings: Listing[]; assignments: Assignment[]; applications: Application[]; wallets: Wallet[]; ledger: LedgerEntry[]; onBack: () => void; onEmployer?: () => void }) {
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
    { label: 'Profile', icon: UserCircle }, { label: 'Settings', icon: Settings },
  ];
  function navTo(label: string) { if (label === 'Find work') onBack(); else setSection(label); }
  const listingMap = new Map(listings.map(x => [x.id, x]));
  const activeContent = section === 'Overview' ? <>
    <div className="worker-welcome"><h2>Welcome back!</h2><p>Discover your next opportunity.</p></div>
    <div className="worker-metrics"><article><span>Earnings</span><b>{earnings}</b></article><article><span>Active tasks</span><b>{activeAssignments.length}</b></article><article title="The current API does not provide a scored accuracy metric."><span>Accuracy</span><b>Not rated</b></article></div>
    <section className="worker-section"><h2>Recommended opportunities</h2>{openListings.length ? openListings.map(item => <button className="worker-opportunity" key={item.id} onClick={onBack}><span className="worker-opportunity-icon"><BriefcaseBusiness size={17}/></span><span className="worker-opportunity-copy"><b>{item.title}</b><small>{item.organization_name}</small></span><b className="worker-opportunity-pay">{amount(item.compensation_minor, item.currency)}</b></button>) : <div className="worker-empty">No open opportunities right now. Check again soon.</div>}</section>
    <EarningsChart bars={bars} maxBar={maxBar} currency={chartCurrency}/>
  </> : section === 'My tasks' ? <section className="worker-section"><h2>My tasks</h2>{ownAssignments.length ? ownAssignments.map(job => <div className="worker-opportunity" key={job.id}><span className="worker-opportunity-icon"><ClipboardList size={17}/></span><span className="worker-opportunity-copy"><b>{listingMap.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><small>{listingMap.get(job.listing)?.organization_name ?? 'Organization'}</small></span><b className="worker-opportunity-pay">{job.status}</b></div>) : <div className="worker-empty">Your assigned work will appear here.</div>}</section> : section === 'Applications' ? <section className="worker-section"><h2>Applications</h2>{ownApplications.length ? ownApplications.map(app => <div className="worker-opportunity" key={app.id}><span className="worker-opportunity-icon"><FileText size={17}/></span><span className="worker-opportunity-copy"><b>{listingMap.get(app.listing)?.title ?? `Opportunity #${app.listing}`}</b><small>Applied {new Date(app.created_at).toLocaleDateString()}</small></span><b className="worker-opportunity-pay">{app.status}</b></div>) : <div className="worker-empty">Your submitted applications will appear here.</div>}</section> : section === 'Earnings' ? <><div className="worker-metrics worker-metrics-single"><article><span>Available balance</span><b>{earnings}</b></article></div><EarningsChart bars={bars} maxBar={maxBar} currency={chartCurrency}/></> : section === 'Messages' || section === 'Profile' || section === 'Settings' ? <section className="worker-section"><h2>{section}</h2><div className="worker-empty">This {section.toLowerCase()} area is not available yet.</div></section> : <section className="worker-section"><h2>Find work</h2>{openListings.length ? openListings.map(item => <button className="worker-opportunity" key={item.id} onClick={onBack}><span className="worker-opportunity-icon"><BriefcaseBusiness size={17}/></span><span className="worker-opportunity-copy"><b>{item.title}</b><small>{item.organization_name}</small></span><b className="worker-opportunity-pay">{amount(item.compensation_minor, item.currency)}</b></button>) : <div className="worker-empty">No open opportunities right now.</div>}</section>;
  return <main className="worker-dashboard"><aside className="worker-sidebar"><button className="worker-brand" onClick={onBack}><span><BriefcaseBusiness size={16}/></span>WorkPlatform</button><nav>{navigation.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => navTo(label)}><Icon size={16}/>{label}</button>)}</nav><div className="worker-sidebar-user"><CircleHelp size={16}/><span>{user?.display_name || user?.username || 'Worker'}</span></div></aside><div className="worker-main"><header className="worker-topbar"><button className="worker-mobile-brand" onClick={onBack}>WorkPlatform</button><span>Worker dashboard</span><div><button className="worker-role-switch" onClick={onEmployer}>Employer dashboard</button><button aria-label="Notifications" onClick={() => setSection('Messages')}><Bell size={16}/></button><button aria-label="Profile" onClick={() => setSection('Profile')}><UserCircle size={17}/></button></div></header><div className="worker-content">{activeContent}</div><nav className="worker-mobile-nav">{navigation.slice(0, 5).map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => navTo(label)}><Icon size={17}/><span>{label === 'My tasks' ? 'Tasks' : label}</span></button>)}</nav></div></main>;
}

function EmployerDashboard({ user, listings, assignments, applications, wallets, ledger, memberships, onPost, onDecide, onReview, onWorker, busy }: { user: User | null; listings: Listing[]; assignments: Assignment[]; applications: Application[]; wallets: Wallet[]; ledger: LedgerEntry[]; memberships: Membership[]; onPost: () => void; onDecide: (app: Application, decision: 'accepted' | 'declined') => void; onReview: (job: Assignment, decision: 'approve' | 'revision') => void; onWorker: () => void; busy: number | null }) {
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
  const orgWallets = wallets.filter(w => w.organization != null && orgIds.has(w.organization));
  const orgLedger = ledger.filter(e => e.organization_id != null && orgIds.has(e.organization_id));
  const uniquePeople = new Set([...apps.map(a => a.worker), ...work.map(a => a.worker)]);
  const nav = [
    { label: 'Overview', icon: Home }, { label: 'Post work', icon: Send }, { label: 'Projects', icon: FolderKanban },
    { label: 'Talent', icon: UserRoundPlus }, { label: 'Applications', icon: FileText }, { label: 'Submissions', icon: ClipboardList },
    { label: 'Workforce', icon: Users }, { label: 'Finance', icon: Banknote }, { label: 'Messages', icon: MessageCircle },
  ];
  const card = (title: string, subtitle: string, status: string, icon = BriefcaseBusiness, actions?: import('react').ReactNode) => <div className="employer-row" key={`${title}-${subtitle}`}><span className="employer-row-icon">{(() => { const Icon = icon; return <Icon size={17}/>; })()}</span><div className="employer-row-copy"><b>{title}</b><small>{subtitle}</small></div><span className="status-pill">{status}</span>{actions}</div>;
  const jobCards = jobs.length ? jobs.map(l => card(l.title, l.organization_name, l.status)) : <div className="worker-empty">Your organization’s work will appear here after you post it.</div>;
  let content: React.ReactNode;
  if (section === 'Overview') content = <>
    <div className="worker-welcome"><h2>Welcome back{user?.display_name ? `, ${user.display_name}` : ''}!</h2><p>Here’s your organization’s work at a glance.</p></div>
    {!hasEmployerOrganization && <section className="worker-section employer-setup"><h2>Set up your employer workspace</h2><p>Create your first work post to register your organization and open the employer tools.</p><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Create organization and post work</button></section>}
    <div className="worker-metrics employer-metrics"><article><span>Open work</span><b>{jobs.filter(l => l.status === 'open').length}</b></article><article><span>Pending applications</span><b>{pending.length}</b></article><article><span>Awaiting review</span><b>{submitted.length}</b></article></div>
    <section className="worker-section"><h2>Quick actions</h2><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Post work</button></section>
    <section className="worker-section"><h2>Applications to review</h2>{pending.length ? pending.slice(0, 5).map(a => card(jobMap.get(a.listing)?.title ?? `Work #${a.listing}`, `Worker #${a.worker} · Applied ${new Date(a.created_at).toLocaleDateString()}`, a.status, Users, <div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onDecide(a, 'accepted')}><Check size={15}/> Accept</button><button disabled={busy === a.id} onClick={() => onDecide(a, 'declined')}><X size={15}/> Decline</button></div>)) : <div className="worker-empty">No applications need a decision right now.</div>}</section>
  </>;
  else if (section === 'Post work') content = <section className="worker-section"><h2>Create jobs and tasks</h2><p className="employer-help">Publish a work opportunity for your organization and manage it from Projects.</p><button className="employer-post-cta" onClick={onPost}><Send size={16}/> Create a work post</button></section>;
  else if (section === 'Projects') content = <section className="worker-section"><h2>Projects and milestones</h2>{jobCards}<div className="employer-note">Project milestones will be shown with their work listing as project tracking becomes available.</div></section>;
  else if (section === 'Talent') { const people = [...new Set([...apps.map(a => a.worker), ...work.map(a => a.worker)])]; content = <section className="worker-section"><h2>Discover and hire workers</h2>{people.length ? people.map(id => card(`Worker #${id}`, `${apps.filter(a => a.worker === id).length} applications · ${work.filter(a => a.worker === id).length} assignments`, 'Talent', Users)) : <div className="worker-empty">Workers will appear here when they apply or join your projects.</div>}</section>; }
  else if (section === 'Applications') content = <section className="worker-section"><h2>Applications</h2>{apps.length ? apps.map(a => card(jobMap.get(a.listing)?.title ?? `Work #${a.listing}`, `Worker #${a.worker} · Applied ${new Date(a.created_at).toLocaleDateString()}`, a.status, Users, a.status === 'pending' ? <div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onDecide(a, 'accepted')}><Check size={15}/> Accept</button><button disabled={busy === a.id} onClick={() => onDecide(a, 'declined')}><X size={15}/> Decline</button></div> : undefined)) : <div className="worker-empty">Applications for your work will appear here.</div>}</section>;
  else if (section === 'Submissions') content = <section className="worker-section"><h2>Completed work for review</h2>{submitted.length ? submitted.map(a => card(jobMap.get(a.listing)?.title ?? `Assignment #${a.id}`, `Worker #${a.worker}`, a.status, ClipboardList, <div className="workspace-actions"><button disabled={busy === a.id} onClick={() => onReview(a, 'approve')}><Check size={15}/> Approve</button><button disabled={busy === a.id} onClick={() => onReview(a, 'revision')}>Request revision</button></div>)) : <div className="worker-empty">No submitted work is waiting for review.</div>}</section>;
  else if (section === 'Workforce') content = <section className="worker-section"><h2>Manage teams</h2>{memberships.filter(m => m.is_active && orgIds.has(m.organization)).map(m => card(m.organization_name, `Membership role: ${m.role}`, 'Active', Users))}</section>;
  else if (section === 'Finance') content = <><section className="worker-section"><h2>Organization balance</h2>{orgWallets.length ? orgWallets.map(w => card(w.currency, orgNames.join(', '), amount(w.balance_minor, w.currency), Banknote)) : <div className="worker-empty">Organization wallets will appear here when finance accounts are set up.</div>}</section><section className="worker-section"><h2>Recent expenditure and payments</h2>{orgLedger.length ? orgLedger.slice(0, 12).map(e => card(e.memo || e.kind, new Date(e.created_at).toLocaleDateString(), amount(e.credit_minor - e.debit_minor, e.currency), Banknote)) : <div className="worker-empty">No organization transactions recorded yet.</div>}</section></>;
  else content = <section className="worker-section"><h2>Messages</h2><div className="worker-empty">Worker conversations will appear here when messaging is available.</div></section>;
  return <main className="worker-dashboard employer-dashboard"><aside className="worker-sidebar"><button className="worker-brand" onClick={onWorker}><span><BriefcaseBusiness size={16}/></span>WorkPlatform</button><nav>{nav.map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => label === 'Post work' ? onPost() : setSection(label)}><Icon size={16}/>{label}</button>)}</nav><div className="worker-sidebar-user"><CircleHelp size={16}/><span>{orgNames.join(', ') || user?.display_name || 'Employer'}</span></div></aside><div className="worker-main"><header className="worker-topbar"><button className="employer-mobile-brand" onClick={onWorker}>WorkPlatform</button><span>{section === 'Post work' ? 'Employer workspace' : `Employer · ${section}`}</span><div><button className="worker-role-switch" onClick={onWorker}>Worker dashboard</button><button aria-label="Messages" onClick={() => setSection('Messages')}><MessageCircle size={16}/></button><button aria-label="Workforce" onClick={() => setSection('Workforce')}><Users size={17}/></button></div></header><div className="worker-content">{content}</div><nav className="worker-mobile-nav employer-mobile-nav">{nav.slice(0, 5).map(({ label, icon: Icon }) => <button key={label} className={section === label ? 'active' : ''} onClick={() => label === 'Post work' ? onPost() : setSection(label)}><Icon size={17}/><span>{label}</span></button>)}</nav></div></main>;
}

function EarningsChart({ bars, maxBar, currency }: { bars: { label: string; cents: number }[]; maxBar: number; currency: string }) {
  return <section className="worker-section worker-earnings"><h2>Earnings overview</h2>{maxBar > 0 ? <div className="worker-chart" role="img" aria-label={`Daily ${currency} earnings for the last seven days`}>{bars.map((bar, index) => <div key={bar.label + index} className="worker-chart-col" title={`${bar.label}: ${amount(bar.cents, currency)}`}><div className={index === bars.length - 1 ? 'worker-chart-bar current' : 'worker-chart-bar'} style={{ height: `${Math.max(4, (bar.cents / maxBar) * 100)}%` }}/><small>{bar.label}</small></div>)}</div> : <div className="worker-chart-empty">Earnings activity will appear here after a work payment is recorded.</div>}</section>;
}

export default function Workspace({ token, user, initialRole, onRoleChange, onBack, onPost, onNotice }: Props) {
  const [listings, setListings] = useState<Listing[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [wallets, setWallets] = useState<Wallet[]>([]);
  const [ledger, setLedger] = useState<LedgerEntry[]>([]);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [role, setRole] = useState<'worker' | 'employer'>(initialRole);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const managers = memberships.filter(m => m.is_active && ['owner', 'manager'].includes(m.role));
  const listingById = useMemo(() => new Map(listings.map(x => [x.id, x])), [listings]);
  const managedNames = new Set(managers.map(m => m.organization_name));
  const managedListings = listings.filter(l => managedNames.has(l.organization_name));

  async function refresh() {
    setLoading(true); setError('');
    try {
      const [ls, apps, jobs, wallet, members, history, orgHistory] = await Promise.all([
        get<Page<Listing>>('/listings/', token), get<Page<Application>>('/applications/', token),
        get<Page<Assignment>>('/assignments/', token), get<Wallet[]>('/wallet/', token), get<Page<Membership>>('/memberships/', token),
        get<Page<LedgerEntry>>('/ledger/?scope=personal', token), get<Page<LedgerEntry>>('/ledger/?scope=organization', token),
      ]);
      setListings(ls.results); setApplications(apps.results); setAssignments(jobs.results); setWallets(wallet); setMemberships(members.results); setLedger([...history.results, ...orgHistory.results]);
    } catch (e) { setError(e instanceof Error ? e.message : 'Workspace data could not be loaded.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void refresh(); }, [token]);

  async function decide(application: Application, decision: 'accepted' | 'declined') {
    setBusy(application.id);
    try { await post(`/applications/${application.id}/decision/`, token, { decision }); await refresh(); onNotice(decision === 'accepted' ? 'Application accepted and assignment created.' : 'Application declined.'); }
    catch (e) { onNotice(e instanceof Error ? e.message : 'Could not update the application.'); }
    finally { setBusy(null); }
  }
  async function review(assignment: Assignment, decision: 'approve' | 'revision') {
    setBusy(assignment.id);
    try { await post(`/assignments/${assignment.id}/review/`, token, { decision, note: decision === 'approve' ? 'Approved.' : 'Please make the requested changes and resubmit.' }); await refresh(); onNotice(decision === 'approve' ? 'Work approved.' : 'Revision requested.'); }
    catch (e) { onNotice(e instanceof Error ? e.message : 'Could not review the work.'); }
    finally { setBusy(null); }
  }
  const workerAssignments = assignments.filter(x => x.worker === user?.id);
  const employerAssignments = assignments.filter(x => x.worker !== user?.id && managedNames.has(listingById.get(x.listing)?.organization_name ?? ''));
  const workerApps = applications.filter(x => x.worker === user?.id);
  const employerApps = applications.filter(x => x.worker !== user?.id && managedNames.has(listingById.get(x.listing)?.organization_name ?? ''));
  const workerWallets = wallets.filter(x => x.organization == null);

  if (!loading && !error && role === 'worker') return <WorkerDashboard user={user} listings={listings} assignments={workerAssignments} applications={workerApps} wallets={workerWallets} ledger={ledger} onBack={onBack} onEmployer={() => { setRole('employer'); onRoleChange('employer'); }}/>;
  if (!loading && !error && role === 'employer') return <EmployerDashboard user={user} listings={listings} assignments={employerAssignments} applications={employerApps} wallets={wallets} ledger={ledger} memberships={memberships} onPost={onPost} onDecide={decide} onReview={review} onWorker={() => { setRole('worker'); onRoleChange('worker'); }} busy={busy}/>;

  return <main className="workspace-page">
    <header className="workspace-header"><button className="workspace-back" onClick={onBack}><ArrowLeft size={17}/> Marketplace</button><span className="workspace-brand"><span className="brand-mark"><BriefcaseBusiness size={17}/></span> DWP workspace</span><span className="workspace-user">{user?.display_name || user?.username}</span></header>
    <div className="workspace-wrap">
      <div className="workspace-title"><div><span className="workspace-kicker">YOUR WORK, IN ONE PLACE</span><h1>Workspace</h1><p>Applications, assignments, and organization activity.</p></div>{role === 'employer' && <button className="primary-button" onClick={onPost}>+ Post work</button>}</div>
      {managers.length > 0 && <div className="role-tabs"><button className={role === 'worker' ? 'active' : ''} onClick={() => setRole('worker')}>Worker</button><button className={role === 'employer' ? 'active' : ''} onClick={() => setRole('employer')}>Employer</button></div>}
      {loading ? <div className="workspace-empty">Loading your workspace…</div> : error ? <div className="workspace-empty"><p>{error}</p><button className="secondary-button" onClick={() => void refresh()}>Try again</button></div> : role === 'worker' ? <>
        <div className="workspace-metrics"><article><WalletCards/><span>Available balance</span><b>{workerWallets.length ? workerWallets.map(w => amount(w.balance_minor, w.currency)).join(' · ') : 'No wallet yet'}</b></article><article><BriefcaseBusiness/><span>Active tasks</span><b>{workerAssignments.filter(x => ['active', 'revision'].includes(x.status)).length}</b></article><article><Clock3/><span>Applications</span><b>{workerApps.length}</b></article></div>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">YOUR CURRENT WORK</span><h2>Assignments</h2></div></div>{workerAssignments.length ? workerAssignments.map(job => <div className="workspace-row" key={job.id}><div className="work-row-icon"><BriefcaseBusiness size={18}/></div><div className="workspace-row-main"><b>{listingById.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>{listingById.get(job.listing)?.organization_name ?? 'Organization'} · Updated {new Date(job.updated_at).toLocaleDateString()}</span></div><span className={`status-pill status-${job.status}`}>{job.status}</span></div>) : <div className="workspace-empty"><h3>Your next project starts here.</h3><p>You don’t have an assignment yet. Explore open work and apply to opportunities that fit your skills.</p><button className="primary-button" onClick={onBack}>Explore opportunities</button></div>}</section>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">APPLICATION TRACKER</span><h2>Applications</h2></div></div>{workerApps.length ? workerApps.map(app => <div className="workspace-row" key={app.id}><div className="workspace-row-main"><b>{listingById.get(app.listing)?.title ?? `Opportunity #${app.listing}`}</b><span>Applied {new Date(app.created_at).toLocaleDateString()}</span></div><span className={`status-pill status-${app.status}`}>{app.status}</span></div>) : <p className="workspace-empty">Your submitted applications will appear here.</p>}</section>
      </> : <>
        <div className="workspace-org">Managing {managers.map(m => m.organization_name).join(', ')}</div>
        <div className="workspace-metrics"><article><BriefcaseBusiness/><span>Open listings</span><b>{managedListings.filter(l => l.status === 'open').length}</b></article><article><Clock3/><span>Applications</span><b>{employerApps.filter(a => a.status === 'pending').length} pending</b></article><article><Check/><span>Assignments</span><b>{employerAssignments.length}</b></article></div>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">NEEDS YOUR ATTENTION</span><h2>Applications</h2></div></div>{employerApps.filter(a => a.status === 'pending').length ? employerApps.filter(a => a.status === 'pending').map(app => <div className="workspace-row" key={app.id}><div className="workspace-row-main"><b>{listingById.get(app.listing)?.title ?? `Opportunity #${app.listing}`}</b><span>Worker #{app.worker} · Applied {new Date(app.created_at).toLocaleDateString()}</span></div><div className="workspace-actions"><button disabled={busy === app.id} onClick={() => void decide(app, 'accepted')} aria-label="Accept application"><Check size={16}/> Accept</button><button disabled={busy === app.id} onClick={() => void decide(app, 'declined')} aria-label="Decline application"><X size={16}/> Decline</button></div></div>) : <p className="workspace-empty">No applications need a decision right now.</p>}</section>
        <section className="workspace-panel"><div className="workspace-panel-title"><div><span className="workspace-kicker">WORK IN PROGRESS</span><h2>Assignments</h2></div></div>{employerAssignments.length ? employerAssignments.map(job => <div className="workspace-row" key={job.id}><div className="workspace-row-main"><b>{listingById.get(job.listing)?.title ?? `Assignment #${job.id}`}</b><span>Worker #{job.worker}</span></div><span className={`status-pill status-${job.status}`}>{job.status}</span>{job.status === 'submitted' && <div className="workspace-actions"><button disabled={busy === job.id} onClick={() => void review(job, 'approve')}><Check size={16}/> Approve</button><button disabled={busy === job.id} onClick={() => void review(job, 'revision')}>Request revision</button></div>}</div>) : <p className="workspace-empty">Assignments created for your organization will appear here.</p>}</section>
      </>}
    </div>
  </main>;
}
