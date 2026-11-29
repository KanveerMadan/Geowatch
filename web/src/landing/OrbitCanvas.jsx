import { Component, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import * as T from 'three'
import { classes, floods, hotspots, transitions } from './content.js'
import { drawDelhi } from './CityPatch.jsx'
import { subsolar } from './solar.js'
import { vertex, surfaceFragment, haloFragment, cloudsFragment } from './shaders.js'

const R = Math.PI / 180
const SPACING = 15
const geoVector = (lat, lon) => new T.Vector3(Math.cos(lat*R)*Math.cos(lon*R), Math.sin(lat*R), -Math.cos(lat*R)*Math.sin(lon*R))
const rgb = hex => new T.Color(hex).convertLinearToSRGB()
const blank = new T.DataTexture(new Uint8Array([0,0,0,255]),1,1)
blank.needsUpdate = true
function angle(start, end, amount) {
  return start + Math.atan2(Math.sin(end-start), Math.cos(end-start))*amount
}

function useMaps(scene, compact, fail) {
  const maxSize = useThree(s => s.gl.capabilities.maxTextureSize)
  const width = compact || maxSize < 8192 ? 4096 : 8192
  const [maps, set] = useState({})
  const cache = useRef(new Map())
  useEffect(() => {
    const textures = cache.current
    return () => { textures.forEach(t => t.dispose()); textures.clear() }
  }, [])
  useEffect(() => {
    const pool = cache.current
    const loader = new T.TextureLoader()
    function get(key, filename){
      if(pool.has(key)) return
      const texture=loader.load('/landing/'+filename+'.webp', loaded => {
        if(pool.get(key)!==loaded) return
        loaded.wrapS=T.RepeatWrapping
        if(key==='classMap'){
          loaded.magFilter=T.NearestFilter
          loaded.minFilter=T.NearestFilter
          loaded.generateMipmaps=false
        }
        set(old=>({...old,[key]:loaded}))
      },undefined,()=>{if(pool.get(key)===texture) fail()})
      pool.set(key,texture)
    }
    get('small','day-small')
    get('dayMap','day-'+width)
    get('nightMap','night')
    get('cloudMap','clouds')
    get('terrainMap','surface')
    if(scene>=1 && scene<=3) get('classMap','classes-'+width)
    if(scene===2) get('riverMap','rivers')
    const timer=setTimeout(()=>{
      if(scene===0) get('classMap','classes-'+width)
      if(scene===1) get('riverMap','rivers')
    },2500)
    return ()=>clearTimeout(timer)
  },[scene,width,fail])
  return maps
}

function Satellite({stage, reduced}) {
  const craft=useRef()
  const panel=useMemo(()=>{
    const image=document.createElement('canvas')
    image.width=128; image.height=192
    const ctx=image.getContext('2d')
    ctx.fillStyle='#263e65';ctx.fillRect(0,0,128,192)
    for(let y=0;y<192;y+=24){
      for(let x=0;x<128;x+=32){
        ctx.fillStyle=(x+y)%3?'#35537e':'#405b83'
        ctx.fillRect(x+1,y+1,30,22)
        ctx.fillStyle='#8b98ac'
        for(let j=3;j<22;j+=4)ctx.fillRect(x+2,y+j,28,.55)
      }
    }
    const map=new T.CanvasTexture(image);map.colorSpace=T.SRGBColorSpace;return map
  },[])
  useEffect(()=>()=>panel.dispose(),[panel])
  useFrame(({clock})=>{
    const t=reduced?0:clock.elapsedTime
    craft.current.position.set(-1.06+Math.sin(t*.11)*.12,1.06+Math.sin(t*.13)*.065,1.72)
    craft.current.rotation.set(.34,-.41+.12*Math.sin(t*.13),-.37)
  })
  return <group ref={craft} visible={stage===0} scale={.42}>
    <mesh><boxGeometry args={[.42,.35,.42]}/><meshStandardMaterial color="#ad8954" metalness={.65} roughness={.36}/></mesh>
    <mesh position={[0,.21,0]}><cylinderGeometry args={[.15,.21,.13,16]}/><meshStandardMaterial color="#cbd1d3"/></mesh>
    <mesh position={[0,0,.25]} rotation={[Math.PI/2,0,0]}><cylinderGeometry args={[.1,.14,.13,24]}/><meshStandardMaterial color="#495865" metalness={.5}/></mesh>
    <mesh position={[.08,.1,.29]} rotation={[Math.PI/2,0,0]}><cylinderGeometry args={[.056,.059,.13,24]}/><meshStandardMaterial color="#152430" metalness={.8}/></mesh>
    <mesh position={[-.12,.34,0]}><cylinderGeometry args={[.007,.012,.31,8]}/><meshStandardMaterial color="#c9c5bb"/></mesh>
    {[-.14,-.08,-.02,.04,.10,.16].map(x=><mesh key={x} position={[x,.01,.213]}><boxGeometry args={[.014,.28,.012]}/><meshStandardMaterial color="#e2bb76" metalness={.6}/></mesh>)}
    {[-1,1].map(sign=><group key={sign} position={[sign*.82,0,0]}>
      <mesh><boxGeometry args={[1.25,.035,.45]}/><meshStandardMaterial color="#a5b7bf" metalness={.6}/></mesh>
      {Array.from({length:6},(_,i)=><mesh key={i} position={[(i-2.5)*.182,.022,0]}>
        <boxGeometry args={[.17,.014,.423]}/><meshStandardMaterial map={panel} metalness={.42} roughness={.36}/>
      </mesh>)}
    </group>)}
  </group>
}

function Starfield({compact,reduced,travel}) {
  const points=useRef(), trails=useRef()
  const [stars,streaks]=useMemo(()=>{
    let seed=4759
    const random=()=>((seed=(Math.imul(1664525,seed)+1013904223)>>>0)/4294967296)
    const coords=[],lines=[]
    for(let i=0;i<(compact?1250:3200);i++){
      const x=(random()-.5)*55,y=(random()-.5)*32,z=4-random()*108
      coords.push(x,y,z)
      if(i%4===0) lines.push(x,y,z,x,y,z-.85)
    }
    return [new Float32Array(coords),new Float32Array(lines)]
  },[compact])
  useFrame(({clock})=>{
    points.current.material.opacity=reduced?.6:.65+Math.sin(clock.elapsedTime*.6)*.08
    trails.current.material.opacity=reduced?0:travel.current*.55
  })
  return <><points ref={points}><bufferGeometry><bufferAttribute attach="attributes-position" args={[stars,3]}/></bufferGeometry>
    <pointsMaterial color="#bed3e5" size={.022} transparent depthWrite={false}/></points>
    <lineSegments ref={trails}><bufferGeometry><bufferAttribute attach="attributes-position" args={[streaks,3]}/></bufferGeometry>
    <lineBasicMaterial color="#a2ccd9" transparent opacity={0} depthWrite={false}/></lineSegments></>
}

function OrbitRing(){
  const coords=useMemo(()=>{
    const p=[]
    for(let i=0;i<=256;i++){const a=i*Math.PI/128; p.push(1.36*Math.cos(a),0,1.36*Math.sin(a))}
    return new Float32Array(p)
  },[])
  return <lineLoop rotation={[-.23,.05,-.31]}><bufferGeometry><bufferAttribute attach="attributes-position" args={[coords,3]}/></bufferGeometry>
    <lineBasicMaterial color="#97bfc8" transparent opacity={.35}/></lineLoop>
}

function DelhiTile({ui}){
  const blocks=useRef()
  const texture=useMemo(()=>{
    const canvas=document.createElement('canvas');canvas.width=640;canvas.height=300
    const map=new T.CanvasTexture(canvas);map.colorSpace=T.SRGBColorSpace;return map
  },[])
  useEffect(()=>{
    drawDelhi(texture.image,{green:ui.green,buildings:false,focus:ui.focus})
    texture.needsUpdate=true
  },[texture,ui.green,ui.focus])
  useEffect(()=>()=>texture.dispose(),[texture])
  useEffect(()=>{
    let seed=2345
    const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296)
    const block=new T.Object3D()
    for(let i=0;i<120;i++){
      const column=i%12,row=Math.floor(i/12),h=.005+rand()*.013
      block.position.set(-.16+column*.014,-.075+row*.016,h/2)
      block.scale.set(.007+rand()*.003,.006+rand()*.004,h)
      block.updateMatrix();blocks.current.setMatrixAt(i,block.matrix)
    }
    blocks.current.instanceMatrix.needsUpdate=true
  },[])
  const normal=useMemo(()=>geoVector(28.61,77.21),[])
  const rotation=useMemo(()=>new T.Quaternion().setFromUnitVectors(new T.Vector3(0,0,1),normal),[normal])
  return <group visible={ui.detail} position={normal.clone().multiplyScalar(1.017)} quaternion={rotation}>
    <mesh><planeGeometry args={[.34,.16]}/><meshBasicMaterial map={texture}/></mesh>
    <instancedMesh ref={blocks} args={[null,null,120]} visible={ui.buildings}>
      <boxGeometry/><meshStandardMaterial color="#dfb897"/>
    </instancedMesh>
  </group>
}

