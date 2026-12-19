import React from 'react';

export const RiskBadge: React.FC<{ category: string; score?: number }> = ({ category, score }) => {
  const styles =
    category === 'High Risk'
      ? 'bg-red-50 text-red-700 border-red-200'
      : category === 'Medium Risk'
        ? 'bg-amber-50 text-amber-700 border-amber-200'
        : 'bg-emerald-50 text-emerald-700 border-emerald-200';

  const dot =
    category === 'High Risk'
      ? 'bg-red-600'
      : category === 'Medium Risk'
        ? 'bg-amber-500'
        : 'bg-emerald-600';

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium whitespace-nowrap ${styles}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      {category}
      {score !== undefined && (
        <span className="font-mono text-[10px] opacity-85">({score.toFixed(0)})</span>
      )}
    </span>
  );
};

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => {
  const s = status.toLowerCase();
  const styles =
    s === 'flagged' || s === 'escalated' || s === 'blocked'
      ? 'bg-red-50 text-red-700 border-red-200'
      : s === 'pending' || s === 'reviewing' || s === 'under review' || s === 'open'
        ? 'bg-amber-50 text-amber-700 border-amber-200'
        : s === 'dismissed' || s === 'unassigned' || s === 'clear'
          ? 'bg-slate-100 text-slate-600 border-slate-200'
          : 'bg-blue-50 text-blue-700 border-blue-200';

  return (
    <span
      className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium capitalize whitespace-nowrap ${styles}`}
    >
      {status}
    </span>
  );
};
