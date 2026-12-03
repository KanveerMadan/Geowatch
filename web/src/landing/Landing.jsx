import {lazy,Suspense,useCallback,useEffect,useRef,useState} from 'react'
import {useReducedMotion} from 'motion/react'
import {ArrowDown,GlobeHemisphereEast,SpeakerHigh,SpeakerSlash,X} from '@phosphor-icons/react'
import {classes,credits,floods,scenes,transitions} from './content.js'
import './orbit.css'

const Space=lazy(()=>import('./OrbitCanvas.jsx'))
const Explorer=lazy(()=>import('../App.jsx'))
const hashScene=()=>Math.max(0,scenes.findIndex(s=>s.hash===location.hash.slice(1)))
const clamp=n=>Math.min(4,Math.max(0,n))
function isReturning(){try{return localStorage.getItem('geowatch-skip')==='1'}catch{return false}}
function Credits({close}){
  const ref=useRef(null)
  useEffect(()=>{const d=ref.current;d.showModal();return ()=>d.close()},[])
  return <dialog ref={ref} className="orb-credits" onCancel={close}><button aria-label="Close credits" onClick={close}><X/></button>
    <h2>Credits</h2>{credits.map(([name,body,url])=><section key={name}><h3>{name}</h3><p>{body} {url&&<a href={url} target="_blank" rel="noreferrer">Source</a>}</p></section>)}</dialog>
}

function Land({active,select}){
  return <div className="orb-classes" aria-label="Surface classes">{classes.map(([name,col],i)=><button key={name} aria-pressed={active===i}
    onPointerEnter={e=>{if(e.pointerType==='mouse')select(i)}} onPointerLeave={e=>{if(e.pointerType==='mouse')select(-1)}}
    onFocus={()=>select(i)} onBlur={()=>select(-1)} onClick={()=>select(i)}><i style={{background:col}}/>{name}</button>)}</div>
}
function Water({active,select}){
  return <><div className="orb-types" aria-label="Water phenomena">{floods.map(([name],i)=><button key={name} aria-pressed={i===active}
    onFocus={()=>select(i)} onPointerEnter={e=>{if(e.pointerType==='mouse')select(i)}} onClick={()=>select(i)}>{name}</button>)}</div>
    <p className="orb-phenomenon" aria-live="polite">{floods[active][1]}</p></>
}
function GlobeControls({turn,reset}){
  return <div className="orb-globe-controls" aria-label="Globe controls">
    <span>Drag the globe to explore</span>
    <button type="button" onClick={()=>turn(-1)}>Turn left</button>
    <button type="button" onClick={reset}>Reset view</button>
    <button type="button" onClick={()=>turn(1)}>Turn right</button>
  </div>
}

