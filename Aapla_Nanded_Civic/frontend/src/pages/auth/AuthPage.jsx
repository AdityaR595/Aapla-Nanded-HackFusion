import React, { useState, useEffect } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { ROLE_CONFIG, WARDS } from '../../data/mockData';
import GovUtilityBar from '../../components/common/GovUtilityBar';
import {
  ShieldCheck,
  KeyRound,
  Smartphone,
  UserPlus,
  LogIn,
  Lock,
  Users,
  ClipboardCheck,
  Wrench,
  BarChart3,
  ArrowLeft,
  CheckCircle2,
  AlertCircle,
  Zap,
  Flame
} from 'lucide-react';

const ROLE_ICONS = {
  citizen: Users,
  officer: ClipboardCheck,
  worker: Wrench,
  admin: BarChart3
};

export default function AuthPage() {
  const [searchParams] = useSearchParams();
  const initialRole = ROLE_CONFIG[searchParams.get('role')] ? searchParams.get('role') : 'citizen';
  const initialPanel = searchParams.get('panel') === 'register' ? 'registration' : 'login';

  const {
    user,
    previewEnabled, loginWithDigiLocker, authCapabilities,
    isFirebaseConfigured,
    registerCitizen,
    loginWithPassword,
    sendPhoneOtp,
    verifyPhoneOtp, clearChallenge,
    loginWithFirebaseGoogle,
    loginAsDemoRole
  } = useAuth();
  const { addToast } = useToast();
  const navigate = useNavigate();

  const [selectedRole, setSelectedRole] = useState(initialRole);

  useEffect(() => {
    const sectionId = initialPanel === 'registration' ? 'registration-panel' : 'login-panel';
    window.requestAnimationFrame(() => {
      document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  }, [initialPanel]);

  // PANEL 1: LOGIN STATE
  const [loginMethod, setLoginMethod] = useState('password'); // 'password' | 'phone' | 'firebase'
  const [loginIdentifier, setLoginIdentifier] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [invitationCode,setInvitationCode]=useState('');
  const [mfa,setMfa]=useState(null);
  const [dateOfBirth,setDateOfBirth]=useState('');
  const productionAuth=authCapabilities?.provider==='supabase';
  const testOtp = productionAuth && authCapabilities.otp_test_mode === true;
  const testPhone = authCapabilities?.otp_test_phone;
  const mobileLabel = testOtp ? 'Reserved test phone' : 'Mobile Number (+91)';
  const [loginPhone, setLoginPhone] = useState('');
  const [loginPhoneHint, setLoginPhoneHint] = useState('');
  const [loginOtpSent, setLoginOtpSent] = useState(false);
  const [loginOtpCode, setLoginOtpCode] = useState('');
  const [loginViaFirebasePhone, setLoginViaFirebasePhone] = useState(false);
  const [loginError, setLoginError] = useState('');
  const [loginBusy, setLoginBusy] = useState(false);

  // PANEL 2: REGISTRATION STATE (Citizen Self-Signup)
  const [regMethod, setRegMethod] = useState('credentials'); // 'credentials' | 'phone' | 'firebase'
  const [regUsername, setRegUsername] = useState('');
  const [regFullName, setRegFullName] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPhone, setRegPhone] = useState('');
  const [regDateOfBirth, setRegDateOfBirth] = useState('');
  const [regPhoneHint, setRegPhoneHint] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regWard, setRegWard] = useState(WARDS[0]);
  const localityOptions=productionAuth?(authCapabilities.jurisdictions||[]):WARDS;
  useEffect(()=>{if(localityOptions.length&&!localityOptions.includes(regWard))setRegWard(localityOptions[0])},[productionAuth,authCapabilities,regWard]);
  const [regLanguage, setRegLanguage] = useState('mr');
  const [regOtpSent, setRegOtpSent] = useState(false);
  const [regOtpCode, setRegOtpCode] = useState('');
  const [regViaFirebasePhone, setRegViaFirebasePhone] = useState(false);
  const [regError, setRegError] = useState('');
  const [regBusy, setRegBusy] = useState(false);

  const roleMeta = ROLE_CONFIG[selectedRole];

  useEffect(() => {
    if (user) {
      navigate(ROLE_CONFIG[user.role]?.dashboardPath || '/citizen', { replace: true });
    }
  }, [user, navigate]);

  useEffect(() => {
    setLoginError('');
    setRegError('');
    clearChallenge('login');clearChallenge('registration');
    setLoginOtpSent(false);setRegOtpSent(false);setRegOtpCode('');
    setLoginOtpCode('');setMfa(null);setInvitationCode('');
    if (!roleMeta.authMethods.includes(loginMethod)) {
      setLoginMethod(roleMeta.authMethods[0]);
    }
    setLoginIdentifier(''); setLoginPhone(''); setLoginPassword('');
  }, [selectedRole]);

  // --- LOGIN PANEL HANDLERS ---
  const handlePasswordLogin = async (e) => {
    e.preventDefault();
    setLoginError('');
    setLoginBusy(true);
    const res = await loginWithPassword({
      identifier: loginIdentifier,
      password: loginPassword, invitationCode,dateOfBirth,
      expectedRole: selectedRole
    });
    setLoginBusy(false);
    if (res.error) return setLoginError(res.error);
    if (res.challenge) { setLoginMethod('phone'); setLoginOtpSent(true); setLoginPhoneHint(res.phoneHint); setLoginViaFirebasePhone(true); return; }
    addToast(`Signed in as ${res.user.name} (${ROLE_CONFIG[res.role].label})`, 'success');
    navigate(ROLE_CONFIG[res.role].dashboardPath);
  };

  const handleLoginSendOtp = async (e) => {
    e.preventDefault();
    setLoginError('');
    setLoginBusy(true);
    const res = await sendPhoneOtp({ phone: loginPhone, expectedRole: selectedRole, purpose: 'login' });
    setLoginBusy(false);
    if (res.error) return setLoginError(res.error);
    setLoginOtpSent(true);
    setLoginPhoneHint(res.formattedPhone || loginPhone);
    setLoginViaFirebasePhone(Boolean(res.viaFirebase));
    addToast(
      res.demoOtp
        ? `OTP issued for ${res.formattedPhone} · Demo Code: ${res.demoOtp}`
        : testOtp ? 'Supabase test challenge issued. Enter the configured test code (no SMS).' : `SMS OTP sent to ${res.formattedPhone}`,
      res.demoOtp || testOtp ? 'notice' : 'info'
    );
  };

  const handleLoginVerifyOtp = async (e) => {
    e.preventDefault();
    setLoginError('');
    setLoginBusy(true);
    const res = await verifyPhoneOtp({
      phone: loginPhone,
      otp: loginOtpCode,
      expectedRole: selectedRole, panel:'login',
      viaFirebase: loginViaFirebasePhone
    });
    setLoginBusy(false);
    if (res.error) return setLoginError(res.error);
    if(res.mfaRequired){setMfa(res);setLoginOtpCode('');setLoginPassword('');setInvitationCode('');return;}
    setMfa(null);
    addToast(`OTP verified! Welcome ${res.user.name}.`, 'success');
    navigate(ROLE_CONFIG[res.role].dashboardPath);
  };

  const handleFirebaseTrigger = async (forRegistration=false) => {
    if (!forRegistration && selectedRole !== 'citizen') {setLoginError('Staff must use their authorized password and OTP.');return;}
    if(productionAuth){(forRegistration?setRegError:setLoginError)("Government identity federation is not enabled. Use verified mobile registration.");return;}
    try { await loginWithDigiLocker(); } catch(e) { (forRegistration ? setRegError : setLoginError)(e.message||'DigiLocker unavailable'); }
  };

  // --- REGISTRATION PANEL HANDLERS ---
  const handleCitizenRegister = async (e) => {
    e.preventDefault();
    setRegError('');
    if (!window.confirm('I agree to the privacy notice and use of my account details for grievance service.')) return;
    setRegBusy(true);
    const res = await registerCitizen({
      username: regUsername,
      fullName: regFullName,
      email: regEmail,
      phone: regPhone,
      password: regPassword, dateOfBirth:regDateOfBirth,
      ward: regWard,
      language: regLanguage,
      useFirebase: isFirebaseConfigured && Boolean(regEmail)
    });
    setRegBusy(false);
    if (res.error) return setRegError(res.error);
    if (res.challenge) { setRegPhoneHint(res.phoneHint);setRegMethod('phone'); setRegOtpSent(true); setRegViaFirebasePhone(true); return; }
    addToast(`Citizen account @${res.user.username} (${res.user.user_code}) created!`, 'success');
    navigate('/citizen');
  };

  const handleRegSendOtp = async (e) => {
    e.preventDefault();
    setRegError('');
    if (!window.confirm('I agree to the privacy notice and use of my account details for grievance service.')) return;
    setRegBusy(true);
    const res = await registerCitizen({username:regUsername||('cit_'+crypto.randomUUID().slice(0,8)),fullName:regFullName,email:regEmail,phone:regPhone,ward:regWard,language:regLanguage,dateOfBirth:regDateOfBirth,phoneOnly:true});
    setRegBusy(false);
    if (res.error) return setRegError(res.error);
    setRegOtpSent(true);
    setRegPhoneHint(res.phoneHint);
    setRegViaFirebasePhone(Boolean(res.viaFirebase));
    addToast(
      res.demoOtp
        ? `Registration OTP sent to ${res.formattedPhone} · Demo Code: ${res.demoOtp}`
        : testOtp ? 'Supabase test challenge issued. Enter the configured test code (no SMS).' : `SMS OTP sent to ${res.formattedPhone}`,
      res.demoOtp || testOtp ? 'notice' : 'info'
    );
  };

  const handleRegVerifyOtp = async (e) => {
    e.preventDefault();
    setRegError('');
    setRegBusy(true);
    const res = await verifyPhoneOtp({
      phone: regPhone,
      otp: regOtpCode,
      expectedRole: 'citizen', panel:'registration',
      username: regUsername,
      fullName: regFullName,
      email: regEmail,
      ward: regWard,
      language: regLanguage,
      viaFirebase: regViaFirebasePhone
    });
    setRegBusy(false);
    if (res.error) return setRegError(res.error);
    addToast(`Phone verified & citizen account created!`, 'success');
    navigate('/citizen');
  };

  const handleQuickDemo = async (roleKey) => {
    const res = await loginAsDemoRole(roleKey);
    if (!res.error) {
      navigate(ROLE_CONFIG[roleKey].dashboardPath);
    }
  };

  return (
    <div className="min-h-screen bg-[#FAF9F6] flex flex-col">
      <GovUtilityBar />
      <div id="firebase-recaptcha-container" />

      <header className="bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2 text-xs sm:text-sm font-semibold text-slate-700 hover:text-teal-700">
            <ArrowLeft className="w-4 h-4" /> Back to Nanded Civic Portal
          </Link>
          <div className="flex items-center gap-2">
            <img className="civiclogo" src="/assets/logo.jpeg" alt="Aapla Nanded"/>
            <span className="font-bold text-xs sm:text-sm text-slate-900">AAPLA NANDED · Unified RBAC Authentication</span>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-7 space-y-6">
        {testOtp && <div role="status" className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-950 text-sm">
          <strong>Local Supabase OTP test · citizen only</strong>
          <p className="mt-1">Use {testPhone} and the OTP configured in Supabase. No SMS is sent. Staff sign-in and real mobile numbers require live SMS configuration. Use synthetic details only.</p>
        </div>}
        {/* Top Role Tree Selector */}
        <div className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-sm">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
            <div>
              <h1 className="text-lg font-bold text-slate-900">Step 1: Choose Your Member Role</h1>
              <p className="text-xs text-slate-500">
                Role-Based Access Control (RBAC) enforces separate credentials and registration rules for citizens vs. municipal personnel.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {previewEnabled && Object.values(ROLE_CONFIG).map((r) => (
                <button
                  key={r.key}
                  type="button"
                  onClick={() => handleQuickDemo(r.key)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#FBF8F1] hover:bg-slate-900 hover:text-white text-[#7D5B20] border border-[#F4EBD6] text-[11px] font-semibold transition-colors"
                >
                  <Zap className="w-3 h-3" /> Demo {r.shortLabel}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {Object.values(ROLE_CONFIG).map((r) => {
              const Icon = ROLE_ICONS[r.key];
              const active = selectedRole === r.key;
              return (
                <button
                  key={r.key}
                  type="button"
                  disabled={loginBusy || regBusy}
                  onClick={() => setSelectedRole(r.key)}
                  className={`text-left p-3.5 rounded-xl border transition-all flex items-start gap-3 ${
                    active
                      ? 'bg-slate-900 text-white border-slate-900 shadow-md ring-2 ring-[#B48A3E]/50'
                      : 'bg-[#FAF9F6] text-slate-800 border-slate-200 hover:border-teal-600'
                  }`}
                >
                  <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${active ? 'bg-[#B48A3E] text-slate-950' : 'bg-white text-slate-700 border border-slate-200'}`}>
                    <Icon className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="font-bold text-xs sm:text-sm truncate">{r.label}</div>
                    <div className={`text-[10px] mt-0.5 ${active ? 'text-[#E5C687]' : 'text-slate-500'}`}>
                      {r.canSelfRegister ? 'Self-Signup Allowed' : 'Admin Provisioned'}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* TWO DEDICATED SIDE-BY-SIDE PANELS: PANEL 1 (LOGIN) + PANEL 2 (REGISTRATION) */}
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          {/* ================= PANEL 1: LOGIN PANEL ================= */}
          <section id="login-panel" className="lg:col-span-6 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden scroll-mt-6">
            <div className="bg-slate-900 text-white px-6 py-4 flex items-center justify-between border-b-2 border-[#B48A3E]">
              <div className="flex items-center gap-2.5">
                <LogIn className="w-5 h-5 text-[#B48A3E]" />
                <div>
                  <h2 className="font-bold text-base">Login Panel</h2>
                  <p className="text-[11px] text-slate-300">Existing {roleMeta.label} Sign-In</p>
                </div>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-[#E5C687]">
                {roleMeta.shortLabel.toUpperCase()}
              </span>
            </div>

            <div className="p-6 space-y-5">
              {/* Login Method Tabs */}
              <div className="grid grid-cols-3 gap-2">
                {roleMeta.authMethods.includes('password') && (
                  <button
                    type="button"
                    onClick={() => {
                      clearChallenge('login');setLoginOtpSent(false);setMfa(null);setLoginOtpCode('');setLoginMethod('password');
                      setLoginError('');
                    }}
                    className={`py-2 px-2 rounded-lg border text-xs font-semibold flex items-center justify-center gap-1.5 ${
                      loginMethod === 'password'
                        ? 'bg-slate-900 text-white border-slate-900'
                        : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    <KeyRound className="w-3.5 h-3.5" /> User ID / Email
                  </button>
                )}

                {(selectedRole === 'citizen' || loginOtpSent) && (
                  <button
                    type="button"
                    onClick={() => {
                      setLoginMethod('phone');
                      setLoginError('');
                    }}
                    className={`py-2 px-2 rounded-lg border text-xs font-semibold flex items-center justify-center gap-1.5 ${
                      loginMethod === 'phone'
                        ? 'bg-slate-900 text-white border-slate-900'
                        : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    <Smartphone className="w-3.5 h-3.5" /> Phone OTP
                  </button>
                )}

                {!productionAuth && roleMeta.authMethods.includes('firebase') && (
                  <button
                    type="button"
                    onClick={() => {
                      setLoginMethod('firebase');
                      setLoginError('');
                    }}
                    className={`py-2 px-2 rounded-lg border text-xs font-semibold flex items-center justify-center gap-1.5 ${
                      loginMethod === 'firebase'
                        ? 'bg-slate-900 text-white border-slate-900'
                        : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    <Flame className="w-3.5 h-3.5 text-amber-400" /> DigiLocker
                  </button>
                )}
              </div>

              {loginError && (
                <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{loginError}</span>
                </div>
              )}

              {/* Login Method A: Username / User ID / Email + Password */}
              {loginMethod === 'password' && (
                <form onSubmit={handlePasswordLogin} className="space-y-4">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">
                      Username, User ID, or Email
                    </label>
                    <input
                      type="text"
                      required
                      value={loginIdentifier}
                      onChange={(e) => setLoginIdentifier(e.target.value)}
                      placeholder="e.g., citizen_nanded or CIT-1001 or email"
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-teal-700"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
                    <input
                      type="password"
                      required
                      value={loginPassword}
                      onChange={(e) => setLoginPassword(e.target.value)}
                      className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-700"
                    />
                    <p className="text-[11px] text-slate-500 mt-1">
                      Enter your registered username, user ID or email.
                    </p>
                  </div>
                  {productionAuth && selectedRole==='citizen' && <div><label className="block text-xs font-semibold text-slate-700 mb-1">Date of birth (only if migrating an older account)</label><input type="date" value={dateOfBirth} onChange={e=>setDateOfBirth(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"/></div>}
                  {productionAuth && selectedRole!=='citizen' && <div><label className="block text-xs font-semibold text-slate-700 mb-1">Invitation code (first activation only)</label><input value={invitationCode} type="password" onChange={e=>setInvitationCode(e.target.value)} autoComplete="off" className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"/><p className="text-xs text-slate-500 mt-1">New staff: choose your own password (12+ characters) and enter the district-issued invitation. Returning staff leave invitation blank.</p></div>}
                  <button
                    type="submit"
                    disabled={loginBusy || authCapabilities.provider==='unknown' || (testOtp && selectedRole!=='citizen')}
                    className="w-full py-2.5 rounded-lg bg-teal-700 hover:bg-teal-600 text-white font-semibold text-sm transition-colors"
                  >
                    {loginBusy ? 'Verifying Credentials...' : `Sign In as ${roleMeta.label}`}
                  </button>
                </form>
              )}

              {/* Login Method B: Phone Number + OTP */}
              {loginMethod === 'phone' && (
                <div>
                  {!loginOtpSent ? (
                    <form onSubmit={handleLoginSendOtp} className="space-y-4">
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">
                          {testOtp ? 'Registered test phone' : 'Registered Mobile Number (+91)'}
                        </label>
                        <input
                          type="tel"
                          required
                          value={loginPhone}
                          onChange={(e) => setLoginPhone(e.target.value)}
                          placeholder={testOtp?testPhone:"+91 98765 00001"}
                          className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-teal-700"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={loginBusy || authCapabilities.provider==='unknown' || (testOtp && selectedRole!=='citizen')}
                        className="w-full py-2.5 rounded-lg bg-teal-700 hover:bg-teal-600 text-white font-semibold text-sm"
                      >
                        {loginBusy ? 'Sending OTP...' : (testOtp?'Request Test OTP':'Send 6-Digit SMS OTP')}
                      </button>
                    </form>
                  ) : (
                    <form onSubmit={handleLoginVerifyOtp} className="space-y-4">
                      <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900 flex items-center gap-2">
                        <CheckCircle2 className="w-4 h-4 text-teal-700 shrink-0" />
                        <span>
                          {mfa ? 'Enter the 6-digit code from your authenticator app.' : <>OTP issued for <strong className="font-mono">{loginPhoneHint || loginPhone}</strong></>}{' '}
                          
                        </span>
                      </div>
                      {mfa?.enrollmentSecret && <div className="p-3 bg-amber-50 rounded-lg text-xs text-slate-800">Add a time-based account named Aapla Nanded in your authenticator app using this setup key. Do not share it.<div className="font-mono break-all select-all mt-2">{mfa.enrollmentSecret}</div></div>}
                      <input
                        inputMode="numeric" autoComplete="one-time-code"
                        type="text"
                        required
                        maxLength={6}
                        value={loginOtpCode}
                        onChange={(e) => setLoginOtpCode(e.target.value)}
                        placeholder="6-digit OTP"
                        className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-center text-lg tracking-[0.4em] font-mono focus:outline-none focus:ring-2 focus:ring-teal-700"
                      />
                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={loginBusy}
                          onClick={() => {clearChallenge('login');setLoginOtpSent(false);setMfa(null);setLoginOtpCode('');if(selectedRole!=='citizen')setLoginMethod('password');}}
                          className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold text-slate-700"
                        >
                          Back
                        </button>
                        <button
                          type="submit"
                          disabled={loginBusy || authCapabilities.provider==='unknown' || (testOtp && selectedRole!=='citizen')}
                          className="flex-1 py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold text-sm"
                        >
                          {mfa?'Verify authenticator & sign in':(testOtp?'Verify test OTP':'Verify SMS OTP')}
                        </button>
                      </div>
                    </form>
                  )}
                </div>
              )}

              {/* Login Method C: DigiLocker Login */}
              {!productionAuth && loginMethod === 'firebase' && (
                <div className="space-y-4">
                  <div className="p-3.5 rounded-xl bg-[#FAF9F6] border border-slate-200 text-xs text-slate-600 space-y-1">
                    <div className="font-bold text-slate-900 flex items-center gap-1.5">
                      <Flame className="w-4 h-4 text-amber-500" /> DigiLocker identity sign-in
                    </div>
                    <p>
                      {isFirebaseConfigured
                        ? 'Verified provider sign-in.'
                        : 'Ready for DigiLocker requires configured provider credentials.'}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleFirebaseTrigger(false)}
                    className="w-full py-3 px-4 rounded-xl bg-white hover:bg-slate-50 border-2 border-slate-300 text-slate-900 font-bold text-sm flex items-center justify-center gap-2.5 shadow-sm"
                  >
                    <span className="w-5 h-5 rounded-full bg-slate-900 text-white text-xs font-bold flex items-center justify-center">G</span>
                    Continue with DigiLocker ({roleMeta.shortLabel})
                  </button>
                </div>
              )}
            </div>
          </section>

          {/* ================= PANEL 2: REGISTRATION PANEL ================= */}
          <section id="registration-panel" className="lg:col-span-6 bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden scroll-mt-6">
            <div className="bg-teal-800 text-white px-6 py-4 flex items-center justify-between border-b-2 border-[#B48A3E]">
              <div className="flex items-center gap-2.5">
                <UserPlus className="w-5 h-5 text-[#E5C687]" />
                <div>
                  <h2 className="font-bold text-base">Registration Panel</h2>
                  <p className="text-[11px] text-teal-100">Create a New Citizen Civic Account</p>
                </div>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-teal-950/60 text-teal-100">
                {roleMeta.canSelfRegister ? 'OPEN' : 'RBAC LOCKED'}
              </span>
            </div>

            <div className="p-6">
              {!roleMeta.canSelfRegister ? (
                <div className="p-5 rounded-xl bg-[#FAF9F6] border border-slate-200 space-y-3 text-center">
                  <div className="w-11 h-11 rounded-full bg-slate-900 text-[#B48A3E] flex items-center justify-center mx-auto">
                    <Lock className="w-5 h-5" />
                  </div>
                  <h3 className="font-bold text-slate-900 text-sm">
                    {roleMeta.label} Self-Registration is Restricted (RBAC)
                  </h3>
                  <p className="text-xs text-slate-600 leading-relaxed max-w-md mx-auto">
                    For municipal security, citizens cannot self-register as Officers, Field Workers, or Administrators.
                    New staff accounts (with User ID, Password & Phone OTP) are provisioned inside the{' '}
                    <strong>Admin Command Centre</strong>.
                  </p>
                  <button
                    type="button"
                    onClick={() => setSelectedRole('citizen')}
                    className="px-4 py-2 rounded-lg bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold"
                  >
                    Switch to Citizen Role to Register
                  </button>
                </div>
              ) : (
                <div className="space-y-4">
                  {/* Registration Method Switcher */}
                  <div className="grid grid-cols-3 gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        clearChallenge('registration');setRegOtpSent(false);setRegOtpCode('');setRegMethod('credentials');
                        setRegError('');
                      }}
                      className={`py-2 px-2 rounded-lg border text-xs font-semibold ${
                        regMethod === 'credentials'
                          ? 'bg-teal-700 text-white border-teal-700'
                          : 'bg-slate-50 text-slate-700 border-slate-200'
                      }`}
                    >
                      User ID + Email
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        if(regMethod!=='phone'){clearChallenge('registration');setRegOtpSent(false);setRegOtpCode('');}setRegMethod('phone');
                        setRegError('');
                      }}
                      className={`py-2 px-2 rounded-lg border text-xs font-semibold ${
                        regMethod === 'phone'
                          ? 'bg-teal-700 text-white border-teal-700'
                          : 'bg-slate-50 text-slate-700 border-slate-200'
                      }`}
                    >
                      Phone + OTP
                    </button>
                    {!productionAuth && <button
                      type="button"
                      onClick={() => {
                        setRegMethod('firebase');
                        setRegError('');
                      }}
                      className={`py-2 px-2 rounded-lg border text-xs font-semibold ${
                        regMethod === 'firebase'
                          ? 'bg-teal-700 text-white border-teal-700'
                          : 'bg-slate-50 text-slate-700 border-slate-200'
                      }`}
                    >
                      DigiLocker
                    </button>}
                  </div>

                  {regError && (
                    <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start gap-2">
                      <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                      <span>{regError}</span>
                    </div>
                  )}

                  {/* Registration Method A: Full Credentials (Username + Email + Phone + Password) */}
                  {regMethod === 'credentials' && (
                    <form onSubmit={handleCitizenRegister} className="space-y-3">
                      <div className="grid sm:grid-cols-2 gap-3">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Username / User ID *</label>
                          <input
                            type="text"
                            required
                            value={regUsername}
                            onChange={(e) => setRegUsername(e.target.value)}
                            placeholder="e.g., varun_nanded"
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-teal-700"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
                          <input
                            type="text"
                            required
                            value={regFullName}
                            onChange={(e) => setRegFullName(e.target.value)}
                            placeholder="e.g., Varun Gaud"
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-700"
                          />
                        </div>
                      </div>

                      <div className="grid sm:grid-cols-2 gap-3">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address *</label>
                          <input
                            type="email"
                            required
                            value={regEmail}
                            onChange={(e) => setRegEmail(e.target.value)}
                            placeholder="name@example.com"
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-700"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">{mobileLabel}</label>
                          <input
                            type="tel"
                            value={regPhone}
                            onChange={(e) => setRegPhone(e.target.value)}
                            required placeholder={testOtp?testPhone:"+91 98765 43210"}
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-teal-700"
                          />
                        </div>
                      </div>

                      <div className="grid sm:grid-cols-2 gap-3">
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Password *</label>
                          <input
                            type="password"
                            required
                            minLength={10}
                            value={regPassword}
                            onChange={(e) => setRegPassword(e.target.value)}
                            placeholder="Min 10 characters"
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-700"
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-semibold text-slate-700 mb-1">Language</label>
                          <select
                            value={regLanguage}
                            onChange={(e) => setRegLanguage(e.target.value)}
                            className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
                          >
                            <option value="mr">मराठी (Marathi)</option>
                            <option value="hi">हिंदी (Hindi)</option>
                            <option value="en">English</option>
                          </select>
                        </div>
                      </div>

                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Nanded Ward / Locality</label>
                        <select
                          value={regWard}
                          onChange={(e) => setRegWard(e.target.value)}
                          className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
                        >
                          {localityOptions.map((w) => (
                            <option key={w} value={w}>{w}</option>
                          ))}
                        </select>
                      </div>

                      {productionAuth && <div><label className="block text-xs font-semibold text-slate-700 mb-1">Date of birth (18+ self-attestation)</label><input type="date" required value={regDateOfBirth} onChange={e=>setRegDateOfBirth(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"/><p className="text-xs text-slate-500 mt-1">Used only to check age eligibility; date of birth is not saved.</p></div>}
                      <button
                        type="submit"
                        disabled={regBusy || authCapabilities.provider==='unknown' || (productionAuth && !localityOptions.length)}
                        className="w-full py-2.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white font-semibold text-sm transition-colors"
                      >
                        {regBusy ? 'Creating Account...' : 'Create Citizen Account'}
                      </button>
                    </form>
                  )}

                  {/* Registration Method B: Phone + OTP Registration */}
                  {regMethod === 'phone' && (
                    <div>
                      {!regOtpSent ? (
                        <form onSubmit={handleRegSendOtp} className="space-y-3">
                          <div className="grid sm:grid-cols-2 gap-3">
                            <div>
                              <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name *</label>
                              <input
                                type="text"
                                required
                                value={regFullName}
                                onChange={(e) => setRegFullName(e.target.value)}
                                placeholder="e.g., Sneha Patil"
                                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"
                              />
                            </div>
                            <div>
                              <label className="block text-xs font-semibold text-slate-700 mb-1">Preferred Username</label>
                              <input
                                type="text"
                                value={regUsername}
                                onChange={(e) => setRegUsername(e.target.value)}
                                placeholder="sneha_nanded"
                                className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono"
                              />
                            </div>
                          </div>
                          <div>
                            <label className="block text-xs font-semibold text-slate-700 mb-1">{mobileLabel} *</label>
                            <input
                              type="tel"
                              required
                              value={regPhone}
                              onChange={(e) => setRegPhone(e.target.value)}
                              placeholder={testOtp?testPhone:"+91 98765 55443"}
                              className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm font-mono"
                            />
                          </div>
                          <div className="grid sm:grid-cols-2 gap-3">
                            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Nanded locality</label><select required value={regWard} onChange={e=>setRegWard(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white">{localityOptions.map(w=><option key={w} value={w}>{w}</option>)}</select></div>
                            <div><label className="block text-xs font-semibold text-slate-700 mb-1">Language</label><select value={regLanguage} onChange={e=>setRegLanguage(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"><option value="mr">मराठी (Marathi)</option><option value="hi">हिंदी (Hindi)</option><option value="en">English</option></select></div>
                          </div>
                          {productionAuth && <div><label className="block text-xs font-semibold text-slate-700 mb-1">Date of birth (18+ self-attestation)</label><input type="date" required value={regDateOfBirth} onChange={e=>setRegDateOfBirth(e.target.value)} className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm"/><p className="text-xs text-slate-500 mt-1">Used only to check age eligibility; date of birth is not saved.</p></div>}
                          <button
                            type="submit"
                            disabled={regBusy || authCapabilities.provider==='unknown' || (productionAuth && !localityOptions.length)}
                            className="w-full py-2.5 rounded-lg bg-teal-700 hover:bg-teal-600 text-white font-semibold text-sm"
                          >
                            {regBusy ? 'Sending OTP...' : 'Send Registration OTP'}
                          </button>
                        </form>
                      ) : (
                        <form onSubmit={handleRegVerifyOtp} className="space-y-3">
                          <div className="p-3 rounded-lg bg-teal-50 border border-teal-200 text-xs text-teal-900">
                            {testOtp?'Enter the configured Supabase test OTP for':'Enter 6-digit OTP sent to'} <strong className="font-mono">{regPhoneHint || regPhone}</strong>{' '}
                            
                          </div>
                          <input
                            type="text"
                            required
                            maxLength={6}
                            value={regOtpCode}
                            onChange={(e) => setRegOtpCode(e.target.value)}
                            placeholder="6-digit OTP"
                            className="w-full px-3 py-2.5 rounded-lg border border-slate-300 text-center text-lg tracking-[0.4em] font-mono"
                          />
                          <div className="flex gap-2">
                            <button
                              type="button"
                              disabled={regBusy}
                              onClick={() => {clearChallenge('registration');setRegOtpSent(false);setRegOtpCode('');}}
                              className="px-4 py-2 rounded-lg border border-slate-300 text-xs font-semibold"
                            >
                              Back
                            </button>
                            <button
                              type="submit"
                              disabled={regBusy || authCapabilities.provider==='unknown' || (productionAuth && !localityOptions.length)}
                              className="flex-1 py-2.5 rounded-lg bg-slate-900 text-white text-sm font-semibold"
                            >
                              Verify OTP & Complete Registration
                            </button>
                          </div>
                        </form>
                      )}
                    </div>
                  )}

                  {/* Registration Method C: DigiLocker Instant Signup */}
                  {!productionAuth && regMethod === 'firebase' && (
                    <div className="space-y-4">
                      <p className="text-xs text-slate-600 bg-[#FAF9F6] p-3.5 rounded-xl border border-slate-200">
                        Instant one-click Citizen registration using <strong>DigiLocker Authentication</strong>. Your
                        Nanded civic profile and tracking ID are provisioned automatically.
                      </p>
                      <button
                        type="button"
                        onClick={() => handleFirebaseTrigger(true)}
                        className="w-full py-3 px-4 rounded-xl bg-white hover:bg-slate-50 border-2 border-slate-300 text-slate-900 font-bold text-sm flex items-center justify-center gap-2.5 shadow-sm"
                      >
                        <span className="w-5 h-5 rounded-full bg-slate-900 text-white text-xs font-bold flex items-center justify-center">G</span>
                        Register with DigiLocker
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          </section>
        </div>
      </main>

    </div>
  );
}
