import {Leadership,RoleIcon} from '../../Civic'
import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ROLE_CONFIG } from '../../data/mockData';

export default function PreviewPage() {
  const { previewEnabled, loading, departments, loginAsDemoRole } = useAuth();
  const [departmentId, setDepartmentId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const navigate = useNavigate();

  async function enter(role) {
    setBusy(true);
    setError('');
    const result = await loginAsDemoRole(role.key, Number(departmentId) || null);
    if (result.error) setError(result.error);
    else navigate(role.dashboardPath);
    setBusy(false);
  }

  return (
    <main className="gateway"><div className="heritage"><section><small>NANDED DISTRICT　 /　 MAHARASHTRA</small><h1>Grievance<br/>redressal portal</h1><p>Report a local issue, follow its progress and review the work done in your neighbourhood.</p></section>
      <div className="mx-auto max-w-xl rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <h2>Choose your portal</h2>
        <label className="mt-6 block text-sm font-medium">
          Officer and worker department
          <select value={departmentId} onChange={event => setDepartmentId(event.target.value)}
            className="mt-2 block w-full rounded-lg border border-slate-300 p-2">
            <option value="">Public Works Department (default)</option>
            {departments.filter(department => department.name !== 'Public Works Department').map(department => (
              <option key={department.id} value={department.id}>{department.name}</option>
            ))}
          </select>
        </label>
        <div className="mt-5 grid grid-cols-2 gap-3">
          {Object.values(ROLE_CONFIG).map(role => (
            <button key={role.key} type="button" disabled={busy || !previewEnabled}
              onClick={() => enter(role)}
              className="rounded-lg bg-teal-800 p-3 text-sm font-semibold text-white hover:bg-teal-900 disabled:opacity-50">
              <RoleIcon role={role.key}/>{role.label}
            </button>
          ))}
        </div>
        {loading && <p className="mt-4 text-sm text-slate-600">Connecting to the demo backend...</p>}
        {!loading && !previewEnabled && <p role="status" className="mt-4 text-sm text-amber-900">Start the local preview backend to open a portal.</p>}
        {error && <p role="alert" className="mt-4 text-sm text-red-800">{error}</p>}
      </div>
    </div><Leadership/></main>
  );
}
