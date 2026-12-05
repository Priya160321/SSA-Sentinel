import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { listAlerts } from '../services/apiClient';
import type { AnomalyEvent } from '../types/api';
import { Card, LoadingState, ErrorState, EmptyState, SeverityBadge } from '../components/ui';

const SEVERITIES = ['ALL', 'critical', 'warning', 'info'];
const RESOLVED_OPTIONS = [
  { label: 'Active', value: false },
  { label: 'Resolved', value: true },
  { label: 'All', value: undefined },
];

export function AlertsPage() {
  const [alerts, setAlerts] = useState<AnomalyEvent[] | null>(null);
  const [severity, setSeverity] = useState('ALL');
  const [resolved, setResolved] = useState<boolean | undefined>(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    listAlerts({ severity: severity === 'ALL' ? undefined : severity, resolved })
      .then(setAlerts)
      .catch((err) => setError(err.friendlyMessage ?? 'Failed to load alerts.'))
      .finally(() => setLoading(false));
  }, [severity, resolved]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Alert Center</h1>

      <div className="flex flex-wrap gap-2">
        <select
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          className="rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        >
          {SEVERITIES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select
          value={resolved === undefined ? 'undefined' : String(resolved)}
          onChange={(e) => setResolved(e.target.value === 'undefined' ? undefined : e.target.value === 'true')}
          className="rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        >
          {RESOLVED_OPTIONS.map((o) => (
            <option key={o.label} value={o.value === undefined ? 'undefined' : String(o.value)}>{o.label}</option>
          ))}
        </select>
      </div>

      {loading ? (
        <LoadingState label="Loading alerts…" />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : !alerts || alerts.length === 0 ? (
        <EmptyState title="No alerts match this filter" />
      ) : (
        <Card className="divide-y divide-slate-800 p-0">
          {alerts.map((a) => (
            <div key={a.id} className="flex items-center justify-between p-3 text-sm">
              <div>
                <SeverityBadge severity={a.severity} />
                <span className="ml-2">{a.message}</span>
                <p className="mt-1 text-xs text-slate-500">
                  {a.type} · {a.sources.join(', ')} · {new Date(a.detected_at).toLocaleString()}
                </p>
              </div>
              <Link to={`/satellites/${a.satellite_norad_id}`} className="text-xs text-sky-400 hover:underline">
                Investigate →
              </Link>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
