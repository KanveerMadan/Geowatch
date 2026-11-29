import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { useReducedMotion } from 'motion/react'
import { GlobeHemisphereEast, ArrowDown, SpeakerHigh, SpeakerSlash, X, Crosshair } from '@phosphor-icons/react'
import { credits, floods, scenes, hotspots } from './content.js'
import { boxAround } from '../lib/geo.js'
import { LandPanel, LandDetail, WaterPanel, ChangePanel, PlaceSearch } from './Panels.jsx'
import './orbit.css'

const OrbitCanvas=lazy(()=>import('./OrbitCanvas.jsx'))
const sceneFromHash=()=>Math.max(0,scenes.findIndex(s=>s.hash===location.hash.slice(1)))
const bounded=n=>Math.max(0,Math.min(scenes.length-1,n))
const settings={selected:0,hotspot:0,split:0,start:2021,end:2026,focus:-1,green:false,buildings:false,detail:false,place:null}
function remembered(){try{return localStorage.getItem('geowatch-skip')==='1'}catch{return false}}
function remember(value){try{localStorage.setItem('geowatch-skip',value?'1':'0')}catch{/* Private storage may be disabled. */}}
function explorer(place){
  if(!place)return '/app'
  const lat=Math.max(-89.98,Math.min(89.98,place.lat))
  const box=boxAround(lat,place.lon,1).map((v,i)=>Math.max(i%2?-90:-180,Math.min(i%2?90:180,v)))
  return '/app?'+new URLSearchParams({bbox:box.map(n=>n.toFixed(5)).join(',')})
}
function UTC(){
  const [now,set]=useState(()=>new Date())
  useEffect(()=>{const timer=setInterval(()=>set(new Date()),1000);return ()=>clearInterval(timer)},[])
  return <time dateTime={now.toISOString()}>{now.toISOString().slice(11,19)} UTC</time>
}
function Credits({close}){
  const dialog=useRef(null)
  useEffect(()=>{const el=dialog.current;el.showModal();return ()=>el.close()},[])
  return <dialog className="orb-credits" ref={dialog} onCancel={close} onClick={e=>{if(e.target===dialog.current)close()}}>
    <div><button className="orb-close" aria-label="Close credits" onClick={close}><X/></button><h2>Credits</h2>
    {credits.map(([title,body,url])=><section key={title}><h3>{title}</h3><p>{body} {url && <a href={url} target="_blank" rel="noreferrer">Source</a>}</p></section>)}</div></dialog>
}
export default function Landing(){
  const [scene,setScene]=useState(sceneFromHash),[opts,setOpts]=useState(settings),[ready,setReady]=useState(false),[failed,setFailed]=useState(false)
  const [dive,setDive]=useState(false),[creditsOpen,setCredits]=useState(false),[sound,setSound]=useState(false),[skip,setSkip]=useState(remembered)
  const reduced=!!useReducedMotion(),dialogTrigger=useRef(null),audio=useRef(null),locked=useRef(0),touch=useRef(null),diveTimer=useRef(null)
  const onReady=useCallback(()=>setReady(true),[])
  const fail=useCallback(()=>{setFailed(true);setReady(true)},[])
  const update=useCallback(changes=>setOpts(old=>({...old,...changes})),[])
  const ui={...opts,scene,dive,reduced}
  useEffect(()=>{
    const before=document.title
    document.title='GeoWatch — Orbit'
    return ()=>{document.title=before;audio.current?.close();clearTimeout(diveTimer.current)}
  },[])
  const navigate=useCallback((n,history=true)=>{
    if(dive)return
    const next=bounded(n)
    if(next===scene)return
    locked.current=performance.now()+(reduced?260:1570)
    setScene(next)
    if(history)window.history.pushState(null,'','#'+scenes[next].hash)
    if(audio.current){
      const a=audio.current,osc=a.createOscillator(),gain=a.createGain()
      osc.type='sine';osc.frequency.setValueAtTime(133,a.currentTime);osc.frequency.exponentialRampToValueAtTime(44,a.currentTime+1.1)
      gain.gain.setValueAtTime(.001,a.currentTime);gain.gain.exponentialRampToValueAtTime(.04,a.currentTime+.17);gain.gain.exponentialRampToValueAtTime(.001,a.currentTime+1.12)
      osc.connect(gain).connect(a.destination);osc.start();osc.stop(a.currentTime+1.2)
    }
  },[scene,dive,reduced])
  const enter=useCallback(()=>{
    if(dive)return
    setDive(true);diveTimer.current=setTimeout(()=>{
      try{sessionStorage.setItem('orbit-handoff',String(Date.now()))}catch{/* Storage is optional. */}
      location.assign(explorer(opts.place))
    },reduced?240:1330)
  },[opts.place,dive,reduced])
  function skipIntro(){remember(true);location.assign('/app')}
  async function toggleSound(){
    if(audio.current){await audio.current.close();audio.current=null;setSound(false);return}
    const Audio=window.AudioContext || window.webkitAudioContext
    if(!Audio)return
    const a=new Audio();await a.resume();const osc=a.createOscillator(), gain=a.createGain()
    osc.frequency.value=54;gain.gain.value=.014;osc.connect(gain).connect(a.destination);osc.start()
    audio.current=a;setSound(true)
  }
  useEffect(()=>{
    // Treat a burst of wheel events as one gesture, even when momentum outlasts the flight.
    let total=0,last=0,used=false
    const wheel=e=>{
      if(creditsOpen || dive || e.ctrlKey)return
      const el=e.target instanceof Element?e.target:null
      const scroll=el?.closest('[data-orbit-scroll]')
      if(scroll && scroll.scrollHeight>scroll.clientHeight+2 && ((e.deltaY>0 && scroll.scrollTop+scroll.clientHeight<scroll.scrollHeight-2)||(e.deltaY<0 && scroll.scrollTop>1)))return
      if(Math.abs(e.deltaX)>Math.abs(e.deltaY))return
      e.preventDefault()
      const now=performance.now()
      if(now-last>190){total=0;used=false}
      last=now
      if(now<locked.current){used=true;return}
      total+=e.deltaY*(e.deltaMode===1?16:1)
      if(!used && Math.abs(total)>24){used=true;navigate(scene+Math.sign(total))}
    }
    const key=e=>{
      if(creditsOpen || dive || e.metaKey || e.ctrlKey || e.altKey)return
      if(e.key==='Escape'){skipIntro();return}
      if(e.target.closest?.('input,select,textarea') || (e.key===' ' && e.target.closest?.('button,a')))return
      const dir=['ArrowDown','ArrowRight','PageDown',' '].includes(e.key)?1:['ArrowUp','ArrowLeft','PageUp'].includes(e.key)?-1:0
      if(dir){e.preventDefault();if(!e.repeat && performance.now()>locked.current)navigate(scene+(e.shiftKey?-dir:dir))}
    }
    const hash=()=>navigate(sceneFromHash(),false)
    window.addEventListener('wheel',wheel,{passive:false});window.addEventListener('keydown',key);window.addEventListener('hashchange',hash)
    return ()=>{window.removeEventListener('wheel',wheel);window.removeEventListener('keydown',key);window.removeEventListener('hashchange',hash)}
  },[scene,navigate,creditsOpen,dive])
  useEffect(()=>{
    if(scene!==1 || reduced)return
    const timer=setTimeout(()=>update({detail:true}),3700)
    return ()=>clearTimeout(timer)
  },[scene,reduced,update])
  const descriptor=scenes[scene],f=floods[opts.selected]
  return <main className={'orbit scene-'+descriptor.hash+(dive?' diving':'')+(failed?' static':'')} data-scene={descriptor.hash}
    onTouchStart={e=>{touch.current=[e.touches[0].clientX,e.touches[0].clientY,e.target.closest('[data-orbit-scroll]')?.scrollTop]}}
    onTouchEnd={e=>{if(!touch.current || dive || creditsOpen || e.target.closest('input,select'))return
      const [x,y,scrollTop]=touch.current,el=e.target.closest('[data-orbit-scroll]')
      touch.current=null
      if(el && Math.abs(el.scrollTop-scrollTop)>4)return
      const dy=y-e.changedTouches[0].clientY
      if(Math.abs(dy)>46 && Math.abs(dy)>Math.abs(x-e.changedTouches[0].clientX)*1.25 && performance.now()>locked.current)navigate(scene+Math.sign(dy))
    }}>
    <div className="orb-space" aria-hidden="true">
      {(failed || !ready) && <picture className="orb-poster"><source media="(max-width:720px)" srcSet={'/landing/phone-'+descriptor.hash+'.webp'}/><img alt="" src={'/landing/still-'+descriptor.hash+'.webp'}/></picture>}
      {!failed && <Suspense fallback={null}><OrbitCanvas ui={ui} ready={onReady} fail={fail}/></Suspense>}
    </div>
    <header className="orb-header"><button className="orb-brand" aria-label="Replay Orbit from Earth" onClick={()=>{remember(false);setSkip(false);navigate(0)}}><GlobeHemisphereEast weight="thin"/><b>ORBIT</b><span>by GeoWatch</span></button>
      <div><button className="orb-skip" onClick={skipIntro}>{skip?'Open explorer':'Skip intro'}</button><button className="orb-primary" onClick={()=>scene===4?enter():navigate(4)}>Start analysis</button></div></header>
    {!ready && <div className="orb-loader" role="status" aria-label="Loading orbital view"><i/></div>}
    <div key={scene} className="orb-copy" data-orbit-scroll={scene>0?'':undefined}>
      <div className="orb-kicker"><i/>{['EARTH OBSERVATION','LAND COVER','HYDROLOGY','SURFACE HISTORY','MAP EXPLORER'][scene]}</div>
      <h1>{descriptor.title}</h1>{descriptor.line && <p className="orb-intro">{descriptor.line}</p>}
      {scene===0 && <button className="orb-enter" onClick={()=>navigate(1)}>Enter orbit <ArrowDown size={19}/></button>}
      {scene===1 && <LandPanel ui={ui} update={update}/>}
      {scene===2 && <WaterPanel ui={ui} update={update}/>}
      {scene===3 && <ChangePanel ui={ui} update={update}/>}
      {scene===4 && <><PlaceSearch choose={place=>update({place})}/><button className="orb-enter" onClick={enter}><Crosshair size={19}/> Start analysis</button></>}
    </div>
    {scene===1 && opts.detail && <LandDetail ui={ui}/>}
    {scene===2 && <div className="orb-location" aria-live="polite"><i/>{f[2]} <b>{f[3]}</b></div>}
    {scene===3 && <label className="orb-wipe">{hotspots[opts.hotspot][0]} <span>Before / after</span><input aria-label="Before and after wipe" type="range" min="-1" max="1" step=".01" value={opts.split} onChange={e=>update({split:+e.target.value})}/></label>}
    <nav className="orb-rail" aria-label="Orbit scenes">{scenes.map((s,i)=><button key={s.hash} aria-label={s.name} aria-current={i===scene?'step':undefined} onClick={()=>navigate(i)}><span>{s.name}</span><i/></button>)}</nav>
    <footer className="orb-footer"><div><span className="orb-live"/> <UTC/></div>
      {scene<4 && <button className="orb-cue" onClick={()=>navigate(scene+1)}><ArrowDown size={15}/><span className="desktop-cue">{scene===0?'Scroll to enter orbit':'Scroll to continue'}</span><span className="phone-cue">Swipe to continue</span></button>}
      <div><button className="orb-audio" aria-label={sound?'Mute sound':'Enable ambient sound'} aria-pressed={sound} onClick={toggleSound}>{sound?<SpeakerHigh/>:<SpeakerSlash/>}</button><button ref={dialogTrigger} onClick={()=>setCredits(true)}>Credits</button></div></footer>
    {creditsOpen && <Credits close={()=>{setCredits(false);dialogTrigger.current?.focus()}}/>}
    {dive && <div className="orb-haze" aria-label="Entering the explorer"/>}
  </main>
}