function Planet({index, maps, ui, compact, progress}) {
  const group=useRef(), globe=useRef(), root=useRef(), beacon=useRef()
  const orient=useRef({init:false,x:0,y:0,scan:0,zoom:1})
  const uniforms=useMemo(()=>{
    const fields={dayMap:blank,nightMap:blank,cloudMap:blank,classMap:blank,riverMap:blank,terrainMap:blank,
      sunshine:new T.Vector3(),palette:[...classes.map(c=>rgb(c[1])),rgb('#707c87')],target:new T.Vector3(),
      changes:hotspots.map(h=>rgb(transitions[h[3]][1])),sites:hotspots.map(h=>geoVector(h[1],h[2])),
      mode:index===4?0:index,clock:0,scan:0,activeClass:-1,greenness:0,split:0,span:1,kind:0,cheap:0}
    return Object.fromEntries(Object.entries(fields).map(([k,value])=>[k,{value}]))
  },[index])
  useFrame(({clock,viewport,camera,size},delta)=>{
    const {scene,selected,focus,split,start,end,green,dive,reduced,place,hotspot}=ui
    const state=orient.current
    const offset=Math.abs(progress.current-index)
    root.current.visible=offset<1.85 || (index>progress.current && index-progress.current<3.1)
    if(!root.current.visible){state.scan=0;return}
    const mobile=size.width<=720
    const atDistance=2*Math.tan(camera.fov*R/2)*4.8
    const ww=atDistance*viewport.aspect
    const scale=mobile?Math.min(ww*.49,1.43):Math.min(atDistance*.445,ww*.298)
    root.current.position.set(mobile?0:ww*(index===0?.205:.19),mobile?atDistance*(index===0?.095:.195):.04,-index*SPACING)
    root.current.rotation.y=Math.atan2(-root.current.position.x,4.8)
    root.current.rotation.x=Math.atan2(root.current.position.y,4.8)
    const detail=index===1 && ui.detail && scene===1
    state.zoom=T.MathUtils.damp(state.zoom,detail?1.28:1,2,delta)
    root.current.scale.setScalar(scale*state.zoom*(index===4?1.04:1))
    const solar=subsolar()
    const target=floods[selected], spot=hotspots[hotspot]
    let lat=solar.lat+9,lon=solar.lon+48
    if(index===1){lat=detail?28.61:25;lon=detail?77.21:72}
    if(index===2){lat=target[4];lon=target[5]}
    if(index===3){lat=spot[1];lon=spot[2]}
    if(index===4 && place){lat=place.lat;lon=place.lon}
    const tx=lat*R, ty=-Math.PI/2-lon*R
    const k=state.init?1-Math.exp(-Math.min(delta,.12)*3.2):1
    state.x=angle(state.x,tx,k);state.y=angle(state.y,ty,k);state.init=true
    group.current.rotation.x=state.x
    globe.current.rotation.y=state.y
    const u=uniforms
    u.sunshine.value.copy(geoVector(solar.lat,solar.lon))
    u.target.value.copy(geoVector(target[4],target[5]))
    for(const key of ['dayMap','nightMap','cloudMap','classMap','riverMap','terrainMap']) u[key].value=maps[key] || (key==='dayMap' && maps.small) || blank
    if(index===1 && scene===1 && offset<.25 && maps.classMap) state.scan=Math.min(1,state.scan+delta*(reduced?5:.53))
    else if(index===1 && scene!==1) state.scan=0
    u.clock.value=reduced?0:clock.elapsedTime; u.scan.value=state.scan
    u.kind.value=selected; u.cheap.value=compact?1:0; u.activeClass.value=focus;u.greenness.value=green?1:0
    u.split.value=split; u.span.value=(end-start)/9
    if(beacon.current){
      const v=index===2?u.target.value:geoVector(spot[1],spot[2])
      beacon.current.position.copy(v).multiplyScalar(1.014)
      beacon.current.quaternion.setFromUnitVectors(new T.Vector3(0,0,1),v)
      beacon.current.scale.setScalar(reduced?1:.92+.14*Math.sin(clock.elapsedTime*3))
    }
  })
  const bindMaterial = material => { if(material) material.uniforms=uniforms }
  return <group ref={root}>
    <group ref={group}><group ref={globe}>
      <mesh><sphereGeometry args={[1,compact?72:112,compact?48:72]}/><shaderMaterial ref={bindMaterial} vertexShader={vertex} fragmentShader={surfaceFragment}/></mesh>
      {(index===0 || index===4) && <mesh scale={1.006}><sphereGeometry args={[1,72,48]}/><shaderMaterial ref={bindMaterial} vertexShader={vertex} fragmentShader={cloudsFragment} transparent depthWrite={false}/></mesh>}
      <mesh scale={1.022}><sphereGeometry args={[1,80,48]}/><shaderMaterial ref={bindMaterial} vertexShader={vertex} fragmentShader={haloFragment} transparent depthWrite={false} side={T.BackSide} blending={T.AdditiveBlending}/></mesh>
      {(index===2 || index===3) && <group ref={beacon}><mesh><ringGeometry args={[.026,.033,40]}/><meshBasicMaterial color="#e4fff5"/></mesh>
        <mesh position={[0,0,.001]}><circleGeometry args={[.008,16]}/><meshBasicMaterial color="#fff8ce"/></mesh></group>}
      {index===1 && <DelhiTile ui={ui}/>}
      {index===2 && floods.map((f,i)=><mesh key={f[0]} position={geoVector(f[4],f[5]).multiplyScalar(1.012)}><sphereGeometry args={[.007,8,6]}/><meshBasicMaterial color={i===ui.selected?'#fff2c8':'#77ddd3'}/></mesh>)}
    </group></group>
    {(index===0 || index===4) && <OrbitRing/>}
  </group>
}

