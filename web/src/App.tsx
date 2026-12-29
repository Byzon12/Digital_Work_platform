import {SitePicker,type Site} from './Sites'
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowDown, ArrowRight, ArrowUpRight, BarChart3, Brain, BriefcaseBusiness, Check, ChevronDown, CircleHelp, Clock3, Code2, Compass, Filter, Globe2, Headphones, Layers3, LayoutDashboard, LogOut, Menu, Palette, PenLine, Plus, Search, ShieldCheck, SlidersHorizontal, Sparkles, WalletCards, X, UserRound, Building2 } from 'lucide-react';
import { authorizedFetch } from './authorizedFetch'
import { destination, forgetRoute, navigateRoute, rememberRoute, sectionFor, useParam, useRoute } from './navigation'
import Workspace from './Workspace';
import Hyperlocal from './Hyperlocal';
import {ThemeButton, setAppearance, type Appearance} from './theme';
import TaskingWorkspacePage from './TaskingWorkspace';
import { startClientTelemetry } from './clientTelemetry';
import { API } from './apiConfig';

type DeviceRequirements = { mandatory:string[]; alternatives:string[][]; optional:string[] };
type Listing = { id:number; title:string; description:string; requirements:string; task_guidelines:string; compensation_minor:number; per_worker_budget_minor:number|null; performance_bonus_budget_minor:number; payment_model:'hourly'|'fixed'; hourly_rate_minor:number|null; estimated_duration_hours:string|null; max_payable_hours:string|null; tracking_method:'active_time'|'agreed_duration'; allow_copy:boolean; allow_paste:boolean; max_applicants:number|null; required_workers:number; application_count:number; remaining_applicant_slots:number|null; device_requirements:DeviceRequirements; currency:string; access_mode:string; work_mode:string; location:string; distance_band_m?:number; deadline:string|null; status:string; close_reason:string; escrow_payment_mode:string|null; created_at:string; organization_name:string; category:number };
type Category = { id:number; name:string; slug:string };
type User = { preferences?: {theme: Appearance}; id:number; username:string; display_name:string; email:string; account_type:'worker'|'employer' };
type Membership = { id:number; organization:number; organization_name:string; role:string; is_active:boolean };
type Page<T> = {results:T[]; count:number};
type PaymentMode = 'mock'|'daraja'|'unknown';
type WorkerApplication = {listing:number; status:string};
const deviceOptions = [{id:'desktop',label:'Desktop computer'},{id:'laptop',label:'Laptop'},{id:'android_phone',label:'Android smartphone'},{id:'iphone',label:'iPhone'},{id:'tablet',label:'Tablet'},{id:'webcam',label:'Webcam'},{id:'microphone',label:'Microphone'},{id:'headphones',label:'Headphones'},{id:'external_monitor',label:'External monitor'},{id:'stable_internet',label:'Stable internet connection'}];
function normalizeDeviceRequirements(requirements?:Partial<DeviceRequirements>|null):DeviceRequirements { const strings=(value:unknown):string[]=>Array.isArray(value)?value.filter((item):item is string=>typeof item==='string'):[];return {mandatory:strings(requirements?.mandatory),alternatives:Array.isArray(requirements?.alternatives)?requirements.alternatives.map(strings).filter(group=>group.length>0):[],optional:strings(requirements?.optional)}; }
function meetsDeviceRequirements(requirements:DeviceRequirements|undefined, available:string[]) { const req=normalizeDeviceRequirements(requirements);return req.mandatory.every(id=>available.includes(id))&&req.alternatives.every(group=>group.some(id=>available.includes(id))); }
function deviceRequirementSummary(requirements:DeviceRequirements|undefined) { const req=normalizeDeviceRequirements(requirements);return [...req.mandatory.map(id=>`${deviceOptions.find(item=>item.id===id)?.label??id} required`),...req.alternatives.map(group=>group.map(id=>deviceOptions.find(item=>item.id===id)?.label??id).join(' or ')+' required')]; }

function taskingIdFromPath() {
  const match = window.location.pathname.match(/^\/worker\/tasking\/(\d+)\/?$/);
  return match ? Number(match[1]) : null;
}

async function api<T>(path:string, init:RequestInit = {}, token?:string|null):Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set('Content-Type','application/json');
  const response = token ? await authorizedFetch(path, token, {...init, headers}) : await fetch(API+path,{...init,headers})
  if (!response.ok) { const body = await response.json().catch(()=>({detail:'Request failed'})); throw new Error(body.detail ?? Object.values(body).flat().join(' ')); }
  return response.status === 204 || response.status === 205 ? undefined as T : response.json();
}
function money(minor:number,currency:string) { const digits=new Intl.NumberFormat('en',{style:'currency',currency}).resolvedOptions().maximumFractionDigits??2; return new Intl.NumberFormat('en-KE',{style:'currency',currency,minimumFractionDigits:0,maximumFractionDigits:digits}).format(minor/(10**digits)); }
function listingPay(item:Listing) { const perWorker=item.per_worker_budget_minor??Math.round(item.compensation_minor/Math.max(1,item.required_workers||1));return item.payment_model==='hourly' ? `${money(item.hourly_rate_minor??0,item.currency)}/hr · up to ${money(perWorker,item.currency)}` : `${money(perWorker,item.currency)} fixed`; }
import { currentLocation } from './location'

