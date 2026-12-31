import {post,getStoredToken,getPreviewRole} from './api'
export function localRecord(user,slot,op='get',value){
 return new Promise((resolve,reject)=>{
  const req=indexedDB.open('aapla-private-device',1)
  req.onupgradeneeded=()=>req.result.createObjectStore('records')
  req.onerror=()=>reject(req.error)
  req.onsuccess=()=>{
   const db=req.result,tx=db.transaction('records',op==='get'?'readonly':'readwrite')
   const store=tx.objectStore('records'),key=[user.id,user.user_code||user.username,slot]
   const r=op==='get'||op==='delete'?store[op](key):store[op](value,key)
   tx.oncomplete=()=>{db.close();resolve(r.result)}
   tx.onabort=()=>{db.close();reject(tx.error)}
  }
 })
}
const active=new Map()
export function transmit(user,body){
 const id=user.user_code||user.username
 if(active.has(id))return body?Promise.reject(Error('An earlier submission is still pending.')):active.get(id)
 const session=getPreviewRole()||getStoredToken()
 const job=(async()=>{
  if(body){
   try{await localRecord(user,'pending','add',body)}
   catch{throw Error('Check the pending report or browser storage before submitting.')}
  }
  const pending=body||await localRecord(user,'pending')
  if(!pending)return
  if(session!==(getPreviewRole()||getStoredToken()))throw Error('Session changed. Resume in the original account.')
  let receipt
  try{receipt=await post('/grievances',pending)}
  catch(e){
   if([400,409,422].includes(e.status)){
    await localRecord(user,'draft','put',{rawInput:pending.original_text,pickedLoc:{lat:pending.lat,lng:pending.lng,address:pending.address},ward:pending.ward,categoryId:pending.category_id||'',severity:pending.reported_severity,affectedPeople:pending.affected_people_estimate||'',beforePhoto:pending.before_photo||'',isSensitive:pending.is_sensitive})
    await localRecord(user,'pending','delete')
    throw Error(e.message+' Resume the saved draft and review again.')
   }
   throw Error('Submission pending on this device. It will retry when connected.')
  }
  await localRecord(user,'pending','delete')
  const saved=await localRecord(user,'draft')
  if(saved?.rawInput===pending.original_text)await localRecord(user,'draft','delete')
  return receipt
 })()
 active.set(id,job)
 return job.finally(()=>active.delete(id))
}
