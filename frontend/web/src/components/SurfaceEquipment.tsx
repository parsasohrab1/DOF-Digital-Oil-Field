import { Component, useLayoutEffect, useRef, useState, type ComponentRef, type ReactNode } from 'react'
import { Canvas, useThree } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import { Box3, PerspectiveCamera, Sphere, Vector3 } from 'three'
import './SurfaceEquipment.css'

type V3 = [number, number, number]
type Metric = [string, string, string?]
type Part = { id: string; name: string; english: string; description: string; metrics: Metric[] }
type Valve = { position?: number; status?: string }
export interface SurfaceData {
  surfaceData?: { wellheadPressure?: number; wellheadTemperature?: number; flowRate?: number }
  wellheadEquipment?: {
    christmasTree?: { height?: number; width?: number; status?: string }
    masterValve?: Valve; wingValve?: Valve; chokeValve?: Valve
    pressureGauges?: { name: string; value: number; unit: string }[]
    flowMeter?: { flowRate?: number; unit?: string }
  }
  bop?: { type?: string; pressureRating?: number; stackHeight?: number; status?: string }
}
const steel = '#889daa', dark = '#344650', silver = '#bbc8d1', red = '#a53b38', blue = '#28678b'
const gold = '#dcb455', green = '#357f79'
const value = (n: unknown) => typeof n === 'number' && Number.isFinite(n) ? n.toLocaleString('en-US', { maximumFractionDigits: 2 }) : '—'
const status = (s?: string) => (({open:'باز', closed:'بسته', maintenance:'در تعمیر'} as Record<string,string>)[s || ''] || '—')
const valve = (v?: Valve): Metric[] => [['وضعیت', status(v?.status)], ['موقعیت', value(v?.position), '%']]
const missing: Metric[] = [['وضعیت / تگ تجهیز', 'داده موجود نیست']]
export function makeParts(data: SurfaceData, mode: 'production' | 'drilling'): Part[] {
  const e = data.wellheadEquipment, s = data.surfaceData, b = data.bop
  const p = (id: string, name: string, english: string, description: string, metrics: Metric[] = missing): Part => ({id,name,english,description,metrics})
  if (mode === 'drilling') return [
    p('base','اسپول و اتصال سرچاهی','Wellhead connector','رابط مدل مفهومی بین مجموعه کنترل چاه و سرچاه.'),
    p('spool','اسپول حفاری','Drilling spool','بدنه و خروجی‌های جانبی؛ مشخصات واقعی ارائه نشده است.'),
    p('pipe-ram','رام لوله‌ای','Pipe ram BOP','نمای شماتیک یک ماژول رام؛ وضعیت مستقل در داده ورودی موجود نیست.'),
    p('shear-ram','رام برشی','Shear ram BOP','نوع و پیکربندی واقعی نیازمند نقشه سازنده است.'),
    p('annular','جلوگیری‌کننده حلقوی','Annular BOP','نمای مفهومی بدنه و درپوش حلقوی.'),
    p('hydraulic','خطوط هیدرولیک','Hydraulic control lines','نمای مسیرهای کنترل؛ بدون فرمان عملیاتی.'),
    p('stack','مجموعه BOP','BOP stack','داده تجمیعی مجموعه؛ به هیچ رام خاصی نسبت داده نمی‌شود.', [['نوع ثبت شده', b?.type || '—'],['فشار نامی',value(b?.pressureRating),'psi'],['ارتفاع ثبت‌شده',value(b?.stackHeight),'m'],['وضعیت مجموعه',status(b?.status)]])
  ]
  return [
    p('base','هد و فلنج سرچاهی','Wellhead / casing head','اتصال سطحی چاه و پایه درخت تولید.', [['فشار سرچاهی',value(s?.wellheadPressure),'psi'],['دمای سرچاهی',value(s?.wellheadTemperature),'°C']]),
    p('lower-master','شیر اصلی پایین','Lower master valve','نمای مفهومی شیر اصلی؛ کانال masterValve موجود به این جزء نسبت داده نشده است.'),
    p('master','شیر اصلی','Master valve','اطلاعات کانال masterValve ثبت‌شده؛ موقعیت فیزیکی دقیق نیازمند نقشه تجهیز است.',valve(e?.masterValve)),
    p('cross','بدنه درخت تولید','Christmas tree cross','توزیع مسیرهای جریان در مدل تولید.', [['وضعیت درخت',status(e?.christmasTree?.status)],['ارتفاع ثبت‌شده',value(e?.christmasTree?.height),'m'],['عرض ثبت‌شده',value(e?.christmasTree?.width),'m']]),
    p('swab','شیر سواب','Swab valve','شیر بالایی در نمای مفهومی درخت؛ داده مستقل موجود نیست.'),
    p('wing','شیر جناح تولید','Production wing valve','کانال wingValve ثبت‌شده.',valve(e?.wingValve)),
    p('kill','شیر جناح مقابل','Kill wing valve','نمای شماتیک جناح مقابل؛ داده مستقل تجهیز موجود نیست.'),
    p('choke','شیر کنترل جریان','Choke valve','کانال chokeValve ثبت‌شده.',valve(e?.chokeValve)),
    p('gauge','فشارسنج‌ها','Pressure instrumentation','مقادیر فشارسنج‌های ثبت‌شده برای چاه.', e?.pressureGauges?.length ? e.pressureGauges.map(g => [g.name,value(g.value),g.unit]) : missing),
    p('meter','دبی‌سنج','Flow meter','کانال دبی‌سنج ثبت‌شده.', [['دبی',value(e?.flowMeter?.flowRate),e?.flowMeter?.unit]]),
    p('line','خط خروجی تولید','Production flowline','نمای مسیر خروجی؛ دبی تجمیعی چاه و نه اندازه‌گیری مستقل لوله.', [['دبی چاه',value(s?.flowRate),'bbl/day']])
  ]
}
function Mat({ color = steel }: {color?:string}) { return <meshStandardMaterial color={color} metalness={0.68} roughness={0.34} /> }
function Cylinder({ at=[0,0,0], r=.3, h=.5, color=steel, rotation=[0,0,0], top }: {at?:V3;r?:number;h?:number;color?:string;rotation?:V3;top?:number}) {
  return <mesh position={at} rotation={rotation} castShadow receiveShadow><cylinderGeometry args={[top ?? r,r,h,32]}/><Mat color={color}/></mesh>
}
function Box({ at=[0,0,0], size, color=steel }: {at?:V3;size:V3;color?:string}) {
  return <mesh position={at} castShadow receiveShadow><boxGeometry args={size}/><Mat color={color}/></mesh>
}
function Ring({at=[0,0,0],r=.27,tube=.045,color=silver,rotation=[0,0,0]}:{at?:V3;r?:number;tube?:number;color?:string;rotation?:V3}) {
  return <mesh position={at} rotation={rotation}><torusGeometry args={[r,tube,12,40]}/><Mat color={color}/></mesh>
}
function Flange({at=[0,0,0], r=.48, rotation=[0,0,0]}:{at?:V3;r?:number;rotation?:V3}) {
  return <group position={at} rotation={rotation}>
    <Cylinder r={r} h={.15} color={dark}/><Cylinder r={r*.96} h={.055} at={[0,.085,0]} color={silver}/>
    {Array.from({length:8},(_,i)=>{const a=i*Math.PI/4; return <mesh key={i} position={[Math.cos(a)*r*.78,.14,Math.sin(a)*r*.78]}><cylinderGeometry args={[.047,.047,.12,6]}/><Mat color={silver}/></mesh>})}
  </group>
}
function ValveBody({color=blue, horizontal=false}:{color?:string;horizontal?:boolean}) {
  return <group rotation={horizontal?[0,0,Math.PI/2]:[0,0,0]}>
    <Cylinder r={.32} h={.82} color={color}/><Box size={[.72,.48,.64]} color={color}/>
    <Flange at={[0,.43,0]} r={.46}/><Flange at={[0,-.43,0]} r={.46}/>
    <Cylinder at={[0,0,.42]} r={.23} h={.38} rotation={[Math.PI/2,0,0]} color={dark}/>
    <Cylinder at={[0,0,.72]} r={.085} h={.38} rotation={[Math.PI/2,0,0]} color={silver}/>
    <Ring at={[0,0,.94]} r={.29} tube={.043} color={gold}/>
    {[0,1,2].map(i=><mesh key={i} position={[0,0,.94]} rotation={[0,0,i*Math.PI/3]}><boxGeometry args={[.53,.046,.05]}/><Mat color={gold}/></mesh>)}
    <Cylinder at={[0,0,.95]} r={.09} h={.09} rotation={[Math.PI/2,0,0]} color={silver}/>
  </group>
}
function Gauge({at}:{at:V3}) {
  return <group position={at}>
    <Cylinder r={.055} h={.35} at={[0,-.2,0]}/><Cylinder r={.2} h={.13} rotation={[Math.PI/2,0,0]} color={dark}/>
    <Cylinder r={.16} h={.02} at={[0,0,.08]} rotation={[Math.PI/2,0,0]} color="#e8ebdf"/>
    <Ring r={.17} tube={.02} at={[0,0,.09]}/>
    {Array.from({length:9},(_,i)=>{const a=(i/8)*Math.PI*1.5-Math.PI*.75;return <mesh key={i} position={[Math.sin(a)*.13,Math.cos(a)*.13,.1]} rotation={[0,0,-a]}><boxGeometry args={[.012,.028,.008]}/><Mat color={dark}/></mesh>})}
  </group>
}
function Pick({id, selected, onSelect, at=[0,0,0], marker=[0,0,0], children}:{id:string;selected:string;onSelect:(id:string)=>void;at?:V3;marker?:V3;children:ReactNode}) {
  return <group position={at} onClick={e=>{e.stopPropagation();onSelect(id)}} onPointerOver={e=>{e.stopPropagation();document.body.style.cursor='pointer'}} onPointerOut={()=>{document.body.style.cursor=''}}>
    {children}
    {selected===id && <mesh position={marker} raycast={()=>null}><sphereGeometry args={[.105,16,16]}/><meshBasicMaterial color="#4cf0de" depthTest={false}/></mesh>}
  </group>
}
function Equipment({mode,selected,onSelect}:{mode:'production'|'drilling';selected:string;onSelect:(id:string)=>void}) {
  const common={selected,onSelect}
  const P=Pick
  return <group>
    <mesh position={[0,-.12,0]} receiveShadow><boxGeometry args={[11,.25,6.8]}/><meshStandardMaterial color="#35414a" roughness={.94}/></mesh>
    <gridHelper args={[11,22,'#617584','#465763']} position={[0,.025,0]}/>
    <group name="surface-equipment-model">
    <P {...common} id="base" at={[0,.3,0]} marker={[.6,.25,.6]}><Cylinder r={.63} h={.5} color={dark}/><Flange at={[0,.28,0]} r={.71}/><Flange at={[0,-.23,0]} r={.78}/></P>
    {mode==='production'? <>
      <P {...common} id="lower-master" at={[0,1.05,0]} marker={[.5,0,.55]}><ValveBody/></P>
      <P {...common} id="master" at={[0,2.03,0]} marker={[.5,0,.55]}><ValveBody/></P>
      <P {...common} id="cross" at={[0,3,0]} marker={[0,.32,.48]}><Cylinder h={.92} r={.31} color={blue}/><Cylinder h={1.24} r={.29} rotation={[0,0,Math.PI/2]} color={blue}/><Box size={[.77,.66,.67]} color={blue}/><Flange at={[0,.46,0]} r={.43}/><Flange at={[.65,0,0]} rotation={[0,0,Math.PI/2]} r={.41}/><Flange at={[-.65,0,0]} rotation={[0,0,Math.PI/2]} r={.41}/></P>
      <P {...common} id="swab" at={[0,3.94,0]} marker={[.48,0,.55]}><ValveBody/><Cylinder at={[0,.63,0]} h={.32} r={.24} color={silver}/><Flange at={[0,.81,0]} r={.38}/></P>
      <P {...common} id="wing" at={[1.15,3,0]} marker={[0,.48,.55]}><ValveBody horizontal/></P>
      <P {...common} id="kill" at={[-1.15,3,0]} marker={[0,.48,.55]}><ValveBody horizontal/><Cylinder at={[-.58,0,0]} r={.23} h={.23} rotation={[0,0,Math.PI/2]} color={silver}/></P>
      <P {...common} id="choke" at={[2.13,3,0]} marker={[0,.72,.3]}><Cylinder r={.3} h={.9} rotation={[0,0,Math.PI/2]} color={green}/><Cylinder r={.34} h={.63} at={[0,.23,0]} color={green}/><Flange at={[-.44,0,0]} r={.38} rotation={[0,0,Math.PI/2]}/><Flange at={[.44,0,0]} r={.38} rotation={[0,0,Math.PI/2]}/><Cylinder r={.12} h={.43} at={[0,.66,0]} color={silver}/><Ring at={[0,.94,0]} rotation={[Math.PI/2,0,0]} r={.33} color={gold}/></P>
      <P {...common} id="meter" at={[3.05,3,0]} marker={[0,.6,.25]}><Cylinder r={.25} h={.86} rotation={[0,0,Math.PI/2]} color={silver}/><Flange at={[-.44,0,0]} r={.36} rotation={[0,0,Math.PI/2]}/><Flange at={[.44,0,0]} r={.36} rotation={[0,0,Math.PI/2]}/><Box at={[0,.36,0]} size={[.42,.37,.4]} color={blue}/><Box at={[0,.36,.21]} size={[.31,.19,.02]} color="#092c38"/></P>
      <P {...common} id="line" at={[4.05,3,0]} marker={[0,.36,.15]}><Cylinder r={.18} h={1.16} rotation={[0,0,Math.PI/2]} color={silver}/><Flange at={[.54,0,0]} r={.28} rotation={[0,0,Math.PI/2]}/><Cylinder at={[.58,-1.45,0]} r={.17} h={2.9} color={silver}/><Cylinder at={[.58,0,0]} r={.26} h={.24} color={dark}/><Box at={[.58,.1,0]} size={[.6,.15,.6]} color={dark}/></P>
      <P {...common} id="gauge" at={[0,2.9,.6]} marker={[.65,.65,.1]}><Gauge at={[-.55,.65,0]}/><Gauge at={[.12,.65,.08]}/><Gauge at={[.68,.65,0]}/><Cylinder at={[.08,.12,0]} r={.075} h={1.5} rotation={[0,0,Math.PI/2]} color={silver}/></P>
    </>:<>
      <P {...common} id="spool" at={[0,.98,0]} marker={[.8,0,.4]}><Cylinder r={.52} h={.75} color={red}/><Flange at={[0,.4,0]} r={.67}/><Cylinder r={.21} h={1.9} rotation={[0,0,Math.PI/2]}/><Flange at={[1,0,0]} r={.33} rotation={[0,0,Math.PI/2]}/><Flange at={[-1,0,0]} r={.33} rotation={[0,0,Math.PI/2]}/></P>
      {(['pipe-ram','shear-ram'] as const).map((id,i)=><P key={id} {...common} id={id} at={[0,1.87+i*1.08,0]} marker={[0,.35,.66]}><Box size={[1.55,.85,1.17]} color={red}/><Flange at={[0,.47,0]} r={.71}/><Flange at={[0,-.47,0]} r={.71}/>{[-1,1].map(side=><group key={side} position={[side,0,0]}><Cylinder r={.34} h={.58} rotation={[0,0,Math.PI/2]} color={dark}/><Flange at={[side*.35,0,0]} r={.43} rotation={[0,0,Math.PI/2]}/><Cylinder at={[side*.56,0,0]} r={.26} h={.38} rotation={[0,0,Math.PI/2]} color={red}/></group>)}</P>)}
      <P {...common} id="annular" at={[0,4.04,0]} marker={[.7,.4,.4]}><Cylinder r={.79} top={.65} h={1.08} color={red}/><Flange at={[0,-.53,0]} r={.78}/><Flange at={[0,.56,0]} r={.71}/><Cylinder at={[0,.73,0]} r={.39} h={.25} color={dark}/></P>
      <P {...common} id="hydraulic" marker={[-1.9,3,.6]}>{[-1,1].map(side=><group key={side}><Cylinder at={[side*1.82,2.5,.55]} r={.043} h={2.9} color={gold}/>{[1.87,2.95,4.04].map(y=><Cylinder key={y} at={[side*1.4,y,.55]} r={.045} h={.85} rotation={[0,0,Math.PI/2]} color={gold}/>)}</group>)}</P>
      <P {...common} id="stack" at={[0,5.04,0]} marker={[.45,.2,.3]}><Cylinder h={.38} r={.32} color={dark}/><Flange at={[0,.23,0]} r={.45}/></P>
    </>}
    </group>
  </group>
}
// Fit the entire equipment bounding sphere in both vertical and horizontal fields of view.
export function fitEquipmentDistance(radius:number, aspect:number, fovDegrees:number) {
  const halfVertical = fovDegrees * Math.PI / 360
  const halfHorizontal = Math.atan(Math.tan(halfVertical) * Math.max(aspect, .01))
  return Math.max(radius, .1) * 1.12 / Math.sin(Math.min(halfVertical, halfHorizontal))
}
function FittedOrbit({rotate,mode}:{rotate:boolean;mode:'production'|'drilling'}) {
  const {camera,scene,size}=useThree()
  const controls=useRef<ComponentRef<typeof OrbitControls>>(null)
  useLayoutEffect(()=>{
    const model=scene.getObjectByName('surface-equipment-model')
    if(!model || !(camera instanceof PerspectiveCamera) || !controls.current || size.width<=0 || size.height<=0) return
    model.updateWorldMatrix(true,true)
    const box=new Box3().setFromObject(model)
    if(box.isEmpty()) return
    const sphere=box.getBoundingSphere(new Sphere())
    const orbit=controls.current
    const distance=fitEquipmentDistance(sphere.radius,size.width/size.height,camera.fov)
    const direction=new Vector3(8,4.4,10).normalize()
    camera.position.copy(sphere.center).addScaledVector(direction,distance)
    camera.near=.05
    camera.far=Math.max(200,distance*5)
    camera.updateProjectionMatrix()
    orbit.target.copy(sphere.center)
    orbit.minDistance=Math.max(.8,sphere.radius*.4)
    orbit.maxDistance=Math.max(40,distance*2)
    orbit.update()
    orbit.saveState()
  },[camera,scene,size.width,size.height,mode])
  return <OrbitControls ref={controls} makeDefault enableDamping autoRotate={rotate} autoRotateSpeed={1.1} maxPolarAngle={Math.PI*.49}/>
}
class ViewerBoundary extends Component<{children:ReactNode},{failed:boolean}> {
  state={failed:false}
  static getDerivedStateFromError(){return {failed:true}}
  render(){return this.state.failed?<div className="se-error">نمای سه‌بعدی در این مرورگر در دسترس نیست؛ فهرست تجهیزات و داده‌ها همچنان قابل استفاده است.</div>:this.props.children}
}
export default function SurfaceEquipment({data,wellId,source}:{data:SurfaceData;wellId:string;source:string}) {
  const [mode,setMode]=useState<'production'|'drilling'>('production')
  const [selected,setSelected]=useState('cross')
  const [rotate,setRotate]=useState(false)
  const [reset,setReset]=useState(0)
  const parts=makeParts(data,mode)
  const part=parts.find(p=>p.id===selected)||parts[0]
  const chooseMode=(m:'production'|'drilling')=>{setMode(m);setSelected(m==='production'?'cross':'stack');setReset(n=>n+1)}
  return <section className="surface-equipment" dir="rtl">
    <div className="se-heading"><div><h3>تجهیزات سطح‌الارضی | {wellId}</h3><p>مدل سه‌بعدی مفهومی، بدون مقیاس مهندسی · {source}</p></div><div className="se-tabs"><button type="button" aria-pressed={mode==='production'} onClick={()=>chooseMode('production')}>درخت تولید</button><button type="button" aria-pressed={mode==='drilling'} onClick={()=>chooseMode('drilling')}>مجموعه BOP</button></div></div>
    <div className="se-layout">
      <div className="se-view">
        <div className="se-tools"><button type="button" aria-pressed={rotate} onClick={()=>setRotate(v=>!v)}>{rotate?'توقف چرخش':'چرخش ۳۶۰°'}</button><button type="button" onClick={()=>{setRotate(false);setReset(n=>n+1)}}>نمای کامل / بازنشانی</button><span>کشیدن: چرخش · اسکرول: بزرگ‌نمایی</span></div>
        <div className="se-stage"><ViewerBoundary key={reset}><Canvas shadows dpr={[1,1.5]} camera={{position:[0,6,18],fov:39,near:.05,far:200}} gl={{antialias:true}}>
          <color attach="background" args={['#101b26']}/><ambientLight intensity={1.25}/><directionalLight position={[4,9,5]} intensity={3} castShadow shadow-mapSize={[1024,1024]}/><directionalLight position={[-6,4,-4]} intensity={2.1} color="#bedfff"/><pointLight position={[1,4,6]} intensity={15} color="#e1eeff"/>
          <Equipment mode={mode} selected={part.id} onSelect={setSelected}/>
          <FittedOrbit mode={mode} rotate={rotate}/>
        </Canvas></ViewerBoundary></div>
        <div className="se-legend"><i/> جزء انتخاب‌شده · برای مشاهده اطلاعات روی تجهیز کلیک کنید</div>
      </div>
      <aside className="se-inspector"><div className="se-detail" aria-live="polite"><span className="se-kicker">{source}</span><h4>{part.name}</h4><p className="se-en" dir="ltr">{part.english}</p><p>{part.description}</p><dl>{part.metrics.map(([label,v,u],i)=><div key={i}><dt>{label}</dt><dd dir="auto">{v}{v!=='—'&&u?' '+u:''}</dd></div>)}</dl></div>
        <div className="se-list" aria-label="فهرست اجزای قابل انتخاب">{parts.map(p=><button key={p.id} type="button" aria-pressed={p.id===part.id} onClick={()=>setSelected(p.id)}><span>{p.name}</span><small>{p.english}</small></button>)}</div>
      </aside>
    </div><p className="se-note">نمای صرفاً خواندنی و آموزشی؛ پیکربندی واقعی، تگ‌ها، ابعاد و صلاحیت بهره‌برداری باید با مستندات سازنده و داده‌های میدانی تأیید شوند.</p>
  </section>
}
