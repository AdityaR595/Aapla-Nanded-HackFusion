export const NANDED_CENTER = [19.1383, 77.3210];

export const WARDS = [
  'Nanded', 'Ardhapur', 'Mudkhed', 'Bhokar', 'Biloli', 'Degloor', 'Kandhar', 'Loha', 'Naigaon', 'Hadgaon', 'Kinwat', 'Mahur', 'Dharmabad', 'Umri', 'Himayatnagar', 'Mukhed',
  'Ward 1 — Vazirabad',
  'Ward 4 — Shivaji Nagar',
  'Ward 7 — Cidco New Nanded',
  'Ward 10 — Taroda Naka',
  'Ward 12 — Workshop Corner',
  'Ward 15 — Itwara & Gurudwara Road',
  'Ward 18 — Hingoli Gate',
  'Ward 21 — Vishnupuri'
];

export const DEPARTMENTS = [
  { id: 'sanitation', name: 'Sanitation & Solid Waste', slaHours: 48 },
  { id: 'water', name: 'Water Supply & Drainage', slaHours: 24 },
  { id: 'roads', name: 'Roads & Public Works', slaHours: 72 },
  { id: 'electrical', name: 'Streetlights & Electrical', slaHours: 36 }
];

export const ROLE_CONFIG = {
  citizen: {
    key: 'citizen',
    label: 'Citizen',
    shortLabel: 'Citizen',
    dashboardPath: '/citizen',
    canSelfRegister: true,
    authMethods: ['password', 'phone', 'firebase'],
    description: 'Report issues in Marathi, Hindi or English, track progress, and verify repair proof.',
    badgeClass: 'bg-teal-50 text-teal-800 border-teal-200'
  },
  officer: {
    key: 'officer',
    label: 'Department Officer',
    shortLabel: 'Officer',
    dashboardPath: '/officer',
    canSelfRegister: false,
    authMethods: ['password'],
    description: 'Review 6-Agent AI routing, override decisions, dispatch work orders, and verify proof.',
    badgeClass: 'bg-sky-50 text-sky-800 border-sky-200'
  },
  worker: {
    key: 'worker',
    label: 'Field Worker',
    shortLabel: 'Field Worker',
    dashboardPath: '/worker',
    canSelfRegister: false,
    authMethods: ['password'],
    description: 'Accept mobile work orders, navigate to Nanded sites, and upload after-repair photos.',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-200'
  },
  admin: {
    key: 'admin',
    label: 'Administrator',
    shortLabel: 'Admin',
    dashboardPath: '/admin',
    canSelfRegister: false,
    authMethods: ['password'],
    description: 'Monitor city-wide GIS intelligence, provision staff RBAC accounts, and inspect AI audit logs.',
    badgeClass: 'bg-slate-100 text-slate-800 border-slate-300'
  }
};

export const DEMO_USERS = [];
export const INITIAL_GRIEVANCES = [];
export const INITIAL_AUDIT_LOGS = [];
