import React, { useState,useEffect } from 'react';
import {
  NANDED_DISTRICT_META,
  EMERGENCY_HELPLINES,
  DISTRICT_LEADERSHIP,
  COLLECTORATE_DEPARTMENTS,
  SUB_DIVISION_OFFICES,
  TAHSIL_OFFICES
} from '../../data/nandedDirectory';
import {apiRequest} from '../../services/api';
import { Phone, Mail, Search, Building2, ShieldAlert, ExternalLink, MapPin } from 'lucide-react';

const TABS = [
  { id: 'leadership', label: 'District Leadership', data: DISTRICT_LEADERSHIP },
  { id: 'collectorate', label: 'Collectorate Depts', data: COLLECTORATE_DEPARTMENTS },
  { id: 'sdo', label: 'Sub-Divisions (SDO)', data: SUB_DIVISION_OFFICES },
  { id: 'tahsil', label: 'Tahsil Offices', data: TAHSIL_OFFICES }
];

export default function OfficialDirectory({ compact = false }) {
  const [activeTab, setActiveTab] = useState('leadership');
  const [query, setQuery] = useState('');

  const [approved,setApproved]=useState(null);
  useEffect(()=>{apiRequest('/public/directory').then(setApproved).catch(()=>setApproved({available:false}))},[]);
  const tabs=import.meta.env.DEV?TABS:TABS.map(t=>({...t,data:(approved?.entries||[]).filter(e=>e.group===t.id)}));
  const helplines=import.meta.env.DEV?EMERGENCY_HELPLINES:approved?.helplines||[];
  const currentTab = tabs.find((t) => t.id === activeTab) || tabs[0];

  const allEntries = tabs.flatMap(t=>t.data.map(x=>({...x,group:t.label})));

  const q = query.trim().toLowerCase();
  const filteredRows = q
    ? allEntries.filter(
        (item) =>
          item.name.toLowerCase().includes(q) ||
          item.designation.toLowerCase().includes(q) ||
          (item.email && item.email.toLowerCase().includes(q)) ||
          (item.phone && item.phone.toLowerCase().includes(q))
      )
    : currentTab.data;

  return (
    <div className="space-y-5">
      {!import.meta.env.DEV&&!approved?.available&&<div className="border rounded p-3 text-sm">Approved contact directory is not configured. <a className="underline" href="https://nanded.gov.in/" target="_blank" rel="noreferrer">Visit the official district website.</a></div>}
      {approved?.available&&<p className="text-xs">District directory reviewed on {approved.verified_on}.</p>}
      {/* Emergency & Civic Helplines Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {helplines.map((h) => (
          <a
            key={h.label}
            href={`tel:${(h.dial || h.number).replace(/[^0-9+]/g, '')}`}
            className="bg-white rounded-xl p-3.5 border border-slate-200 hover:border-teal-600 transition-colors flex flex-col justify-between shadow-sm"
          >
            <div className="flex items-center justify-between gap-1">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-teal-700 bg-teal-50 px-1.5 py-0.5 rounded">
                {h.category}
              </span>
              <Phone className="w-3.5 h-3.5 text-slate-400" />
            </div>
            <div className="mt-2">
              <div className="font-mono font-bold text-slate-900 text-sm">{h.number}</div>
              <div className="text-[11px] text-slate-600 leading-tight mt-0.5">{h.label}</div>
            </div>
          </a>
        ))}
      </div>

      {/* Directory Table Card */}
      <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
        <div className="p-4 sm:p-5 border-b border-slate-200 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <h3 className="font-bold text-slate-900 text-base flex items-center gap-2">
              <Building2 className="w-4 h-4 text-teal-700" />
              Nanded District Official Contact Directory
            </h3>
            <p className="text-xs text-slate-500 mt-0.5">
              Official source:{' '}
              <a
                href={NANDED_DISTRICT_META.sourceUrl}
                target="_blank"
                rel="noreferrer"
                className="text-teal-700 hover:underline inline-flex items-center gap-0.5 font-medium"
              >
                nanded.gov.in <ExternalLink className="w-3 h-3" />
              </a>
            </p>
          </div>

          <div className="relative w-full md:w-72">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search officer, tahsil, email..."
              className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-300 text-xs focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
        </div>

        {/* Category Tabs */}
        {!q && (
          <div className="px-4 pt-3 bg-slate-50 border-b border-slate-200 flex gap-2 overflow-x-auto">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`px-3.5 py-2 text-xs font-semibold border-b-2 whitespace-nowrap transition-colors ${
                  activeTab === t.id
                    ? 'border-teal-700 text-teal-800 bg-white rounded-t-lg'
                    : 'border-transparent text-slate-600 hover:text-slate-900'
                }`}
              >
                {t.label} ({t.data.length})
              </button>
            ))}
          </div>
        )}

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-slate-500">
              <tr>
                <th className="px-4 py-3 font-semibold">Official Name</th>
                <th className="px-4 py-3 font-semibold">Designation</th>
                <th className="px-4 py-3 font-semibold">Official Email</th>
                <th className="px-4 py-3 font-semibold">Landline / Phone</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredRows.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                    No matching approved contacts found.
                  </td>
                </tr>
              ) : (
                filteredRows.map((row, idx) => (
                  <tr key={`${row.name}-${idx}`} className="hover:bg-slate-50/80">
                    <td className="px-4 py-3 font-semibold text-slate-900 whitespace-nowrap">{row.name}</td>
                    <td className="px-4 py-3 text-slate-700">{row.designation}</td>
                    <td className="px-4 py-3 font-mono text-[11px]">
                      {row.email ? (
                        <a
                          href={`mailto:${row.email}`}
                          className="inline-flex items-center gap-1 text-teal-700 hover:underline"
                        >
                          <Mail className="w-3 h-3 shrink-0" /> {row.email}
                        </a>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] whitespace-nowrap">
                      {row.phone ? (
                        <a
                          href={`tel:${row.phone.replace(/[^0-9+]/g, '')}`}
                          className="inline-flex items-center gap-1 text-slate-700 hover:text-teal-700"
                        >
                          <Phone className="w-3 h-3 shrink-0 text-slate-400" /> {row.phone}
                        </a>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Postal Address & Governance Note */}
        {!compact && import.meta.env.DEV && (
          <div className="px-4 py-3.5 bg-slate-50 border-t border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-[11px] text-slate-600">
            <div className="flex items-start gap-1.5">
              <MapPin className="w-3.5 h-3.5 text-teal-700 shrink-0 mt-0.5" />
              <span>
                <strong>District Collectorate Address:</strong> {NANDED_DISTRICT_META.postalAddress}
              </span>
            </div>
            <div className="flex items-center gap-1.5 text-slate-500 shrink-0">
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>NIC District Center: {NANDED_DISTRICT_META.nicPhone} ({NANDED_DISTRICT_META.nicEmail})</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
