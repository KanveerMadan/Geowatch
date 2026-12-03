// All scattering lengths below are expressed in Earth radii. Materials output
// linear scene radiance; the HDR compositor applies bloom and the display curve once.
export const vertex = `
varying vec3 pos;
varying vec2 tileUv;
void main(){pos=position;tileUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}
`
const common = `
precision highp float;
varying vec3 pos;varying vec2 tileUv;
uniform vec3 sun,eye;
uniform float clock,exposureScale;
const float PI=3.14159265359;
const float TAU=6.28318530718;
vec2 uvFor(vec3 n){return vec2(fract(atan(-n.z,n.x)/TAU+.5),asin(clamp(n.y,-1.,1.))/PI+.5);}
vec3 linearRGB(vec3 c){return pow(max(c,vec3(0.)),vec3(2.2));}
vec3 east(vec3 n){return normalize(vec3(n.z,0.,-n.x)+vec3(.000001,0.,0.));}
float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
float detailNoise(vec2 p){return .55*noise(p)+.29*noise(p*2.17+7.)+.16*noise(p*5.1-3.);}
vec2 hit(vec3 o,vec3 d,float radius){float b=dot(o,d),c=dot(o,o)-radius*radius,h=b*b-c;if(h<0.)return vec2(1e4,-1e4);h=sqrt(h);return vec2(-b-h,-b+h);}
float fresnel(float v){return .021+.979*pow(1.-clamp(v,0.,1.),5.);}
float specular(vec3 n,vec3 light,vec3 view,float rough){
  vec3 h=normalize(light+view);float nh=max(dot(n,h),0.),nl=max(dot(n,light),0.),nv=max(dot(n,view),.001);
  float a=rough*rough,a2=a*a,k=(rough+1.)*(rough+1.)*.125;
  float den=nh*nh*(a2-1.)+1.;
  float d=a2/(PI*den*den+.00001);
  float geom=nl/(nl*(1.-k)+k)*nv/(nv*(1.-k)+k);
  return d*geom*fresnel(dot(h,view))/(4.*nv+.001);
}
`
const closing=`
#include <tonemapping_fragment>
#include <colorspace_fragment>
`
export const atmosphere=common+`
void main(){
 vec3 ray=normalize(pos*1.016-eye);vec2 outer=hit(eye,ray,1.016);
 float lo=max(0.,outer.x),hi=outer.y;
 vec2 ground=hit(eye,ray,.9998);if(ground.x>0.)hi=min(hi,ground.x);
 if(hi<=lo)discard;
 vec3 betaR=vec3(35.,82.,199.);float betaM=24.;
 float mu=dot(ray,sun),phaseR=3./(16.*PI)*(1.+mu*mu);
 float g=.76,phaseM=(1.-g*g)/(4.*PI*pow(max(.015,1.+g*g-2.*g*mu),1.5));
 float ds=(hi-lo)/7.;vec2 depth=vec2(0.);vec3 radiance=vec3(0.);
 for(int i=0;i<7;i++){
   vec3 p=eye+ray*(lo+(float(i)+.5)*ds);float h=max(length(p)-1.,0.);
   vec2 dens=exp(-h/vec2(.00127,.00022));depth+=dens*ds*.5;
   // Sample optical depth from this point towards the sun, including the
   // planet's shadow. Blue light takes the longer, more attenuated twilight path.
   vec2 shadow=hit(p,sun,1.);float lit=shadow.x>0. && shadow.y>shadow.x?0.:1.;
   float toSun=max(0.,hit(p,sun,1.016).y);vec2 sunDepth=vec2(0.);
   for(int j=0;j<4;j++){
     float a=float(j)/4.,b=float(j+1)/4.;
     float dist=(a*a+b*b)*.5*toSun;
     float sh=max(length(p+sun*dist)-1.,0.);
     sunDepth+=exp(-sh/vec2(.00127,.00022))*(b*b-a*a)*toSun;
   }
   vec2 total=depth+sunDepth;
   vec3 attenuation=exp(-betaR*total.x-vec3(betaM)*total.y);
   radiance+=lit*attenuation*(dens.x*betaR*phaseR+dens.y*betaM*phaseM)*ds*3.15;
   depth+=dens*ds*.5;
 }
 float opacity=1.-exp(-dot(betaR,vec3(.2126,.7152,.0722))*depth.x-betaM*depth.y);
 gl_FragColor=vec4(radiance*exposureScale,max(opacity,.0001));
 `+closing+`
}`