function Space({ui,ready,fail}){
  const compact=useThree(s=>s.size.width<=720)
  const maps=useMaps(ui.scene,compact,fail)
  const progress=useRef(ui.scene), travel=useRef(0)
  const flight=useRef({to:ui.scene,from:ui.scene,at:0})
  const arrived=useRef(false), diveAt=useRef(null)
  useFrame(({camera,clock,pointer,size})=>{
    if(!arrived.current && maps.small){arrived.current=true;ready()}
    const time=clock.elapsedTime
    const f=flight.current
    if(f.to!==ui.scene){f.from=progress.current;f.to=ui.scene;f.at=time}
    const t=Math.min(1,(time-f.at)/(ui.reduced?.22:1.55))
    const ease=ui.reduced?1:t*t*(3-2*t)
    progress.current=T.MathUtils.lerp(f.from,f.to,ease)
    const streak=f.from===f.to?0:Math.sin(t*Math.PI)
    travel.current=streak
    const mobile=size.width<=720
    const drift=ui.reduced?0:Math.sin(time*.17)*.018+pointer.x*.022
    const bend=ui.reduced?0:streak*(mobile?2.1:1.85)
    camera.position.set(drift-bend,ui.reduced?0:Math.cos(time*.14)*.013,4.8-SPACING*progress.current)
    if(ui.dive){
      diveAt.current??=time
      const p=Math.min(1,(time-diveAt.current)/(ui.reduced?.22:1.28))
      const targetX=mobile?0:2*Math.tan(camera.fov*R/2)*4.8*(size.width/size.height)*.19
      camera.position.x+=targetX*p*p
      camera.position.y+=mobile?.75*p*p:0
      camera.position.z-=3.6*p*p
    }else diveAt.current=null
  },-1)
  return <><ambientLight intensity={1.5}/><directionalLight position={[-3,4,5]} intensity={3}/>
    <Starfield compact={compact} reduced={ui.reduced} travel={travel}/>
    {[0,1,2,3,4].map(i=><Planet key={i} index={i} ui={ui} progress={progress} maps={maps} compact={compact}/>)}
    <Satellite stage={ui.scene} reduced={ui.reduced}/></>
}

