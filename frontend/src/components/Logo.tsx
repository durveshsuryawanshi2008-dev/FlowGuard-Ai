import React from 'react';

export const Logo: React.FC<{ compact?: boolean }> = ({ compact = false }) => (
  <div className="flex items-center gap-2.5 select-none">
    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 shadow-sm">
      <svg viewBox="0 0 28 28" className="h-5 w-5" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path
          d="M14 2.5L4.5 6.8V13.8C4.5 19.8 8.55 24.4 14 26C19.45 24.4 23.5 19.8 23.5 13.8V6.8L14 2.5Z"
          stroke="#ffffff"
          strokeWidth="1.9"
          strokeLinejoin="round"
        />
        <circle cx="10.2" cy="12" r="1.8" fill="#bfdbfe" />
        <circle cx="17.8" cy="11.2" r="1.8" fill="#ffffff" />
        <circle cx="14" cy="18.2" r="2" fill="#93c5fd" />
        <path
          d="M12 11.7L15.9 11.3M11.1 13.6L13.1 16.5M16.9 12.9L14.9 16.5"
          stroke="#ffffff"
          strokeWidth="1.35"
          strokeLinecap="round"
        />
      </svg>
    </div>
    {!compact && (
      <div className="flex flex-col leading-none">
        <span className="text-[14px] font-bold tracking-tight text-slate-900">
          FlowGuard <span className="text-blue-600">AI</span>
        </span>
        <span className="mt-0.5 text-[10px] font-medium text-slate-500">
          Bank Risk Monitoring
        </span>
      </div>
    )}
  </div>
);
