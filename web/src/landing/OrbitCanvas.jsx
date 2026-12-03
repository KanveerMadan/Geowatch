import {Component,useEffect,useMemo,useRef,useState} from 'react'
import {Canvas,useFrame,useThree} from '@react-three/fiber'
import * as T from 'three'
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js'
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js'
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js'
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js'
import {classes} from './content.js'
import {subsolar} from './solar.js'
import {vertex,ground,cloud,atmosphere,water} from './shaders.js'
import {motion} from '../design/tokens.js'

const R=Math.PI/180, FOV=39, VIEW=5.6, GAP=19.2
const blank=new T.DataTexture(new Uint8Array([0,0,0,255]),1,1)
blank.needsUpdate=true
const geo=(lat,lon)=>new T.Vector3(Math.cos(lat*R)*Math.cos(lon*R),Math.sin(lat*R),-Math.cos(lat*R)*Math.sin(lon*R))
const dubai=geo(25.115,55.135)
const focusSites=Array.from({length:9},(_,i)=>geo(18*Math.sin(i*1.53),i*40-145))
const tileList=Array.from({length:32},(_,i)=>({x:i%8,y:Math.floor(i/8),dir:geo(67.5-Math.floor(i/8)*45,-157.5+(i%8)*45)}))
const dampAngle=(a,b,k)=>a+Math.atan2(Math.sin(b-a),Math.cos(b-a))*k

function useMaps(scene,phone,onFail){
  const maximum=useThree(s=>s.gl.capabilities.maxTextureSize)
  const cache=useRef(new Map()),[maps,setMaps]=useState({})
  useEffect(()=>{const pool=cache.current;return ()=>{pool.forEach(t=>t.dispose());pool.clear()}},[])
  useEffect(()=>{
    const pool=cache.current
    function load(key,file,attempt=0){
      if(pool.has(key))return
      const t=new T.TextureLoader().load('/landing/'+file+'.webp',image=>{
        if(pool.get(key)!==image)return
        image.wrapS=T.RepeatWrapping
        setMaps(old=>({...old,[key]:image}))
      },undefined,()=>{
        if(pool.get(key)!==t)return
        if(attempt===1){onFail();return}
        setTimeout(()=>{
          if(pool.get(key)!==t)return
          t.dispose();pool.delete(key);load(key,file,attempt+1)
        },450)
      })
      pool.set(key,t)
    }
    if(scene>=1)load('oceanMap','ocean-normal')
    load('base','day-base');load('topoMap','topography');load('cloudMap','clouds');load('nightMap','night')
    if(phone && maximum>=8192)load('phoneMap','day-8192')
    if(scene<=2)load('biomes','biomes')
    if(scene>=2){load('beforeMap','dubai-before');load('afterMap','dubai-after')}
  },[scene,phone,maximum,onFail])
  return maps
}

// Keep only the nearest visible high-resolution tiles resident. The lower-detail
// global surface remains behind them while each tile is fetched or evicted.
function DayTiles({enabled,uniforms,travel,index}){
  const [wanted,setWanted]=useState([])
  const last=useRef(-2),key=useRef('')
  useFrame(({clock})=>{
    if(clock.elapsedTime-last.current<.7)return
    last.current=clock.elapsedTime
    const v=uniforms.eye.value, near=Math.abs(travel.current.position-index)<.82
    const visible=enabled && near?tileList.map(t=>({t,score:t.dir.dot(v)/Math.max(1,v.length())}))
      .filter(o=>o.score>.08).sort((a,b)=>b.score-a.score).slice(0,12).map(o=>o.t):[]
    const id=visible.map(t=>t.x+'-'+t.y).sort().join('/')
    if(id!==key.current){key.current=id;setWanted(visible)}
  })
  return wanted.map(tile=><DayTile key={tile.x+'-'+tile.y} tile={tile} uniforms={uniforms}/>)
}
function DayTile({tile,uniforms}){
  const [texture,setTexture]=useState(null)
  useEffect(()=>{
    let live=true
    const t=new T.TextureLoader().load('/landing/daylight/'+tile.x+'-'+tile.y+'.webp',image=>{if(live)setTexture(image)})
    return ()=>{live=false;t.dispose()}
  },[tile])
  const material=useMemo(()=>({...uniforms,highTile:{value:1},dayMap:{value:texture}}),[uniforms,texture])
  if(!texture)return null
  return <mesh scale={1.00006} renderOrder={1}><sphereGeometry args={[1,40,32,tile.x*Math.PI/4,Math.PI/4,tile.y*Math.PI/4,Math.PI/4]}/>
    <shaderMaterial ref={m=>{if(m)m.uniforms=material}} vertexShader={vertex} fragmentShader={ground} depthWrite={false} polygonOffset polygonOffsetFactor={-2}/></mesh>
}
function lane(index,phone){
  return new T.Vector3(index*(phone?2.1:11.7),index*(phone?6.3:4.9),-index*GAP)
}
function layout(index,w,h){
  const height=2*VIEW*Math.tan(FOV*R/2),width=height*w/h,phone=w<=720
  if(index===4){
    const mapRadius=512*2**motion.globe.idleZoom/(2*Math.PI*Math.cos(12*R))
    const focalMap=h*1.5
    const projected=focalMap*mapRadius/Math.sqrt((focalMap+mapRadius)**2-mapRadius**2)
    const focal=h/(2*Math.tan(FOV*R/2))
    return {x:0,y:0,r:VIEW*projected/Math.sqrt(focal*focal+projected*projected)}
  }
  if(index===0)return {x:0,y:0,r:Math.min(width*(phone?.46:.42),height*.43)}
  return {x:width*(phone?-.12:-.205),y:phone?height*.16:0,r:Math.min(width*(phone?.48:.265),height*.405)}
}

