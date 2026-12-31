import React,{useState,useEffect,useRef} from 'react'
import {Navigate} from 'react-router-dom'
import {useAuth} from '../../context/AuthContext'
import {useUiText} from '../../i18n/language'
import {apiRequest,post} from '../../services/api'
import {ROLE_CONFIG} from '../../data/mockData'

const input='block mt-1.5 w-full rounded-lg border border-slate-300 bg-white p-2.5 text-base font-normal'
const primary='rounded-lg px-4 py-2.5 bg-teal-800 font-semibold text-white disabled:opacity-60'
function HomeIntro(){
 const t=useUiText()
 return <section aria-label={t("Nanded citizen grievance portal")}>
   <small>{t("Local complaints in Nanded")}</small>
   <h1>{t("What needs attention in your area?")}</h1>
   <p>{t("Describe the issue, mark its location and follow the department’s response.")}</p>
 </section>
}

const leaders=[
 {image:'prime-minister.webp',name:'Narendra Modi',role:'Prime Minister of India',source:'https://www.pmindia.gov.in/en/image-gallery/'},
 {image:'maharashtra-chief-minister.webp',name:'Devendra Fadnavis',role:'Chief Minister of Maharashtra',source:'https://aaplesarkar.mahaonline.gov.in/'}
]

function DistrictResources(){
 const t=useUiText()
 return <>
   <section className="district-showcase" aria-labelledby="district-showcase-title">
     <div>
       <h2 id="district-showcase-title">{t("Across Nanded district")}</h2>
       <figure>
         <img src="/assets/hero/sahasrakund.webp" alt={t("Sahasrakund waterfall, Nanded")} width="1200" height="347" loading="lazy"/>
         <figcaption><a href="https://www.maharashtra.gov.in/">{t("Sahasrakund waterfall, Nanded")} · {t("Maharashtra Government")}</a></figcaption>
       </figure>
     </div>
     <div className="district-portraits">
       {leaders.map(leader=><figure key={leader.name}>
         <img src={'/assets/hero/'+leader.image} alt={t(leader.name)} loading="lazy" width="400" height="480"/>
         <figcaption><a href={leader.source}><strong>{t(leader.name)}</strong><span>{t(leader.role)}</span></a></figcaption>
       </figure>)}
       <div className="portrait-strokes" aria-hidden="true"><span/><span/><span/></div>
     </div>
   </section>
   <section className="district-resources" aria-labelledby="district-resources-title">
     <div>
       <h2 id="district-resources-title"><span>{t("Nanded district")}</span> {t("Civic services")}</h2>
       <p>{t("Find Nanded department contacts and explore Maharashtra services and Government of India schemes.")}</p>
       <ul>
         <li><a href="https://nanded.gov.in/en/directory/">{t("District directory")}</a></li>
         <li><a href="https://aaplesarkar.mahaonline.gov.in/">{t("Maharashtra services")}</a></li>
         <li><a href="https://www.myscheme.gov.in/">{t("Government schemes")}</a></li>
       </ul>
     </div>
   </section>
 </>
}

function Field({label,name,type='text',autoComplete,maxLength=128}){
 const t=useUiText()
 return <label className="block text-sm font-semibold">{t(label)}<input className={input} required name={name} type={type} autoComplete={autoComplete} maxLength={maxLength}/></label>
}
export default function AccountPage(){
 const {user,loading,accept}=useAuth()
 const t=useUiText()
 const [mode,view]=useState('login'),[role,choose]=useState('citizen'),[options,list]=useState([])
 const [error,fail]=useState(''),[message,notify]=useState(''),[busy,wait]=useState(false)
 const signup=mode==='register',login=mode==='login',staff=signup&&role!=='citizen'
 useEffect(()=>{if(!staff)return
   apiRequest('/auth/departments').then(r=>list(r.departments)).catch(e=>fail(e.message))
 },[staff,role])
 if(loading)return <main className="p-8" aria-busy="true"/>
 if(user)return <Navigate to={ROLE_CONFIG[user.role].dashboardPath} replace/>
 function change(next,msg=''){view(next);fail('');notify(msg);choose('citizen')}
 async function submit(event){
   event.preventDefault()
   const data=Object.fromEntries(new FormData(event.currentTarget))
   if(signup)data.role=role
   wait(true);fail('');notify('')
   try{
     const r=await post('/auth/'+mode,data)
     if(r.access_token)accept(r)
     else change('login',signup?(role==='worker'?'Waiting for department officer approval.':'Waiting for administrator approval.'):'Password updated. Sign in again.')
   }catch(e){fail(e.message)}finally{wait(false)}
 }
 return <main className="gateway"><div className="heritage account-entry">
   <HomeIntro/>
   <div className="bg-white p-8 text-slate-900">
    <h2>{t(login?'Sign In':signup?'Register':'Forgot Password')}</h2>
    {message&&<p role="status" className="mt-3 text-sm text-teal-800">{t(message)}</p>}
    <form key={mode} className="mt-5 space-y-4" onSubmit={submit}>
     {signup?<><label className="block text-sm font-semibold">Role
       <select value={role} className={input} onChange={e=>{choose(e.target.value);fail('')}}>
         <option value="citizen">Citizen</option><option value="officer">Department Officer</option><option value="worker">Worker</option>
       </select></label><Field name="name" label="Full Name" maxLength={150} autoComplete="name"/></>:
       <Field name="identifier" label={login?'User ID / Email / Phone':'User ID'} maxLength={180} autoComplete="username"/>}
     {!login&&<Field name="contact" label="Phone / Email" maxLength={180}/>}
     {signup&&!staff&&<Field name="ward" label="Address / Ward" maxLength={150} autoComplete="street-address"/>}
     {staff?<label className="block text-sm font-semibold">{t(role==='officer'?'Department':'Worker Role / Trade')}
       <select key={role} required name="department_id" className={input} defaultValue="">
         <option value="">Select</option>{options.map(d=><option key={d.id} value={d.id}>{role==='worker'?d.trade:d.name}</option>)}
       </select></label>:<Field name="password" type="password" autoComplete={login?'current-password':'new-password'} label={mode==='forgot'?'New Password':'Password'}/>}
     {error&&<p role="alert" className="text-sm text-red-800">{t(error)}</p>}
     <button className={primary+' w-full account-submit'} disabled={busy}>{t(login?'Sign In':signup?'Register':'Reset Password')}</button>
    </form>
    <div className="flex justify-between mt-3 text-sm font-semibold">
     {login?<><button disabled={busy} onClick={()=>change('register')}>Register</button><button disabled={busy} onClick={()=>change('forgot')}>Forgot Password</button></>:<button disabled={busy} onClick={()=>change('login')}>Back to Login</button>}
    </div>
   </div>
 </div>{login&&<DistrictResources/>}</main>
}