export const cloud=common+`
uniform sampler2D cloudMap;uniform float cloudOpacity;
float density(vec2 uv){return smoothstep(.51,.965,texture2D(cloudMap,uv).r);}
void main(){
 vec3 n=normalize(pos);vec2 uv=uvFor(n)+vec2(clock*.00011,0.);
 vec3 e=east(n),north=cross(n,e),view=normalize(eye-pos);
 vec2 ls=vec2(dot(sun,e),dot(sun,north));float cs=density(uv);
 float ahead=density(uv+ls*.0017),back=density(uv-ls*.0012);
 float relief=clamp((cs-ahead)*1.8,-.45,.45);
 float light=smoothstep(-.085,.23,dot(n,sun));
 vec3 tint=mix(vec3(.048,.07,.106),vec3(.93,.94,.96),light);
 vec2 parallax=vec2(dot(view,e),dot(view,north))*.0012/max(.28,dot(n,view));
 float column=.45*cs+.35*density(uv+parallax*.45)+.20*density(uv+parallax);
 float thick=1.-exp(-column*1.53/max(.41,dot(n,view)));
 vec3 illumination=tint*(.14+light*(.35+.85*max(dot(n,sun),0.)+relief));
 illumination+=vec3(1.,.53,.23)*.17*exp(-abs(dot(n,sun))/.11)*max(0.,cs-back);
 gl_FragColor=vec4(illumination*exposureScale,thick*.85*cloudOpacity*(1.-.43*smoothstep(.63,.99,abs(n.y))));
 `+closing+`
}`