function Planet({index,ui,orbit,travel,maps,phone}){
  const root=useRef(),tilt=useRef(),spin=useRef()
  const state=useRef({lat:null,lon:null,zoom:0,entered:0,hold:0})
  const u=useMemo(()=>{
    const fields={eye:new T.Vector3(0,0,4),sun:new T.Vector3(0,0,1),clock:0,exposureScale:1,mode:index===4?0:index,
      dayMap:blank,topoMap:blank,nightMap:blank,cloudMap:blank,biomes:blank,beforeMap:blank,afterMap:blank,oceanMap:blank,
      selected:-1,highTile:0,kind:0,focus:new T.Vector3(),dubai,palette:[...classes.map(c=>new T.Color(c[1])),new T.Color('#75828c')],zoom:0,wipe:0,cloudAmount:index===0?.14:index===4?1:0,cloudOpacity:index===0?.24:index===4?1:0}
    return Object.fromEntries(Object.entries(fields).map(([k,value])=>[k,{value}]))
  },[index])
  useFrame(({clock,camera,size},dt)=>{
    const p=travel.current.position,t=clock.elapsedTime,s=state.current,seat=layout(index,size.width,size.height)
    root.current.visible=index>=Math.floor(p)-1
    if(!root.current.visible)return
    const frameSubsolar=travel.current.solar
    const localTime=ui.reduced?0:t
    const distance=Math.abs(index-p)
    if(index===3 && ui.changeFocus && distance<.24 && maps.beforeMap && maps.afterMap){
      s.hold+=Math.min(dt,.12)
    }else{s.hold=0}
    const zoomGoal=ui.changeFocus?(ui.reduced?.97:T.MathUtils.smoothstep(s.hold,1.7,6.6)):0
    s.zoom=T.MathUtils.damp(s.zoom,zoomGoal,3.2,dt)
    root.current.position.copy(lane(index,phone));root.current.position.x+=seat.x;root.current.position.y+=seat.y
    root.current.scale.setScalar(seat.r*(index===3?1+s.zoom*.1:1))
    root.current.rotation.set(Math.atan2(seat.y,VIEW),Math.atan2(-seat.x,VIEW),0,'YXZ')
    let lat=frameSubsolar.lat+7,lon=frameSubsolar.lon+47+localTime*.70
    if(index===1){lon=frameSubsolar.lon+28+localTime*.29;lat=Math.max(-12,frameSubsolar.lat+16)}
    if(index===2){lat=18*Math.sin(ui.flood*1.53);lon=ui.flood*40-145}
    if(index===3){lat=15;lon=45;if(ui.changeFocus){lat=25.115;lon=55.135}}
    if(index===4){
      lat=12;lon=20-5*Math.min(1,distance)
      if(travel.current.mapStart && !ui.reduced)lon=20+motion.globe.degPerSecond*(performance.now()-travel.current.mapStart)/1000
    }
    if(index===ui.scene && index<4){
      const rotation=orbit.current.rotations[index]
      lat+=rotation.pitch/R;lon+=rotation.yaw/R
    }
    const step=s.lat===null?1:1-Math.exp(-dt*2.65)
    s.lat=dampAngle(s.lat??0,lat*R,step);s.lon=dampAngle(s.lon??0,-Math.PI/2-lon*R,step)
    tilt.current.rotation.x=s.lat;spin.current.rotation.y=s.lon
    spin.current.updateWorldMatrix(true,false)
    spin.current.worldToLocal(u.eye.value.copy(camera.position))
    u.sun.value.copy(travel.current.sun)
    if(index===2){
      // The fictional ocean has its own sun-relative observing orbit; maintain a
      // raking reflection as each local disturbance rotates into view.
      const oceanSun=geo(lat+20,lon-51)
      u.sun.value.copy(oceanSun)
    }
    u.exposureScale.value=1-.977*T.MathUtils.smoothstep(distance,.23,.98);u.clock.value=localTime;u.kind.value=ui.flood;u.focus.value.copy(focusSites[ui.flood])
    u.selected.value=ui.land;u.zoom.value=s.zoom
    u.wipe.value=ui.wipe??(.82*Math.sin((ui.reduced?0:t)*.54));u.cloudAmount.value=index===0?.14:index===4?1:0;u.cloudOpacity.value=index===0?.24:index===4?1:0
    u.dayMap.value=maps.phoneMap||maps.base||blank
    for(const k of ['nightMap','topoMap','cloudMap','biomes','beforeMap','afterMap','oceanMap'])u[k].value=maps[k]||blank
  })
  const bind=m=>{if(m)m.uniforms=u}
  return <group ref={root}><group ref={tilt}><group ref={spin}>
    <mesh><sphereGeometry args={[1,phone?96:144,phone?64:96]}/>
      <shaderMaterial ref={bind} vertexShader={vertex} fragmentShader={index===2?water:ground}/></mesh>
    {(index===0||index===4) && <>
      <DayTiles enabled={!phone} uniforms={u} travel={travel} index={index}/>
      <mesh scale={1.0021} renderOrder={2}><sphereGeometry args={[1,128,88]}/><shaderMaterial ref={bind} vertexShader={vertex} fragmentShader={cloud} transparent depthWrite={false}/></mesh>
    </>}
    <mesh scale={1.016} renderOrder={3}><sphereGeometry args={[1,112,72]}/>
      <shaderMaterial ref={bind} vertexShader={vertex} fragmentShader={atmosphere} transparent depthWrite={false}
        blending={T.CustomBlending} blendSrc={T.OneFactor} blendDst={T.OneMinusSrcAlphaFactor}/></mesh>
  </group></group></group>
}

