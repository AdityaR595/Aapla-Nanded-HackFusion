import {apiRequest} from '../../services/api';
import {Leadership} from '../../Civic'
import React, { useState } from 'react';
import {useUiLanguage,setUiLanguage} from '../../i18n/language';
import { Link, useNavigate } from 'react-router-dom';
import { useGrievances } from '../../context/GrievanceContext';
import GovUtilityBar from '../../components/common/GovUtilityBar';
import NandedMap from '../../components/maps/NandedMap';
import OfficialDirectory from '../../components/directory/OfficialDirectory';
import { NANDED_DISTRICT_META } from '../../data/nandedDirectory';
import { DEPARTMENTS } from '../../data/mockData';
import { StatusBadge, PriorityBadge } from '../../components/common/StatusBadge';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid
} from 'recharts';
import {
  ShieldCheck,
  Search,
  ArrowRight,
  Users,
  ClipboardCheck,
  Wrench,
  BarChart3,
  CheckCircle2,
  FileText,
  MapPin,
  Sparkles,
  PhoneCall,
  ThumbsUp,
  ThumbsDown,
  Building2
} from 'lucide-react';

const COPY = {
  en: {
    eyebrow: 'Nanded District',
    h1: 'Intelligent Municipal Services & Verified Grievance Redressal',
    sub: 'Report civic issues in Marathi, Hindi, or English and follow the repair.',
    ctaPrimary: 'File a Civic Grievance',
    ctaAuth: 'Login / Register Portal'
  },
  mr: {
    eyebrow: 'शून्य नोकरशाही नागरी उपक्रम · नांदेड जिल्हा',
    h1: 'स्मार्ट नागरी सेवा आणि प्रमाणित तक्रार निवारण प्रणाली',
    sub: 'मराठी, हिंदी किंवा इंग्रजीमध्ये तक्रार नोंदवा. ६-एजंट AI वर्गीकरण, नांदेड GIS नकाशा आणि त्रि-स्तरीय फोटो पडताळणीसह पारदर्शक सेवा.',
    ctaPrimary: 'तक्रार नोंदवा',
    ctaAuth: 'लॉगिन / नोंदणी पोर्टल'
  },
  hi: {
    eyebrow: 'शून्य नौकरशाही नागरिक पहल · नांदेड़ जिला',
    h1: 'स्मार्ट नागरिक सेवाएं एवं सत्यापित शिकायत निवारण पोर्टल',
    sub: 'मराठी, हिंदी या अंग्रेजी में शिकायत दर्ज करें। 6-एजेंट AI रूटिंग, नांदेड़ GIS मानचित्र और त्रि-स्तरीय फोटो सत्यापन के साथ पारदर्शी समाधान।',
    ctaPrimary: 'शिकायत दर्ज करें',
    ctaAuth: 'लॉगिन / पंजीकरण पोर्टल'
  }
};

