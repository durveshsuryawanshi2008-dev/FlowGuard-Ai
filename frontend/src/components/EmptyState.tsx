import React from 'react';
import { Database, AlertCircle } from 'lucide-react';
import { Link } from 'react-router-dom';

export const EmptyState: React.FC<{
  title?: string;
  description?: string;
  error?: string | null;
  actionLabel?: string;
  actionTo?: string;
  onRetry?: () => void;
}> = ({
  title = 'No data available yet',
  description = 'Generate synthetic demo transactions or import a dataset to begin analysis.',
  error,
  actionLabel = 'Open Data Management',
  actionTo = '/data',
  onRetry,
}) => (
  <div className="fg-panel flex flex-col items-center justify-center px-6 py-14 text-center">
    <div
      className={`mb-3 flex h-12 w-12 items-center justify-center rounded-lg border ${
        error
          ? 'border-red-200 bg-red-50 text-red-600'
          : 'border-blue-200 bg-blue-50 text-blue-600'
      }`}
    >
      {error ? <AlertCircle className="h-6 w-6" /> : <Database className="h-6 w-6" />}
    </div>
    <h3 className="text-base font-semibold text-slate-900">{error ? 'Unable to load data' : title}</h3>
    <p className="mt-1.5 max-w-md text-sm text-slate-500">{error || description}</p>
    <div className="mt-5 flex items-center gap-2.5">
      {onRetry && (
        <button onClick={onRetry} className="fg-btn-secondary">
          Retry
        </button>
      )}
      {actionTo && !error && (
        <Link to={actionTo} className="fg-btn-primary">
          {actionLabel}
        </Link>
      )}
    </div>
  </div>
);

export const LoadingSpinner: React.FC<{ label?: string }> = ({ label = 'Loading...' }) => (
  <div className="flex flex-col items-center justify-center py-16 text-slate-500">
    <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-blue-600" />
    <p className="mt-3 text-sm">{label}</p>
  </div>
);
