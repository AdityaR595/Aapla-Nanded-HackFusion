import {useEffect,useRef,useState} from 'react';
import {Link,useNavigate} from 'react-router-dom';
import {useAuth} from '../../context/AuthContext';
export default function DigiLockerCallbackPage(){const once=useRef(false),{handleDigiLockerCallback}=useAuth(),nav=useNavigate(),[error,setError]=useState('');useEffect(()=>{if(once.current)return;once.current=true;const q=new URLSearchParams(location.search);history.replaceState(history.state,'',location.pathname);handleDigiLockerCallback(q.get('code'),q.get('state')).then(()=>nav('/citizen',{replace:true})).catch(e=>setError(e.message));},[]);return <main className="max-w-xl mx-auto p-6"><p>{error||'Verifying identity…'}</p><Link to="/auth">Back to sign in</Link></main>}
