import {indiaTime} from '../../services/indiaTime';
import {useUiText} from '../../i18n/language';
import {localRecord,transmit} from '../../services/outbox'
import {EvidenceReview,History} from '../../components/common/Extensions'
import { Questions, FollowUp } from '../../components/common/PolicyQuestions';
import CasePrecedents from '../../components/common/CasePrecedents';
import {transcribeVoiceAudio,apiRequest} from '../../services/api';
import EvidenceImage,{Photo} from '../../components/common/EvidenceImage';
import React, { useState, useRef, useEffect } from 'react';
import GeminiLiveCall from './GeminiLiveCall';
import DashboardLayout from '../../layouts/DashboardLayout';
import { useAuth } from '../../context/AuthContext';
import { useGrievances } from '../../context/GrievanceContext';
import { useToast } from '../../context/ToastContext';
import { runAiIntakePipeline } from '../../services/aiExtractor';
import { NANDED_CENTER, WARDS, DEPARTMENTS } from '../../data/mockData';
import NandedMap from '../../components/maps/NandedMap';
import OfficialDirectory from '../../components/directory/OfficialDirectory';
import { StatusBadge, PriorityBadge } from '../../components/common/StatusBadge';
import {
  Mic,
  MapPin,
  Upload,
  CheckCircle2,
  RotateCcw,
  AlertTriangle,
  Crosshair,
  Clock,
} from 'lucide-react';