export default function LandingPage() {
  const { publicSummary, publicMarkers } = useGrievances();
  const navigate = useNavigate();

  const lang = useUiLanguage();
  const [siteSearch, setSiteSearch] = useState('');
  const [trackId, setTrackId] = useState('');
  const [tracked, setTracked] = useState(null);
  const [trackError, setTrackError] = useState('');
  const [helpfulVote, setHelpfulVote] = useState(null);

  const t = COPY[lang];

  const handleTrack = async (e) => {e.preventDefault();setTracked(null);setTrackError('');try {const r=await apiRequest('/grievances/track/'+encodeURIComponent(trackId.trim()));setTracked({...r,timeline:[]});}catch(e){setTrackError(e.message);}};
  const handlePopularKeyword = (kw) => {
    setSiteSearch(kw);
    if (kw.includes('Track') || kw.startsWith('NIV')) {
      document.getElementById('tracker-card')?.scrollIntoView({ behavior: 'smooth' });
    } else if (kw.includes('Directory') || kw.includes('Collector')) {
      document.getElementById('official-directory')?.scrollIntoView({ behavior: 'smooth' });
    } else if (kw.includes('Open Data')) {
      document.getElementById('open-data')?.scrollIntoView({ behavior: 'smooth' });
    } else if (kw.includes('Map')) {
      document.getElementById('public-map')?.scrollIntoView({ behavior: 'smooth' });
    } else {
      navigate('/auth?role=citizen');
    }
  };

  const deptChartData=publicSummary.map(d=>({name:d.department,Active:d.open,Resolved:d.resolved}));
  const resolvedCount=publicSummary.reduce((n,d)=>n+d.resolved,0);
  const totalCount=publicSummary.reduce((n,d)=>n+d.open+d.resolved,0);
  const verifiedRate=totalCount?Math.round(resolvedCount/totalCount*100):0;
  return (
    <div className="min-h-screen bg-[#FAF9F6] text-slate-900">
      {/* MoET-inspired Accessibility & Language Bar */}
      <GovUtilityBar lang={lang} setLang={setUiLanguage} />

      {/* Main Executive Masthead */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30 shadow-sm">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-18 py-3 flex flex-wrap items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-slate-900 flex items-center justify-center border border-[#B48A3E]/60">
              <img className="civiclogo" src="/assets/logo.jpeg" alt="Aapla Nanded"/>
            </div>
            <div>
              <div className="font-extrabold tracking-tight text-lg text-slate-900 leading-none">
                AAPLA NANDED <span className="text-xs font-medium text-[#9A722C] ml-1">निवारण</span>
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5">
                Nanded District Smart Grievance & Field Operations
              </div>
            </div>
          </Link>

          <nav className="hidden lg:flex items-center gap-6 text-xs font-semibold text-slate-700">
            <a href="#eservices" className="hover:text-teal-700">eServices</a>
            <a href="#open-data" className="hover:text-teal-700">Open Data</a>
            <a href="#public-map" className="hover:text-teal-700">Nanded GIS Map</a>
            <a href="#official-directory" className="hover:text-teal-700">Official Contacts</a>
          </nav>

          <div className="flex items-center gap-2.5">
            <Link
              to="/auth?panel=register&role=citizen"
              className="hidden sm:inline-flex px-4 py-2 rounded-lg border border-slate-300 hover:border-slate-900 text-slate-800 text-xs font-semibold transition-colors"
            >
              Register
            </Link>
            <Link
              to="/auth?panel=login"
              className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition-colors border border-[#B48A3E]/40"
            >
              {t.ctaAuth}
            </Link>
          </div>
        </div>
      </header>

      {/* Authoritative Hero Section (MoET-inspired Dark Slate + Gold Trim + Search + Live Tracker) */}
      <section className="landingphoto bg-[#0F172A] text-white border-b-4 border-[#B48A3E]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-12 lg:py-16 grid lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 space-y-5">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-800/90 border border-[#B48A3E]/40 text-[#E5C687] text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5" /> {t.eyebrow}
            </div>
            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight leading-tight text-white">
              {t.h1}
            </h1>
            <p className="text-slate-300 text-sm sm:text-base max-w-2xl leading-relaxed">{t.sub}</p>

            {/* MoET-inspired Popular Search Bar */}
            <div className="bg-white/5 border border-slate-700 rounded-xl p-3 space-y-2.5 max-w-2xl">
              <div className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="text"
                    value={siteSearch}
                    onChange={(e) => setSiteSearch(e.target.value)}
                    placeholder="Search services, Nanded Collectorate contacts, or grievance topics..."
                    className="w-full pl-9 pr-3 py-2 rounded-lg bg-slate-900/90 border border-slate-700 text-xs text-white placeholder-slate-400 focus:outline-none focus:border-[#B48A3E]"
                  />
                </div>
                <button
                  type="button"
                  onClick={() => handlePopularKeyword(siteSearch || 'File Grievance')}
                  className="px-4 py-2 rounded-lg bg-[#B48A3E] hover:bg-[#9A722C] text-slate-950 font-bold text-xs transition-colors"
                >
                  Search
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="text-slate-400 mr-1">Popular Search:</span>
                {['Water Leakage', 'Track Grievance', 'Nanded GIS Map', 'Open Data', 'Collector Directory'].map((kw) => (
                  <button
                    key={kw}
                    type="button"
                    onClick={() => handlePopularKeyword(kw)}
                    className="px-2.5 py-0.5 rounded-full bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition-colors"
                  >
                    {kw}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                to="/auth?role=citizen&panel=register"
                className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-teal-700 hover:bg-teal-600 text-white font-semibold text-sm transition-colors"
              >
                {t.ctaPrimary} <ArrowRight className="w-4 h-4" />
              </Link>
              <a
                href="#official-directory"
                className="inline-flex items-center gap-2 px-5 py-3 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold text-sm border border-slate-700 transition-colors"
              >
                <Building2 className="w-4 h-4 text-[#B48A3E]" /> Nanded Collectorate Contacts
              </a>
            </div>
          </div>

          {/* Right Card: Instant Public Grievance Tracker */}
          <div id="tracker-card" className="lg:col-span-5 bg-white text-slate-900 rounded-2xl p-6 shadow-2xl border border-slate-200">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <h2 className="font-bold text-base text-slate-900 flex items-center gap-2">
                <Search className="w-4 h-4 text-teal-700" /> Track Your Grievance
              </h2>
              <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded bg-[#FBF8F1] text-[#7D5B20] border border-[#F4EBD6]">
                Real-Time SLA
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-2">
              Enter the reference number from your submission.
            </p>
            <form onSubmit={handleTrack} className="mt-3 flex gap-2">
              <input
                type="text"
                value={trackId}
                onChange={(e) => setTrackId(e.target.value)}
                placeholder="Tracking reference"
                className="flex-1 px-3 py-2.5 rounded-lg border border-slate-300 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-teal-700"
              />
              <button
                type="submit"
                className="px-4 py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
              >
                Track
              </button>
            </form>

            {trackError && <p className="text-xs text-rose-600 mt-3">{trackError}</p>}

            {tracked && (
              <div className="mt-4 p-4 rounded-xl bg-[#FAF9F6] border border-slate-200 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-slate-900">{tracked.id}</span>
                  <StatusBadge status={tracked.status} />
                </div>
                <div className="text-sm font-bold text-slate-900">{tracked.title || 'Grievance status'}</div>
                <div className="flex items-center gap-2 text-xs text-slate-600">
                  <PriorityBadge priority={tracked.priority} />
                  <span>{tracked.slaDeadline ? 'SLA: '+new Date(tracked.slaDeadline).toLocaleDateString() : ''}</span>
                </div>
                <div className="border-t border-slate-200 pt-2 space-y-1.5">
                  {tracked.timeline.slice(-2).map((step, idx) => (
                    <div key={idx} className="text-xs flex items-start gap-2">
                      <CheckCircle2 className="w-3.5 h-3.5 text-teal-700 shrink-0 mt-0.5" />
                      <div>
                        <span className="font-semibold text-slate-800">{step.stage}</span>{' '}
                        <span className="text-slate-500">· {step.time}</span>
                        <div className="text-slate-600">{step.note}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </section><Leadership/>

      {/* MoET-inspired "Most Used eServices" Strip */}
      <section id="eservices" className="max-w-7xl mx-auto px-4 sm:px-6 py-12">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2 mb-6">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-widest text-[#9A722C]">Most Used eServices</span>
            <h2 className="text-2xl font-bold text-slate-900 mt-1">Four Role-Based Portals & Smart Services</h2>
          </div>
          <Link to="/auth" className="text-xs font-semibold text-teal-700 hover:underline inline-flex items-center gap-1">
            Open Dual-Panel Login & Registration <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            {
              role: 'citizen',
              title: 'Citizen Grievance Portal',
              icon: Users,
              auth: 'Username · Email · Phone OTP · Firebase',
              access: 'Self-Registration Panel Open',
              desc: 'Report a local issue, pin its location and review the repair photos.'
            },
            {
              role: 'officer',
              title: 'Department Officer Desk',
              icon: ClipboardCheck,
              auth: 'Official User ID · Email · Phone OTP',
              access: 'Admin-Provisioned RBAC',
              desc: 'Inspect AI reasoning & RAG case memory, override classifications, dispatch work orders, and verify evidence.'
            },
            {
              role: 'worker',
              title: 'Field Worker Operations',
              icon: Wrench,
              auth: 'Mobile OTP · Worker User ID',
              access: 'Admin-Provisioned RBAC',
              desc: 'Mobile-first Nanded field queue with site map and mandatory after-repair photo upload.'
            },
            {
              role: 'admin',
              title: 'Administrator Command Centre',
              icon: BarChart3,
              auth: 'Executive Login · Firebase SSO',
              access: 'Collectorate & NWCMC Desk',
              desc: 'City-wide SLA analytics, staff RBAC provisioning, CSV exports, and immutable AI decision audit logs.'
            }
          ].map((card) => {
            const Icon = card.icon;
            return (
              <Link
                key={card.role}
                to={`/auth?role=${card.role}`}
                className="group bg-white rounded-xl p-5 border border-slate-200 hover:border-[#B48A3E] hover:shadow-md transition-all flex flex-col justify-between"
              >
                <div>
                  <div className="w-10 h-10 rounded-lg bg-[#FBF8F1] border border-[#F4EBD6] group-hover:bg-slate-900 flex items-center justify-center text-[#7D5B20] group-hover:text-[#B48A3E] mb-4 transition-colors">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h3 className="font-bold text-slate-900 text-base">{card.title}</h3>
                  <p className="text-xs text-slate-600 mt-1.5 leading-relaxed">{card.desc}</p>
                </div>
                <div className="mt-4 pt-3 border-t border-slate-100 space-y-1">
                  <div className="text-[11px] font-semibold text-teal-800">{card.auth}</div>
                  <div className="text-[11px] text-slate-500">{card.access}</div>
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      {/* MoET-inspired "Nanded Civic Operations in Numbers" Open Data Section */}
      <section id="open-data" className="bg-white border-y border-slate-200 py-12">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="grid lg:grid-cols-12 gap-8 items-center">
            <div className="lg:col-span-5 space-y-4">
              <span className="text-[11px] font-bold uppercase tracking-widest text-[#9A722C]">Open Data Transparency</span>
              <h2 className="text-2xl font-bold text-slate-900">Nanded Civic Performance in Numbers</h2>
              <p className="text-sm text-slate-600 leading-relaxed">
                Aggregated municipal accountability metrics across {NANDED_DISTRICT_META.stats.tahsils} tahsils and{' '}
                {NANDED_DISTRICT_META.stats.blocks} administrative blocks serving {NANDED_DISTRICT_META.stats.population} residents.
              </p>
              <div className="grid grid-cols-2 gap-3 pt-2">
                <div className="p-4 rounded-xl bg-[#FAF9F6] border border-slate-200">
                  <div className="text-xs text-slate-500">Tracked Complaints</div>
                  <div className="text-2xl font-extrabold text-slate-900 mt-1">{totalCount}</div>
                </div>
                <div className="p-4 rounded-xl bg-[#FAF9F6] border border-slate-200">
                  <div className="text-xs text-slate-500">Citizen-Verified Closure</div>
                  <div className="text-2xl font-extrabold text-teal-700 mt-1">{verifiedRate}%</div>
                </div>
                <div className="p-4 rounded-xl bg-[#FAF9F6] border border-slate-200">
                  <div className="text-xs text-slate-500">District Area</div>
                  <div className="text-lg font-bold text-slate-900 mt-1">{NANDED_DISTRICT_META.stats.area}</div>
                </div>
                <div className="p-4 rounded-xl bg-[#FAF9F6] border border-slate-200">
                  <div className="text-xs text-slate-500">AI Verification Gates</div>
                  <div className="text-lg font-bold text-[#9A722C] mt-1">3-Stage Proof</div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-7 bg-[#FAF9F6] rounded-2xl border border-slate-200 p-5">
              <div className="flex items-center justify-between mb-4">
                <h3 className="font-bold text-slate-900 text-sm flex items-center gap-2">
                  <FileText className="w-4 h-4 text-teal-700" /> Department-Wise Active vs. Verified Resolutions
                </h3>
                <span className="text-[11px] font-mono text-slate-500">Live Aggregated Feed</span>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={deptChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                    <Tooltip />
                    <Bar dataKey="Active" fill="#0F172A" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Resolved" fill="#0F766E" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Public Privacy-Aware GIS Map */}
      <section id="public-map" className="max-w-7xl mx-auto px-4 sm:px-6 py-12">
        <div className="mb-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-widest text-[#9A722C]">GIS Intelligence</span>
            <h2 className="text-2xl font-bold text-slate-900 mt-0.5 flex items-center gap-2">
              <MapPin className="w-5 h-5 text-teal-700" /> Nanded Live Public Issue Map
            </h2>
            <p className="text-sm text-slate-600">
              Approximate areas with at least three open, non-sensitive reports. No individual case details are published.
            </p>
          </div>
          <span className="text-xs font-mono text-slate-600 bg-white border border-slate-200 px-3 py-1 rounded-full self-start">
            {publicMarkers.length} Public Markers
          </span>
        </div>
        <NandedMap grievances={publicMarkers} height="420px" publicMode={true} showHotspots={true} />
      </section>

      {/* Official Nanded District Directory & Helplines */}
      <section id="official-directory" className="max-w-7xl mx-auto px-4 sm:px-6 pb-12">
        <div className="mb-5">
          <span className="text-[11px] font-bold uppercase tracking-widest text-[#9A722C]">Verified Government Contacts</span>
          <h2 className="text-2xl font-bold text-slate-900 mt-0.5">Nanded District Administration Directory & Helplines</h2>
          <p className="text-sm text-slate-600 mt-1">
            Direct public directory sourced from nanded.gov.in — District Collector, NWCMC Commissioner, Collectorate Departments, SDOs, and Tahsil Offices.
          </p>
        </div>
        <OfficialDirectory />
      </section>

      {/* MoET-inspired Page Helpfulness Feedback Strip */}
      <section className="bg-white border-t border-slate-200 py-5">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 flex flex-wrap items-center justify-between gap-4 text-xs">
          <div className="flex items-center gap-3">
            <span className="font-semibold text-slate-800">Did you find this civic portal helpful?</span>
            {helpfulVote ? (
              <span className="text-teal-700 font-semibold">Thank you for your feedback!</span>
            ) : (
              <div className="flex gap-2">
                <button
                  onClick={() => setHelpfulVote('yes')}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded-lg border border-slate-300 hover:bg-teal-50 hover:border-teal-600 font-medium"
                >
                  <ThumbsUp className="w-3.5 h-3.5 text-teal-700" /> Yes
                </button>
                <button
                  onClick={() => setHelpfulVote('no')}
                  className="inline-flex items-center gap-1 px-3 py-1 rounded-lg border border-slate-300 hover:bg-slate-100 font-medium"
                >
                  <ThumbsDown className="w-3.5 h-3.5 text-slate-500" /> No
                </button>
              </div>
            )}
          </div>
          <div className="text-slate-500 font-mono text-[11px]">
            Unified Citizen Call Center: <strong className="text-slate-900">155300</strong> · Disaster Control:{' '}
            <strong className="text-slate-900">02462-262626</strong>
          </div>
        </div>
      </section>

      {/* Executive Government Footer */}
      <footer className="bg-[#0F172A] text-slate-300 border-t-4 border-[#B48A3E]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-10 grid md:grid-cols-3 gap-8 text-xs">
          <div className="space-y-2">
            <div className="font-bold text-white text-sm">AAPLA NANDED · Nanded Civic Operations</div>
            <p className="text-slate-400 leading-relaxed">
              Grievance and repair tracking for Nanded, Maharashtra.
            </p>
          </div>
          <div className="space-y-1.5">
            <div className="font-semibold text-white">District Collectorate Address</div>
            <p className="text-slate-400 leading-relaxed">{NANDED_DISTRICT_META.postalAddress}</p>
            <p className="font-mono text-[#E5C687]">{NANDED_DISTRICT_META.primaryEmail}</p>
          </div>
          <div className="space-y-1.5">
            <div className="font-semibold text-white flex items-center gap-1.5">
              <PhoneCall className="w-3.5 h-3.5 text-[#B48A3E]" /> Unified Communication Channels
            </div>
            <p>Disaster Management: <span className="font-mono text-white">02462-262626</span></p>
            <p>Citizen Call Center: <span className="font-mono text-white">155300</span> · Women: <span className="font-mono text-white">1091</span> · Child: <span className="font-mono text-white">1098</span></p>
            <p className="text-slate-500 pt-1">Reference Directory: nanded.gov.in/en/</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
