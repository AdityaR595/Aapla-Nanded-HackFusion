import React,{createContext,useContext,useState,useEffect,useCallback,useRef} from 'react';
import {apiRequest,post,getStoredToken,setStoredToken,checkBackendHealth} from '../services/api';
const AuthContext=createContext(null);
export const useAuth=()=>useContext(AuthContext);
export function AuthProvider({children}){
 const [user,setUser]=useState(null),[loading,setLoading]=useState(true),[backendOnline,setOnline]=useState(false),[previewEnabled,setPreview]=useState(false),[directory,setDirectory]=useState([]),[departments,setDepartments]=useState([]);
 const [authCapabilities,setCapabilities]=useState({provider:'portal',jurisdictions:[]});
 const logout=useCallback(async()=>{
   const token=getStoredToken();
   setStoredToken(null);setUser(null);setDirectory([]);
   if(token) await apiRequest('/auth/logout',{method:'POST',token}).catch(()=>{});
 },[]);
 const refreshDirectory=useCallback(async()=>{
   const identity=getStoredToken();try{const r=await apiRequest('/auth/directory');if((getStoredToken())===identity)setDirectory(r.users||[]);}catch{if((getStoredToken())===identity)setDirectory([]);}
 },[]);
 useEffect(()=>{let active=true;async function initialize(){
  const online=await checkBackendHealth(); if(!active)return;setOnline(online);
  if(online){
    if(getStoredToken())try{const r=await apiRequest('/auth/me');if(active)setUser(r.user);}catch(e){if(active&&e.status===401)setStoredToken(null);}
    apiRequest('/auth/capabilities').then(r=>active&&setCapabilities(r)).catch(()=>{});
    apiRequest('/public/config').then(r=>active&&setDepartments(r.departments||[])).catch(()=>{});
  }if(active)setLoading(false);
 }initialize();const timer=setInterval(()=>checkBackendHealth().then(v=>active&&setOnline(v)),15000);return()=>{active=false;clearInterval(timer);};},[logout]);
 useEffect(()=>{setDirectory([]);if(user?.role==='admin'||user?.role==='officer')refreshDirectory();},[user,refreshDirectory]);
 function accept(data){setStoredToken(data.access_token);setUser(data.user);}
 async function disableStaff(id){
   try{await post('/auth/staff/'+id+'/disable');await refreshDirectory();return {ok:true};}
   catch(e){return {error:e.message};}
 }
 return <AuthContext.Provider value={{user,loading,authCapabilities,backendOnline,directory,departments,logout,accept,disableStaff,refreshDirectory}}>{children}</AuthContext.Provider>;
}
