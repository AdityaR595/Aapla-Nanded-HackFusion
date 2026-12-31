import {useEffect,useRef,useState} from 'react';
import {fetchEvidence} from '../../services/api';

export function Photo({src,alt,...props}){
  const dialog=useRef(null);
  if(!src)return null;
  return <>
    <button type="button" aria-label={alt} className="block w-full cursor-zoom-in" onClick={()=>dialog.current.showModal()}>
      <img src={src} alt={alt} {...props}/>
    </button>
    <dialog ref={dialog} className="m-auto max-h-[95vh] max-w-[96vw] rounded-xl bg-slate-950 backdrop:bg-black/80"
      onClick={e=>{if(e.target===dialog.current)dialog.current.close()}}>
      <div className="flex justify-end p-2">
        <button type="button" className="rounded px-3 py-1 text-white" onClick={()=>dialog.current.close()}>Close</button>
      </div>
      <img src={src} alt={alt} className="max-h-[82vh] max-w-[94vw] object-contain"/>
    </dialog>
  </>
}

export default function EvidenceImage({src,alt,...props}){
  const [url,set]=useState(null),[error,fail]=useState(false);
  useEffect(()=>{
    let active=true,object;
    const controller=new AbortController();
    set(null);fail(false);
    if(src)fetchEvidence(src,controller.signal).then(blob=>{
      if(active){object=URL.createObjectURL(blob);set(object)}
    }).catch(()=>{if(active)fail(true)});
    return ()=>{active=false;controller.abort();if(object)URL.revokeObjectURL(object)};
  },[src]);
  return url?<Photo key={url} src={url} alt={alt} {...props}/>:
    <p className="text-xs text-slate-500">{error?'Evidence unavailable':src?'Loading evidence…':'No evidence uploaded'}</p>;
}
