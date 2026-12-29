/// <reference types="google.maps" />
import {useEffect,useRef,useState} from 'react'
import {authorizedFetch} from './authorizedFetch'
import {currentLocation} from './location'

type Point = {latitude:number; longitude:number}
export type Site = Point & {address:string; building:string; instructions:string; location:string}
type Place = {formattedAddress:string;displayName:{text:string};location:Point}
type Route = {distanceMeters:number;duration:string;polyline?:{encodedPolyline:string};warnings?:string[]}
const key = import.meta.env.VITE_GOOGLE_MAPS_KEY
let ready:Promise<void>|undefined
function loadMaps(){
  return ready ??= new Promise<void>((resolve,reject)=>{
    const script=document.createElement('script')
    script.src='https://maps.googleapis.com/maps/api/js?libraries=geometry&key='+encodeURIComponent(key)
    script.onload=()=>resolve()
    script.onerror=()=>reject(new Error('Maps unavailable'))
    document.head.append(script)
  })
}
async function call<T>(token:string,path:string,body:object):Promise<T>{
  const response=await authorizedFetch(path,token,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  const data=await response.json()
  if(!response.ok)throw new Error(data.detail || data[0] || 'Location service unavailable')
  return data
}
function SiteMap({point,line,move}:{point:Point;line?:string;move?:(p:Point)=>void}){
  const ref=useRef<HTMLDivElement>(null)
  const [failed,fail]=useState(false)
  useEffect(()=>{
    if(!key)return
    let active=true
    loadMaps().then(()=>{
      if(!active || !ref.current)return
      const center={lat:point.latitude,lng:point.longitude}
      const map=new google.maps.Map(ref.current,{center,zoom:17,streetViewControl:false,mapTypeControl:false})
      const marker=new google.maps.Marker({position:center,map,draggable:!!move})
      if(move)marker.addListener('dragend',()=>{const p=marker.getPosition();if(p)move({latitude:p.lat(),longitude:p.lng()})})
      if(line){
        const path=google.maps.geometry.encoding.decodePath(line)
        new google.maps.Polyline({path,map,strokeColor:'#2563eb',strokeWeight:6})
        const bounds=new google.maps.LatLngBounds()
        path.forEach(p=>bounds.extend(p))
        map.fitBounds(bounds,32)
      }
    }).catch(()=>fail(true))
    return ()=>{active=false}
  },[point.latitude,point.longitude,line])
  return !key||failed?<p>Map unavailable. Verify the coordinates in Google Maps.</p>:<div ref={ref} style={{height:265,width:'100%',borderRadius:12}}/>
}
export function SitePicker({token,confirm}:{token:string;confirm:(site:Site|null)=>void}){
  const [site,set]=useState<Site|null>(null)
  const [query,search]=useState('')
  const [places,show]=useState<Place[]>([])
  const [error,message]=useState('')
  const [checked,check]=useState(false)
  const version=useRef(0)
  function update(p:Point,address='',building=''){
    version.current++
    confirm(null);check(false);message('')
    set({latitude:p.latitude,longitude:p.longitude,address,building,location:'',instructions:''})
  }
  function locate(){
    const id=++version.current
    message('Locating...')
    currentLocation().then(p=>{if(id===version.current)update(p)}).catch(e=>{if(id===version.current)message(e.message)})
  }
  useEffect(()=>{confirm(null);locate();return ()=>{version.current++;confirm(null)}},[])
  return <div className="post-grid">
    <label>Search address or building<input value={query} onChange={e=>search(e.target.value)}/></label>
    <button type="button" onClick={async()=>{
      try{message('Searching...');const data=await call<{places:Place[]}>(token,'/locations/search/',{query})
        show(data.places);message(data.places.length?'':'No places found')}
      catch(e){message((e as Error).message)}
    }}>Search Google Maps</button>
    {places.map((p,i)=><button type="button" key={i} onClick={()=>{show([]);update(p.location,p.formattedAddress,p.displayName.text)}}>{p.displayName.text} {p.formattedAddress}</button>)}
    <button type="button" onClick={locate}>Use current location</button><p role="status">{error}</p>
    {site && <>
      <div style={{gridColumn:'1/-1'}}><SiteMap point={site} move={update}/>
      <a target="_blank" rel="noreferrer" href={'https://www.google.com/maps/search/?api=1&query='+site.latitude+','+site.longitude}>{site.latitude}, {site.longitude}</a></div>
      <button type="button" onClick={async()=>{
        const id=++version.current
        try {
          const data=await call<{address:string}>(token,'/locations/reverse/',site)
          if(id===version.current && data.address){set({...site,address:data.address});confirm(null);check(false)}
          else if(!data.address)message('No address found. Enter it manually.')
        }catch(e){message((e as Error).message)}
      }}>Look up pin address</button>
      {(['location','address','building','instructions'] as const).map(k=><label key={k}>{k==='location'?'Public area only':k}
        <input value={site[k]} maxLength={k==='instructions'?800:k==='address'?400:180} onChange={e=>{version.current++;set({...site,[k]:e.target.value});check(false);confirm(null)}}/></label>)}
      <label><input type="checkbox" required checked={checked} onChange={e=>{check(e.target.checked);confirm(e.target.checked?site:null)}}/> Confirm actual worksite</label>
    </>}
  </div>
}
const modes={DRIVE:'driving',WALK:'walking',TWO_WHEELER:'two-wheeler',BICYCLE:'bicycling',TRANSIT:'transit'}
export function Travel({token,id,site,state}:{token:string;id:number;site:Site;state:string}){
  const [routes,set]=useState<Record<string,Route>>({})
  const [mode,select]=useState('')
  const [msg,message]=useState('')
  const [busy,lock]=useState(false)
  const [origin,start]=useState<Point>()
  const route=routes[mode]
  const address=[site.building,site.address].filter(Boolean).join(', ') || site.latitude+','+site.longitude
  const url='https://www.google.com/maps/dir/?api=1&destination='+site.latitude+','+site.longitude+
    (mode?'&travelmode='+modes[mode as keyof typeof modes]:'')
  async function directions(){
    lock(true);message('Finding routes...');set({});select('')
    try{
      const p=await currentLocation()
      start(p)
      const found:Record<string,Route>={}
      await Promise.allSettled(Object.keys(modes).map(async m=>{
        found[m]=await call<Route>(token,'/locations/route/',{...p,assignment:id,mode:m})
      }))
      const first=Object.keys(modes).find(k=>found[k])
      set(found);select(first||'');message(first?'':'No routes available. Open Google Maps for directions.')
    }catch(e){message((e as Error).message)}finally{lock(false)}
  }
  async function status(action:string){
    lock(true)
    try{
      await call(token,'/assignments/'+id+'/attendance/',{action,...(action==='arrive'?await currentLocation():{})})
      message(action==='arrive'?'Arrival confirmed':'Employer notified')
      window.dispatchEvent(new Event('dwp-work-change'))
    }catch(e){message((e as Error).message)}finally{lock(false)}
  }
  return <section><h3>Worksite</h3><p>{address} {site.instructions}</p><SiteMap point={site} line={route?.polyline?.encodedPolyline}/>
    <button disabled={busy} onClick={directions}>{origin?'Refresh Current Location / Recalculate Route':'Get Directions'}</button>
    {Object.keys(routes).map(m=><button key={m} aria-pressed={mode===m} onClick={()=>select(m)}>{modes[m as keyof typeof modes]} {Math.ceil(parseFloat(routes[m].duration)/60)} min</button>)}
    {route && <p>{route.distanceMeters} m / {Math.ceil(parseFloat(route.duration)/60)} min {route.warnings?.join(' ')}</p>}
    <a href={url} target="_blank" rel="noreferrer">Open in Google Maps</a>
    <button onClick={()=>navigator.clipboard.writeText(address).then(()=>message('Address copied')).catch(()=>message('Select the address to copy it.'))}>Copy Worksite Address</button>
    {state==='assigned' && <button disabled={busy} onClick={()=>void status('travel')}>En Route</button>}
    <a href={url+'&dir_action=navigate'} target="_blank" rel="noreferrer">Start Navigation</a>
    {['assigned','en_route'].includes(state) && <button disabled={busy} onClick={()=>void status('arrive')}>Confirm Arrival</button>}
    <p role="status">{msg||state.replace(/_/g,' ')}</p></section>
}
