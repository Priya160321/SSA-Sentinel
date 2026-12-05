import { useEffect, useState, useCallback } from 'react';
import { getThresholds, putThresholds, listAuditLogs } from '../services/apiClient';
import type { Thresholds } from '../types/api';
import { useAuth } from '../hooks/useAuth';
import { Card, LoadingState, ErrorState, EmptyState } from '../components/ui';

const FIELD_GROUPS: Array<{ title: string; fields: Array<keyof Thresholds> }> = [
  { title: 'Freshness (hours)', fields: ['stale_warning_hours', 'stale_critical_hours'] },
  { title: 'Position difference (km)', fields: ['position_warning_km', 'position_critical_km'] },
  { title: 'Velocity difference (km/s)', fields: ['velocity_warning_km_s', 'velocity_critical_km_s'] },
  { title: 'Risk classification bands (0-100)', fields: ['risk_safe_max', 'risk_caution_max', 'risk_warning_max'] },
];

export function AdminPage() {
  const { role } = useAuth();
  const [thresholds, setThresholds] = useState<Thresholds | null>(null);
  const [auditLogs, setAuditLogs] = useState<any[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([getThresholds(), role === 'ADMIN' ? listAuditLogs() : Promise.resolve([])])
      .then(([t, logs]) => { setThresholds(t); setAuditLogs(logs); })
      .catch((err) => setError(err.friendlyMessage ?? 'Failed to load configuration.'))
      .finally(() => setLoading(false));
  }, [role]);

  useEffect(() => {
    load();
  }, [load]);

  const handleChange = (field: keyof Thresholds, value: number) => {
    if (!thresholds) return;
    setThresholds({ ...thresholds, [field]: value });
  };

  const handleSave = async () => {
    if (!thresholds) return;
    setSaving(true);
    setSaveMessage(null);
    setError(null);
    try {
      const updated = await putThresholds(thresholds);
      setThresholds(updated);
      setSaveMessage('Configuration saved.');
    } catch (err: any) {
      setError(err.friendlyMessage ?? 'Failed to save configuration.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState label="Loading admin configuration…" />;

  if (role !== 'ADMIN') {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-bold">Admin</h1>
        <ErrorState message="Admin privileges are required to view this page." />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">Admin — Thresholds &amp; Configuration</h1>

      {error && <ErrorState message={error} onRetry={load} />}
      {saveMessage && <p className="rounded-md bg-emerald-950/30 px-3 py-2 text-sm text-emerald-300">{saveMessage}</p>}

      {thresholds && (
        <Card>
          <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
            {FIELD_GROUPS.map((group) => (
              <div key={group.title}>
                <h3 className="mb-2 text-sm font-semibold text-slate-300">{group.title}</h3>
                <div className="space-y-2">
                  {group.fields.map((field) => (
                    <label key={field} className="flex items-center justify-between gap-2 text-xs text-slate-400">
                      {field.replace(/_/g, ' ')}
                      <input
                        type="number"
                        step="any"
                        value={thresholds[field] as number}
                        onChange={(e) => handleChange(field, Number(e.target.value))}
                        className="w-28 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-sm text-slate-100"
                      />
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>
          <button
            onClick={handleSave}
            disabled={saving}
            className="mt-6 rounded-md bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {saving ? 'Saving…' : 'Save configuration'}
          </button>
        </Card>
      )}

      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-300">Audit log</h2>
        {!auditLogs || auditLogs.length === 0 ? (
          <EmptyState title="No audit events yet" />
        ) : (
          <ul className="max-h-64 space-y-1 overflow-y-auto text-xs text-slate-400">
            {auditLogs.map((log) => (
              <li key={log.id} className="border-b border-slate-800/60 py-1">
                <span className="font-medium text-slate-300">{log.action}</span> — {log.resource ?? '—'} ·{' '}
                {new Date(log.created_at).toLocaleString()}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
