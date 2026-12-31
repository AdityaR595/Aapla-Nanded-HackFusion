import {Password,Invitations} from '../pages/auth/AccountPage';
import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { ROLE_CONFIG } from '../data/mockData';
import GovUtilityBar from '../components/common/GovUtilityBar';
import { ShieldCheck, LogOut, MapPin } from 'lucide-react';
import {useGrievances} from '../context/GrievanceContext';
import { useToast } from '../context/ToastContext';

export default function DashboardLayout({ title, subtitle, children, headerAction }) {
  const { user, logout, backendOnline, previewEnabled } = useAuth();
  const {hasMore,loadMore,error}=useGrievances();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    if (!previewEnabled) addToast('Signed out successfully.', 'info');
    navigate('/');
  };

  const roleInfo = user ? ROLE_CONFIG[user.role] : null;

  return (
    <div className="dashboard-shell min-h-screen flex flex-col bg-[#FAF9F6]">
      <GovUtilityBar />
      <header className="sticky top-0 z-30 bg-white text-slate-900 border-b border-slate-200 shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 min-h-16 py-2 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <Link to="/" className="flex items-center gap-2.5 shrink-0">
              <div className="w-9 h-9 rounded-lg bg-slate-900 flex items-center justify-center border border-[#B48A3E]/50">
                <img className="civiclogo" src="/assets/logo.jpeg" alt="Aapla Nanded"/>
              </div>
              <div className="leading-tight">
                <div className="font-extrabold tracking-tight text-sm sm:text-base text-slate-900">AAPLA NANDED</div>
                <div className="text-[10px] text-slate-500 hidden sm:flex items-center gap-1">
                  <MapPin className="w-2.5 h-2.5 text-teal-700" /> Nanded Municipal Operations
                </div>
              </div>
            </Link>
            {roleInfo && (
              <span className={`hidden md:inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${roleInfo.badgeClass}`}>
                {roleInfo.label} Portal
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="text-right">
              <div className="text-xs font-bold text-slate-900 truncate max-w-[180px]">{user?.name}</div>
              <div className="text-xs text-slate-600"><span className="md:hidden">{roleInfo?.label} · </span>{user?.user_code}</div>
            </div>

            {user?.department&&<span className="text-xs rounded-lg bg-teal-50 px-2 py-1">{user.department}</span>}
            {headerAction}<Password/>
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span >Logout</span>
            </button>
          </div>
        </div>
      </header>

      <main className="dashboard-main flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {user?.initial&&<p className="mb-4 rounded-lg bg-amber-50 p-3 text-sm">Please change your initial password.</p>}
        {['admin','officer'].includes(user?.role)&&<Invitations/>}
        <div className="mb-6 flex flex-col sm:flex-row sm:items-end justify-between gap-2">
          <div>
            <h1 className="dashboard-title text-2xl font-bold text-slate-900 tracking-tight">{title}</h1>
            {subtitle && <p className="text-sm text-slate-600 mt-0.5">{subtitle}</p>}
          </div>
{!backendOnline && <span role="status" className="text-xs text-amber-800">Connection unavailable</span>}
        </div>
        {error&&<p role="alert" className="bg-amber-50 text-amber-900 p-3 rounded mb-3">Data update: {error}</p>}
        {hasMore&&<div className="bg-white border rounded p-3 mb-3 flex items-center justify-between gap-2 text-sm"><span>Showing loaded cases only. Load additional records for more complete lists and analytics.</span><button className="underline font-semibold" onClick={loadMore}>Load more cases</button></div>}
        {children}
      </main>
    </div>
  );
}
