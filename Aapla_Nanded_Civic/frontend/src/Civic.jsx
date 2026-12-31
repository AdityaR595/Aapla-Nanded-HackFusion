import React,{useEffect,useRef,useState} from 'react'
import {Accessibility,Pause,Play,X,ArrowRight,ClipboardPen,HardHat,Landmark,Users} from 'lucide-react'
import {useLocation} from 'react-router-dom'
import {localPreview} from './services/api'
import {useUiLanguage,setUiLanguage,useUiText} from './i18n/language'

const profiles={
 'Seizure Safe':['Pause animations','Low saturation'],
 'Color Blindness':['High saturation','Highlight links'],
 'Low Vision':['Big cursor','Highlight links'],
 'Senior Citizens':['Line height','Big cursor'],
 'Visually Impaired':['Highlight links','Line height'],
 'Motor Impairment':['Big cursor','Highlight links','Pause animations'],
 'Dyslexia':['Dyslexia font','Letter spacing','Line height'],
 'Cognitive / ADHD':['Reading guide','Pause animations','Hide images']
}
const filters={'Monochrome':'grayscale(1)','High saturation':'saturate(1.7)','Low saturation':'saturate(.45)','Dark mode':'invert(.92) hue-rotate(180deg)','Invert colors':'invert(1)'}
const tools=['Letter spacing','Line height','Dyslexia font','Highlight links','Hide images','Reading guide','Big cursor','Pause animations']
const advice={
 'Report a problem':'Open Citizen, describe the issue and choose its location. Generate a draft, check the details and confirm submission.',
 'Track a grievance':'Open My Cases in the Citizen portal. Find your NIV reference and review the resolution timeline.',
 'Review a repair':'In My Cases, open the officer-verified report. Check the photos, then confirm or dispute the repair.',
 'Protect my details':'Mark a report as privacy-sensitive before filing. Open Privacy & data for processing and access records.'
}
export function RoleIcon({role}){
 const Icon={citizen:Users,officer:ClipboardPen,worker:HardHat,admin:Landmark}[role]
 return <Icon aria-hidden size={23}/>
}
export function Leadership(){
 return <section className="leaders">{[['NM','Shri Narendra Modi','Hon’ble Prime Minister'],['CM','Chief Minister','Government of Maharashtra'],['DC','District Collector','Nanded District']].map(([id,name,title])=><div key={id}><span><b>{id}</b><img alt="" src={'/assets/dignitaries/'+id+'.jpg'} onError={e=>e.currentTarget.hidden=true}/></span><div><strong>{name}</strong><small>{title}</small></div></div>)}</section>
}
export function GovReveal({children}){
 const ref=useRef()
 useEffect(()=>{
  if(!window.IntersectionObserver)return
  const observer=new IntersectionObserver(entries=>entries.forEach(e=>{
   if(e.isIntersecting){e.target.classList.add('arrive');observer.unobserve(e.target)}
  }),{threshold:.01,rootMargin:'0px 0px 120px 0px'})
  observer.observe(ref.current)
  return ()=>observer.disconnect()
 },[])
 return <div ref={ref}>{children}</div>
}
function Lotus(){
 return <svg viewBox="0 0 48 48" aria-hidden="true"><path fill="#15803d" d="M24 41Q6 41 3 23Q18 24 24 41Q30 24 45 23Q42 41 24 41"/><path fill="#ea580c" d="M24 36Q10 24 24 5Q38 24 24 36M20 33Q7 29 8 14Q16 17 20 33M28 33Q41 29 40 14Q32 17 28 33"/><circle cx="24" cy="29" r="8" fill="white" stroke="#0b3d91"/>{Array.from({length:24},(_,i)=><path key={i} transform={'rotate('+15*i+' 24 29)'} stroke="#0b3d91" strokeWidth=".55" d="M24 29V21"/>)}</svg>
}
export function CivicThemeProvider({children}){
 const {pathname}=useLocation()
 const uiLanguage=useUiLanguage()
 const text=useUiText()
 const preview=localPreview&&['/','/preview'].includes(pathname)
 const [theme,choose]=useState(()=>{try{return localStorage.getItem('civic')||'blue'}catch{return 'blue'}})
 const [options,setOptions]=useState([]),[scale,size]=useState(100),[paused,pause]=useState(false)
 const [grid,layout]=useState(true),[lang,voice]=useState(null),[answer,reply]=useState(''),[profile,pick]=useState('')
 const drawer=useRef(),help=useRef(),guide=useRef(),line=useRef()
 const has=name=>options.includes(name)
 function toggle(name){
  pick('')
  setOptions(has(name)?options.filter(x=>x!==name):[...options.filter(x=>!(filters[name]&&filters[x])),name])
 }
 useEffect(()=>{
  const root=document.documentElement
  root.dataset.civicTheme=theme
  try{localStorage.setItem('civic',theme)}catch{}
  root.style.setProperty('--font-scale',scale/100)
  root.classList.toggle('ux-pause-anim',has('Pause animations'))
 },[theme,scale,options])
 useEffect(()=>{
  const root=document.documentElement
  const syncSize=()=>{
   const legacy=root.style.fontSize||'100%'
   if(root.style.getPropertyValue('--legacy-size')!==legacy) root.style.setProperty('--legacy-size',legacy)
  }
  const observer=new MutationObserver(syncSize)
  observer.observe(root,{attributes:true,attributeFilter:['style']})
  syncSize()
  function key(e){if(e.ctrlKey&&e.key==='F2'){e.preventDefault();drawer.current.open?drawer.current.close():drawer.current.showModal()}}
  function move(e){if(line.current)line.current.style.top=e.clientY+12+'px'}
  window.addEventListener('keydown',key);window.addEventListener('pointermove',move)
  return ()=>{observer.disconnect();window.removeEventListener('keydown',key);window.removeEventListener('pointermove',move)}
 },[])
 function read(){
  window.speechSynthesis.cancel()
  const utterance=new SpeechSynthesisUtterance(document.getElementById('portal-content').innerText)
  utterance.lang=lang || uiLanguage+"-IN"
  window.speechSynthesis.speak(utterance)
 }
 const noticePaused=paused||has('Pause animations')
 const tile=name=><button key={name} aria-pressed={has(name)} onClick={()=>toggle(name)}>{text(name)}</button>
 return <>
 <div id="app-visual-root" data-tools={options.join('|')} style={{filter:options.map(x=>filters[x]).filter(Boolean).join(' ')||'none'}}>
 <div className="civicbar"><div><span>महाराष्ट्र शासन　|　Government of Maharashtra</span><a href="#portal-content">Skip to Main Content</a>
 <nav>{['orange','blue','green'].map((color,i)=><button key={color} style={{background:['#c2410c','#0b3d91','#15803d'][i]}} aria-label={color+' theme'} aria-pressed={theme===color} onClick={()=>choose(color)}/>)}</nav>
 <button onClick={()=>size(Math.max(90,scale-10))}>A−</button><button onClick={()=>size(100)}>A</button><button onClick={()=>size(Math.min(150,scale+10))}>A+</button>
 <select value={uiLanguage} aria-label="Language" onChange={e=>setUiLanguage(e.target.value)}>
  <option value="mr" lang="mr">मराठी</option><option value="hi" lang="hi">हिन्दी</option><option value="en" lang="en">{'English'}</option>
 </select>
 <button onClick={()=>drawer.current.showModal()}>Accessibility · Ctrl+F2</button></div></div>
 {(preview||pathname==="/" )&&<header className="mast"><img src="/assets/emblem.svg" alt="Satyameva Jayate"/><img src="/assets/logo.jpeg" alt=""/><div><strong>आपला नांदेड</strong><p>Aapla Nanded</p></div><nav><a href="https://www.india.gov.in/">india.gov.in ↗</a><a href="https://www.digitalindia.gov.in/">Digital India ↗</a></nav></header>}
 {['/','/preview'].includes(pathname)&&<div className="bulletin"><b>Notice</b><div><span style={{animationPlayState:noticePaused?'paused':'running'}}>{'Save your grievance reference to track its progress.'}　 •　 Report civic issues in Marathi, Hindi or English.　 •　 Review the repair evidence before confirming resolution.</span></div><button aria-label={noticePaused?'Play notices':'Pause notices'} onClick={()=>pause(!paused)}>{noticePaused?<Play size={16}/>:<Pause size={16}/>}</button></div>}
 <div id="portal-content" tabIndex={-1}><GovReveal>{children}</GovReveal></div>
 </div>
 {has('Reading guide')&&<div ref={line} className="readingline"/>}
 <button className="accesskey" aria-label="Open accessibility options" onClick={()=>drawer.current.showModal()}><Accessibility/></button>
 <button className="namaste" onClick={()=>guide.current.showModal()} aria-label="Namaste Nanded"><Lotus/><strong>Namaste Nanded</strong><span>Hi there 👋🏻<br/>Welcome to <b>Namaste Nanded</b>. Get help with reports, tracking and repair reviews.</span></button>
 <dialog className="civicdrawer" ref={guide} aria-label="Namaste Nanded"><header>Namaste Nanded<button aria-label="Close guide" onClick={()=>guide.current.close()}><X/></button></header><section><h2>How can I help?</h2>{Object.keys(advice).map(q=><button key={q} onClick={()=>reply(q)}>{text(q)}<ArrowRight size={16}/></button>)}<p role="status">{text(advice[answer])}</p></section></dialog>
 <dialog className="civicdrawer ux" ref={drawer} aria-label="Accessibility options">
 <header>Accessibility options · UX4G<button aria-label="Close options" onClick={()=>drawer.current.close()}><X/></button></header>
 <section><button onClick={()=>layout(!grid)}>{grid?'List view':'Grid view'}</button>
 <details><summary>Accessibility profiles</summary>{Object.entries(profiles).map(([name,items])=><button key={name} aria-pressed={profile===name} onClick={()=>{pick(name);setOptions(items);size(['Low Vision','Senior Citizens','Visually Impaired'].includes(name)?130:100)}}>{text(name)}</button>)}</details>
 <h2>Colour adjustment</h2><div className={grid?'tiles':''}>{Object.keys(filters).map(tile)}</div>
 <h2>Text and reading</h2><div className={grid?'tiles':''}><button onClick={()=>size(Math.min(150,scale+10))}>Bigger text</button><button onClick={()=>size(Math.max(90,scale-10))}>Smaller text</button>{tools.map(tile)}</div>
 <h2>Read page aloud</h2><select aria-label="Reading voice" value={lang || uiLanguage+"-IN"} onChange={e=>voice(e.target.value)}><option value="en-IN">English</option><option value="mr-IN">मराठी</option><option value="hi-IN">हिन्दी</option></select>
 <div className="tiles"><button disabled={!window.speechSynthesis} onClick={read}>Read aloud</button><button onClick={()=>window.speechSynthesis?.cancel()}>Stop</button>
 <button onClick={()=>{setOptions([]);size(100);pick('');voice(null);window.speechSynthesis?.cancel()}}>Reset</button><button onClick={()=>help.current.showModal()}>Need help?</button></div></section></dialog>
 <dialog className="civicdrawer" ref={help}><header>Accessibility help<button aria-label="Close help" onClick={()=>help.current.close()}><X/></button></header><section>Use Ctrl+F2 to open options. Select a profile or individual settings. Press Escape to return to the page. Voices depend on your device. Reset clears the reading adjustments.</section></dialog>
 </>
}
