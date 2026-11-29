import { useEffect, useRef, useState } from 'react'
import { Waves,Tree,Buildings,Grains,Mountains,Plant,Snowflake,Drop,MagnifyingGlass,Plus,Minus } from '@phosphor-icons/react'
import { classes, layers, floods, transitions, example, hotspots } from './content.js'
import { searchPlaces } from '../lib/geocode.js'
import { parseCoordinates } from '../lib/geo.js'
import CityPatch from './CityPatch.jsx'
const icons={Waves,Tree,Buildings,Grains,Mountains,Plant,Snowflake,Drop}

export function LandPanel({ui,update}){
  return <><div className="orb-classes" aria-label="Surface classes">{classes.map(([label,col,icon],i)=>{
    const Icon=icons[icon]
    return <button key={label} style={{'--swatch':col}} aria-pressed={ui.focus===i}
      onPointerEnter={e=>{if(e.pointerType==='mouse')update({focus:i})}} onPointerLeave={e=>{if(e.pointerType==='mouse')update({focus:-1})}}
      onFocus={()=>update({focus:i})} onBlur={()=>update({focus:-1})} onClick={()=>update({focus:i})}><Icon size={16}/>{label}</button>
  })}</div><div className="orb-toggles">{layers.map((label,i)=><label key={label}><input type="checkbox" checked={i?ui.buildings:ui.green}
        onChange={e=>update(i?{buildings:e.target.checked,detail:true}:{green:e.target.checked})}/>{label}</label>)}</div>
    <button className="orb-detail-action" aria-expanded={ui.detail} onClick={()=>update({detail:!ui.detail})}>{ui.detail?<Minus/>:<Plus/>} Delhi surface detail</button></>
}
export function LandDetail({ui}){return <figure className="orb-patch"><CityPatch {...ui}/><figcaption>Delhi floodplain <span>Illustrative detail</span></figcaption></figure>}
const profiles=[
  'M1 17 Q10 22 17 12 T33 9', 'M2 4 l-1 6 m10 -6 -3 8 m11 -9 -3 9 m10 -8 -2 8 M1 21h31',
  'M1 18q5 -5 10 0t10 0t12 0', 'M1 2l9 11 7 -5 8 11 8 -1','M1 18q6 4 11 -5t10 -4q-3 7 11 6',
  'M1 14l7 -10 6 9 5 -6 5 11 9 2','M1 9h10v-6h3v12q10 8 19 3',
  'M1 10l5 -6 4 7 5 -7 5 8 m-18 7q10 -4 28 0','M1 5q9 3 14 10t17 0 M1 20q10 -8 20 -2t12 -2',
]
export function WaterPanel({ui,update}){
  return <div className="orb-floods" aria-label="Flood types">{floods.map(([title,desc,place,year],i)=><button key={title} aria-pressed={ui.selected===i}
    onPointerEnter={e=>{if(e.pointerType==='mouse')update({selected:i})}} onFocus={()=>update({selected:i})} onClick={()=>update({selected:i})}>
    <svg width="34" height="25" viewBox="0 0 34 25" aria-hidden="true"><path d={profiles[i]}/><path className="flow" d={profiles[i]}/></svg>
    <span><strong>{title}</strong><small>{desc}</small></span>
  </button>)}</div>
}
function Count({value, signed=false, places=2}){
  const ref=useRef(null), current=useRef(0)
  useEffect(()=>{
    const start=current.current,t0=performance.now()
    let frame
    function tick(now){
      const p=matchMedia('(prefers-reduced-motion: reduce)').matches?1:Math.min(1,(now-t0)/430)
      current.current=start+(value-start)*(1-(1-p)**3)
      ref.current.textContent=(signed && current.current>0?'+':'')+current.current.toFixed(places)
      if(p<1)frame=requestAnimationFrame(tick)
    }
    frame=requestAnimationFrame(tick);return ()=>cancelAnimationFrame(frame)
  },[value,signed,places])
  return <span ref={ref}>{value.toFixed(places)}</span>
}
export function ChangePanel({ui,update}){
  const factor=(ui.end-ui.start)/5
  return <><div className="orb-year"><b>{ui.start} — {ui.end}</b><button onClick={()=>update({start:2021,end:2026})}>5 years ago vs now</button></div>
    <div className="orb-ranges">{['start','end'].map((key,i)=><label key={key}>{i?'To':'From'} <input type="range" min="2017" max="2026" value={ui[key]} aria-label={i?'Comparison end year':'Comparison start year'}
      onChange={e=>update({[key]:i?Math.max(ui.start+1,+e.target.value):Math.min(ui.end-1,+e.target.value)})}/></label>)}</div>
    <table><caption>Gurugram · Illustrative example</caption><thead><tr>{['Class','Δ km²','Δ %','±','Confidence'].map(s=><th key={s}>{s}</th>)}</tr></thead>
    <tbody>{example.map(([name,area,pct,range,confidence],i)=>{
      const span=i===6?Math.max(0,Math.min(ui.end,2023)-ui.start)/2:factor
      const available=i!==6 || ui.start<2023
      return <tr key={name}><th>{name}</th>{[area,pct,range].map((v,j)=><td key={j}>{available?<Count value={v*span} signed={j<2} places={j===1?1:2}/>: '—'}</td>)}<td>{available?confidence:'—'}</td></tr>
    })}</tbody></table><small className="orb-notes">¹ Δ NDVI in index units. ² Footprint area through 2023.</small>
    <div className="orb-transitions">{transitions.map(([label,color])=><span key={label}><i style={{background:color}}/>{label}</span>)}</div>
    <label className="orb-select">Change hotspot <select value={ui.hotspot} onChange={e=>update({hotspot:+e.target.value})}>{hotspots.map(([name],i)=><option value={i} key={name}>{name}</option>)}</select></label></>
}

export function PlaceSearch({choose}){
  const [text,setText]=useState(''),[results,setResults]=useState([]),[note,setNote]=useState(''),[busy,setBusy]=useState(false)
  const version=useRef(0)
  useEffect(()=>()=>{version.current++},[])
  async function submit(e){
    e.preventDefault()
    if(!text.trim() || busy)return
    const id=++version.current
    setBusy(true);setNote('');setResults([])
    try{
      const point=parseCoordinates(text)
      if(point){choose({...point,name:text});return}
      const list=await searchPlaces(text)
      if(id!==version.current)return
      setResults(list);setNote(list.length?'Search by OpenStreetMap Nominatim':'No places found. Try coordinates or another name.')
    }catch{if(id===version.current)setNote('Search is unavailable. Enter latitude, longitude to select a place.')}
    finally{if(id===version.current)setBusy(false)}
  }
  return <div className="orb-search"><form role="search" onSubmit={submit}><input aria-label="Search a city or place" placeholder="Search a city or place" value={text}
    onChange={e=>{version.current++;setBusy(false);setText(e.target.value);setResults([]);setNote('');choose(null)}}/><button aria-label="Search" disabled={busy}><MagnifyingGlass size={20}/></button></form>
    {results.length>0 && <ul>{results.map(p=><li key={p.id}><button onClick={()=>{choose(p);setText(p.name);setResults([]);setNote('')}}>{p.name} <small>{p.region}</small></button></li>)}</ul>}
    <small role="status">{busy?'Searching…':note}</small></div>
}
