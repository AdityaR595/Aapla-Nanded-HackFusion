import {transmit} from '../services/outbox'
import React,{createContext,useContext,useState,useEffect,useCallback,useRef} from 'react';
import {apiRequest,post} from '../services/api';
import {useAuth} from './AuthContext';
const Context=createContext(null);
export const useGrievances=()=>useContext(Context);
export function GrievanceProvider({children}){
 const {user,backendOnline}=useAuth();
 const [grievances,setCases]=useState([]),[auditLogs,setAudit]=useState([]),[publicSummary,setSummary]=useState([]),[publicMarkers,setMarkers]=useState([]),[error,setError]=useState('');
 const [owner,setOwner]=useState(null);
 const [pageLimit,setPageLimit]=useState(300),[hasMore,setHasMore]=useState(false);
 const [revision,bump]=useState(0);const refreshFromBackend=useCallback(()=>bump(n=>n+1),[]);
 const key=useRef(null);
 useEffect(()=>{setCases([]);setAudit([]);key.current=null;setPageLimit(300);setHasMore(false);},[user?.id]);
 useEffect(()=>{let active=true;async function read(){
  try{const [s,m]=await Promise.all([apiRequest('/public/summary'),apiRequest('/public/hotspots')]);if(active){setSummary(s);setMarkers(m.items);}}catch(e){if(active)setError(e.message);}
  if(!user)return;
  try{let items=[],page,cursor=null;do{page=await apiRequest('/grievances?limit=100'+(cursor?'&before_id='+cursor:''));items.push(...page.items);cursor=page.next_before_id;}while(active&&cursor&&items.length<pageLimit);if(active){setCases(items);setHasMore(!!cursor);setOwner(user.id);setError('');}
   if(user.role==='officer'){const a=await apiRequest('/ai/audit-logs');if(active)setAudit(a.logs);}
  }catch(e){if(active){setError(e.message);if(e.status===401){setCases([]);setAudit([]);}}}
 }if(backendOnline)read();const timer=setInterval(()=>{if(backendOnline)read()},30000);return()=>{active=false;clearInterval(timer);};},[user,backendOnline,revision,pageLimit]);
 async function createGrievance(p){const signature=JSON.stringify(p);if(!key.current||key.current.signature!==signature)key.current={signature,value:crypto.randomUUID()};const r=await transmit(user,{submission_key:key.current.value,category_id:p.categoryId||null,policy_version:p.policyVersion,answers:p.answers,consent_version:'1',title:p.title,original_text:p.originalText,language:p.language,category:p.category,department:p.department,priority:p.priority,ward:p.ward,address:p.address,lat:p.lat,lng:p.lng,before_photo:p.beforePhoto||null,is_sensitive:!!p.isSensitive,allow_hosted_ai:!!p.allowHostedAI,reported_severity:p.reportedSeverity||"unknown",affected_people_estimate:p.affectedPeople||null});key.current=null;refreshFromBackend();return r;}
 async function act(id,op,body){const r=await post('/grievances/'+encodeURIComponent(id)+'/'+op,body);refreshFromBackend();return r;}
 return <Context.Provider value={{grievances:owner===user?.id?grievances:[],auditLogs:owner===user?.id?auditLogs:[],publicSummary,publicMarkers,error,hasMore,loadMore:()=>setPageLimit(n=>n+100),refreshFromBackend,createGrievance,overrideGrievanceAI:(id,p)=>act(id,'override',p),assignWorkOrder:(id,p)=>act(id,'assign',{worker_id:Number(p.worker.id),instructions:p.instructions}),startWorkOrder:id=>act(id,'start'),submitWorkCompletion:(id,p)=>act(id,'complete',{after_photo:p.afterPhoto||null,remarks:p.remarks}),verifyWorkProof:(id,approved,note)=>act(id,'verify',{approved,note}),citizenResolveOrReopen:(id,resolved,p)=>act(id,'citizen-confirm',{resolved,...p})}}>{children}</Context.Provider>
}