export default function CitizenDashboard() {
  const { user, backendOnline, authCapabilities } = useAuth();
  const { grievances, publicMarkers, refreshFromBackend, createGrievance, citizenResolveOrReopen } = useGrievances();
  const { addToast } = useToast();

  const [activeTab, setActiveTab] = useState('report');
  const [rawInput, setRawInput] = useState('');
  const [listening, setListening] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [catalog,setCatalog] = useState({version:1,categories:[]});
  const [categoryId,setCategoryId] = useState('');
  const [answers,setAnswers] = useState({});
  useEffect(() => {

    const load = () => apiRequest('/policies/catalog').then(next => setCatalog(previous => previous.version === next.version && previous.categories.length ? previous : next)).catch(() => {});
    load();
    const timer = setInterval(load,10000);
    return () => clearInterval(timer);
  },[]);
  useEffect(() => {setDraft(null); setAnswers({});},[catalog.version,categoryId]);
  const [pickedLoc, setPickedLoc] = useState(null);
  const [voiceMapRevision,setVoiceMapRevision]=useState(0);
  const [voiceNotice,setVoiceNotice]=useState('');
  const [ward, setWard] = useState(user?.ward || WARDS[0]);
  const localities=authCapabilities.provider==='supabase'?authCapabilities.jurisdictions:WARDS;
  useEffect(()=>{if(ward&&localities?.length&&!localities.includes(ward))setWard(localities[0])},[authCapabilities,ward]);
  const [severity,setSeverity]=useState('unknown');
  const [affectedPeople,setAffectedPeople]=useState('');
  const [locLat,setLocLat]=useState(''),[locLng,setLocLng]=useState('');
  const [submitting,setSubmitting]=useState(false);
  const [beforePhoto, setBeforePhoto] = useState('');
  const [manualSensitive, setIsSensitive] = useState(false);
  const safetyLocked = categoryId==='C017' || /\b(?:sexual(?:ly)?[\s-]+(?:har+a(?:ss|s)(?:ment|ed|ing)?|assault(?:ed)?|abus(?:e[ds]?|ing)|violence|exploitation|misconduct)|rape[ds]?|molestation|eve[\s-]teasing|women['’]?s? safety|harassment)\b|(?:लैंगिक|यौन)\s*(?:छळ|उत्पीड़न|उत्पीडन|शोषण|अत्याचार|हिंसा|दुर्व्यवहार)|बलात्कार|विनयभंग|छेड़छाड़|छेडछाड/iu.test(rawInput.normalize('NFKC').replace(/[\u200b-\u200f\ufeff]/g,''));
  const isSensitive = manualSensitive || safetyLocked;
  const [draft, setDraft] = useState(null);

  useEffect(()=>{setDraft(null)},[rawInput,pickedLoc,ward,isSensitive,severity,affectedPeople]);
  const [reviewingCase, setReviewingCase] = useState(null);
  const [rating, setRating] = useState(5);
  const [feedbackNote, setFeedbackNote] = useState('');

  const myGrievances = grievances;
  const activeCount = myGrievances.filter((g) => g.status !== 'Citizen Resolved').length;
  const resolvedCount = myGrievances.filter((g) => g.status === 'Citizen Resolved').length;
  const awaitingMySignoff = myGrievances.filter((g) => g.status === 'Officer Verified');

  const recorder = useRef(null);
  const voiceTimer = useRef(null);
  const [capabilities,setCapabilities]=useState(null);
  const [hostedConsent,setHostedConsent]=useState(false);
  const draftInput=useRef('');
  draftInput.current=JSON.stringify([categoryId,catalog.version,rawInput,pickedLoc,ward,isSensitive,hostedConsent,severity,affectedPeople]);
  useEffect(()=>{let alive=true;apiRequest('/ai/capabilities').then(c=>{if(alive)setCapabilities(c)}).catch(()=>{});return()=>{alive=false}},[]);
  const [voiceLang,setVoiceLang] = useState(user?.language || 'mr');
  useEffect(()=>()=>{clearTimeout(voiceTimer.current);if(recorder.current){recorder.current.onstop=null;recorder.current.stream.getTracks().forEach(t=>t.stop());}},[]);
  const handleVoiceInput = async () => {
    if(recorder.current?.state==='recording'){recorder.current.stop();return;}
    if(!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder){addToast('Voice recording requires a supported browser and HTTPS or localhost.','notice');return;}
    if(!capabilities || capabilities.asr==='disabled'){addToast('Voice is not configured. Please type your complaint.','notice');return;}
    if(capabilities.hosted_voice && isSensitive){addToast('Use text for sensitive complaints when voice is hosted.','notice');return;}
    const consent=capabilities.hosted_voice && window.confirm('Voice will be sent to the approved Sarvam service for transcription. Do not record sensitive or identifying information. Continue?');
    if(capabilities.hosted_voice && !consent)return;
    let stream;
    try {
      stream=await navigator.mediaDevices.getUserMedia({audio:true});
      const r=new MediaRecorder(stream);recorder.current=r;const chunks=[];
      r.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
      r.onstop=async()=>{clearTimeout(voiceTimer.current);stream.getTracks().forEach(t=>t.stop());recorder.current=null;try{const result=await transcribeVoiceAudio(new Blob(chunks,{type:r.mimeType}),voiceLang,consent);edited.current=true;setInputError('');setRawInput(prev=>[prev,result.text].filter(Boolean).join(' '));}catch(e){addToast(e.message,'error');}finally{setListening(false);}};
      r.start();setListening(true);voiceTimer.current=setTimeout(()=>{if(r.state==='recording')r.stop()},25000);
    }catch(e){stream?.getTracks().forEach(t=>t.stop());setListening(false);addToast(e.message,'error');}
  };

  const handleUseGPS = () => {
    if (!navigator.geolocation) {
      addToast('Geolocation not supported. Click directly on the Nanded map.', 'notice');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setPickedLoc({ lat: Number(pos.coords.latitude.toFixed(5)), lng: Number(pos.coords.longitude.toFixed(5)) });
        addToast('Captured current GPS coordinates.', 'success');
      },
      () => addToast('Location permission denied. Click on the Nanded map manually.', 'notice')
    );
  };

  const attachPhoto = async (file, stillActive = () => true) => {
    if(!["image/jpeg","image/png"].includes(file.type)||file.size>2900000)
      throw Error("Select a JPEG or PNG under 2.9 MB.");
    const photo = await new Promise((resolve,reject)=>{
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(Error("Could not read the photo."));
      reader.readAsDataURL(file);
    });
    if(stillActive())setBeforePhoto(photo);
  };

  const handlePhotoUpload = async event => {
    const file = event.target.files?.[0];
    if(!file)return;
    try{await attachPhoto(file)}
    catch(error){addToast(error.message,"error")}
  };

  const applyVoiceIntake = details => {
    const key = value => value.normalize("NFKC").toLowerCase().replace(/[\s,.–—-]/g,"");
    const placeNames = [details.locality, details.locality_match?.split(",")[0]]
      .filter(Boolean).map(key);
    const matchedWard = (localities||[]).find(option=>
      [option, option.replace(/^Ward\s+\d+\s+[–—-]\s+/i,"")].some(label=>placeNames.includes(key(label))));
    edited.current=true;
    setDraft(null);
    setRawInput(details.description);
    setAnswers({});
    if(matchedWard||details.locality)setWard(matchedWard||'');
    if(details.locality||details.landmark){
      setPickedLoc(details.location);
      setVoiceMapRevision(value=>value+1);
    }
    setCategoryId(catalog.categories.some(category=>category.id===details.category_id)?details.category_id:"");
    setInputError('');
    setVoiceNotice(details.locality&&!matchedWard
      ? "Check Ward / Locality. The spoken area did not match an available option."
      : details.location
        ? "Check the suggested map pin and adjust it to the exact site."
        : "Choose the incident location on the map.");
    setActiveTab("report");
  };

  // Temporary recovery stays in this tab, separate from explicit saved copies.
  const [pending,setPending]=useState(false);
  const recoveryKey='civic-report:'+user.id+':'+(user.user_code||user.username);
  const [recoverable,setRecoverable]=useState(false);
  const translateInput=useUiText();
  const [inputError,setInputError]=useState('');
  const tempTimer=useRef(null);
  const edited=useRef(false);
  const restoring=useRef(null);
  function forgetTemporary(){
    clearTimeout(tempTimer.current);
    try{sessionStorage.removeItem(recoveryKey)}catch{}
    setRecoverable(false);
  }
  function readTemporary(){
    try{
      const copy=JSON.parse(sessionStorage.getItem(recoveryKey));
      if(copy?.expires>Date.now())return copy;
    }catch{}
    forgetTemporary();
    return null;
  }
  function saveTemporary(summary){
    if(!rawInput.trim()){forgetTemporary();return}
    const copy={rawInput,pickedLoc,ward,categoryId,severity,affectedPeople,isSensitive:manualSensitive,beforePhoto,
      summary,answers,version:catalog.version,expires:Date.now()+30*60*1000};
    try{
      sessionStorage.setItem(recoveryKey,JSON.stringify(copy));
    }catch{
      try{
        sessionStorage.setItem(recoveryKey,JSON.stringify({...copy,beforePhoto:''}));
        setDevice('Temporary copy saved without the photo.');
      }catch{setDevice('Temporary storage unavailable. Use Save draft.');return}
    }
    setRecoverable(true);
    clearTimeout(tempTimer.current);
    tempTimer.current=setTimeout(forgetTemporary,30*60*1000);
  }
  useEffect(()=>{
    const copy=readTemporary();
    setRecoverable(!!copy);
    if(copy)tempTimer.current=setTimeout(forgetTemporary,copy.expires-Date.now());
    return ()=>clearTimeout(tempTimer.current);
  },[recoveryKey]);
  useEffect(()=>{
    if(restoring.current){
      const copy=restoring.current;
      restoring.current=null;
      if(copy.version===catalog.version){
        setDraft(copy.summary||null);
        setAnswers(copy.answers||{});
      }
      return;
    }
    if(!edited.current||submitting||pending)return;
    const persist=()=>{if(edited.current)saveTemporary(draft)};
    const timer=setTimeout(persist,350);
    window.addEventListener('pagehide',persist);
    window.addEventListener('offline',persist);
    return ()=>{
      clearTimeout(timer);
      window.removeEventListener('pagehide',persist);
      window.removeEventListener('offline',persist);
    };
  },[rawInput,pickedLoc,ward,categoryId,severity,affectedPeople,isSensitive,manualSensitive,beforePhoto,draft,answers,submitting,pending,catalog.version]);

  const handleGenerateDraft = async () => {
    if (!rawInput.trim()) {
      addToast('Describe your issue first in Marathi, Hindi, or English.', 'error');
      return;
    }
    if (!ward) { setInputError("Select a ward or locality first."); return; }
    if (!pickedLoc) { addToast("Select the complaint location first.", "error"); return; }
    const submittedInput=draftInput.current;
    edited.current=true;
    setInputError('');
    setDraft(null);
    saveTemporary(null);
    setVoiceNotice('');
    setAnalyzing(true);
    try {
    const extracted = await runAiIntakePipeline({
      text: rawInput, categoryId,
      lat: pickedLoc?.lat,
      lng: pickedLoc?.lng,
      isSensitive,
      allowHostedAI:hostedConsent && !isSensitive,reportedSeverity:severity,affectedPeople:affectedPeople?Number(affectedPeople):null,
      ward,
      existingGrievances: grievances,
      backendOnline
    });
    if(submittedInput!==draftInput.current){addToast("Complaint details changed. Analyze again.","notice");return;}
    setAnswers({});
    setDraft(extracted);
    saveTemporary(extracted);
    } catch(e) {
      if(submittedInput===draftInput.current){
        if(e.status===422&&e.message.includes('without instructions')){edited.current=false;forgetTemporary()}
        setInputError(e.status?e.message:'Connection interrupted. Try generating the draft again.');
      }
    } finally {setAnalyzing(false);}
  };

  const [device,setDevice]=useState('');

  const [saved,setSaved]=useState(false);
  const checkDevice=async()=>{
    try{setPending(!!await localRecord(user,'pending'));setSaved(!!await localRecord(user,'draft'))}
    catch{setDevice('Device storage unavailable. Enable browser storage to save and submit.')}
  };
  const retry=async()=>{
    try{
      const receipt=await transmit(user);
      if(receipt){
        edited.current=false;forgetTemporary();
        setDevice('Filed successfully · '+receipt.id);refreshFromBackend();
        setDraft(null);addToast('Submitted '+receipt.id,'success');
      }
    }catch(e){setDevice(e.message)}
    finally{await checkDevice()}
  };
  useEffect(()=>{
    checkDevice();if(backendOnline&&!submitting)retry();
    const reconnect=()=>retry()
    window.addEventListener('online',reconnect)
    const timer=setInterval(()=>{if(pending&&navigator.onLine&&!submitting)retry()},20000)
    return()=>{clearInterval(timer);window.removeEventListener('online',reconnect)}
  },[user.id,backendOnline,pending]);
  const deviceAction=async(action)=>{
    try{
      if(action==='save'){
        await localRecord(user,'draft','put',{rawInput,pickedLoc,ward,categoryId,severity,affectedPeople,isSensitive:manualSensitive,beforePhoto});
        setDevice('Saved in this browser. Review the current policy and questions when you resume.')
      }else if(action==='resume'||action==='recover'){
        const d=action==='recover'?readTemporary():await localRecord(user,'draft')
        if(!d)return
        edited.current=true;
        setInputError('');
        restoring.current=d;
        setAnswers({});
        setRawInput(d.rawInput);setPickedLoc(d.pickedLoc);setWard(d.ward);setCategoryId(d.categoryId);
        setSeverity(d.severity);setAffectedPeople(d.affectedPeople);setIsSensitive(d.isSensitive);
        setBeforePhoto(d.beforePhoto);setHostedConsent(false);setDraft(null);setDevice('Draft restored. Review before filing.')
      }else{await localRecord(user,'draft','delete');setDevice('Saved copy removed.')}
      await checkDevice()
    }catch(e){setDevice(e.message)}
  }
  const handleConfirmSubmit = async (e) => {
    e.preventDefault();
    if (!draft || !pickedLoc || submitting || pending) return;
    if (!window.confirm("Confirm the complaint details and consent to processing for grievance resolution?")) return;
    setSubmitting(true);
    try {
      const created = await createGrievance(
        {
          title: draft.title, categoryId, policyVersion: draft.policyVersion, answers,
          originalText: rawInput,
          allowHostedAI:hostedConsent && !isSensitive,reportedSeverity:severity,affectedPeople:affectedPeople?Number(affectedPeople):null,
          language: draft.language,
          category: draft.category,
          department: draft.department,
          priority: draft.priority,
          slaHours: draft.slaHours,
          ward,
          address: pickedLoc.address || `${ward}, Nanded`,
          lat: pickedLoc?.lat,
          lng: pickedLoc?.lng,
          beforePhoto: beforePhoto || undefined,
          isSensitive,
          confidence: draft.confidence,
          aiReason: draft.reason,
          similarCasesCount: draft.similarCases?.length || 0,
          linkedIncidentId: draft.nearbyDuplicate?.incidentId || null,
          duplicateOfId: draft.nearbyDuplicate?.id || null
        },
        user
      );
      addToast(`Grievance ${created.id} submitted and routed to ${created.department}!`, 'success');
      edited.current=false;forgetTemporary();
      setDevice('');setRawInput('');
      setAnswers({});
      setCategoryId('');
      setDraft(null);
      setBeforePhoto('');
      setIsSensitive(false);
      setHostedConsent(false);
      setSeverity('unknown');setAffectedPeople('');
      setActiveTab('my-cases');
    } catch (err) {
      addToast(err.message || 'Submission failed.', 'error');
    }finally{setSubmitting(false);checkDevice()}
  };

  const handleCitizenDecision = async (resolved) => {
    if (!reviewingCase) return;
    try {
      await citizenResolveOrReopen(reviewingCase.id, resolved, { rating, comment: feedbackNote }, user);
      addToast(
        resolved
          ? `Grievance ${reviewingCase.id} closed as Citizen Resolved!`
          : `Grievance ${reviewingCase.id} reopened and escalated.`,
        resolved ? 'success' : 'info'
      );
      setReviewingCase(null);
      setFeedbackNote('');
    } catch (err) {
      addToast(err.message || 'Action failed.', 'error');
    }
  };

  return (
    <DashboardLayout
      headerAction={capabilities?.gemini_live && (
        <GeminiLiveCall
          sensitive={isSensitive}
          disabled={analyzing || submitting || pending}
          onUseIntake={applyVoiceIntake}
          onPhotoSelected={attachPhoto}
        />
      )}
      title={`Welcome, ${user?.name}`}
      subtitle="Submit grievances in Marathi, Hindi, or English and track repairs."
    >
      {/* Top KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="bg-white rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500 font-medium">Total Reported</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{myGrievances.length}</div>
        </div>
        <div className="bg-white rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500 font-medium">Active Cases</div>
          <div className="text-2xl font-bold text-amber-600 mt-1">{activeCount}</div>
        </div>
        <div className="bg-white rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500 font-medium">Awaiting Your Sign-Off</div>
          <div className="text-2xl font-bold text-teal-700 mt-1">{awaitingMySignoff.length}</div>
        </div>
        <div className="bg-white rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500 font-medium">Verified Resolved</div>
          <div className="text-2xl font-bold text-emerald-600 mt-1">{resolvedCount}</div>
        </div>
      </div>

      {awaitingMySignoff.length > 0 && (
        <div className="mb-6 p-4 rounded-xl bg-teal-50 border border-teal-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-start gap-3">
            <CheckCircle2 className="w-5 h-5 text-teal-700 shrink-0 mt-0.5" />
            <div className="text-sm">
              <div className="font-bold text-teal-950">
                {awaitingMySignoff.length} complaint(s) verified by the Officer — your final sign-off is required.
              </div>
              <p className="text-xs text-teal-800 mt-0.5">
                Compare before-and-after photos to close or reopen the ticket.
              </p>
            </div>
          </div>
          <button
            onClick={() => setActiveTab('my-cases')}
            className="px-4 py-2 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold shrink-0"
          >
            Review Proof Now
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-2 border-b border-slate-200 mb-6 overflow-x-auto">
        {[
          { id: 'report', label: 'Report Civic Issue' },
          { id: 'my-cases', label: `My Grievances (${myGrievances.length})` },
          { id: 'directory', label: 'Nanded Official Contacts & Helplines' },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setActiveTab(t.id)}
            className={`px-4 py-2.5 text-sm font-semibold border-b-2 whitespace-nowrap transition-colors ${
              activeTab === t.id
                ? 'border-teal-700 text-teal-800'
                : 'border-transparent text-slate-500 hover:text-slate-900'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === 'directory' ? (
        <OfficialDirectory />
      ) : activeTab === 'report' ? (
        <div className="grid lg:grid-cols-12 gap-6">
          <div className="lg:col-span-7 space-y-5">
            <div className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0 basis-full sm:basis-auto sm:flex-1">
                  <h2 className="font-bold text-slate-900 text-base">Describe Your Civic Problem</h2>
                  <p className="text-xs text-slate-500">
                    नमस्कार! आज तुम्हाला कोणती समस्या भेडसावत आहे? (Marathi, Hindi, or English)
                  </p>
                </div>
                <select aria-label="Voice language" value={voiceLang} onChange={e=>setVoiceLang(e.target.value)} className="rounded-lg border border-slate-300 text-xs px-2 py-1"><option value="mr">मराठी</option><option value="hi">हिन्दी</option><option value="en">English</option></select>
                  <button
                  type="button"
                  onClick={handleVoiceInput}
                  className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border ${
                    listening ? 'bg-rose-600 text-white border-rose-600' : 'bg-slate-50 text-slate-700 border-slate-300'
                  }`}
                >
                  <Mic className="w-3.5 h-3.5" /> {listening ? 'Listening...' : 'Voice Input'}
                </button>
              </div>

              <div className="rounded-lg bg-slate-50 p-3 space-y-2 text-xs">
                <div className="flex gap-4 flex-wrap text-teal-800 font-semibold">
                <button type="button" disabled={pending||!rawInput.trim()} onClick={()=>deviceAction('save')}>Save draft</button>
                {recoverable&&<><button type="button" disabled={pending||analyzing} onClick={()=>deviceAction('recover')}>Restore temporary draft</button>
                <button type="button" onClick={()=>{edited.current=false;forgetTemporary()}}>Clear temporary copy</button></>}
                {saved&&<><button type="button" onClick={()=>deviceAction('resume')}>Resume draft</button><button type="button" onClick={()=>deviceAction('remove')}>Delete saved copy</button></>}
                {pending&&<button type="button" onClick={retry}>Pending · Retry now</button>}</div>
                <p>Drafts and pending reports with photos stay in this browser. Use a private device. Confirmed submissions retry on reconnect while this account is open.</p>
                <p>Temporary drafts stay in this tab for 30 minutes after editing.</p>
                {device&&<p role="status">{device}</p>}
              </div>
              <textarea
                rows={4}
                value={rawInput}
                onChange={(e) => {edited.current=true;setInputError('');setRawInput(e.target.value)}}
                placeholder="Example: माझ्या घराजवळ तीन दिवसांपासून कचरा पडलेला आहे आणि दुर्गंधी येत आहे."
                className="w-full p-3.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-700"
              />

              <div className="flex flex-wrap gap-2">
              </div>

              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  {catalog.categories.length > 0 && <label className="block text-xs font-semibold">Category · V{catalog.version}
                    <select className="mt-1 block w-full rounded-lg border p-2" value={categoryId} onChange={e => setCategoryId(e.target.value)}>
                      <option value="">Detect from complaint</option>
                      {catalog.categories.map(c => <option key={c.id} value={c.id}>{c.id} · {c.name}</option>)}
                    </select>
                  </label>}
                  <label htmlFor="complaint-ward" className="block text-xs font-semibold text-slate-700 mb-1">Ward / Locality</label>
                  <select id="complaint-ward" value={ward} onChange={(e) => setWard(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white">
                    <option value="" disabled>Select a ward or locality</option>
                    {(localities||[]).map((w) => (
                      <option key={w} value={w}>{w}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Evidence Photo (Optional)</label>
                  <label className="flex items-center justify-center gap-2 px-3 py-2 rounded-lg border border-dashed border-slate-300 hover:border-teal-600 text-xs font-medium text-slate-600 cursor-pointer bg-slate-50">
                    <Upload className="w-3.5 h-3.5" />
                    {beforePhoto ? 'Photo Attached' : 'Upload Photo'}
                    <input type="file" accept="image/*" onChange={handlePhotoUpload} className="hidden" />
                  </label>
                </div>
              </div>

              {beforePhoto&&<Photo src={beforePhoto} alt="Before" className="h-28 rounded-lg object-contain"/>}
              <div className="grid sm:grid-cols-2 gap-3">
                <label className="text-xs font-semibold">Reported severity<select value={severity} onChange={e=>setSeverity(e.target.value)} className="block w-full p-2 border rounded"><option value="unknown">Not sure</option><option value="minor">Minor issue</option><option value="disruption">Service disruption</option><option value="hazard">Immediate hazard</option></select></label>
                <label className="text-xs font-semibold">Estimated affected people (optional)<input type="number" min="1" max="1000000" value={affectedPeople} onChange={e=>setAffectedPeople(e.target.value)} className="block w-full p-2 border rounded" /></label>
              </div>
              <p className="text-xs text-slate-500">Estimates guide officer review only; they are not treated as verified facts.</p>
              <div className="flex flex-wrap gap-2 items-center"><input aria-label="Latitude" type="number" step="any" placeholder="Latitude" value={locLat} onChange={e=>setLocLat(e.target.value)} className="w-28 p-2 border rounded text-xs"/><input aria-label="Longitude" type="number" step="any" placeholder="Longitude" value={locLng} onChange={e=>setLocLng(e.target.value)} className="w-28 p-2 border rounded text-xs"/><button type="button" className="text-xs underline" onClick={()=>{const lat=Number(locLat),lng=Number(locLng);if(locLat&&locLng&&Number.isFinite(lat)&&Number.isFinite(lng)&&Math.abs(lat)<=90&&Math.abs(lng)<=180)setPickedLoc({lat,lng});else addToast('Enter valid coordinates.','error')}}>Use coordinates</button></div>
              <label className="flex items-center gap-2 text-xs text-slate-600">
                <input type="checkbox" checked={isSensitive || !!draft?.isSensitive} disabled={safetyLocked || (!!draft?.isSensitive && !manualSensitive)} onChange={(e) => setIsSensitive(e.target.checked)} className="rounded border-slate-300" />
                Mark as privacy-sensitive (automatically hides marker from the public city map)
              </label>

              {capabilities?.hosted_llm && !isSensitive && <label className="flex gap-2 text-xs text-slate-600"><input type="checkbox" checked={hostedConsent} onChange={e=>{setHostedConsent(e.target.checked);setDraft(null);}}/> Allow approved external AI to check and summarize redacted complaint text during analysis and filing. Leave unchecked for local processing.</label>}
              <button
                type="button"
                disabled={analyzing}
                onClick={handleGenerateDraft}
                className="w-full py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold text-sm flex items-center justify-center gap-2"
              >

                {analyzing ? 'Preparing draft…' : 'Generate draft'}
              </button>
            </div>

            {!!voiceNotice&&<p role="status" className="text-sm text-slate-700">{translateInput(voiceNotice)}</p>}
            {inputError&&<p role="alert" className="text-sm text-red-800">{translateInput(inputError)}</p>}
            {draft && (
              <form onSubmit={handleConfirmSubmit} className="portal-summary rounded-xl border border-slate-200 p-5 space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">

                    <h3 className="font-bold text-slate-900 text-sm">Review your complaint</h3>
                  </div>
                  <span className="text-xs text-slate-600">
                    {draft.language} · {draft.confidence == null ? 'Unclassified' : Math.round(draft.confidence * 100) + '% model score'} · Triage {draft.slaRisk?.risk_score ?? 'Unavailable'}/100
                  </span>
                </div>

                {draft.modelAssistance && <div className="border rounded-lg p-3 text-xs"><strong>AI-suggested summary (not verified)</strong><p>{draft.modelAssistance.summary}</p><p>Estimated sentiment: {draft.modelAssistance.sentiment}</p><p>Optional details to check: {draft.modelAssistance.missing_details?.join(', ') || 'None suggested'}</p></div>}
                {draft.intakeEngine==='llm_unavailable_fallback'&&<p className="text-xs text-amber-800">AI provider unavailable. Local processing was used.</p>}
                {draft.needsHumanReview && <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"><strong>Human review required.</strong> {draft.policyReasons?.map(r=>r.replaceAll('_',' ').toLowerCase()).join(' · ')}. No automatic rejection or closure.</div>}
                {draft.confidenceBasis === 'regional_phrase_unvalidated' && <p className="text-xs text-slate-600">Regional-language phrase interpretation is provisional and will be reviewed by an officer.</p>}
                {draft.missingDetails?.length>0 && <div className="text-xs text-slate-600"><strong>Check before submission:</strong> {draft.missingDetails.join(' · ')}</div>}
                {draft.recurrence?.possible_recurrence && <p className="text-xs font-semibold text-amber-800">Possible recurring issue: {draft.recurrence.prior_resolved_incidents} prior distinct resolved incidents in 90 days; requires officer confirmation.</p>}
                {draft.slaForecast?.prediction_available && <div className="rounded-lg bg-white border border-slate-200 p-3 text-xs text-slate-700"><strong>Historical SLA estimate: {Math.round(draft.slaForecast.breach_probability*100)}% late-resolution likelihood.</strong> Based on {draft.slaForecast.sample_size} {draft.slaForecast.source==='DISTRICT_APPROVED' ? 'approved historical' : 'synthetic'} cases; not a guaranteed deadline or verified prediction.</div>}
                {draft.agentTrace?.length > 0 && (
                  <details className="rounded-lg border border-slate-200 bg-[#FAF9F6] p-3">
                    <summary className="cursor-pointer text-xs font-semibold text-slate-700">Review steps</summary>
                    <div className="mt-2 space-y-1.5">
                    {draft.agentTrace.map((node, i) => (
                      <div key={i} className="text-xs flex items-start gap-2">
                        <span className={`mt-1 w-2 h-2 rounded-full shrink-0 ${node.status === 'completed' ? 'bg-emerald-600' : 'bg-[#B48A3E]'}`} />
                        <div>
                          <strong className="text-slate-900">{node.agent}:</strong>{' '}
                          <span className="text-slate-600">{node.detail}</span>
                        </div>
                      </div>
                    ))}
                    </div>
                  </details>
                )}

                {draft.nearbyDuplicate && (
                  <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900 flex items-start gap-2">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
                    <div>
                      <strong>Smart Incident Grouping:</strong> A potential nearby report ({draft.nearbyDuplicate.distanceMeters}m away) was detected. Your reference remains independent.
                    </div>
                  </div>
                )}

                <CasePrecedents guidance={draft.ragGuidance} />
                {draft.policyDetails && <section className="rounded-lg border p-3 text-xs">
                  <p>V{draft.policyVersion} · {draft.policyDetails.owner?.replace(' (Demo)', '')}</p>
                  <p>Required details can be added after filing.</p>
                  <Questions fields={draft.policyDetails.missing} values={answers} onChange={setAnswers}/>
                </section>}

                <div className="space-y-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Complaint title</label>
                    <input
                      type="text"
                      required
                      value={draft.title}
                      onChange={(e) => setDraft({ ...draft, title: e.target.value })}
                      className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                    />
                  </div>
                  <dl className="grid gap-3 rounded-lg border border-slate-200 p-3 text-sm sm:grid-cols-3">
                    <div><dt className="text-xs text-slate-500">Department</dt><dd>{draft.linkedTasks?.length?draft.linkedTasks.map(t=><div key={t.title}>{t.department} · {translateInput(t.title)}</div>):draft.department}</dd></div>
                    <div><dt className="text-xs text-slate-500">Priority</dt><dd>{draft.priority}</dd></div>
                    <div><dt className="text-xs text-slate-500">Service target</dt><dd>{draft.slaHours} hours</dd></div>
                  </dl>
                </div>

                <div className="flex gap-2 justify-end pt-1">
                  <button type="button" onClick={() => {edited.current=false;forgetTemporary();setDraft(null)}} className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700">
                    Discard
                  </button>
                  <button type="submit" disabled={submitting||pending} className="px-5 py-2 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold">
                    {pending?'Submission pending':submitting?'Submitting…':'Confirm & Submit Grievance'}
                  </button>
                </div>
              </form>
            )}
          </div>

          <div className="lg:col-span-5 space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="font-bold text-slate-900 text-sm flex items-center gap-1.5">
                  <MapPin className="w-4 h-4 text-teal-700" /> Pin Complaint Location in Nanded
                </h3>
                <p className="text-xs text-slate-500">Click on the map or capture GPS.</p>
              </div>
              <button
                type="button"
                onClick={handleUseGPS}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-medium text-slate-700"
              >
                <Crosshair className="w-3.5 h-3.5" /> Use GPS
              </button>
            </div>
            <NandedMap key={voiceMapRevision} grievances={publicMarkers} showHotspots height="390px" interactivePick={true} pickedLocation={pickedLoc} onPickLocation={setPickedLoc} publicMode={true} />
            <div className="text-xs font-mono text-slate-600 bg-white px-3 py-2 rounded-lg border border-slate-200">
              Selected Coordinates: {pickedLoc?.lat}, {pickedLoc?.lng}
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {myGrievances.map((g) => (
            <div key={g.id} className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
              <FollowUp key={g.timeline[0]?.policy_details?.version} grievance={g} refresh={refreshFromBackend}/>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-xs font-bold text-slate-900">{g.id}</span>
                    <StatusBadge status={g.status} />
                    <PriorityBadge priority={g.priority} />
                    {g.linkedCount > 1 && (
                      <span className="text-[11px] bg-slate-100 text-slate-700 px-2 py-0.5 rounded font-mono">
                        {g.incidentId} ({g.linkedCount} linked)
                      </span>
                    )}
                  </div>
                  <h3 className="font-bold text-slate-900 text-base mt-1.5">{g.title}</h3>
                  <p className="text-xs text-slate-500 mt-0.5">{g.linkedDepartments?.length>1?g.linkedDepartments.join(' · '):g.department} · {g.address || g.ward}</p>
                  {!!g.linkedWorkPending?.length && <p role="status" className="mt-2 rounded-lg bg-slate-50 p-2 text-xs text-slate-800">
                    <span>Work still pending with</span> {g.linkedWorkPending.map(translateInput).join(', ')}.{' '}
                    <span>We’ll notify you when all work has been verified and is ready for your confirmation.</span>
                  </p>}
                  {g.createdAt && <p className="text-xs text-slate-600 mt-1"><span>Filed on</span> {indiaTime(g.createdAt)}</p>}
                </div>

                {g.status === 'Citizen Resolved' && <button onClick={()=>setReviewingCase(g)} className="px-4 py-2 rounded-lg border border-amber-600 text-amber-800 text-xs font-semibold">Dispute & Reopen</button>}
                {g.status === 'Officer Verified' && (
                  <button
                    onClick={() => setReviewingCase(g)}
                    className="px-4 py-2 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold"
                  >
                    Inspect Proof & Confirm Resolution
                  </button>
                )}
              </div>

              {g.beforePhoto&&!g.afterPhoto&&<EvidenceImage src={g.beforePhoto} alt="Before" className="h-32 rounded-lg object-contain"/>}
              {g.afterPhoto && (
                <div className="grid sm:grid-cols-2 gap-3 bg-[#FAF9F6] p-3 rounded-lg border border-slate-200">
                  <div>
                    <div className="text-[11px] font-semibold text-slate-500 mb-1">BEFORE</div>
                    <EvidenceImage src={g.beforePhoto} alt="Before" className="w-full h-36 object-cover rounded-lg border" />
                  </div>
                  <div>
                    <div className="text-[11px] font-semibold text-teal-700 mb-1">AFTER (Field Proof)</div>
                    <EvidenceImage src={g.afterPhoto} alt="After" className="w-full h-36 object-cover rounded-lg border" />
                  </div>
                </div>
              )}

              <div className="border-t border-slate-100 pt-3">
                <div className="text-xs font-semibold text-slate-700 mb-2 flex items-center gap-1.5">
                  <Clock className="w-3.5 h-3.5" /> Resolution Timeline
                </div>
                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
                  <History items={g.escalationHistory}/>
                  {g.timeline.map((t, idx) => (
                    <div key={idx} className="p-2.5 rounded-lg bg-[#FAF9F6] border border-slate-200 text-xs">
                      <div className="font-semibold text-slate-900">{t.stage}</div>
                      <div className="text-[11px] text-slate-500">{indiaTime(idx===0 && t.stage==='Submitted' ? g.createdAt : t.timestamp) || indiaTime(t.time) || t.time}</div>
                      <div className="text-slate-600 mt-1 leading-snug">{t.note}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {reviewingCase && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="font-bold text-slate-900 text-base">
              Stage 3 Gate: Confirm Resolution — <span className="font-mono">{reviewingCase.id}</span>
            </h3>
            <p className="text-xs text-slate-600">{reviewingCase.workerRemarks}</p>
            <EvidenceReview item={reviewingCase}/>
            <div className="grid grid-cols-2 gap-3">
              <EvidenceImage src={reviewingCase.beforePhoto} alt="Before" className="w-full h-32 object-cover rounded-lg" />
              <EvidenceImage src={reviewingCase.afterPhoto} alt="After" className="w-full h-32 object-cover rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Satisfaction Rating (1–5)</label>
              <div className="flex gap-2">
                {[1, 2, 3, 4, 5].map((star) => (
                  <button
                    key={star}
                    type="button"
                    onClick={() => setRating(star)}
                    className={`w-9 h-9 rounded-lg border text-sm font-bold ${
                      rating >= star ? 'bg-teal-700 text-white border-teal-700' : 'bg-white text-slate-500 border-slate-300'
                    }`}
                  >
                    {star}
                  </button>
                ))}
              </div>
            </div>
            <textarea
              rows={2}
              value={feedbackNote}
              onChange={(e) => setFeedbackNote(e.target.value)}
              placeholder="Confirm resolution or explain why it should be reopened..."
              className="w-full p-2.5 rounded-lg border border-slate-300 text-sm"
            />
            <div className="flex flex-wrap gap-2 justify-end">
              <button onClick={() => setReviewingCase(null)} className="px-3 py-2 text-xs font-semibold text-slate-600">Cancel</button>
              <button
                onClick={() => handleCitizenDecision(false)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-rose-50 text-rose-700 border border-rose-200 text-xs font-semibold"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Reopen
              </button>
              <button
                disabled={reviewingCase.status === 'Citizen Resolved'} onClick={() => handleCitizenDecision(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-700 text-white text-xs font-semibold"
              >
                <CheckCircle2 className="w-3.5 h-3.5" /> Confirm Resolved
              </button>
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}