class Boundary extends Component {
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  componentDidCatch(){this.props.fail()}
  render(){return this.state.failed?null:this.props.children}
}
export default function OrbitCanvas({ui,ready,fail}){
  const [hidden,setHidden]=useState(document.hidden)
  useEffect(()=>{const onChange=()=>setHidden(document.hidden);document.addEventListener('visibilitychange',onChange);return ()=>document.removeEventListener('visibilitychange',onChange)},[])
  const [supported,setSupported]=useState(false)
  useEffect(()=>{
    const probe=document.createElement('canvas').getContext('webgl2')
    if(!probe){fail();return}
    probe.getExtension('WEBGL_lose_context')?.loseContext()
    setSupported(true)
  },[fail])
  if(!supported)return null
  return <Boundary fail={fail}><Canvas aria-hidden="true" dpr={[1,innerWidth<=720?1.45:1.65]} camera={{fov:44,near:.04,far:130,position:[0,0,4.8]}}
    gl={{alpha:true,antialias:true,powerPreference:'high-performance'}} frameloop={hidden?'never':'always'}
    onCreated={({gl})=>gl.domElement.addEventListener('webglcontextlost',fail,{once:true})}
    >
    <Space ui={ui} ready={ready} fail={fail}/>
  </Canvas></Boundary>
}
