import React,{useEffect,useRef,useState} from "react";
import {PhoneOff,Mic,MicOff,X} from "lucide-react";
import {useUiLanguage,useUiText} from "../../i18n/language";
import {post,geminiVoiceSocketURL} from "../../services/api";
import {createPlayback,nativeVoice} from "./geminiAudio";

const primary="rounded-lg px-4 py-2.5 bg-slate-900 text-white font-semibold disabled:opacity-40";
const secondary="rounded-lg border border-slate-200 px-3 py-2 text-slate-700 font-semibold disabled:opacity-40";
const character="/assets/voice-assistant.png";

export default function GeminiLiveCall({sensitive,disabled,onUseIntake,onPhotoSelected}) {
  const language=useUiLanguage();
  const [lang,setLang]=useState(language);
  const text=useUiText();
  const sensitiveRef=useRef(sensitive);
  sensitiveRef.current=sensitive;
  const dialog=useRef(null), resources=useRef(null), seq=useRef(0), intakeRef=useRef(null), bottom=useRef(null);
  const [consent,setConsent]=useState(false), [status,setStatus]=useState("Ready"), [error,setError]=useState("");
  const [active,setActive]=useState(false),[muted,setMuted]=useState(false),[lines,setLines]=useState([]),[typed,setTyped]=useState(""),[intake,setIntake]=useState(null);
  const [busy,setBusy]=useState(false);
  const [photoPending,setPhotoPending]=useState(false);
  const [readingPhoto,setReadingPhoto]=useState(false);
  const [finishing,setFinishing]=useState(false);
  function append(role,text){
    if(!text)return;
    setLines(prev=>{
      const a=[...prev], last=a.at(-1);
      if(last?.role===role)a[a.length-1]={role,text:last.text+text};
      else a.push({role,text});
      return a.slice(-40);
    });
  }
  const [soundBlocked,setSoundBlocked]=useState(false);
  const [audioInfo,report]=useState("");
  const [canReplay,setReplay]=useState(false);
  const [device,setDevice]=useState(false);
  const speaker=useRef(null);
  function output(){
    if(!speaker.current)speaker.current=nativeVoice(report);
    return speaker.current;
  }
  const testContext=useRef(null);
  function testSound(){
    const Ctx=window.AudioContext||window.webkitAudioContext;
    const ctx=testContext.current??=new Ctx();
    ctx.resume().catch(()=>{});
    output().test(data=>{
      if(ctx.state==="running"){
        report("Testing Web Audio");
        createPlayback(ctx).play(data);
      }else report("Speaker test blocked");
    });
  }
  function replay(r){
    if(!r)return;
    r.playback.clear();
    output().replay(data=>{
      if(resources.current!==r)return;
      if(r.output.state==="running"&&r.playback.play(data))report("Playing reply through Web Audio");
      else {setSoundBlocked(true);report("Select Replay reply to enable audio.")}
    });
  }
  function speakMissingAudio(r){
    const reply=r.reply.trim();
    r.hasAudio=output().finish();
    setReplay(r.hasAudio);
    if(r.hasAudio&&(!r.device||!reply))replay(r);
    else if(reply){
      const synth=window.speechSynthesis;
      const locale={mr:"mr-IN",hi:"hi-IN",en:"en-IN"}[lang]||"en-IN";
      const voices=synth?.getVoices().filter(v=>v.localService)||[];
      const voice=voices.find(v=>v.lang===locale)||voices.find(v=>v.lang.split(/[-_]/)[0]===locale.slice(0,2));
      if(voice){
        const speech=new SpeechSynthesisUtterance(reply);
        speech.voice=voice;speech.lang=locale;
        speech.onend=()=>{if(r.speech===speech)r.speech=null};
        speech.onerror=()=>{if(resources.current===r&&r.speech===speech)setError("Voice unavailable. See the conversation below.")};
        report(r.device?"Playing device voice":"No Gemini audio. Using device voice.");
        r.speech=speech;synth.speak(speech);
      }else if(r.hasAudio)replay(r);
      else report("No audio received or matching voice installed.");
    }
    r.reply="";r.hasAudio=false;
  }
  function cleanup(){
    testContext.current?.close().catch(()=>{});testContext.current=null;
    speaker.current?.close();speaker.current=null;
    seq.current++;
    const r=resources.current;resources.current=null;
    if(!r)return;
    clearTimeout(r.finishTimer);
    try{r.socket?.close()}catch{}
    try{r.node?.disconnect()}catch{}
    try{r.input?.disconnect()}catch{}
    r.stream?.getTracks().forEach(t=>t.stop());
    if(r.speech)window.speechSynthesis?.cancel();
    if(r.output)r.output.onstatechange=null;
    r.playback?.clear();
    r.capture?.close().catch(()=>{});
    if(r.output!==r.capture)r.output?.close().catch(()=>{});
  }
  useEffect(()=>()=>cleanup(),[]);
  useEffect(()=>{bottom.current?.scrollIntoView({block:"nearest"});},[lines]);
  function close(){
    cleanup();setActive(false);setBusy(false);setStatus("Ready");setConsent(false);setPhotoPending(false);setReadingPhoto(false);setFinishing(false);dialog.current?.close();
  }
  function end(){
    cleanup();setActive(false);setBusy(false);setPhotoPending(false);setReadingPhoto(false);setFinishing(false);setStatus("Call ended");
  }
  function open(){
    setLang(language);report("");setReplay(false);setDevice(false);
    cleanup();intakeRef.current=null;setIntake(null);setPhotoPending(false);setReadingPhoto(false);setFinishing(false);setLines([]);setTyped("");setError("");setStatus("Ready");setBusy(false);setActive(false);setConsent(false);setMuted(false);
    dialog.current.showModal();
  }
  async function start(){
    if(!consent||sensitive||busy||active)return;
    setBusy(true);setStatus("Connecting…");setError("");
    const id=++seq.current;
    setSoundBlocked(false);
    window.speechSynthesis?.getVoices();
    output().unlock();report("");setReplay(false);
    const r={muted:false,reply:"",hasAudio:false,device};resources.current=r;
    try {
      const Ctx=window.AudioContext||window.webkitAudioContext;
      if(!Ctx)throw Error("Audio playback is not supported by this browser.");
      r.output=new Ctx();r.playback=createPlayback(r.output); r.output.onstatechange=()=>{if(resources.current===r)setSoundBlocked(r.output.state!=="running")};
      r.output.onstatechange();
      r.output.resume().catch(()=>{if(resources.current===r)setSoundBlocked(true)});
      if(id!==seq.current)return;
      // Audio is requested once, and unavailable microphones may use typed input.
      try{
        const request=navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}});
        r.capture=new Ctx();r.capture.resume().catch(()=>{});
        r.stream=await request;
        if(id!==seq.current){r.stream.getTracks().forEach(t=>t.stop());return}
        r.input=r.capture.createMediaStreamSource(r.stream);
        const send=frames=>{
          if(sensitiveRef.current||resources.current!==r||r.muted||r.photoPending||r.finishing||!r.ready||r.socket?.readyState!==WebSocket.OPEN)return;
          let phase=r.phase||0, sum=r.sum||0, count=r.count||0, samples=[];
          const ratio=r.capture.sampleRate/16000;
          for(const x of frames){sum+=x;count++;phase++;if(phase>=ratio){samples.push(Math.round(Math.max(-1,Math.min(1,sum/count))*32767));phase-=ratio;sum=0;count=0}}
          r.phase=phase;r.sum=sum;r.count=count;
          const packet=new ArrayBuffer(samples.length*2),view=new DataView(packet);
          samples.forEach((x,i)=>view.setInt16(i*2,x,true));
          if(packet.byteLength&&r.socket.bufferedAmount<256000)r.socket.send(packet);
        };
        // Native microphone rate; portable fallback without a worklet asset.
        r.node=r.capture.createScriptProcessor(2048,1,1);
        r.node.onaudioprocess=e=>send(e.inputBuffer.getChannelData(0));
        r.input.connect(r.node);
        r.quiet=r.capture.createGain();r.quiet.gain.value=0;r.node.connect(r.quiet).connect(r.capture.destination);
        await r.capture.resume();
        // Route fallback playback through the same active device clock as the microphone.
        if(id===seq.current){
          r.output.onstatechange=null;
          r.output.close().catch(()=>{});
          r.output=r.capture;r.playback=createPlayback(r.capture);
          r.output.onstatechange=()=>{if(resources.current===r)setSoundBlocked(r.output.state!=="running")};
          r.output.onstatechange();
        }
      } catch(e) {
        r.stream?.getTracks().forEach(t=>t.stop());r.stream=null;
        r.capture?.close().catch(()=>{});r.capture=null;
        if(id!==seq.current)return;
        setError(e?.name==="NotAllowedError"?"Microphone blocked. Open the full site in Chrome, allow microphone in site settings, then end and reconnect. You can type meanwhile.":"Microphone unavailable. Check your device, then end and reconnect. Typed replies still work.");
      }
      const receipt=await post("/voice/session",{language:lang,consent:true});
      if(id!==seq.current)return;
      r.socket=new WebSocket(geminiVoiceSocketURL());r.socket.binaryType="arraybuffer";
      r.socket.onopen=()=>{if(id===seq.current)r.socket.send(JSON.stringify({ticket:receipt.ticket}))};
      r.socket.onmessage=event=>{
        if(id!==seq.current)return;
        if(event.data instanceof ArrayBuffer){
          try{output().push(event.data)}
          catch{setError("Unable to play audio. Check the browser sound settings.")}
          return
        }
        let data;try{data=JSON.parse(event.data)}catch{return}
        if(data.type==="ready"){
          r.ready=true;setBusy(false);setActive(true);setStatus("Connected");
          r.socket.send(JSON.stringify({type:"rate",rate:16000}));
        }else if(data.type==="intake"){
          intakeRef.current=data.details;
          setIntake(data.details);
          if(r.finishing){
            useIntake();
          }else if(data.photo_requested){
            r.photoPending=true;
            r.stream?.getAudioTracks().forEach(track=>{track.enabled=false});
            setPhotoPending(true);
            setStatus("Waiting for photo");
          }
        }else if(data.type==="photo_cancelled"){
          r.photoPending=false;
          r.stream?.getAudioTracks().forEach(track=>{track.enabled=!r.muted});
          setPhotoPending(false);
          setStatus("Connected");
        }else if(data.type==="transcript"){
          if(data.role==="assistant")r.reply+=data.text;
          append(data.role,data.text);
        }
        else if(data.type==="interrupted"){
          r.playback.clear();output().interrupt();report("Reply interrupted");r.reply="";r.hasAudio=false;
          if(r.speech){r.speech=null;window.speechSynthesis?.cancel()}
        }
        else if(data.type==="turn_complete"){
          speakMissingAudio(r);
          if(!r.photoPending&&!r.finishing)setStatus("Connected");
        }else if(data.type==="error"){setError(data.message);end()}
      };
      r.socket.onerror=()=>{if(id===seq.current){setError("Cannot connect to Gemini Live. Please retry or use standard intake.");end()}};
      r.socket.onclose=()=>{if(id===seq.current)end()};
    } catch(e){
      if(id===seq.current){setError(e.message||"Could not start call");end()}
    }
  }
  function sendTyped(e){
    e.preventDefault();const r=resources.current,value=typed.trim();
    if(sensitive||!value||!r?.ready||r.photoPending||r.finishing||r.socket.readyState!==WebSocket.OPEN)return;
    append("citizen",value+" ");
    r.socket.send(JSON.stringify({type:"text",text:value}));setTyped("");
  }
  function toggle(){
    const r=resources.current;if(!r?.stream||r.photoPending||r.finishing)return;
    r.muted=!r.muted;r.stream.getAudioTracks().forEach(t=>t.enabled=!r.muted);
    if(r.muted&&r.socket?.readyState===WebSocket.OPEN)r.socket.send(JSON.stringify({type:"audio_end"}));
    setMuted(r.muted);
  }
  function useIntake(){
    const fields=intakeRef.current;
    if(!fields||fields.description.trim().length<8)return;
    close();
    onUseIntake({...fields,description:fields.description.trim()});
  }
  function finish(){
    const call=resources.current;
    if(intakeRef.current?.description.trim().length>=8){
      useIntake();
    }else if(call?.ready&&call.socket.readyState===WebSocket.OPEN&&!call.finishing){
      call.finishing=true;
      setFinishing(true);
      setStatus("Preparing complaint…");
      call.socket.send(JSON.stringify({type:"finish_intake"}));
      call.finishTimer=setTimeout(()=>{
        if(resources.current!==call)return;
        setError("Could not prepare the complaint. Type the issue in the regular form.");
        end();
      },12000);
    }else if(!call?.finishing){
      end();
    }
  }
  function resumeAfterPhoto(attached){
    const call=resources.current;
    if(!call?.photoPending||call.socket.readyState!==WebSocket.OPEN)return;
    call.socket.send(JSON.stringify({type:"photo_result",attached}));
    call.photoPending=false;
    call.stream?.getAudioTracks().forEach(track=>{track.enabled=!call.muted});
    setPhotoPending(false);
    setStatus("Connected");
  }
  async function selectPhoto(event){
    const file=event.target.files?.[0];
    event.target.value="";
    if(!file)return;
    const call=resources.current;
    setReadingPhoto(true);
    setError("");
    try{
      await onPhotoSelected(file,()=>resources.current===call&&call.photoPending);
      if(resources.current===call)resumeAfterPhoto(true);
    }catch(error){
      if(resources.current===call)setError(error.message);
    }finally{
      if(resources.current===call)setReadingPhoto(false);
    }
  }
  return <>
    <button
      type="button"
      aria-label="Open voice call"
      title="Open voice call"
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-slate-900 hover:bg-slate-800 disabled:opacity-50"
      disabled={disabled||sensitive}
      onClick={open}
    >
      <img src={character} alt="" className="h-7 w-7 rounded-full bg-white p-0.5 object-contain"/>
    </button>
    <dialog
      ref={dialog}
      aria-label="Voice call"
      onCancel={event=>{event.preventDefault();close()}}
      className="m-auto max-h-[90vh] w-[94vw] max-w-xl overflow-y-auto rounded-xl p-0 text-sm text-slate-900 shadow-xl backdrop:bg-slate-900/50"
    >
      <div className="space-y-4 p-5">
        <header className="flex items-center gap-3 border-b border-slate-200 pb-3">
          <img src={character} alt="" className={`h-8 w-8 object-contain ${active&&!muted?"motion-safe:animate-pulse":""}`}/>
          <h2 className="text-lg font-bold">Voice call</h2>
          <button type="button" className="ml-auto rounded p-2 hover:bg-slate-100" aria-label="Close" onClick={close}><X size={18}/></button>
        </header>
        <p role="status" className="flex items-center gap-2 font-medium">
          <span aria-hidden="true" className={`h-2.5 w-2.5 rounded-full ${active?"bg-emerald-600":"bg-slate-400"}`}/>
          {text(status)}
        </p>
        <label className="flex items-center justify-between gap-2 font-medium">
          Language
          <select className="rounded-lg border border-slate-300 px-2 py-1.5" value={lang} onChange={e=>setLang(e.target.value)} disabled={active||busy}>
            <option value="mr">मराठी</option><option value="hi">हिंदी</option><option value="en">English</option>
          </select>
        </label>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button type="button" className={secondary} onClick={testSound}>Test speaker</button>
          {active&&canReplay&&<button type="button" className={secondary} onClick={()=>replay(resources.current)}>Replay reply</button>}
          <button type="button" className={secondary} aria-pressed={device} onClick={()=>{
            if(resources.current)resources.current.device=!device;
            window.speechSynthesis?.getVoices();setDevice(!device);
          }}>{device?"Use Gemini voice":"Use device voice"}</button>
          {audioInfo&&<span aria-live="polite" className="text-slate-600">{audioInfo}</span>}
        </div>
        {!active&&!busy&&<label className="flex gap-2 rounded-lg bg-slate-50 p-3 leading-relaxed">
          <input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/>
          <span>I agree to send fictional voice and text to Google Gemini. Use the regular form for private details.</span>
        </label>}
        {lines.length>0&&<details className="rounded-lg border border-slate-200 p-2">
          <summary className="cursor-pointer font-medium">Conversation</summary>
          <div className="mt-2 max-h-28 space-y-2 overflow-y-auto">
            {lines.map((line,i)=><p key={i} className="whitespace-pre-wrap break-words"><strong>{line.role==="citizen"?text("You"):text("Assistant")}</strong> · {line.text}</p>)}
            <div ref={bottom}/>
          </div>
        </details>}
        {intake&&<section className="space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <label className="block font-semibold">
            Complaint description
            <textarea value={intake.description} rows={3} maxLength={1200}
              onChange={event=>{
                const next={...intake,description:event.target.value};
                intakeRef.current=next;
                setIntake(next);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2 font-normal"/>
          </label>
          {intake.locality&&<p><strong>Ward / Locality</strong> · {intake.locality}</p>}
          {intake.landmark&&<p><strong>Area or landmark</strong> · {intake.landmark}</p>}
        </section>}
        {photoPending&&<section className="space-y-2 rounded-lg border border-slate-200 p-3">
          <p className="font-semibold">Attach a photo</p>
          <p>The call will resume after you attach or skip the photo.</p>
          <input type="file" aria-label="Attach a photo" accept="image/jpeg,image/png" disabled={readingPhoto} onChange={selectPhoto}/>
          <button type="button" className={secondary} disabled={readingPhoto} onClick={()=>resumeAfterPhoto(false)}>Skip photo</button>
        </section>}
        {active&&!photoPending&&!finishing&&<form className="flex gap-2" onSubmit={sendTyped}>
          <input value={typed} onChange={e=>setTyped(e.target.value)} maxLength={1000} placeholder="Type a reply if needed" className="min-w-0 flex-1 rounded-lg border p-2"/>
          <button type="submit" disabled={!typed.trim()} className={secondary}>Send</button>
        </form>}
        {active&&soundBlocked&&<button type="button" className={secondary} onClick={()=>resources.current?.output?.resume().catch(()=>setError("Allow sound for this site in browser settings."))}>Enable sound</button>}
        {error&&<p role="alert" className="text-amber-800">{text(error)}</p>}
        <p className="text-xs text-slate-600">Ending the call fills the form with the complaint details.</p>
        <div className="flex flex-wrap justify-end gap-2 border-t border-slate-200 pt-3">
          {!active&&!busy&&<button type="button" disabled={!consent} onClick={start} className={primary}>Start call</button>}
          {!active&&!busy&&intake?.description.trim().length>=8&&<button type="button" onClick={useIntake} className={primary}>Use complaint details</button>}
          {active&&<button type="button" className={secondary+" inline-flex items-center gap-2"} onClick={toggle} disabled={!resources.current?.stream||photoPending||finishing}>
            {muted?<MicOff size={16}/>:<Mic size={16}/>} {muted?"Unmute":"Mute"}
          </button>}
          {(active||busy)&&<button type="button" className={primary+" inline-flex items-center gap-2"} disabled={photoPending||finishing} onClick={finish}><PhoneOff size={16}/> End call</button>}
        </div>
      </div>
    </dialog>
  </>;
}
