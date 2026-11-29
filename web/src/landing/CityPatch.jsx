import { useEffect, useRef } from 'react'
import { classes } from './content.js'

// Illustrative Delhi floodplain. Draw lots first, then streets, the river and roofs.
export function drawDelhi(canvas, {green, buildings, focus}) {
    const ctx=canvas.getContext('2d')
    const w=640,h=300
    let seed=971
    const rnd=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296)
    const color=(i)=> green?['#254f77','#178350','#966d49','#9eb044','#af8550','#67a762','#b9cdc7','#398d77'][i]:classes[i][1]
    const paint=(i)=>{ctx.globalAlpha=focus<0 || focus===i?1:.28;ctx.fillStyle=color(i)}
    ctx.clearRect(0,0,w,h);ctx.fillStyle='#101d23';ctx.fillRect(0,0,w,h)
    ctx.save();ctx.translate(w/2,h/2);ctx.rotate(-.22)
    for(let y=-240;y<240;y+=15){for(let x=-380;x<380;x+=22){
      const r=rnd(),city=x<15 || x>220
      const id=city?(r<.82?2:r<.9?1:4):(r<.5?3:r<.79?5:r<.92?1:7)
      paint(id);ctx.fillRect(x,y,20,13)
      if(city && id===2){
        for(let i=0;i<5;i++){
          const bx=x+rnd()*13,by=y+rnd()*8
          ctx.fillStyle=buildings?'#67504c':'#bb715e';ctx.fillRect(bx,by,4,4)
          ctx.fillStyle=buildings?'#ffe6c5':'#ed9881';ctx.fillRect(bx,by-(buildings?4:1),4,3)
        }
      }
    }}
    ctx.restore();ctx.globalAlpha=1
    function river(width,c){ctx.lineWidth=width;ctx.strokeStyle=c;ctx.beginPath();ctx.moveTo(349,-20);ctx.bezierCurveTo(457,60,284,152,411,324);ctx.stroke()}
    river(47,color(7));river(31,color(0));ctx.lineWidth=4;ctx.strokeStyle='#d3c7ac';ctx.beginPath();ctx.moveTo(-5,239);ctx.lineTo(164,190);ctx.lineTo(340,195);ctx.lineTo(650,92);ctx.stroke()
}
export default function CityPatch({green, buildings, focus}) {
  const ref=useRef(null)
  useEffect(()=>drawDelhi(ref.current,{green,buildings,focus}),[green,buildings,focus])
  return <canvas ref={ref} width="640" height="300" aria-label="Illustrative classification of streets, floodplain and building footprints in Delhi"/>
}