export const ground=common+`
uniform sampler2D dayMap,nightMap,cloudMap,topoMap,biomes,beforeMap,afterMap;
uniform float mode,selected,zoom,wipe,highTile,cloudAmount;
uniform vec3 palette[9],dubai;
void main(){
 vec3 n=normalize(pos);vec3 e=east(n),north=cross(n,e);vec2 uv=uvFor(n);
 vec3 view=normalize(eye-pos);vec3 geo=texture2D(topoMap,uv).rgb;
 float ocean=smoothstep(.12,.52,geo.b);
 vec3 terrainN=normalize(n-(geo.r-.5)*e*1.25-(geo.g-.5)*north*1.25);
 float wind=noise(uv*190.+vec2(clock*.022,0.));
 vec3 seaN=normalize(n+.014*e*(wind-.5)+.009*north*sin(uv.y*380.+wind*3.+clock*.19));
 vec3 norm=normalize(mix(terrainN,seaN,ocean));
 float ndl=dot(norm,sun),daylight=smoothstep(-.10,.13,ndl);
 vec3 albedo=linearRGB(texture2D(dayMap,highTile>.5?tileUv:uv).rgb);
 vec3 shadowUV=vec3(dot(sun,e),dot(sun,north),0.);
 vec2 cuv=uv+vec2(clock*.00011,0.)+shadowUV.xy*.0014/max(.28,dot(n,sun));
 float shade=smoothstep(.51,.97,texture2D(cloudMap,cuv).r)*cloudAmount;
 float diffuse=.017+daylight*(.15+1.18*max(ndl,0.));
 vec3 light=vec3(1.06,.99,.91);
 float stars=pow(max(0.,texture2D(nightMap,uv).r-.095),1.4);
 vec3 col=albedo*light*diffuse*(1.-.34*shade)+vec3(1.,.62,.23)*stars*(1.-daylight)*1.15;
 float rough=mix(.29,.18,smoothstep(.55,1.,geo.b))+.02*(wind-.5);
 col+=ocean*(1.-shade)*specular(norm,sun,view,rough)*light*1.8;
 if(mode>.5 && mode<1.5){
   vec3 c=texture2D(biomes,uv).rgb;int a=int(clamp(floor(c.r*255./28.+.5),0.,8.)),b=int(clamp(floor(c.g*255./28.+.5),0.,8.));
   vec3 p=mix(palette[a],palette[b],c.b);float id=mix(float(a),float(b),c.b);
   float waterClass=1.-smoothstep(.30,.72,abs(id));
   float trees=1.-smoothstep(.30,.72,abs(id-1.));
   float built=1.-smoothstep(.30,.72,abs(id-2.));
   float farms=1.-smoothstep(.30,.72,abs(id-3.));
   float bare=1.-smoothstep(.30,.72,abs(id-4.));
   float grass=1.-smoothstep(.30,.72,abs(id-5.));
   float snow=1.-smoothstep(.30,.72,abs(id-6.));
   float wetland=1.-smoothstep(.30,.72,abs(id-7.));
   float canopy=detailNoise(uv*105.+vec2(13.,-7.));
   float grit=detailNoise(uv*135.-vec2(4.,17.));
   float rows=.5+.5*sin((uv.x*.72+uv.y*1.34)*175.+detailNoise(uv*25.)*3.);
   float blocks=(smoothstep(.82,.98,fract(uv.x*76.))+smoothstep(.84,.98,fract(uv.y*68.)))*.5;
   vec3 material=p;
   // Water keeps its photographic satellite texture; land gets broad, readable material grain.
   material=mix(material,albedo,waterClass);
   material=mix(material,p*mix(.70,1.07,canopy),trees);
   material=mix(material,p*mix(.84,1.08,blocks),built);
   material=mix(material,p*mix(.78,1.13,rows),farms);
   material=mix(material,p*mix(.78,1.12,grit),bare);
   material=mix(material,p*mix(.76,1.10,detailNoise(uv*95.)),grass);
   material=mix(material,mix(vec3(.36,.49,.55),p,light*.72+.28),snow);
   material=mix(material,mix(vec3(.025,.19,.19),p,detailNoise(uv*250.)),wetland);
   float reliefTone=mix(.72,1.24,dot(albedo,vec3(.299,.587,.114)));
   col=material*(.13+diffuse*1.08)*mix(.86,1.16,dot(albedo,vec3(.333)))*mix(1.,reliefTone,.34);
   vec3 classNormal=normalize(mix(terrainN,seaN,waterClass*.9+wetland*.34));
   col+=(waterClass*1.2+wetland*.24)*light*specular(mix(classNormal,seaN,waterClass),sun,view,.22)*1.15;
   col+=snow*specular(terrainN,sun,view,.46)*light*.18;
   float chosen=mix(1.-step(.1,abs(float(a)-selected)),1.-step(.1,abs(float(b)-selected)),c.b);
   if(selected>=0.)col=col*mix(.24,1.18,chosen)+p*chosen*.24;
 }
 if(mode>2.5){
   // Keep the coast fixed to the curved surface and narrow its geographic
   // field of view continuously from the entire hemisphere to Palm Jumeirah.
   float a=acos(clamp(dot(n,dubai),-.99999,.99999)),k=exp(-zoom*6.73);
   vec3 tangent=normalize(n-dubai*dot(n,dubai)+vec3(.0000001));
   vec3 mapped=normalize(dubai*cos(a*k)+tangent*sin(a*k));
   vec2 ll=vec2(atan(-mapped.z,mapped.x),asin(mapped.y))*180./PI;
   vec2 city=(ll-vec2(55.135,25.115))/vec2(.435,.395)+vec2(.115,.455);
   vec3 base=linearRGB(texture2D(dayMap,uvFor(mapped)).rgb)*(.55+.6*max(dot(n,view),0.));
   col=base;
   if(all(greaterThan(city,vec2(0.))) && all(lessThan(city,vec2(1.)))){
     vec3 old=texture2D(beforeMap,city).rgb,now=texture2D(afterMap,city).rgb;
     float contrast=length(now)-length(old);float reclaimed=smoothstep(.15,.5,contrast)*(1.-smoothstep(.16,.43,length(old)));
     float developed=smoothstep(.27,.65,length(now-old))*(1.-reclaimed);
     float coord=dot(n,east(dubai));
     float which=smoothstep(wipe-.013,wipe+.013,coord);
     vec3 image=linearRGB(mix(old,now,which));
     image+=which*(vec3(.42,.22,.035)*reclaimed+vec3(.025,.105,.105)*developed);
     float edge=smoothstep(.0,.037,min(min(city.x,city.y),min(1.-city.x,1.-city.y)));
     col=mix(col,image*(.72+.4*max(dot(n,view),0.)),edge);
   }
   float line=abs(dot(n,east(dubai))-wipe);
   col+=vec3(.41,.83,.8)*exp(-line*240.)*.8;
 }
 gl_FragColor=vec4(col*exposureScale,1.);
 `+closing+`
}`

