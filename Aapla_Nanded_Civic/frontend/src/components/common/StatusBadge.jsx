import React from 'react';

const STATUS_STYLES = {
  Submitted: 'bg-slate-100 text-slate-700 border-slate-300',
  Reviewed: 'bg-sky-50 text-sky-700 border-sky-200',
  Assigned: 'bg-blue-50 text-blue-700 border-blue-200',
  'In Progress': 'bg-amber-50 text-amber-800 border-amber-200',
  'Work Completed': 'bg-cyan-50 text-cyan-800 border-cyan-200',
  'Officer Verified': 'bg-teal-50 text-teal-800 border-teal-300',
  'Citizen Resolved': 'bg-emerald-50 text-emerald-800 border-emerald-300',
  Reopened: 'bg-rose-50 text-rose-800 border-rose-300'
};

const PRIORITY_STYLES = {
  Critical: 'bg-rose-600 text-white',
  High: 'bg-orange-500 text-white',
  Medium: 'bg-amber-500 text-white',
  Low: 'bg-slate-500 text-white'
};

export function StatusBadge({ status }) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${
        STATUS_STYLES[status] || STATUS_STYLES.Submitted
      }`}
    >
      {status}
    </span>
  );
}

export function PriorityBadge({ priority }) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold uppercase tracking-wide ${
        PRIORITY_STYLES[priority] || PRIORITY_STYLES.Medium
      }`}
    >
      {priority}
    </span>
  );
}
