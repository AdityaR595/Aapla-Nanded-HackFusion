import CaseQueues from '../../components/common/CaseQueues';
import {Extensions,EvidenceReview} from '../../components/common/Extensions'
import {apiRequest} from '../../services/api';
import React, { useEffect, useState } from 'react';
import DashboardLayout from '../../layouts/DashboardLayout';
import { useAuth } from '../../context/AuthContext';
import { useGrievances } from '../../context/GrievanceContext';
import { useToast } from '../../context/ToastContext';
import { DEPARTMENTS, WARDS } from '../../data/mockData';
import NandedMap from '../../components/maps/NandedMap';
import PolicyManagement from './PolicyManagement';
import OfficialDirectory from '../../components/directory/OfficialDirectory';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  LineChart,
  Line
} from 'recharts';
import { UserPlus, Download, ShieldCheck } from 'lucide-react';

function auditDecision(log){
  let decision=log.decision;
  try {
    const parsed=JSON.parse(decision);
    decision=typeof parsed.reasoning==='string'?parsed.reasoning:
      typeof parsed.action==='string'?parsed.action.replaceAll('_',' '):'Recorded audit event';
  } catch { /* Older entries already use plain text. */ }
  if(log.agent==='Duplicate & GIS Agent'){
    if(decision==='Potential linked incident')return 'Possible duplicate found. The reports may refer to the same issue.';
    if(decision==='No eligible match')return 'Duplicate check completed. No matching report found.';
  }
  return decision;
}

