export function decodePcm16(data) {
  const view = new DataView(data), out = new Float32Array(Math.floor(view.byteLength/2));
  for(let i=0;i<out.length;i++) out[i]=view.getInt16(i*2,true)/32768;
  return out;
}

export function createPlayback(context) {
  let next=0; const sources=new Set();
  return {
    play(data) {
      if(context.state==="closed"||data.byteLength<2) return false;
      if(context.state!=="running") context.resume().catch(()=>{});
      const samples=decodePcm16(data);
      const buffer=context.createBuffer(1,samples.length,24000);
      buffer.copyToChannel(samples,0);
      const source=context.createBufferSource();
      source.buffer=buffer;source.connect(context.destination);
      const start=Math.max(context.currentTime+0.02,next);
      sources.add(source);
      source.onended=()=>sources.delete(source);
      source.start(start);next=start+buffer.duration;
      return samples.some(x=>Math.abs(x)>0.0001);
    },
    clear(){
      for(const source of sources){try {source.stop();} catch {}}
      sources.clear();next=0;
    }
  };
}

// One native media element per call. Keep only the latest reply in memory.
function wav(pcm){
  const head=new ArrayBuffer(44), v=new DataView(head);
  const label=(at,s)=>[...s].forEach((c,i)=>v.setUint8(at+i,c.charCodeAt(0)));
  label(0,'RIFF');v.setUint32(4,36+pcm.byteLength,true);
  label(8,'WAVEfmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);
  v.setUint16(22,1,true);v.setUint32(24,24000,true);v.setUint32(28,48000,true);
  v.setUint16(32,2,true);v.setUint16(34,16,true);
  label(36,'data');v.setUint32(40,pcm.byteLength,true);
  return URL.createObjectURL(new Blob([head,pcm],{type:'audio/wav'}));
}

export function nativeVoice(report){
  const audio=new Audio();
  let url, chunks=[], size=0, last, generation=0, watchdog;
  function stop(){
    generation++;clearInterval(watchdog);
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    if(url)URL.revokeObjectURL(url);
    url=null;
  }
  function play(pcm, fallback, test=false){
    stop();
    const id=generation;
    url=wav(pcm);
    audio.src=url;
    audio.volume=1;
    audio.muted=false;
    let previous=-1;
    function recover(){
      if(id!==generation)return;
      stop();
      fallback();
    }
    if(pcm.byteLength!==2400){
      watchdog=setInterval(()=>{
        if(audio.ended){clearInterval(watchdog);return}
        if(audio.currentTime<=previous+0.005){recover();return}
        previous=audio.currentTime;
      },500);
      audio.onended=()=>{if(id===generation){clearInterval(watchdog);report(test?"Speaker test finished":"Reply finished")}};
    }
    audio.play().then(()=>{
      if(id===generation&&pcm.byteLength!==2400)report(test?'Speaker test playing':'Playing reply');
    }).catch(recover);
  }
  return {
    unlock(){
      play(new ArrayBuffer(2400),()=>{},true);
    },
    test(backup){
      const tone=new Int16Array(10800);
      for(let i=0;i<tone.length;i++)tone[i]=5000*Math.sin(2*Math.PI*520*i/24000)*Math.sin(Math.PI*i/tone.length);
      play(tone.buffer,()=>backup(tone.buffer),true);
    },
    push(data){
      if(data.byteLength && size+data.byteLength<=48000*120){
        chunks.push(new Uint8Array(data)); size+=data.byteLength;
        if(chunks.length===1)report('Receiving voice');
      }
    },
    finish(){
      const bytes=new Uint8Array(size);
      let offset=0;
      for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length}
      chunks=[];size=0;
      const pcm=new Int16Array(bytes.buffer,0,Math.floor(bytes.length/2));
      let peak=0;
      for(const sample of pcm)peak=Math.max(peak,Math.abs(sample));
      if(peak<32){last=null;return false}
      const gain=Math.min(12,26000/peak);
      if(gain>1)for(let i=0;i<pcm.length;i++)pcm[i]*=gain;
      last=pcm.buffer;
      return true;
    },
    replay(fallback){if(last)play(last,()=>fallback(last))},
    interrupt(){stop();chunks=[];size=0},
    close(){stop();chunks=[];size=0;last=null}
  };
}
