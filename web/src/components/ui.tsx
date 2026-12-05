import type { ReactNode } from 'react';

const CLASS_COLORS: Record<string, string> = {
  SAFE: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  CAUTION: 'bg-yellow-500/20 text-yellow-300 border-yellow-500/40',
  WARNING: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
  CRITICAL: 'bg-red-500/20 text-red-300 border-red-500/40',
};

export function RiskBadge({ classification }: { classification: string | null }) {
  if (!classification) {
    return <span className="text-xs text-slate-500">No data</span>;
  }
  const cls = CLASS_COLORS[classification] ?? 'bg-slate-500/20 text-slate-300 border-slate-500/40';
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${cls}`}>
      {classification}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  const map: Record<string, string> = {
    critical: 'bg-red-500/20 text-red-300 border-red-500/40',
    warning: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
    info: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
  };
  const cls = map[severity] ?? 'bg-slate-500/20 text-slate-300 border-slate-500/40';
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase ${cls}`}>
      {severity}
    </span>
  );
}

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-10 text-slate-400" role="status" aria-live="polite">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-slate-600 border-t-sky-400" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-lg border border-red-500/30 bg-red-950/30 p-4 text-sm text-red-300">
      <p>{message}</p>
      {onRetry && (
        <button
          onClick={onRetry}
          className="mt-2 rounded-md border border-red-500/40 px-3 py-1 text-xs font-medium hover:bg-red-500/10"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-slate-700 p-8 text-center text-slate-500">
      <p className="font-medium">{title}</p>
      {hint && <p className="mt-1 text-sm">{hint}</p>}
    </div>
  );
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-xl border border-slate-800 bg-slate-900/60 p-4 shadow-sm ${className}`}>
      {children}
    </div>
  );
}