function Modal({title,close,children}){
 const ref=useRef()
 useEffect(()=>{const el=ref.current;el.showModal();return ()=>el.close()},[])
 return <dialog ref={ref} onCancel={close} aria-label={title} className="m-auto w-[92%] max-w-md rounded-xl p-6 shadow-xl backdrop:bg-slate-900/50">
   <div className="flex justify-between items-center mb-5"><h2 className="font-bold text-lg">{title}</h2><button className="text-sm underline" onClick={close}>Close</button></div>{children}
 </dialog>
}
export function Password(){
 const {accept}=useAuth(),t=useUiText()
 const [open,show]=useState(false),[error,fail]=useState('')
 async function save(e){
   e.preventDefault()
   try{accept(await post('/auth/change',Object.fromEntries(new FormData(e.currentTarget))));show(false)}
   catch(err){fail(err.message)}
 }
 return <><button className="text-xs font-semibold underline" onClick={()=>{fail('');show(true)}}>Change Password</button>
 {open&&<Modal title={t('Change Password')} close={()=>show(false)}>
  <form onSubmit={save} className="space-y-4">
   <Field name="current" label="Current Password" type="password" autoComplete="current-password"/>
   <Field name="password" label="New Password" type="password" autoComplete="new-password"/>
   {error&&<p role="alert" className="text-red-800">{t(error)}</p>}
   <button className={primary}>Save</button>
  </form></Modal>}</>
}
export function Invitations(){
 const {user,refreshDirectory}=useAuth(),t=useUiText()
 const [rows,set]=useState([]),[credential,show]=useState(null),[error,fail]=useState(''),[busy,wait]=useState(false),[copied,mark]=useState(false)
 const title=user.role==='admin'?'Officer Registration Invitations':'Worker Registration Invitations'
 useEffect(()=>{
   let active=true
   const load=()=>apiRequest('/auth/invitations').then(data=>{if(active){set(data);fail('')}}).catch(e=>active&&fail(e.message))
   load();const id=setInterval(load,12000)
   return ()=>{active=false;clearInterval(id)}
 },[user.id,busy])
 async function decide(id,action){
   wait(true);fail('')
   try{
     const data=await post('/auth/invitations/'+id+'/'+action)
     if(data.id){show(data);mark(false);refreshDirectory()}
     set(prev=>prev.filter(r=>r.id!==id))
   }catch(e){fail(e.message)}finally{wait(false)}
 }
 const info=credential&&[t(credential.role==='worker'?'Worker':'Department Officer'),credential.department,t('User ID')+' · '+credential.id,t('Password')+' · '+credential.password].join('\n')
 return <>
 <details className="mb-5 bg-white rounded-xl border border-slate-200 p-4 text-sm">
  <summary className="cursor-pointer font-semibold">{t(title)} ({rows.length})</summary>
  {!rows.length&&<p className="mt-3">No pending requests</p>}
  {rows.map(r=><div key={r.id} className="flex gap-3 flex-wrap items-center border-t mt-3 pt-3">
    <div className="grow break-all"><strong>{r.name}</strong><p>{r.contact}</p><p>{r.department}</p></div>
    <button className={primary} disabled={busy} onClick={()=>decide(r.id,'accept')}>Accept</button>
    <button className="rounded-lg border p-2 text-red-800" disabled={busy} onClick={()=>decide(r.id,'reject')}>Reject</button>
  </div>)}
 </details>
 {error&&<p role="alert" className="text-red-800">{error}</p>}
 {credential&&<Modal title={t('Account approved')} close={()=>show(null)}>
   <p className="whitespace-pre-line leading-8 select-all">{info}</p>
   <button className={primary+' mt-4'} onClick={async()=>{try{await navigator.clipboard.writeText(info);mark(true)}catch{const range=document.createRange();range.selectNodeContents(document.querySelector('dialog[open] p'));const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);mark(document.execCommand('copy'))}}}>{t(copied?'Copied':'Copy')}</button>
 </Modal>}</>
}