export default function AdminDashboard() {
  const { directory, departments, disableStaff } = useAuth();
  const { grievances } = useGrievances();
  const { addToast } = useToast();

  const [tab, setTab] = useState('overview'); // 'overview' | 'staff' | 'audit'

  const [areaReports,setAreaReports] = useState(null);
  const [areaError,setAreaError] = useState(false);
  const [areaQuery,setAreaQuery] = useState('');
  const [repeatOnly,setRepeatOnly] = useState(false);
  useEffect(()=>{
    if(tab!=='overview')return;
    let active=true;
    async function load(){
      try{
        const result=await apiRequest('/ai/complaints-by-area');
        if(active){setAreaReports(result.items);setAreaError(false)}
      }catch{if(active)setAreaError(true)}
    }
    load();
    const timer=setInterval(load,30000);
    return ()=>{active=false;clearInterval(timer)};
  },[tab]);
  const search=areaQuery.trim().toLowerCase();
  const areaRows=(areaReports||[]).filter(row=>(!repeatOnly||row.count>1)&&
    (row.area+' '+row.issue).toLowerCase().includes(search));

  const [fullAudit,setFullAudit] = useState(false);
  const [blockedOnly,setBlockedOnly] = useState(false);
  const [cursors,setCursors] = useState([]);
  const [audit,setAudit] = useState({logs:[],total:null,blocked:null});
  const [auditError,setAuditError] = useState(false);
  useEffect(()=>{
    let active=true, timer;
    async function load(){
      const cursor=cursors.at(-1);
      try {
        const result=await apiRequest('/ai/audit-logs?limit='+(tab==='audit'?50:1)
          +'&highlights_only='+!fullAudit+'&blocked_only='+blockedOnly+(cursor?'&before_id='+cursor:''));
        if(active){setAudit(result);setAuditError(false)}
      } catch {
        if(active)setAuditError(true);
      } finally {
        if(active)timer=setTimeout(load,tab==='audit'?5000:30000);
      }
    }
    load();
    return ()=>{active=false;clearTimeout(timer)};
  },[tab,blockedOnly,cursors,fullAudit]);
  function changePage(stack,blocked=blockedOnly){
    setAudit(prev=>({...prev,logs:[],next_before_id:null}));
    setCursors(stack); setBlockedOnly(blocked);
  }

  const options=departments;
  const total = grievances.length;
  const privateLocations = grievances.filter(g=>g.isSensitive).length;
  const missingPins = grievances.filter(g=>!g.isSensitive&&!(Number.isFinite(g.lat)&&Number.isFinite(g.lng))).length;
  const mappedCount = total-privateLocations-missingPins;
  const resolved = grievances.filter((g) => g.status === 'Citizen Resolved').length;
  const overdue = grievances.filter(g=>g.slaDeadline && new Date(g.slaDeadline)<new Date() && g.status!=='Citizen Resolved').length;
  const verifiedRate = total ? Math.round((resolved / total) * 100) : 0;

  const deptChartData = options.map((d) => {
    const items = grievances.filter((g) => g.department === d.name);
    return {
      name: d.name.split(' ')[0],
      Open: items.filter((g) => g.status !== 'Citizen Resolved').length,
      Resolved: items.filter((g) => g.status === 'Citizen Resolved').length
    };
  });

  const weeklyData=Array.from({length:7},(_,i)=>{const date=new Date();date.setDate(date.getDate()-6+i);const day=date.toISOString().slice(0,10);return {day,Reported:grievances.filter(g=>g.createdAt?.slice(0,10)===day).length,Resolved:grievances.filter(g=>g.status==='Citizen Resolved'&&g.timeline?.some(t=>t.stage==='Citizen Resolved'&&t.timestamp?.slice(0,10)===day)).length};});
  const handleExportCSV = () => {
    const headers = ['ID', 'IncidentID', 'Title', 'Department', 'Priority', 'Status', 'Ward', 'SLA_Risk'];
    const safeCell=v=>{let x=String(v??'');if(/^\s*[=+@-]/.test(x)||/^[\t\r\n]/.test(x))x="'"+x;return '"'+x.replaceAll('"','""')+'"';};
    const rows = grievances.filter(g=>!g.isSensitive).map(g=>[g.id,g.incidentId,g.title,g.department,g.priority,g.status,g.ward,g.slaRiskScore].map(safeCell));
    const csv = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = 'nivaran-nanded-grievances.csv';
    link.click();
    URL.revokeObjectURL(url);
    addToast('Exported loaded, non-sensitive grievance records.', 'success');
  };

  return (
    <DashboardLayout
      title="Nanded Operations Command Centre"
    >
      {/* Top KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <div className="portal-summary rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500">Loaded Grievances</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">{total}</div>
        </div>
        <div className="portal-summary rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500">Citizen-Verified Resolution</div>
          <div className="text-2xl font-bold text-teal-700 mt-1">{verifiedRate}%</div>
        </div>
        <div className="portal-summary rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500">SLA Deadline Breached</div>
          <div className="text-2xl font-bold text-rose-600 mt-1">{overdue}</div>
        </div>
        <div className="portal-summary rounded-xl p-4 border border-slate-200">
          <div className="text-xs text-slate-500">Provisioned Staff Accounts</div>
          <div className="text-2xl font-bold text-slate-900 mt-1">
            {directory.filter((u) => u.role === 'officer' || u.role === 'worker').length}
          </div>
        </div>
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <div className="flex flex-wrap gap-2">
          {[
            { id: 'overview', label: 'GIS & Analytics' },
            {id:'board',label:'Departments'},
            { id: 'staff', label: 'Staff' },
            { id: 'audit', label: 'Audit log' },
            { id: 'directory', label: 'Nanded Official Directory' }, {id:'policies',label:'Policy Management'}
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`px-4 py-2 rounded-lg text-xs font-semibold border transition-colors ${
                tab === t.id
                  ? 'bg-slate-900 text-white border-slate-900'
                  : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex gap-2">
          <button
            onClick={handleExportCSV}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white hover:bg-slate-50 border border-slate-300 text-xs font-semibold text-slate-700"
          >
            <Download className="w-3.5 h-3.5" /> Export CSV
          </button>
        </div>
      </div>

      {tab === 'board' && <Extensions key={tab} page={tab}/>}
      {tab === 'overview' && (
        <div className="space-y-6">
          <CaseQueues/>
          <NandedMap grievances={grievances} height="380px" showHotspots includeResolvedHotspots />
          <p className="text-sm text-slate-600">
            {mappedCount} / {total} <span>loaded reports mapped</span>
            {missingPins>0&&<> · {missingPins} <span>without a map pin</span></>}
            {privateLocations>0&&<> · {privateLocations} <span>with protected locations</span></>}
          </p>

          <section className="rounded-xl border border-slate-200 bg-white p-5 space-y-3">
            <h3 className="font-bold text-sm">Complaints by area and issue</h3>
            <p className="text-xs text-slate-600">Counts include open and resolved complaints.</p>
            <div className="flex flex-wrap items-center gap-4 text-sm">
              <input aria-label="Filter by ward or issue" placeholder="Filter by ward or issue" value={areaQuery}
                onChange={event=>setAreaQuery(event.target.value)} className="rounded-lg border p-2"/>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={repeatOnly} onChange={event=>setRepeatOnly(event.target.checked)}/>
                Repeated reports only
              </label>
            </div>
            {areaError&&<p role="alert">Could not refresh area counts.</p>}
            {!areaReports&&!areaError&&<p>Loading complaint counts…</p>}
            {areaReports&&!areaRows.length&&<p>No matching complaints</p>}
            {!!areaRows.length&&<div className="max-h-80 overflow-auto">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 bg-slate-50"><tr>
                  <th scope="col" className="p-2">Ward / Locality</th>
                  <th scope="col" className="p-2">Issue</th>
                  <th scope="col" className="p-2 text-right">Reports</th>
                </tr></thead>
                <tbody className="divide-y">
                  {areaRows.map(row=><tr key={JSON.stringify([row.area,row.issue])}>
                    <td className="p-2">{row.area}</td>
                    <td className="p-2">{row.issue}</td>
                    <td className="p-2 text-right font-semibold">{row.count}</td>
                  </tr>)}
                </tbody>
              </table>
            </div>}
          </section>

          <div className="grid lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-xl border border-slate-200 p-5">
              <h3 className="font-bold text-slate-900 text-sm mb-4">Grievances by Department</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={deptChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Bar dataKey="Open" fill="#0F172A" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Resolved" fill="#0F766E" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5">
              <h3 className="font-bold text-slate-900 text-sm mb-4">Weekly Intake vs. Verified Resolution</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={weeklyData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="day" tick={{ fontSize: 12 }} />
                    <YAxis tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="Reported" stroke="#0F172A" strokeWidth={2.5} />
                    <Line type="monotone" dataKey="Resolved" stroke="#0F766E" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'staff' && (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          {/* Directory Table */}
          <div className="lg:col-span-12 bg-white rounded-xl border border-slate-200 overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 font-bold text-sm text-slate-900 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-teal-700" /> Authorized Directory ({directory.length} accounts)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Name</th>
                    <th className="px-4 py-2.5">Role</th>
                    <th className="px-4 py-2.5">User ID</th>
                    <th className="px-4 py-2.5">Department / Ward</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {directory.map((u) => (
                    <tr key={u.id}>
                      <td className="px-4 py-3 font-semibold text-slate-900">{u.name}</td>
                      <td className="px-4 py-3 uppercase font-mono text-[11px]">{u.role}</td>
                      <td className="px-4 py-3 font-mono text-[11px] text-slate-600">
                        <div>{u.user_code}</div>
                      </td>
                      <td className="px-4 py-3 text-slate-600">{u.department || u.ward}<div>{u.isActive===false ? "Disabled" : <button className="text-rose-700 underline" onClick={async()=>{if(window.confirm('Disable this staff account?')){const result=await disableStaff(u.id);addToast(result.error||'Account disabled',result.error?'error':'success');}}}>Disable access</button>}</div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === 'policies' && <PolicyManagement/>}
      {tab === 'directory' && <OfficialDirectory />}

      {tab === 'audit' && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
          <div className="flex flex-wrap items-center gap-4 p-4 text-sm">
            <label className="flex gap-2 items-center">
              <input type="checkbox" checked={blockedOnly} onChange={e=>changePage([],e.target.checked)}/>
              <span>Blocked requests</span> ({audit.blocked ?? '…'})
            </label>
            <button type="button" className="text-teal-800 underline" onClick={()=>{changePage([],false);setFullAudit(v=>!v)}}>
              {fullAudit?'Show key decisions':'Show full audit history'}
            </button>
            <button className="ml-auto text-teal-800 disabled:opacity-40" disabled={!cursors.length} onClick={()=>changePage(cursors.slice(0,-1))}>Newer</button>
            <button className="text-teal-800 disabled:opacity-40" disabled={!audit.next_before_id} onClick={()=>changePage([...cursors,audit.next_before_id])}>Older</button>
            {auditError&&<span role="alert">Could not refresh audit log.</span>}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Grievance</th>
                  <th className="px-4 py-3">Agent / Gate</th>
                  <th className="px-4 py-3">Decision</th>
                  <th className="px-4 py-3">Human Oversight</th>
                  {fullAudit&&<th className="px-4 py-3">Actor</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {audit.logs.map((log) => (
                  <tr key={log.id}>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">{log.timestamp ? new Date(log.timestamp).toLocaleString('en-IN',{timeZone:'Asia/Kolkata',hour12:true})+' IST' : '—'}</td>
                    <td className="px-4 py-3 font-mono font-bold text-slate-900">{!fullAudit&&log.grievanceId?.startsWith('DRAFT-')?'Draft':log.grievanceId}</td>
                    <td className="px-4 py-3 font-medium text-slate-800">{log.agent}</td>
                    <td className="px-4 py-3 text-slate-700">{auditDecision(log)}</td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 font-medium">
                        {log.humanApproval}
                      </span>
                    </td>
                    {fullAudit&&<td className="px-4 py-3 text-slate-600">{log.actor}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </DashboardLayout>
  );
}
