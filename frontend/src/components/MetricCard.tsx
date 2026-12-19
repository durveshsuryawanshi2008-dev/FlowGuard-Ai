import React from 'react';
import { LucideIcon } from 'lucide-react';

interface MetricCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon: LucideIcon;
  accent?: 'cyan' | 'blue' | 'rose' | 'amber' | 'emerald' | 'indigo';
  badge?: string;
}

const ACCENT_MAP = {
  cyan: 'bg-sky-50 text-sky-700 border-sky-200',
  blue: 'bg-blue-50 text-blue-700 border-blue-200',
  rose: 'bg-red-50 text-red-700 border-red-200',
  amber: 'bg-amber-50 text-amber-700 border-amber-200',
  emerald: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  indigo: 'bg-indigo-50 text-indigo-700 border-indigo-200',
};

export const MetricCard: React.FC<MetricCardProps> = ({
  title,
  value,
  subtitle,
  icon: Icon,
  accent = 'blue',
  badge,
}) => (
  <div className="fg-panel fg-panel-hover p-4">
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500">{title}</p>
        <p className="mt-1.5 truncate font-mono text-2xl font-bold tracking-tight tabular-nums text-slate-900">
          {value}
        </p>
      </div>
      <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md border ${ACCENT_MAP[accent]}`}>
        <Icon className="h-4 w-4" />
      </div>
    </div>
    {(subtitle || badge) && (
      <div className="mt-3 flex items-center justify-between gap-2 border-t border-slate-100 pt-2 text-xs">
        <span className="truncate text-slate-500">{subtitle}</span>
        {badge && (
          <span className="shrink-0 rounded bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-blue-700">
            {badge}
          </span>
        )}
      </div>
    )}
  </div>
);
