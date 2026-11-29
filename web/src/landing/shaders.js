export const vertex = `
uniform vec3 sunshine; varying vec3 lightView;
varying vec2 geo;
varying vec3 localN;
varying vec3 eye;
varying vec3 facing;
void main(){
  geo=uv; localN=normal; lightView=normalMatrix*sunshine;
  vec4 mv=modelViewMatrix*vec4(position,1.);
  eye=-mv.xyz; facing=normalMatrix*normal;
  gl_Position=projectionMatrix*mv;
}`

// Textures contain display-referred satellite colours. Illumination is evaluated
// in globe coordinates so rotating a globe never moves its geographic terminator.
export const surfaceFragment = `
varying vec2 geo; varying vec3 localN,eye,facing,lightView;
uniform sampler2D dayMap,nightMap,cloudMap,terrainMap,classMap,riverMap;
uniform vec3 sunshine, palette[9], target, sites[7], changes[7];
uniform float mode,clock,scan,activeClass,greenness,split,span,kind,cheap;
float grid(vec2 p){vec2 d=abs(fract(p-.5)-.5)/max(fwidth(p),vec2(.001));return 1.-smoothstep(.1,1.,min(d.x,d.y));}
void main(){
  vec3 n=normalize(localN), view=normalize(eye), f=normalize(facing);
  float limb=pow(1.-max(dot(f,view),0.),3.7);
  vec3 day=texture2D(dayMap,geo).rgb;
  vec2 terrain=texture2D(terrainMap,geo).rg;
  float sun=dot(n,sunshine);
  float daylight=smoothstep(-.14,.25,sun);
  float diffuse=.15+.85*sqrt(max(0.,sun));
  float elev=texture2D(terrainMap,geo+vec2(.0008,.0004)).r-terrain.r;
  vec2 cloudUV=vec2(fract(geo.x+clock*.00055),geo.y);
  float shadow=cheap>.5?0.:texture2D(cloudMap,cloudUV+vec2(.002,.001)).r;
  vec3 color=day*(.17+1.17*diffuse)*(1.-.33*shadow)*(1.+elev*.18);
  vec3 lights=texture2D(nightMap,geo).rgb;
  float light=max(0.,lights.r-.10);
  color+=vec3(1.,.67,.34)*light*(1.-daylight)*1.55;
  vec3 sunView=normalize(lightView);
  float spec=pow(max(dot(normalize(sunView+view),f),0.),36.);
  color+=vec3(.57,.70,.80)*spec*terrain.g*daylight*.77;
  color+=limb*mix(vec3(.37,.12,.045),vec3(.28,.59,.94),daylight)*(.25+.75*daylight);
  if(mode>.5 && mode<3.5){
    int id=int(clamp(floor(texture2D(classMap,geo).r*255./28.+.5),0.,8.));
    float facingLight=.51+.49*max(dot(f,normalize(vec3(-.55,.74,.85))),0.);
    if(mode<1.5){
      vec3 classified=palette[id]*(.8+.35*dot(day,vec3(.333)))*facingLight;
      if(greenness>.01) classified=mix(classified,mix(vec3(.55,.40,.17),vec3(.05,.93,.39),id==1?.96:id==3?.7:id==5?.55:.12),greenness*.79);
      if(activeClass>=0.) classified*=abs(float(id)-activeClass)<.1?1.5:.31;
      float edge=scan*2.3-1.15;
      color=mix(day*facingLight,classified,smoothstep(-.025,.025,edge-f.x));
      color+=vec3(.45,.94,.8)*exp(-abs(edge-f.x)*100.);
    }else if(mode<2.5){
      vec3 river=texture2D(riverMap,geo).rgb;
      float phase=.5+.5*sin(6.283*river.g-clock*2.6);
      float water=id==0?1.:0.;
      float waves=sin(geo.y*1300.+8.*sin(geo.x*310.)+clock*2.);
      float ripple=.5+.5*sin(clock*1.8);
      float fringe=texture2D(riverMap,geo+vec2(.00065*ripple,.0003)).r;
      color=mix(day*.3+vec3(.018,.065,.068),vec3(.018,.16,.24)+.018*waves,water)*facingLight;
      color+=vec3(.18,.84,.95)*(river.r*(.5+.5*phase)+fringe*.32+river.b*.49);
      float coast=abs(terrain.g-texture2D(terrainMap,geo+vec2(.0012,.0006)*ripple).g);
      color+=vec3(.05,.42,.55)*coast*ripple;
      float d=distance(n,target);
      vec2 p=(geo-vec2(atan(-target.z,target.x)/6.283185+.5,asin(target.y)/3.14159+.5))*vec2(34.,21.);
      float wave=.5+.5*sin(17.*length(p)-clock*3.);
      float effect=wave;
      if(kind<.5) effect=exp(-abs(p.y-.12*sin(p.x*7.))*12.)*wave;
      else if(kind<1.5) effect=grid(p*12.)*(.5+.5*sin(p.y*44.+clock*8.));
      else if(kind<2.5) effect=smoothstep(.1,.85,sin(15.*p.x)*cos(p.y*13.)+ripple);
      else if(kind<3.5) effect=exp(-abs(p.y-p.x*.6)*16.)*(.5+.5*sin(18.*p.x-clock*8.));
      else if(kind<4.5) effect=pow(.5+.5*cos(p.x*21.+p.y*4.-clock*2.),4.);
      else if(kind<5.5) effect=max(exp(-length(p-vec2(.2,.1))*8.),exp(-abs(p.x+.24*sin(p.y*7.))*15.)*wave);
      else if(kind<6.5) effect=step(0.,p.x)*exp(-abs(p.y)*8.)*wave;
      else if(kind<7.5) effect=grid(p*7.)*wave;
      else effect=(wave+.5+.5*sin(18.*p.y-clock*3.))*.5;
      color+=mix(vec3(.15,.75,.99),vec3(.77,.96,1.),step(6.5,kind)*step(kind,7.5))*effect*exp(-d*d*95.)*.8;
    }else{
      float side=smoothstep(split-.012,split+.012,f.x);
      color=mix(day*vec3(.75,.72,.65),day*1.06,side)*facingLight;
      for(int i=0;i<7;i++){
        float dist=distance(n,sites[i]);
        float cells=smoothstep(.5,.8,.5+.27*sin(geo.x*1800.)+.26*cos(geo.y*975.));
        float strength=exp(-dist*dist/(.0005+.004*span));
        color=mix(color,changes[i],side*strength*(.55+.45*cells));
      }
      color+=exp(-abs(f.x-split)*180.)*vec3(.56,.91,.9);
    }
    color+=limb*vec3(.08,.22,.28);
  }
  gl_FragColor=vec4(color,1.);
}`
export const cloudsFragment=`
varying vec2 geo;varying vec3 localN;
uniform sampler2D cloudMap;uniform vec3 sunshine;uniform float clock;
void main(){
  float density=texture2D(cloudMap,vec2(fract(geo.x+clock*.00055),geo.y)).r;
  float light=smoothstep(-.15,.72,dot(normalize(localN),sunshine));
  gl_FragColor=vec4(mix(vec3(.12,.15,.21),vec3(.97,.97,.94),light),smoothstep(.46,.99,density)*.91);
}`
export const haloFragment=`
varying vec3 facing,eye,localN; uniform vec3 sunshine;
void main(){
  float edge=pow(clamp(1.+dot(normalize(facing),normalize(eye)),0.,1.),15.);
  float sun=dot(normalize(localN),sunshine);
  vec3 tint=mix(vec3(.72,.25,.12),vec3(.23,.62,1.),smoothstep(-.12,.12,sun));
  gl_FragColor=vec4(tint,edge*(.08+.65*smoothstep(-.22,.55,sun)));
}`