export const water=common+`
uniform vec3 focus;uniform float kind;uniform sampler2D oceanMap;
float wave(vec2 p,vec2 dir,float k,float speed){return sin(dot(p,dir)*k+clock*speed);}
void main(){
 vec3 n=normalize(pos),v=normalize(eye-pos),e=east(n),b=cross(n,e);
 vec2 p=uvFor(n)*vec2(44.,22.);float t=clock;
 vec2 advect=vec2(t*.010,-t*.006);vec2 warp=vec2(noise(p*.42),noise(p*.57+9.))*.11;
 vec2 q=p+warp;
 vec3 broad=texture2D(oceanMap,fract(q*.80+advect)).rgb;
 vec3 chopMap=texture2D(oceanMap,fract(mat2(.8,-.6,.6,.8)*q*2.45-advect*1.7)).rgb;
 vec2 slope=(broad.rg-.5)*.58+(chopMap.rg-.5)*.25;
 float wx=slope.x,wy=slope.y;
 vec3 fe=east(focus),fb=cross(focus,fe);vec2 s=vec2(dot(n,fe),dot(n,fb));
 float r=length(s),envelope=exp(-r*r*32.)*smoothstep(.42,.76,dot(focus,n));
 float pulse=.5+.5*cos(8.*s.x-t*1.1);
 float field=0.,ice=0.;
 if(kind<.5)field=exp(-abs(s.y-.12*sin(6.*s.x+t*.4))*18.)*pulse;
 else if(kind<1.5){vec2 tile=fract(s*12.)-.5;field=pow(.5+.5*cos(length(tile)*22.-t*4.+hash(floor(s*12.))*TAU),5.)*exp(-length(tile)*2.);}
 else if(kind<2.5)field=smoothstep(.43,.67,detailNoise(s*14.+t*.08))*(.6+.4*pulse);
 else if(kind<3.5)field=exp(-abs(s.y-.11*sin(s.x*8.))*28.)*pow(.5+.5*cos(20.*s.x-t*4.),2.);
 else if(kind<4.5)field=pow(.5+.5*cos(22.*s.y+5.*s.x*s.x-t*1.4),6.);
 else if(kind<5.5)field=pow(.5+.5*cos(r*32.-t*2.4),5.)*exp(-r*2.);
 else if(kind<6.5)field=smoothstep(-.12,.0,s.x)*exp(-abs(s.y)/(max(.02,.08+s.x*.4)))*pulse;
 else if(kind<7.5){ice=smoothstep(.51,.6,detailNoise(s*32.+t*.06));field=ice;}
 else field=.5*pow(.5+.5*cos(28.*s.y+9.*s.x-t*1.7),4.)+.5*pow(.5+.5*cos(23.*s.x-12.*s.y+t),4.);
 float ripplePhase=r*175.-t*4.2+detailNoise(p*1.9)*8.;
 float localCrest=smoothstep(.78,.97,.5+.5*sin(ripplePhase))*envelope;
 float effect=field*envelope;
 vec3 normal=normalize(n+e*(wx+effect*.10)+b*(wy+effect*.13));
 float nl=dot(normal,sun),nv=max(dot(v,normal),0.),light=smoothstep(-.13,.31,nl);
 vec3 deep=mix(vec3(.001,.007,.018),vec3(.004,.031,.046),detailNoise(p*.07)*light);
 vec3 col=deep*(.25+light*(.45+.65*max(nl,0.)));
 col+=vec3(.045,.12,.20)*fresnel(nv)*(.18+light*.82);
 col+=vec3(1.,.87,.64)*specular(normal,sun,v,.205)*2.3;
 float chop=detailNoise(q*.42+vec2(t*.04,-t*.015));
 float crest=smoothstep(.74,.95,broad.b+.12*(chopMap.b-.5));
 col+=vec3(.006,.024,.031)*chop*(.35+.65*light);
 float foam=clamp(crest*.045+localCrest*(.16+.14*field)+effect*(.08+.12*detailNoise(p*1.9))+ice*envelope*.4,0.,.64);
 col=mix(col,vec3(.42,.66,.68)*(.2+.8*light),foam);
 gl_FragColor=vec4(col*exposureScale,1.);
 `+closing+`
}`