function App() {
  const [locating,setLocating] = useState(false)
  const [nearbyError,setNearbyError] = useState('')
  async function nearby() {
    if (!token || user?.account_type !== 'worker') {
      setAuthMode('login')
      setAuthRole('worker')
      setAuthOpen(true)
      return
    }
    try {
      setPage('marketplace')
      setLocating(true)
      setNearbyError('')
      setMode('onsite')
      setListings(old => old.filter(item => item.work_mode !== 'onsite'))
      requestAnimationFrame(() => document.getElementById('opportunities')?.scrollIntoView({block:'start'}))
      const {latitude, longitude} = await currentLocation()
      const page = await api<Page<Listing>>('/listings/?work_mode=onsite&latitude='+latitude+'&longitude='+longitude, {}, token)
      if (!localStorage.getItem('dwp.access')) return
      setListings(old => [...page.results, ...old.filter(x => x.work_mode !== 'onsite')])
      setMode('onsite')
      setCategory('all')
      setQuery('')
    } catch(e) { setNearbyError((e as Error).message) }
    finally { setLocating(false) }
  }
  const [listings,setListings] = useState<Listing[]>([]), [categories,setCategories] = useState<Category[]>([]), [query,setQuery] = useParam('search'), [category,setCategory] = useParam('category','all'), [mode,setMode] = useParam('mode','all');
  const [token,setToken] = useState(localStorage.getItem('dwp.access')), [user,setUser] = useState<User|null>(null), [authOpen,setAuthOpen] = useState(false), [authMode,setAuthMode] = useState<'login'|'register'>('login');
  const [selected,setSelected] = useState<Listing|null>(null), [notice,setNotice] = useState(''), [loading,setLoading] = useState(true), [authBusy,setAuthBusy] = useState(false);
  const [postOpen,setPostOpen] = useState(false), [posting,setPosting] = useState(false), [company,setCompany] = useState(''), [jobTitle,setJobTitle] = useState(''), [jobDescription,setJobDescription] = useState(''), [jobRequirements,setJobRequirements] = useState(''), [jobBudget,setJobBudget] = useState(''), [fundingPhone,setFundingPhone] = useState(''), [jobCurrency,setJobCurrency] = useState('KES'), [jobCategory,setJobCategory] = useState(''), [jobAccess,setJobAccess] = useState('hybrid'), [jobMode,setJobMode] = useState('remote');
  const [jobGuidelines,setJobGuidelines] = useState(''), [paymentModel,setPaymentModel] = useState<'hourly'|'fixed'>('hourly'), [hourlyRate,setHourlyRate] = useState('500'), [estimatedHours,setEstimatedHours] = useState('2'), [maximumHours,setMaximumHours] = useState('8'), [bonusBudget,setBonusBudget] = useState('0'), [trackingMethod,setTrackingMethod] = useState<'active_time'|'agreed_duration'>('active_time'), [allowCopy,setAllowCopy] = useState(true), [allowPaste,setAllowPaste] = useState(true), [jobDeadline,setJobDeadline] = useState('');
  const [email,setEmail] = useState(''), [password,setPassword] = useState(''), [username,setUsername] = useState('');
  const [authRole,setAuthRole] = useState<'worker'|'employer'|null>(null), [workspaceRole,setWorkspaceRole] = useState<'worker'|'employer'>('worker');

  const [paymentMode,setPaymentMode] = useState<PaymentMode>('unknown');
  const [employerMemberships,setEmployerMemberships] = useState<Membership[]>([]), [selectedOrganizationId,setSelectedOrganizationId] = useState('new');
  const pendingFundingListingId = useRef<number|null>(null);
  const postSubmitLock = useRef(false);
  const [appliedListingIds,setAppliedListingIds] = useState<number[]>([]);
  const [requiredWorkers,setRequiredWorkers] = useState('1'), [maxApplicants,setMaxApplicants] = useState('100');
  const [deviceModes,setDeviceModes] = useState<Record<string,string>>({});
  const [workerDeviceSelection,setWorkerDeviceSelection] = useState<string[]>([]);
  const [workspaceRefresh,setWorkspaceRefresh] = useState(0);

  const [mobileNavOpen,setMobileNavOpen] = useState(false);
  useEffect(() => {
    if (!token) {
      setListings(old => old.filter(x => x.work_mode !== 'onsite'))
      setSelected(null)
    }
  }, [token])

  useEffect(()=>{ Promise.all([api<Page<Listing>>('/listings/'),api<Page<Category>>('/categories/')]).then(([l,c])=>{setListings(l.results);setCategories(c.results)}).catch(e=>setNotice(e.message)).finally(()=>setLoading(false)); },[]);
  useEffect(()=>{api<{payment_mode:'mock'|'daraja'}>('/payment-mode/').then(config=>setPaymentMode(config.payment_mode)).catch(()=>setPaymentMode('unknown'));},[]);
  const route = useRoute()
  const [authError, setAuthError] = useState('')
  const [retry, setRetry] = useState(0)
  const protectedPath = /^\/(worker|employer)(\/|$)/.test(location.pathname)
  const page = protectedPath && user ? 'workspace' : 'marketplace'
  const taskingAssignmentId = taskingIdFromPath()
  function setPage(next: 'workspace' | 'marketplace') {
    if (next === 'marketplace') navigateRoute('/explore')
    else if (user && !protectedPath) navigateRoute('/' + user.account_type + '/overview')
  }
  useEffect(() => {
    const expired = () => {
      setUser(null)
      setToken(null)
      setPostOpen(false)
      setSelected(null)
      setAuthMode('login')
      setAuthOpen(true)
    }
    const switched = (event: StorageEvent) => {
      if (event.key === 'dwp.access' && event.newValue !== event.oldValue) {
        if (!event.newValue) expired()
        else { setUser(null); setToken(event.newValue) }
      }
    }
    window.addEventListener('dwp-expired', expired)
    window.addEventListener('storage', switched)
    return () => {
      window.removeEventListener('dwp-expired', expired)
      window.removeEventListener('storage', switched)
    }
  }, [])
  useEffect(() => {
    if (!token) {
      if (protectedPath) {
        setAuthRole(location.pathname.startsWith('/employer') ? 'employer' : 'worker')
        setAuthOpen(true)
      }
      return
    }
    let active = true
    setAuthError('')
    api<User>('/me/', {}, token).then(current => {
      if (!active) return
      const role = current.account_type
      const owner = role + ':' + current.id
      const fallback = '/' + role + '/overview'
      const target = destination(owner, fallback)
      navigateRoute(target, true)
      rememberRoute(owner)
      setAppearance(current.preferences?.theme)
      setWorkspaceRole(role)
      setUser(current)
      setAuthOpen(false)
      if (role === 'worker') void api<Page<WorkerApplication>>('/applications/',{},token)
        .then(apps => { if (active) setAppliedListingIds(apps.results.map(a=>a.listing)) })
        .catch(()=>setAppliedListingIds([]))
      else setAppliedListingIds([])
    }).catch(() => {
      if (active && localStorage.getItem('dwp.access')) setAuthError('Unable to load your account.')
    })
    return () => { active = false }
  }, [token, retry])
  React.useLayoutEffect(() => {
    if (!user) return
    const role = user.account_type
    const owner = role + ':' + user.id
    const allowed = sectionFor(role) || (role === 'worker' && taskingAssignmentId) ||
      ['/', '/explore'].includes(location.pathname)
    if (!allowed || (history.state?.owner && history.state.owner !== owner)) {
      navigateRoute('/' + role + '/overview', true)
    }
    rememberRoute(owner)
  }, [user, route])
  useEffect(()=>{if(!token)return;api<Page<Membership>>('/memberships/',{},token).then(page=>{const manageable=page.results.filter(item=>item.is_active&&['owner','manager'].includes(item.role));setEmployerMemberships(manageable);if(manageable.length)setSelectedOrganizationId(String(manageable[0].organization));}).catch(()=>setEmployerMemberships([]))},[token]);
  useEffect(()=>{if(!token||!user)return;return startClientTelemetry('0.1.0',payload=>api('/client-telemetry/',{method:'POST',body:JSON.stringify(payload)},token))},[token,user?.account_type]);
  const visible = useMemo(()=>listings.filter(x=>x.status==='open'&&(category==='all'||String(x.category)===category)&&(mode==='all'||x.work_mode===mode)&&`${x.title} ${x.description} ${x.organization_name} ${x.location}`.toLowerCase().includes(query.toLowerCase())),[listings,category,mode,query]);
  const landingCategories=[{name:'AI & Data',icon:Brain},{name:'Development',icon:Code2},{name:'Design',icon:Palette},{name:'Writing',icon:PenLine},{name:'Support',icon:Headphones},{name:'Marketing',icon:BarChart3}];
  function chooseLandingCategory(name:string){const match=categories.find(c=>c.name.toLowerCase()===name.toLowerCase()||c.slug===name.toLowerCase().replace(/ /g,'-').replace('&','and'));setCategory(match?String(match.id):'all');setQuery(match?'':name);document.getElementById('opportunities')?.scrollIntoView({behavior:'smooth'});}
  function hireFromLanding(){if(token&&user?.account_type==='employer'){setPage('workspace');setPostOpen(true)}else{setAuthMode('login');setAuthRole('employer');setAuthOpen(true)}}
  async function authenticate(e:React.FormEvent) { e.preventDefault(); setAuthBusy(true); try {
    const selectedRole=authRole??'worker';
    if(authMode==='register') await api('/auth/register/',{method:'POST',body:JSON.stringify({username,email,password,display_name:username,account_type:selectedRole})});
    const pair = await api<{access:string;refresh:string}>(`/auth/${selectedRole}/token/`,{method:'POST',body:JSON.stringify({username:authMode==='register'?email:email,password})});
    localStorage.setItem('dwp.access',pair.access);localStorage.setItem('dwp.refresh',pair.refresh);setWorkspaceRole(selectedRole);setToken(pair.access);setAuthOpen(false);if(location.pathname==='/explore')navigateRoute('/'+selectedRole+'/overview',true);setNotice('You are signed in.');
  } catch(e){setNotice(e instanceof Error?e.message:'Unable to sign in.')} finally{setAuthBusy(false)} }
  async function apply(item:Listing) { if(item.access_mode==='managed'){setNotice('This listing uses managed assignments. The employer will invite selected workers.');return} if(!token){setAuthMode('login');setAuthOpen(true);return} if(appliedListingIds.includes(item.id)){setNotice('You already applied for this opportunity.');return} if(!meetsDeviceRequirements(item.device_requirements,workerDeviceSelection)){setNotice('Select devices that meet every required equipment group before applying.');return} try { await api('/applications/',{method:'POST',body:JSON.stringify({listing:item.id,...(item.work_mode==='onsite'?await currentLocation():{}),proposal:'I am interested in this opportunity.',available_devices:workerDeviceSelection})},token);setAppliedListingIds(ids=>ids.includes(item.id)?ids:[...ids,item.id]);setNotice('Application sent. No payout number is needed to apply; live payment details are requested at work submission.');setSelected(null); } catch(e){setNotice(e instanceof Error?e.message:'Could not apply.')} }
  const [site,confirmSite]=useState<Site|null>(null)
  async function createOpportunity(e:React.FormEvent){e.preventDefault();if(!token||postSubmitLock.current)return;postSubmitLock.current=true;setPosting(true);try{
    if(jobMode==='onsite'&&!site)throw new Error('Confirm the worksite before posting.')

    let listingId=pendingFundingListingId.current;
    if(listingId===null){
      let organizationId=selectedOrganizationId==='new'?undefined:Number(selectedOrganizationId);
      if(!organizationId){if(!company.trim())throw new Error('Enter the organization name to continue.');const slug=company.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')+'-'+Math.random().toString(36).slice(2,6);const org=await api<{id:number}>('/organizations/',{method:'POST',body:JSON.stringify({name:company.trim(),slug,country_code:'KE'})},token);organizationId=org.id;}
      const digits=new Intl.NumberFormat('en',{style:'currency',currency:jobCurrency}).resolvedOptions().maximumFractionDigits??2;
      const fixedBudgetMinor=Math.round(Number(jobBudget)*(10**digits));
      const hourlyRateMinor=Math.round(Number(hourlyRate)*(10**digits));
      const bonusBudgetMinor=Math.round(Number(bonusBudget||0)*(10**digits));
      const modes=Object.entries(deviceModes);const device_requirements:DeviceRequirements={mandatory:modes.filter(([,value])=>value==='mandatory').map(([id])=>id),alternatives:['alternative_1','alternative_2','alternative_3'].map(group=>modes.filter(([,value])=>value===group).map(([id])=>id)).filter(group=>group.length>0),optional:modes.filter(([,value])=>value==='optional').map(([id])=>id)};
      const listing=await api<Listing>('/listings/',{method:'POST',body:JSON.stringify({organization:organizationId,category:Number(jobCategory),title:jobTitle,description:jobDescription,requirements:jobRequirements,task_guidelines:jobGuidelines,payment_model:paymentModel,compensation_minor:paymentModel==='fixed'?fixedBudgetMinor:undefined,hourly_rate_minor:paymentModel==='hourly'?hourlyRateMinor:null,estimated_duration_hours:estimatedHours,max_payable_hours:maximumHours,performance_bonus_budget_minor:bonusBudgetMinor,tracking_method:jobMode==='onsite'?'active_time':trackingMethod,allow_copy:allowCopy,allow_paste:allowPaste,max_applicants:Number(maxApplicants),required_workers:Number(requiredWorkers),device_requirements,currency:jobCurrency,access_mode:jobMode==='onsite'?'application':jobAccess,work_mode:jobMode,...(jobMode==='onsite'?{...site,site_confirmed:true}:{location:''}),deadline:jobDeadline?`${jobDeadline}T23:59:59Z`:null})},token);
      listingId=listing.id;pendingFundingListingId.current=listing.id;
    }
    const funding=await api<{detail:string;escrow_status:string}>(`/listings/${listingId}/fund/`,{method:'POST',body:JSON.stringify({phone_number:paymentMode==='daraja'?fundingPhone:''})},token);
    const savedListing=await api<Listing>(`/listings/${listingId}/`,{},token).catch(()=>null);
    pendingFundingListingId.current=null;if(savedListing)setListings(current=>[savedListing,...current.filter(item=>item.id!==listingId)]);setPostOpen(false);setFundingPhone('');setWorkspaceRefresh(value=>value+1);setNotice(funding.detail||(paymentMode==='mock'?'Mock funding recorded. No money moved. Work is waiting for DWP admin review.':'M-Pesa prompt sent. Your work will enter admin review after funding succeeds.'));
  }catch(e){if(pendingFundingListingId.current!==null){setWorkspaceRefresh(value=>value+1);setNotice(`Work post saved. ${e instanceof Error?e.message:'Funding could not start.'} Retry funding from this form without creating another work post.`)}else setNotice(e instanceof Error?e.message:'Could not create the work post.')}finally{postSubmitLock.current=false;setPosting(false)}}
  const moneyDigits=new Intl.NumberFormat('en',{style:'currency',currency:jobCurrency}).resolvedOptions().maximumFractionDigits??2;
  const perWorkerBudgetMinor=paymentModel==='hourly'?Math.round(Number(hourlyRate||0)*(10**moneyDigits)*Number(maximumHours||0)):Math.round(Number(jobBudget||0)*(10**moneyDigits));
  const bonusBudgetMinor=Math.round(Number(bonusBudget||0)*(10**moneyDigits));
  const workerCount=Math.max(1,Number(requiredWorkers)||1);
  const estimatedBudgetMinor=(perWorkerBudgetMinor+bonusBudgetMinor)*workerCount;
  const estimatedGrossMinor=(paymentModel==='hourly'?Math.round(Number(hourlyRate||0)*(10**moneyDigits)*Math.min(Number(estimatedHours||0),Number(maximumHours||0))):perWorkerBudgetMinor)*Math.max(1,Number(requiredWorkers)||1);
  const platformFeeMinor=Math.round((estimatedBudgetMinor*.25)/100)*100;
  const estimatedFeeMinor=Math.round((estimatedGrossMinor*.25)/100)*100;
  const postTermsValid=pendingFundingListingId.current!==null||(Number.isInteger(Number(requiredWorkers))&&Number(requiredWorkers)>=1&&Number.isInteger(Number(maxApplicants))&&Number(maxApplicants)>=Number(requiredWorkers)&&Number(estimatedHours)>0&&Number(maximumHours)>0&&Number(estimatedHours)<=Number(maximumHours)&&Number(bonusBudget)>=0&&bonusBudgetMinor%100===0&&estimatedBudgetMinor>=400&&estimatedBudgetMinor%100===0&&(paymentModel==='hourly'?Number(hourlyRate)>0:Number(jobBudget)>0)&&['alternative_1','alternative_2','alternative_3'].every(group=>{const count=Object.values(deviceModes).filter(value=>value===group).length;return count===0||count>=2;}));
  function postForm(){return <form onSubmit={createOpportunity}>
    <section className="post-form-section"><h3>Work information</h3>
      <label>Organization<select value={selectedOrganizationId} onChange={event=>setSelectedOrganizationId(event.target.value)}><option value="new">Create a new organization</option>{employerMemberships.map(member=><option key={member.id} value={member.organization}>{member.organization_name}</option>)}</select></label>
      {selectedOrganizationId==='new'&&<label>Organization name<input required value={company} onChange={event=>setCompany(event.target.value)} placeholder="Your organization"/></label>}
      <label>Work title<input required value={jobTitle} onChange={event=>setJobTitle(event.target.value)} placeholder="e.g. AI data annotation"/></label>
      <label>Work description<textarea required rows={4} value={jobDescription} onChange={event=>setJobDescription(event.target.value)} placeholder="Describe the work and expected outcome."/></label>
      <label>Requirements<textarea rows={3} value={jobRequirements} onChange={event=>setJobRequirements(event.target.value)} placeholder="Skills, qualifications and experience"/></label>
      <label>Task guidelines<textarea rows={3} value={jobGuidelines} onChange={event=>setJobGuidelines(event.target.value)} placeholder="Instructions workers will see in the tasking workspace"/></label>
      <div className="post-grid"><label>Category<select required value={jobCategory} onChange={event=>setJobCategory(event.target.value)}><option value="">Choose a category</option>{categories.map(item=><option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Completion deadline<input type="date" value={jobDeadline} onChange={event=>setJobDeadline(event.target.value)}/></label></div>
      <div className="post-grid"><label>Workers required<input required type="number" min="1" step="1" value={requiredWorkers} onChange={event=>setRequiredWorkers(event.target.value)}/><small>Budget is reserved per worker.</small></label><label>Maximum applicants<input required type="number" min={requiredWorkers} step="1" value={maxApplicants} onChange={event=>setMaxApplicants(event.target.value)}/><small>Recruitment closes at this number. Increase it later to reopen.</small></label></div>
    </section>
    <section className="post-form-section"><h3>Payment and budget</h3>
      <div className="post-radio-list"><label><input type="radio" name="payment-model" checked={paymentModel==='hourly'} onChange={()=>setPaymentModel('hourly')}/><span><b>Hourly payment</b><small>Pay for eligible hours, up to the maximum payable hours.</small></span></label><label><input type="radio" name="payment-model" checked={paymentModel==='fixed'} onChange={()=>setPaymentModel('fixed')}/><span><b>Fixed-price payment</b><small>Pay the agreed amount after the employer approves completed work.</small></span></label></div>
      {paymentModel==='hourly'?<div className="post-grid"><label>Hourly rate per worker (KES)<input required min="1" step="0.01" type="number" value={hourlyRate} onChange={event=>setHourlyRate(event.target.value)}/></label><label>Maximum payable hours per worker<input required min="0.25" step="0.25" type="number" value={maximumHours} onChange={event=>setMaximumHours(event.target.value)}/></label></div>:<><label>Fixed price per worker (KES)<input required min="4" step="1" type="number" value={jobBudget} onChange={event=>setJobBudget(event.target.value)} placeholder="Whole KES"/></label><label>Maximum payable hours per worker (tracking cap)<input required min="0.25" step="0.25" type="number" value={maximumHours} onChange={event=>setMaximumHours(event.target.value)}/></label></>}
      <label>Optional error-free performance bonus reserve per worker (KES)<input min="0" step="1" type="number" value={bonusBudget} onChange={event=>setBonusBudget(event.target.value)}/><small>Only used when approved work receives a 100% no-errors review. This is funded with the listing; quality ratings never reduce agreed pay.</small></label>
      <div className="post-grid"><label>Estimated duration (hours)<input required min="0.25" step="0.25" type="number" value={estimatedHours} onChange={event=>setEstimatedHours(event.target.value)}/></label><label>Currency<select value={jobCurrency} onChange={event=>setJobCurrency(event.target.value)}><option>KES</option></select></label></div>
      <div className="post-funding-breakdown"><b>Funding breakdown</b><div><span>Work budget ({requiredWorkers} workers)</span><strong>{money(perWorkerBudgetMinor*workerCount,jobCurrency)}</strong></div><div><span>Optional bonus reserve ({requiredWorkers} workers)</span><strong>{money(bonusBudgetMinor*workerCount,jobCurrency)}</strong></div><div><span>Total employer budget reserved</span><strong>{money(estimatedBudgetMinor,jobCurrency)}</strong></div><div><span>Estimated DWP platform fee on work earnings</span><strong className="post-fee">− {money(platformFeeMinor,jobCurrency)}</strong></div><hr/><div><span>Estimated net worker earnings at expected duration</span><strong className="post-net">{money(Math.max(0,estimatedGrossMinor-estimatedFeeMinor),jobCurrency)}</strong></div><small>{paymentModel==='hourly'?'Final hourly earnings use eligible hours for each worker and cannot exceed the per-worker funded maximum.':'Fixed worker earnings are settled per worker after approval.'} Bonus payouts use a separate fee policy, currently 0% unless configured by DWP.</small></div>
    </section>
    {jobMode!=='onsite' && <section className="post-form-section"><h3>Tasking workspace settings</h3><div className="post-radio-list"><label><input type="radio" name="tracking-method" checked={trackingMethod==='active_time'} onChange={()=>setTrackingMethod('active_time')}/><span><b>DWP active-time tracker</b><small>Record qualifying task activity. Hourly payment uses verified active hours.</small></span></label><label><input type="radio" name="tracking-method" checked={trackingMethod==='agreed_duration'} onChange={()=>setTrackingMethod('agreed_duration')}/><span><b>Agreed task duration</b><small>Hourly payment uses the estimated agreed duration, capped by maximum payable hours.</small></span></label></div>
      <div className="post-permissions"><b>Clipboard permissions</b><label><input type="checkbox" checked={allowCopy} onChange={event=>setAllowCopy(event.target.checked)}/> Allow workers to copy task content</label><label><input type="checkbox" checked={allowPaste} onChange={event=>setAllowPaste(event.target.checked)}/> Allow workers to paste into response fields</label></div>
    </section>}
    <section className="post-form-section"><h3>Device and equipment requirements</h3><p>Workers declare equipment they have. Every mandatory device and one device from each alternative group is required.</p><div className="device-requirement-list">{deviceOptions.map(item=><label key={item.id}><span>{item.label}</span><select aria-label={`${item.label} requirement`} value={deviceModes[item.id]??'none'} onChange={event=>setDeviceModes(current=>({...current,[item.id]:event.target.value}))}><option value="none">Not required</option><option value="mandatory">Mandatory</option><option value="alternative_1">Alternative group 1</option><option value="alternative_2">Alternative group 2</option><option value="alternative_3">Alternative group 3</option><option value="optional">Optional</option></select></label>)}</div>{['alternative_1','alternative_2','alternative_3'].some(group=>Object.values(deviceModes).filter(value=>value===group).length===1)&&<small className="post-funding-retry">Each alternative group needs at least two devices.</small>}</section>
    <section className="post-form-section"><h3>Work access</h3>{jobMode==='onsite' && <SitePicker token={token!} confirm={confirmSite}/>}<div className="post-grid"><label>Worker access<select disabled={jobMode==='onsite'} value={jobMode==='onsite'?'application':jobAccess} onChange={event=>setJobAccess(event.target.value)}><option value="hybrid">Applications + managed assignment</option><option value="application">Applications</option><option value="managed">Managed assignment</option></select></label><label>Work mode<select value={jobMode} onChange={event=>setJobMode(event.target.value)}><option value="remote">Remote</option><option value="onsite">On-site</option><option value="hybrid">Hybrid</option></select></label></div>
      {paymentMode==='daraja'&&<label>Employer M-Pesa number<input required type="tel" value={fundingPhone} onChange={event=>setFundingPhone(event.target.value)} placeholder="0712345678"/><small>Fund the full budget before DWP admin review.</small></label>}{paymentMode==='mock'&&<p className="optional-note">Mock escrow reserves the full budget. No payment is sent; DWP admin review is next.</p>}{paymentMode==='unknown'&&<p className="optional-note">Checking payment setup. No funding request can be sent until setup is confirmed.</p>}
    </section>
    {pendingFundingListingId.current!==null&&<p className="post-funding-retry">This work post is already saved. Retrying below will reuse its funding record.</p>}
    {!postTermsValid&&<p className="post-funding-retry">Enter positive durations with the estimate no greater than maximum payable hours. KES funding must be at least KES 4 and a whole shilling amount.</p>}
    <button className="primary-button auth-submit" disabled={posting||paymentMode==='unknown'||!postTermsValid}>{posting?(paymentMode==='mock'?'Recording mock escrow…':'Starting funding…'):(pendingFundingListingId.current!==null?'Retry funding for saved work':paymentMode==='mock'?'Reserve mock budget & submit':'Fund & submit for admin review')} <ArrowRight size={16}/></button>
  </form>}
  function signOut(){forgetRoute();history.replaceState(null,'','/');setPostOpen(false);setEmployerMemberships([]);setSelectedOrganizationId('new');const refresh=localStorage.getItem('dwp.refresh');if(refresh)void api('/auth/token/blacklist/',{method:'POST',body:JSON.stringify({refresh})}).catch(()=>undefined);localStorage.removeItem('dwp.access');localStorage.removeItem('dwp.refresh');setToken(null);setUser(null)}
  function openTasking(id:number){navigateRoute('/worker/tasking/'+id)}
  function exitTasking(){navigateRoute('/worker/my-tasks',true);setWorkspaceRefresh(value=>value+1)}
  if(token && !user) return <main className="loading">{authError ? <button onClick={()=>setRetry(v=>v+1)}>{authError} Retry</button> : 'Loading account...'}</main>
  if(user && history.state?.owner && history.state.owner !== user.account_type+':'+user.id) return null
  if(taskingAssignmentId && token && user?.account_type==='worker')return <TaskingWorkspacePage key={taskingAssignmentId} accountId={user.id} assignmentId={taskingAssignmentId} token={token} onExit={exitTasking} onNotice={setNotice}/>
  const hyperlocal = <Hyperlocal employer={user?.account_type==='employer'} onFind={nearby}
    onPost={() => {setJobMode('onsite');setPage('workspace');setPostOpen(true)}}/>
  if(page==='workspace') return token ? <><Workspace hyperlocal={hyperlocal} key={workspaceRefresh} token={token} user={user} initialRole={workspaceRole} onBack={()=>setPage('marketplace')} onPost={()=>workspaceRole==='employer'?setPostOpen(true):setNotice('Sign in with an employer account to post work.')} onLogout={signOut} onOpenTasking={openTasking} onNotice={setNotice}/>{notice&&<div className="toast"><span><Check size={15}/></span>{notice}<button aria-label="Dismiss" onClick={()=>setNotice('')}><X size={15}/></button></div>}{postOpen&&<div className="modal-backdrop" onMouseDown={e=>e.target===e.currentTarget&&setPostOpen(false)}><div className="modal post-modal"><button className="modal-close" aria-label="Close" onClick={()=>setPostOpen(false)}><X/></button><div className="eyebrow dark"><span/> START A PROJECT</div><h2>Post new work</h2><p>{paymentMode==='mock'?'Mock escrow reserves the full budget in the ledger. No payment is sent; DWP admin review is next.':'Fund the full budget first. DWP admin reviews funded work before it appears to workers.'}</p>{postForm()}</div></div>}</> : <div className="workspace-empty"><h2>Sign in to open your workspace</h2><button className="primary-button" onClick={()=>{setPage('marketplace');setAuthMode('login');setAuthRole(null);setAuthOpen(true)}}>Sign in</button></div>;
  return <div className="app-shell">
    <aside className="sidebar"><a className="brand" href="#top" aria-label="DWP Digital Work Platform"><img className="dwp-brand-mark" src="/dwp-mark.png" alt=""/><span className="brand-copy"><b>DWP</b><small>Digital Work Platform</small></span></a>
      <div className="side-label">WORKSPACE</div><nav><a className="nav-item active"><Compass size={18}/>Explore work</a><a className="nav-item" onClick={()=>token?setPage('workspace'):setAuthOpen(true)}><LayoutDashboard size={18}/>My workspace</a><a className="nav-item" onClick={()=>token?setPage('workspace'):setNotice('Sign in to view your earnings.') }><WalletCards size={18}/>Earnings</a></nav>
      <div className="side-label browse-label">BROWSE BY</div><nav>{categories.map(c=><a className={`nav-item small ${category===String(c.id)?'selected':''}`} key={c.id} onClick={()=>setCategory(category===String(c.id)?'all':String(c.id))}><span className="category-dot"/>{c.name}</a>)}</nav>
      <div className="sidebar-spacer"/><div className="help-card"><div className="help-icon"><CircleHelp size={17}/></div><b>Need a hand?</b><p>Get tips to find your next opportunity.</p><a onClick={()=>setNotice('Help center coming soon.')}>Visit help center <ArrowRight size={13}/></a></div>
      <div className="side-user">{user?<><div className="avatar">{(user.display_name||user.username).slice(0,1).toUpperCase()}</div><div className="user-meta"><b>{user.display_name||user.username}</b><span>Member account</span></div><button className="icon-button" aria-label="Sign out" onClick={signOut}><LogOut size={16}/></button></>:<><div className="avatar muted-avatar">?</div><div className="user-meta"><b>Guest explorer</b><span>Sign in to get started</span></div><button className="icon-button" aria-label="Sign in" onClick={()=>setAuthOpen(true)}><ArrowUpRight size={16}/></button></>}</div>
    </aside>
    <main id="top" className="main"><header className="topbar landing-topbar"><a className="landing-brand" href="#top" aria-label="DWP Digital Work Platform"><img className="landing-brand-mark" src="/dwp-mark.png" alt=""/><span>DWP</span></a><ThemeButton save={token ? theme => api('/me/',{method:'PATCH',body:JSON.stringify({preferences:{theme}})},token) : undefined}/><nav className="landing-links"><button onClick={()=>document.getElementById('opportunities')?.scrollIntoView({behavior:'smooth'})}>Find work</button><button onClick={hireFromLanding}>Hire talent</button>{user?<button className="landing-signup" onClick={()=>setPage('workspace')}>My workspace</button>:<><button onClick={()=>{setAuthMode('login');setAuthRole(null);setAuthOpen(true)}}>Log in</button><button className="landing-signup" onClick={()=>{setAuthMode('register');setAuthRole(null);setAuthOpen(true)}}>Sign up</button></>}</nav><button className="mobile-menu icon-button" aria-label="Open menu" aria-expanded={mobileNavOpen} onClick={()=>setMobileNavOpen(!mobileNavOpen)}><Menu/></button></header>
      {mobileNavOpen&&<nav className="mobile-nav-popover"><button onClick={()=>{setPage('marketplace');setMobileNavOpen(false)}}><Compass size={17}/> Explore work</button><button onClick={()=>{setMobileNavOpen(false);if(token)setPage('workspace');else{setAuthMode('login');setAuthOpen(true)}}}><LayoutDashboard size={17}/> My workspace</button></nav>}
      <section className="hero landing-hero"><div className="hero-copy landing-hero-copy"><div className="landing-eyebrow">THE FUTURE OF WORK</div><h1>Work without<br className="desktop-break"/> boundaries.</h1><p>Connect with global opportunities, find skilled talent and get work done seamlessly.</p><div className="landing-hero-actions"><button className="landing-primary" onClick={()=>document.getElementById('opportunities')?.scrollIntoView({behavior:'smooth'})}>Find work</button><button className="landing-secondary" onClick={hireFromLanding}>Post a job</button></div></div><div className="landing-hero-art"><img src="/workplatform-hero.png" alt="A connected network of employers and workers sharing opportunities on a digital platform."/></div></section>
      {hyperlocal}
      <section className="landing-categories" aria-labelledby="landing-category-title"><h2 id="landing-category-title">Explore work categories</h2><div className="landing-category-grid">{landingCategories.map(({name,icon:Icon})=><button key={name} className="landing-category-card" onClick={()=>chooseLandingCategory(name)}><Icon size={19}/><span>{name}</span></button>)}</div></section>
      <section className="stats-row"><div><span className="stat-icon peach"><BriefcaseBusiness size={17}/></span><span><b>{listings.length || '—'}</b><small>Open opportunities</small></span></div><div><span className="stat-icon mint"><Globe2 size={17}/></span><span><b>Work, everywhere</b><small>Local and remote roles</small></span></div><div><span className="stat-icon lavender"><ShieldCheck size={17}/></span><span><b>Work with confidence</b><small>Clear terms, tracked progress</small></span></div><button className="stats-link" onClick={()=>setNotice('Every opportunity has clear terms, progress history, and a review trail.')}>How it works <ArrowUpRight size={15}/></button></section>
      <section className="ecosystem-section" aria-labelledby="ecosystem-title"><div className="ecosystem-copy"><div className="eyebrow dark"><span/> ONE PLATFORM · THREE SIDES</div><h2 id="ecosystem-title">Work moves better<br/><em>when we connect.</em></h2><p>Digital Work Platform brings employers, work coordination and workers into one shared flow.</p><div className="ecosystem-steps"><div><span>01</span><b>Employers post</b><small>Define work, budgets and deadlines.</small></div><div><span>02</span><b>DWP coordinates</b><small>Match, assign, review and track the work.</small></div><div><span>03</span><b>Workers deliver</b><small>Complete tasks, submit results and earn.</small></div></div></div><div className="ecosystem-visual"><img src="/dwp-ecosystem.png" alt="Digital Work Platform connects employers who post work with workers who discover tasks, complete work and earn." loading="lazy"/><span className="graphic-caption">The work ecosystem · Digital Work Platform</span></div></section>      <section id="opportunities" className="opportunities"><div className="section-heading"><div><div className="eyebrow dark"><span/> MADE FOR YOUR NEXT MOVE</div><h2>Find your kind of work<span>.</span></h2><p>Good opportunities are out there. Let’s find the one that fits.</p></div><button className="view-all" onClick={()=>{setCategory('all');setMode('all');setQuery('')}}>View all work <ArrowRight size={15}/></button></div>
        <div className="search-row"><label className="search-box"><Search size={18}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Role, skill, or company"/><kbd>⌘ K</kbd></label><button className="filter-button" onClick={()=>mode==='remote'&&user?.account_type==='worker'?void nearby():setMode(mode==='all'?'remote':mode==='hybrid'?'all':'hybrid')}><SlidersHorizontal size={16}/> {mode==='all'?'Filters':mode==='remote'?'Remote':mode==='onsite'?'On-site':'Hybrid'} <span className="filter-count">{(category!=='all'?1:0)+(mode!=='all'?1:0)}</span></button></div>
        <div className="category-tabs"><button className={category==='all'?'tab active-tab':'tab'} onClick={()=>setCategory('all')}>All opportunities</button>{categories.map(c=><button key={c.id} className={category===String(c.id)?'tab active-tab':'tab'} onClick={()=>setCategory(String(c.id))}>{c.name}</button>)}</div>
        <div className="results-line">{user?.account_type==='worker' && <button onClick={nearby} disabled={locating}>On-site within 500 m</button>}<span><b>{visible.length}</b> opportunities to explore</span><button onClick={()=>mode==='remote'&&user?.account_type==='worker'?void nearby():setMode(mode==='all'?'remote':mode==='hybrid'?'all':'hybrid')}><Filter size={14}/>{mode==='all'?'All work modes':mode==='remote'?'Remote only':mode==='onsite'?'On-site only':'Hybrid only'}<ChevronDown size={14}/></button></div>
        {locating?<div role="status" className="loading">Finding nearby jobs...</div>:mode==='onsite' && nearbyError?<div role="alert" className="empty-state"><h3>Location unavailable</h3><p>{nearbyError}</p><button className="text-button" onClick={nearby}>Try again</button></div>:loading?<div className="loading"><span className="spinner"/>Finding good work for you…</div>:visible.length===0?<div className="empty-state"><span><Search/></span>{mode==='onsite'?<><h3>No matching jobs within 500 m</h3><p>Only open, funded and approved on-site jobs appear here.</p></>:<><h3>No opportunities found yet</h3><p>Try another search or check back soon as new work is posted.</p></>}<button className="text-button" onClick={()=>{setQuery('');setCategory('all');setMode('all')}}>Clear filters</button></div>:<div className="listing-grid">{visible.map((item,i)=><article className="listing-card" key={item.id} style={{animationDelay:`${i*60}ms`}}><div className="listing-top"><span className={`work-type type-${item.work_mode}`}>{item.work_mode==='remote'?'↗ Remote':item.work_mode==='onsite'?'⌖ On-site':'◉ Hybrid'}</span><button className="bookmark" aria-label="Save opportunity" onClick={()=>setNotice('Sign in to save opportunities.')}><Plus size={17}/></button></div><div className="company-line"><div className={`company-mark mark-${i%4}`}>{item.organization_name.slice(0,1).toUpperCase()}</div><span>{item.organization_name}</span><span className="verified"><ShieldCheck size={14}/></span></div><h3>{item.title}</h3><p className="listing-summary">{item.description}</p><div className="listing-meta"><span><Clock3 size={14}/>{item.deadline?`Due ${new Date(item.deadline).toLocaleDateString()}`:'Flexible deadline'}</span><span>{item.required_workers} worker{item.required_workers===1?'':'s'} · {item.max_applicants===null?'No applicant cap':`${item.remaining_applicant_slots??0} slots left`}</span></div><div className="listing-bottom"><div><b>{listingPay(item)}</b><small>{item.payment_model==='hourly'?'per worker · maximum funded budget':'fixed price per worker'}</small></div><button className="card-arrow" aria-label={`View ${item.title}`} onClick={()=>{setWorkerDeviceSelection([]);setSelected(item)}}><ArrowUpRight size={17}/></button></div></article>)}</div>}
      </section>
      <section className="cta-band"><div className="cta-mark"><Sparkles size={22}/></div><div><span>FOR EMPLOYERS & ORGANIZATIONS</span><h2>Have work that matters?</h2><p>Meet the people who can move it forward.</p></div><button onClick={()=>user?setPostOpen(true):(setAuthMode('register'),setAuthOpen(true))}>Find your people <ArrowRight size={16}/></button><div className="cta-ornament">✳</div></section>
      <footer><a className="brand footer-brand" aria-label="DWP Digital Work Platform"><img className="dwp-brand-mark" src="/dwp-mark.png" alt=""/><span className="brand-copy"><b>DWP</b><small>Digital Work Platform</small></span></a><span>Work with purpose. Grow with people.</span><div><a onClick={()=>setNotice('Developer API documentation is available at /api/docs/.')}>Developers</a><a onClick={()=>setNotice('Help center coming soon.')}>Support</a><a>Privacy</a></div><small>© 2025 Digital Work Platform</small></footer>
    </main>
    {notice&&<div className="toast"><span><Check size={15}/></span>{notice}<button aria-label="Dismiss" onClick={()=>setNotice('')}><X size={15}/></button></div>}
    {authOpen&&<div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget){setAuthOpen(false);setAuthRole(null)}}}><div className="modal auth-modal auth-role-modal"><button className="modal-close" aria-label="Close" onClick={()=>{setAuthOpen(false);setAuthRole(null)}}><X/></button><div className="modal-brand"><img className="dwp-brand-mark" src="/dwp-mark.png" alt=""/><span><b>DWP</b><small>Digital Work Platform</small></span></div><div className="auth-mode-tabs"><button className={authMode==='login'?'active':''} onClick={()=>{setAuthMode('login');setAuthRole(null)}}>Log in</button><button className={authMode==='register'?'active':''} onClick={()=>{setAuthMode('register');setAuthRole(null)}}>Sign up</button></div><div className="eyebrow dark"><span/> YOUR NEXT CHAPTER</div><h2>{authMode==='login'?'Welcome back!':'Join us today'}</h2><p>{authRole ? (authMode==='login'?'Log in':'Register')+` as ${authRole==='worker'?'Jobseeker / Worker':'Employer'}.` : authMode==='login'?'Choose how you want to log in.':'Choose your account type.'}</p>{!authRole ? <div className="auth-role-options"><button onClick={()=>setAuthRole('worker')}><span><UserRound/></span><b>{authMode==='login'?'Log in':'Register'} as Jobseeker / Worker</b><small>Find opportunities, complete tasks and earn money.</small><ArrowRight/></button><button onClick={()=>setAuthRole('employer')}><span><Building2/></span><b>{authMode==='login'?'Log in':'Register'} as Employer</b><small>Hire skilled talent, publish jobs and manage your workforce.</small><ArrowRight/></button></div> : <><button className="auth-role-back" onClick={()=>setAuthRole(null)}>‹ Choose a different account type</button><form onSubmit={authenticate}>{authMode==='register'&&<label>Your name<input required value={username} onChange={e=>setUsername(e.target.value)} placeholder="How should we call you?"/></label>}<label>{authMode==='login'?'Email or username':'Email address'}<input required type={authMode==='login'?'text':'email'} value={email} onChange={e=>setEmail(e.target.value)} placeholder={authMode==='login'?'you@example.com or username':'you@example.com'}/></label><label>Password<input required minLength={10} type="password" value={password} onChange={e=>setPassword(e.target.value)} placeholder="At least 10 characters"/></label><button className="primary-button auth-submit" disabled={authBusy}>{authBusy?'Please wait…':authMode==='login'?'Log in':'Create account'} <ArrowRight size={16}/></button></form></>}<div className="auth-legal">By continuing, you agree to our <u>Terms</u> and <u>Privacy Policy</u>.</div></div></div>}
    {selected&&<div className="modal-backdrop" onMouseDown={e=>e.target===e.currentTarget&&setSelected(null)}><div className="modal detail-modal"><button className="modal-close" aria-label="Close" onClick={()=>setSelected(null)}><X/></button><span className="work-type type-remote">{selected.work_mode==='remote'?'↗ Remote':selected.work_mode}</span><div className="company-line detail-company"><div className="company-mark mark-1">{selected.organization_name.slice(0,1).toUpperCase()}</div><span>{selected.organization_name}</span><span className="verified"><ShieldCheck size={14}/></span></div><h2>{selected.title}</h2><div className="detail-pay"><b>{listingPay(selected)}</b><span>{selected.payment_model==='hourly'?'hourly rate · per-worker funded cap':'fixed price per worker'}</span></div><div className="detail-info">{selected.distance_band_m && <span>Within {selected.distance_band_m} m / about {Math.ceil(selected.distance_band_m/75)} min walking (straight-line estimate)</span>}{selected.location&&<span><Globe2 size={15}/>{selected.location}</span>}<span><Clock3 size={15}/>{selected.deadline?new Date(selected.deadline).toLocaleDateString():'Flexible deadline'}</span><span><BriefcaseBusiness size={15}/>{selected.required_workers} worker{selected.required_workers===1?'':'s'} requested</span><span>{selected.application_count} / {selected.max_applicants??'∞'} applications</span></div><h4>About this opportunity</h4><p className="detail-copy">{selected.description}</p>{selected.requirements&&<><h4>What you’ll bring</h4><p className="detail-copy">{selected.requirements}</p></>}{deviceRequirementSummary(selected.device_requirements).length>0&&<section className="worker-device-check"><h4>Device compatibility</h4><p>Declare the equipment you have. Device ownership is not automatically detected.</p>{deviceOptions.map(device=><label key={device.id}><input type="checkbox" checked={workerDeviceSelection.includes(device.id)} onChange={event=>setWorkerDeviceSelection(current=>event.target.checked?[...current,device.id]:current.filter(id=>id!==device.id))}/>{device.label}{normalizeDeviceRequirements(selected.device_requirements).mandatory.includes(device.id)&&<b>Required</b>}</label>)}{deviceRequirementSummary(selected.device_requirements).map(requirement=><small key={requirement}>{requirement}</small>)}<div className={meetsDeviceRequirements(selected.device_requirements,workerDeviceSelection)?'device-eligibility-ok':'device-eligibility-missing'}>{meetsDeviceRequirements(selected.device_requirements,workerDeviceSelection)?'Your selected equipment meets these requirements.':'Select all mandatory devices and one item from each alternative group to apply.'}</div></section>}<div className="detail-actions"><button className="primary-button" disabled={appliedListingIds.includes(selected.id)||selected.remaining_applicant_slots===0} onClick={()=>apply(selected)}>{selected.access_mode==='managed'?'View assignment':appliedListingIds.includes(selected.id)?'Applied':selected.remaining_applicant_slots===0?'Applications full':'Apply for this work'} <ArrowRight size={16}/></button><button className="secondary-button" onClick={()=>setNotice('Sign in to save opportunities.')}>Save for later <Plus size={15}/></button></div></div></div>}
    {postOpen&&<div className="modal-backdrop" onMouseDown={e=>e.target===e.currentTarget&&setPostOpen(false)}><div className="modal post-modal"><button className="modal-close" aria-label="Close" onClick={()=>setPostOpen(false)}><X/></button><div className="eyebrow dark"><span/> EMPLOYER WORKSPACE</div><h2>Post an opportunity</h2><p>Set clear terms so the right people can find your work.</p>{postForm()}</div></div>}
  </div>;
}
export default App;