function Stars({phone,travel,reduced}){
  const streak=useRef()
  const [points,lines]=useMemo(()=>{
    let seed=1113;const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296)
    const p=[],l=[]
    for(let i=0;i<(phone?1200:3000);i++){
      const x=(rand()-.5)*75,y=(rand()-.5)*47,z=4-rand()*110
      p.push(x,y,z);if(i%3===0)l.push(x,y,z,x,y,z-.6-rand()*.9)
    }
    return [new Float32Array(p),new Float32Array(l)]
  },[phone])
  useFrame(()=>{streak.current.material.opacity=reduced?0:Math.min(.48,Math.abs(travel.current.speed)*.22)})
  return <><points><bufferGeometry><bufferAttribute attach="attributes-position" args={[points,3]}/></bufferGeometry><pointsMaterial size={.025} color="#92a2ae" transparent opacity={.76} depthWrite={false}/></points>
    <lineSegments ref={streak}><bufferGeometry><bufferAttribute attach="attributes-position" args={[lines,3]}/></bufferGeometry><lineBasicMaterial color="#9fbdc9" transparent opacity={0} depthWrite={false}/></lineSegments></>
}

function Film({phone,travel}){
  const {gl,scene,camera,size,viewport,setDpr}=useThree()
  const sample=useRef({frames:0,elapsed:0})
  const passes=useMemo(()=>{
    if(!gl.extensions.has('EXT_color_buffer_float'))return null
    const target=new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType})
    const composer=new EffectComposer(gl,target)
    const bloom=new UnrealBloomPass(new T.Vector2(1,1),.16,.28,1.1)
    const output=new OutputPass()
    composer.addPass(new RenderPass(scene,camera));composer.addPass(bloom);composer.addPass(output)
    return {composer,bloom,output}
  },[gl,scene,camera])
  useEffect(()=>{
    if(!passes)return
    passes.composer.setPixelRatio(Math.min(gl.getPixelRatio(),phone?1.25:1.5))
    passes.composer.setSize(size.width,size.height)
  },[gl,passes,phone,size,viewport.dpr])
  useEffect(()=>()=>{if(passes){passes.bloom.dispose();passes.output.dispose();passes.composer.dispose()}},[passes])
  useFrame((_,dt)=>{
    // Adapt only after a sustained slow window. A single asset decode or tab
    // restore should not lower the resolution of the entire journey.
    const perf=sample.current
    if(dt<.25){perf.frames++;perf.elapsed+=dt}
    if(perf.frames>=80){
      if(perf.elapsed/perf.frames>.04 && viewport.dpr>1)setDpr(Math.max(1,viewport.dpr-.25))
      perf.frames=0;perf.elapsed=0
    }
    if(passes){passes.bloom.strength=.14+.055*Math.min(2,Math.abs(travel.current.speed));passes.composer.render()}
    else gl.render(scene,camera)
  },1)
  return null
}

