import {apiRequest,post} from '../../services/api';
import {indiaTime} from '../../services/indiaTime';
import {CaseInbox} from '../../components/common/ActionCentre';
import EvidenceImage,{Photo} from '../../components/common/EvidenceImage';
import React, { useState } from 'react';
import DashboardLayout from '../../layouts/DashboardLayout';
import { useAuth } from '../../context/AuthContext';
import { useGrievances } from '../../context/GrievanceContext';
import { useToast } from '../../context/ToastContext';
import NandedMap from '../../components/maps/NandedMap';
import { StatusBadge, PriorityBadge } from '../../components/common/StatusBadge';
import { Play, Camera, CheckCircle2, MapPin } from 'lucide-react';

export default function WorkerDashboard() {
  const { user } = useAuth();
  const { grievances, startWorkOrder, submitWorkCompletion } = useGrievances();
  const { addToast } = useToast();

  const [siteId,setSiteId] = useState(null);
  const siteMap = React.useRef(null);
  const [activeProofId, setActiveProofId] = useState(null);
  const [proofPhoto, setProofPhoto] = useState('');
  const [remarks, setRemarks] = useState('');

  const [linkedOrders,setLinkedOrders]=useState([]);
  const [revision,refreshLinked]=useState(0);
  React.useEffect(()=>{
    let active=true;
    async function load(){
      try{
        const data=await apiRequest('/extensions/linked-work');
        if(active)setLinkedOrders(data.items);
      }catch(error){if(active&&revision===0)addToast(error.message,'error')}
    }
    load();
    const timer=setInterval(load,10000);
    return ()=>{active=false;clearInterval(timer)};
  },[user?.id,revision]);

  // Server-scoped assigned work orders
  const myOrders = grievances.filter(
    (g) => g.workOrderId && String(g.assignedWorkerId) === String(user?.id)
  ).concat(linkedOrders.map(item=>({
    ...item,id:item.ref+'/'+item.task,workOrderId:'Task '+item.task,originalText:item.report,
    workOrderInstructions:item.instructions,slaDeadline:item.deadline,linked:true,
    status:item.status==='Done'?'Officer Verified':item.status
  })));

  const site = myOrders.find(g=>g.id===siteId && !g.isSensitive);
  const pendingOrders = myOrders.filter((g) => g.status === 'Assigned' || g.status === 'In Progress');
  const submittedOrders = myOrders.filter(
    (g) => g.status === 'Work Completed' || g.status === 'Officer Verified' || g.status === 'Citizen Resolved'
  );

  const handlePhotoChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setProofPhoto(reader.result);
    reader.readAsDataURL(file);
  };

  const handleStart = async (g) => {
    try {
      if(g.linked){
        await post('/extensions/linked-work/'+g.id,{action:'start'});
        refreshLinked(n=>n+1);
      }else await startWorkOrder(g.id, user);
    } catch(e) {addToast(e.message,'error');return;}
    addToast(`Started work on ${g.workOrderId} (${g.id}).`, 'info');
  };

  const handleSubmitProof = async (e) => {
    e.preventDefault();
    if (!activeProofId) return;
    const order=myOrders.find(g=>g.id===activeProofId);
    if(!order)return;
    if(!proofPhoto){addToast('Upload a completion photo first.','error');return;}
    try {
      if(order.linked){
        await post('/extensions/linked-work/'+order.id,{action:'complete',remarks:remarks.trim(),after_photo:proofPhoto});
        refreshLinked(n=>n+1);
      }else await submitWorkCompletion(
      activeProofId,
      {
        afterPhoto: proofPhoto || undefined,
        remarks: remarks.trim() || 'Field work completed as instructed.'
      },
      user
    );
    } catch(e) {addToast(e.message,'error');return;}
    addToast('Completion proof uploaded! Sent to Department Officer for verification.', 'success');
    setActiveProofId(null);
    setProofPhoto('');
    setRemarks('');
  };

  return (
    <DashboardLayout
      title="Nivaran Field — Today's Work Orders"
      subtitle={`${user?.department || 'Municipal Field Crew'}`}
    >
      {/* Important Governance Notice */}

      {/* Mobile-Friendly Stats */}
      <div className="grid grid-cols-2 gap-3 mb-6 max-w-md">
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <div className="text-xs text-slate-500">Active Assignments</div>
          <div className="text-2xl font-bold text-amber-600 mt-1">{pendingOrders.length}</div>
        </div>
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <div className="text-xs text-slate-500">Submitted / Verified</div>
          <div className="text-2xl font-bold text-teal-700 mt-1">{submittedOrders.length}</div>
        </div>
      </div>

      <div className="grid lg:grid-cols-12 gap-6 items-start">
        {/* Work Order Cards */}
        <div className="lg:col-span-7 space-y-4">
          {myOrders.length === 0 && (
            <div className="bg-white p-6 rounded-xl border border-slate-200 text-sm text-slate-500 text-center">
              No active work orders assigned yet.
            </div>
          )}

          {myOrders.map((order) => (
            <div key={order.id} className="bg-white rounded-xl border border-slate-200 p-5 space-y-3.5 shadow-sm">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2 flex-wrap break-all">
                  <span className="font-mono text-xs font-bold bg-slate-900 text-white px-2 py-0.5 rounded">
                    {order.workOrderId}
                  </span>
                  <span className="font-mono text-xs text-slate-500">{order.ref||order.id}</span>
                  <PriorityBadge priority={order.priority} />
                </div>
                <StatusBadge status={order.status} />
              </div>

              <div>
                <h3 className="font-bold text-slate-900 text-base">{order.title}</h3>
                <p className="text-xs text-slate-600 mt-1">{order.category} · {order.department}</p>
                {!order.isSensitive && order.originalText && <div className="mt-3 text-sm text-slate-800">
                  <h4 className="font-semibold text-xs text-slate-600">Reported problem</h4>
                  <p className="whitespace-pre-wrap break-words">{order.originalText}</p>
                </div>}
                {order.slaDeadline && <p className="mt-2 text-xs"><span>Due by</span> {indiaTime(order.slaDeadline)}</p>}
              </div>

              <div className="space-y-1 text-sm">
                <h4 className="flex items-center gap-1 font-semibold"><MapPin className="w-4 h-4 text-teal-700" /> Work site</h4>
                {!order.isSensitive && <p>{order.address || order.ward}{order.landmark && <> · {order.landmark}</>}</p>}
                {!order.isSensitive && Number.isFinite(order.lat) && Number.isFinite(order.lng) ?
                  <div className="flex gap-3 items-center flex-wrap">
                    <span className="font-mono text-xs">{order.lat}, {order.lng}</span>
                    <button type="button" className="font-semibold text-teal-800 underline" onClick={()=>{
                      setSiteId(order.id);
                      siteMap.current?.scrollIntoView({block:'center'});
                    }}>Show site on map</button>
                  </div> : <p className="text-xs text-amber-800">Ask the officer for site directions.</p>}
              </div>

              <div className="portal-summary p-3 rounded-lg border border-slate-200 text-xs text-slate-700">
                <span className="font-semibold text-slate-900">Officer Instructions:</span>{' '}
                <span className="whitespace-pre-wrap break-words">{order.workOrderInstructions || 'Ask the officer for work instructions.'}</span>
                {order.status==='In Progress' && order.reworkNote && <p className="mt-2 font-semibold text-amber-900"><span>Rework requested</span> · {order.reworkNote}</p>}
              </div>

              {order.beforePhoto && (
                <div>
                  <div className="text-[11px] font-semibold text-slate-500 mb-1">Citizen Reported Photo</div>
                  <EvidenceImage src={order.beforePhoto} alt="Site" className="w-full max-w-xs h-32 object-cover rounded-lg border" />
                </div>
              )}

              {order.afterPhoto&&<EvidenceImage src={order.afterPhoto} alt="After" className="h-28 rounded-lg object-contain"/>}
              {/* Actions */}
              <div className="pt-2 flex flex-wrap gap-2">
                {order.status === 'Assigned' && (
                  <button
                    onClick={() => handleStart(order)}
                    className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold"
                  >
                    <Play className="w-3.5 h-3.5" /> Accept & Start Work
                  </button>
                )}

                {(order.status === 'In Progress' || order.status === 'Assigned') && (
                  <button
                    onClick={() => {if(activeProofId!==order.id){setProofPhoto('');setRemarks('')}setActiveProofId(order.id)}}
                    className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold"
                  >
                    <Camera className="w-3.5 h-3.5" /> Upload Completion Proof
                  </button>
                )}

                {order.status === 'Work Completed' && (
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-cyan-800 bg-cyan-50 px-3 py-1.5 rounded-lg">
                    <CheckCircle2 className="w-4 h-4" /> Proof Submitted — Awaiting Officer Verification
                  </span>
                )}
              </div>

              {/* Inline Proof Upload Form */}
              {activeProofId === order.id && (
                <form
                  onSubmit={handleSubmitProof}
                  className="mt-3 p-4 rounded-xl bg-teal-50 border border-teal-200 space-y-3"
                >
                  <div className="font-bold text-xs text-teal-950">Submit After-Repair Proof ({order.workOrderId})</div>
                  <div>
                    <label className="block text-xs font-semibold text-teal-900 mb-1">
                      Capture / Upload After-Repair Photograph
                    </label>
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      onChange={handlePhotoChange}
                      className="block w-full text-xs text-slate-700 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-slate-900 file:text-white file:text-xs file:font-semibold"
                    />
                    {proofPhoto&&<Photo src={proofPhoto} alt="After" className="h-28 object-contain rounded-lg"/>}
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-teal-900 mb-1">Completion Remarks</label>
                    <textarea
                      rows={2}
                      required
                      value={remarks}
                      onChange={(e) => setRemarks(e.target.value)}
                      placeholder="Describe work performed on site..."
                      className="w-full p-2.5 rounded-lg border border-teal-300 bg-white text-xs"
                    />
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => setActiveProofId(null)}
                      className="px-3 py-2 text-xs font-semibold text-slate-600"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="px-4 py-2 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold"
                    >
                      Submit for Officer Verification
                    </button>
                  </div>
                </form>
              )}
            </div>
          ))}
        </div>

        {/* Assignment Location Map */}
        <div ref={siteMap} className="lg:col-span-5 space-y-2">
          <h3 className="font-bold text-sm text-slate-900">Assigned Site Locations (Nanded)</h3>
          {site && <div className="flex items-center justify-between gap-2 text-xs">
            <span>{site.workOrderId} · {site.title}</span>
            <button type="button" className="font-semibold text-teal-800 underline" onClick={()=>setSiteId(null)}>Show all sites</button>
          </div>}
          <NandedMap focus={site?.id} grievances={site?[site]:myOrders} showHotspots height="420px" />
        </div>
      </div>
      <div className="mt-6"><CaseInbox /></div>
    </DashboardLayout>
  );
}