export default function Landing(){
  const first=useRef(hashScene())
  const travel=useRef({position:Math.min(first.current,3.5),target:first.current,speed:0})
  const [scene,setScene]=useState(Math.min(3,first.current)),[land,setLand]=useState(-1),[flood,setFlood]=useState(0),[wipe,setWipe]=useState(null),[changeFocus,setChangeFocus]=useState(false)
  const [ready,setReady]=useState(false),[failed,setFailed]=useState(false),[creditsOpen,setCredits]=useState(false)
  const [sound,setSound]=useState(false),[returning,setReturning]=useState(isReturning)
  const [handoff,setHandoff]=useState('orbit')
  const reduced=!!useReducedMotion(),audio=useRef(null),finger=useRef(null),root=useRef(null)
  const orbit=useRef({rotations:Array.from({length:4},()=>({yaw:0,pitch:0})),dragging:false,lastInteraction:0})
  const readyFn=useCallback(()=>setReady(true),[])
  const fail=useCallback(()=>{setFailed(true);setReady(true)},[])
  const aim=useCallback(n=>{travel.current.target=clamp(n)},[])
  const beginMap=useCallback(()=>{
    if(location.pathname!=='/app')history.pushState(null,'','/app')
    setHandoff('loading')
  },[])
  useEffect(()=>{
    document.title=handoff==='app'?'GeoWatch':'GeoWatch — Orbit'
    return ()=>{document.title='GeoWatch'}
  },[handoff])
  useEffect(()=>()=>{audio.current?.close()},[])
  useEffect(()=>{
    if(handoff!=='orbit')return
    let frame,last=performance.now(),previousScene=Math.min(3,Math.round(travel.current.position))
    function tick(now){
      const dt=Math.min(.075,(now-last)/1000);last=now
      const a=travel.current,diff=a.target-a.position
      const next=a.position+Math.sign(diff)*Math.min(Math.abs(diff)*(1-Math.exp(-dt*(reduced?5.5:4.4))),dt*(reduced?1.4:1.05))
      a.speed=(next-a.position)/Math.max(.001,dt);a.position=next
      root.current?.style.setProperty('--travel-blur',reduced?'0px':Math.min(.8,Math.abs(a.speed)*.65)+'px')
      const nearest=Math.min(3,Math.round(next))
      root.current?.style.setProperty('--panel-opacity',String(Math.max(0,Math.min(1,(.52-Math.abs(next-nearest))*3.25))))
      if(nearest!==previousScene){
        previousScene=nearest;setScene(nearest);setWipe(null);setChangeFocus(false)
        history.replaceState(null,'',nearest===0?location.pathname:'#'+scenes[nearest].hash)
      }
      if(a.target===4 && next>3.993){a.position=4;a.speed=0;beginMap();return}
      frame=requestAnimationFrame(tick)
    }
    frame=requestAnimationFrame(tick);return ()=>cancelAnimationFrame(frame)
  },[beginMap,reduced,handoff])
  useEffect(()=>{
    if(handoff!=='loading')return
    // Keep the final globe in place until the actual explorer has drawn its
    // imagery. Its own map initializes beneath the opaque ORBIT canvas.
    const start=performance.now()
    let timer,deadline
    const fade=()=>{clearInterval(timer);clearTimeout(deadline);setHandoff('blend')}
    timer=setInterval(()=>{
      const canvas=document.querySelector('.orb-map-stage .maplibregl-canvas')
      if(canvas && !travel.current.mapStart)travel.current.mapStart=performance.now()
      const tiles=performance.getEntriesByType('resource').some(r=>r.name.includes('/World_Imagery/MapServer/tile/') && r.responseEnd>start)
      if(canvas && tiles && performance.now()-start>550)fade()
    },85)
    deadline=setTimeout(fade,7500)
    return ()=>{clearInterval(timer);clearTimeout(deadline)}
  },[handoff])
  useEffect(()=>{
    if(handoff!=='blend')return
    const timer=setTimeout(()=>{setHandoff('app');audio.current?.close();audio.current=null;setSound(false)},reduced?220:1120)
    return ()=>clearTimeout(timer)
  },[handoff,reduced])
  useEffect(()=>{
    const handle=()=>{
      if(location.pathname==='/app')return
      const next=hashScene()
      if(handoff!=='orbit'){
        travel.current.mapStart=0;travel.current.position=next;setScene(Math.min(3,next));setHandoff('orbit');setReady(false);setFailed(false)
      }
      aim(next)
    }
    window.addEventListener('popstate',handle);window.addEventListener('hashchange',handle)
    return ()=>{window.removeEventListener('popstate',handle);window.removeEventListener('hashchange',handle)}
  },[handoff,aim])
  useEffect(()=>{
    if(creditsOpen||handoff!=='orbit')return
    const wheel=e=>{
      if(e.ctrlKey||Math.abs(e.deltaX)>Math.abs(e.deltaY))return
      const panel=e.target.closest?.('.orb-copy')
      if(panel && panel.scrollHeight>panel.clientHeight+2 && (e.deltaY>0?panel.scrollTop+panel.clientHeight<panel.scrollHeight-2:panel.scrollTop>1))return
      e.preventDefault()
      const pixels=e.deltaY*(e.deltaMode===1?18:e.deltaMode===2?innerHeight:1)
      aim(travel.current.target+pixels/Math.max(550,innerHeight*.88))
    }
    const key=e=>{
      if(e.altKey||e.metaKey||e.ctrlKey||e.target.closest?.('input,select'))return
      if(e.key==='Escape'){location.assign('/app');return}
      if(e.target.closest?.('button,a')&&e.key===' ')return
      const forward=['ArrowDown','ArrowRight','PageDown',' '].includes(e.key),back=['ArrowUp','ArrowLeft','PageUp'].includes(e.key)
      if(forward||back){e.preventDefault();if(!e.repeat)aim(Math.round(travel.current.target)+(back||e.shiftKey?-1:1))}
    }
    window.addEventListener('wheel',wheel,{passive:false});window.addEventListener('keydown',key)
    return ()=>{window.removeEventListener('wheel',wheel);window.removeEventListener('keydown',key)}
  },[aim,creditsOpen,handoff])
  useEffect(()=>{if(scene>=2)import('../App.jsx')},[scene])
  async function toggleSound(){
    if(audio.current){await audio.current.close();audio.current=null;setSound(false);return}
    const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)return
    const a=new Audio();await a.resume();const g=a.createGain(),osc=a.createOscillator();g.gain.value=.012;osc.frequency.value=48;osc.connect(g).connect(a.destination);osc.start();audio.current=a;setSound(true)
  }
  const turn=useCallback(direction=>{
    const rotation=orbit.current.rotations[scene]
    rotation.yaw+=direction*.56
    orbit.current.lastInteraction=performance.now()
  },[scene])
  const resetOrbit=useCallback(()=>{
    const rotation=orbit.current.rotations[scene]
    rotation.yaw=0;rotation.pitch=0
    orbit.current.lastInteraction=performance.now()
  },[scene])
  const item=scenes[scene],poster=handoff==='orbit'?item.hash:'start',ui={scene,land,flood,wipe,reduced,changeFocus}
  return <>{handoff!=='orbit' && <div className={'orb-map-stage '+handoff}><Suspense fallback={null}><Explorer/></Suspense></div>}
    {handoff!=='app' && <main ref={root} data-scene={item.hash} data-handoff={handoff}
      className={'orbit scene-'+item.hash+(failed?' static':'')+(handoff==='blend'?' orb-blending':'')}
      onTouchStart={e=>{if(creditsOpen||handoff!=='orbit'||e.target.closest?.('canvas'))return;finger.current={x:e.touches[0].clientX,y:e.touches[0].clientY,base:travel.current.target};}}
      onTouchMove={e=>{if(!finger.current || e.target.closest('input,dialog,canvas'))return
        const f=finger.current,dy=f.y-e.touches[0].clientY,dx=f.x-e.touches[0].clientX
        if(Math.abs(dy)>Math.abs(dx)*1.1)aim(f.base+dy/Math.max(230,innerHeight*.43))
      }} onTouchEnd={()=>{finger.current=null}} onTouchCancel={()=>{finger.current=null}}>
      <div className="orb-space" aria-hidden="true">
        {(!ready||failed) && <picture className="orb-poster"><source media="(max-width:720px)" srcSet={'/landing/phone-'+poster+'.webp'}/><img src={'/landing/still-'+poster+'.webp'} alt=""/></picture>}
        {!failed && <Suspense fallback={null}><Space ui={ui} orbit={orbit} travel={travel} ready={readyFn} fail={fail}/></Suspense>}
      </div>
      {handoff==='orbit' && <><header className="orb-header"><button className="orb-brand" aria-label="Replay Orbit" onClick={()=>{setReturning(false);aim(0)}}><GlobeHemisphereEast weight="thin"/> ORBIT</button>
        <a href="/app" onClick={()=>{try{localStorage.setItem('geowatch-skip','1')}catch{}}}>{returning?'Open explorer':'Skip intro'}</a></header>
      <section className="orb-copy" aria-live="off"><div className="orb-kicker">{item.eyebrow}</div><h1>{item.title}</h1><p className="orb-intro">{item.line}</p>
        {scene===1 && <Land active={land} select={setLand}/>}
        {scene===2 && <Water active={flood} select={setFlood}/>}
        {scene===3 && <><div className="orb-change-key">{transitions.map(([name,col])=><span key={name}><i style={{background:col}}/>{name}</span>)}</div>
          <label className="orb-compare"><span>Before</span><input aria-label="Compare the Dubai coast" type="range" min="-100" max="100" value={Math.round((wipe??0)*100)} onChange={e=>setWipe(+e.target.value/100)}/><span>After</span></label></>}
        {scene>0 && scene<4 && <GlobeControls turn={turn} reset={resetOrbit}/>}
        {scene===3 && <button type="button" className="orb-focus" onClick={()=>setChangeFocus(v=>!v)}>{changeFocus?'Return to global view':'Focus Palm Jumeirah'}</button>}
      </section>
      <nav className="orb-rail" aria-label="Orbit scenes">{scenes.map((s,i)=><button key={s.hash} aria-label={s.name} onClick={()=>aim(i)} aria-current={scene===i?'step':undefined}><i/><span>{s.name}</span></button>)}</nav>
      <footer className="orb-footer"><button onClick={()=>setCredits(true)}>Credits</button><button className="orb-continue" onClick={()=>aim(scene+1)}><ArrowDown size={16}/>{scene===3?'Continue to explorer':scene===0?'Enter orbit':'Continue'}</button>
        <button aria-label={sound?'Mute ambient sound':'Enable ambient sound'} aria-pressed={sound} onClick={toggleSound}>{sound?<SpeakerHigh/>:<SpeakerSlash/>}</button></footer></>}
      {!ready && <span className="sr-only" role="status">Loading orbital view</span>}
      {creditsOpen&&<Credits close={()=>setCredits(false)}/>}
    </main>}</>
}