function World({ui,orbit,travel,ready,fail}){
  const size=useThree(s=>s.size),phone=size.width<=720,maps=useMaps(ui.scene,phone,fail)
  const loaded=useRef(false),lastSun=useRef(-100)
  const path=useMemo(()=>{
    const nodes=[]
    for(let i=0;i<5;i++){
      const seat=lane(i,phone);seat.z+=VIEW;nodes.push(seat)
      if(i<4){
        const way=layout(i,size.width,size.height)
        const pass=lane(i+.53,phone);pass.x+=Math.max(.9,way.x+way.r+.55);pass.y-=.12;pass.z+=VIEW;nodes.push(pass)
      }
    }
    return new T.CatmullRomCurve3(nodes,false,'centripetal')
  },[size.width,size.height])
  useFrame(({camera,clock})=>{
    const a=travel.current,p=a.position,t=clock.elapsedTime
    if(t-lastSun.current>1 || !a.solar){
      a.solar=subsolar();a.sun=geo(a.solar.lat,a.solar.lon);lastSun.current=t
    }
    path.getPoint(Math.min(1,Math.max(0,p/4)),camera.position)
    if(!ui.reduced){
      const strength=1-T.MathUtils.smoothstep(p,3.4,4)
      camera.position.x+=.075*Math.sin(t*.087)*strength
      camera.position.y+=.046*Math.sin(t*.11)*strength
      camera.rotation.z=.009*Math.sin(t*.07)*strength
    }
    const sceneReady=ui.scene===3?maps.beforeMap&&maps.afterMap:ui.scene===2?maps.oceanMap:ui.scene===1?maps.biomes:true
    if(!loaded.current && sceneReady && maps.base && maps.topoMap && maps.cloudMap && maps.nightMap){loaded.current=true;ready()}
  },-1)
  return <><color attach="background" args={['#04080c']}/><Stars travel={travel} phone={phone} reduced={ui.reduced}/>
    {[0,1,2,3,4].map(i=><Planet key={i} index={i} ui={ui} orbit={orbit} maps={maps} travel={travel} phone={phone}/>)}
    <Film phone={phone} travel={travel}/></>
}

class Boundary extends Component{
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  componentDidCatch(){this.props.fail()}
  render(){return this.state.failed?null:this.props.children}
}
export default function OrbitCanvas({ui,orbit,travel,ready,fail}){
  const [supported,setSupported]=useState(false),[visible,setVisible]=useState(!document.hidden)
  useEffect(()=>{
    const probe=document.createElement('canvas').getContext('webgl2')
    if(!probe){fail();return}
    probe.getExtension('WEBGL_lose_context')?.loseContext();setSupported(true)
    const update=()=>setVisible(!document.hidden)
    document.addEventListener('visibilitychange',update);return ()=>document.removeEventListener('visibilitychange',update)
  },[fail])
  const startDrag=e=>{
    if(ui.scene>3)return
    e.currentTarget.setPointerCapture?.(e.pointerId)
    orbit.current.dragging=true
    orbit.current.pointer={id:e.pointerId,x:e.clientX,y:e.clientY}
    orbit.current.lastInteraction=performance.now()
  }
  const moveDrag=e=>{
    const pointer=orbit.current.pointer
    if(!orbit.current.dragging || !pointer || pointer.id!==e.pointerId)return
    const rotation=orbit.current.rotations[ui.scene]
    rotation.yaw+=(e.clientX-pointer.x)*.0062
    rotation.pitch=T.MathUtils.clamp(rotation.pitch+(e.clientY-pointer.y)*.0042,-.85,.85)
    pointer.x=e.clientX;pointer.y=e.clientY;orbit.current.lastInteraction=performance.now()
  }
  const endDrag=e=>{
    if(orbit.current.pointer?.id!==e.pointerId)return
    orbit.current.dragging=false;orbit.current.pointer=null;orbit.current.lastInteraction=performance.now()
  }
  if(!supported)return null
  return <Boundary fail={fail}><Canvas aria-hidden="true" dpr={[1,innerWidth<=720?1.3:1.5]} camera={{fov:FOV,near:.06,far:150,position:[0,0,VIEW]}}
    gl={{alpha:false,antialias:true,powerPreference:'high-performance',toneMapping:T.ACESFilmicToneMapping}}
    onCreated={({gl})=>{gl.toneMapping=T.ACESFilmicToneMapping;gl.toneMappingExposure=1.08;gl.domElement.addEventListener('webglcontextlost',fail,{once:true})}}
    onPointerDown={startDrag} onPointerMove={moveDrag} onPointerUp={endDrag} onPointerCancel={endDrag}
    style={{touchAction:'none'}} frameloop={visible?'always':'never'}><World ui={ui} orbit={orbit} travel={travel} ready={ready} fail={fail}/></Canvas></Boundary>
}
