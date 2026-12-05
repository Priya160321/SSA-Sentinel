import { useEffect, useState, useCallback } from 'react';
import { listProviders, testProviderConnection } from '../services/apiClient';
import type { ProviderStatus } from '../types/api';
import { Card, LoadingState, ErrorState } from '../components/ui';

function statusLabel(p: ProviderStatus): { label: string; className: string } {
  if (!p.configured) return { label: 'NOT CONFIGURED', className: 'text-slate-500' };
  if (!p.enabled) return { label: 'DISABLED', className: 'text-slate-500' };
  if (p.last_error && !p.last_success_at) return { label: 'ERROR', className: 'text-red-400' };
  if (p.last_error) return { label: 'OFFLINE', className: 'text-red-400' };
  if (p.last_success_at) return { label: 'ONLINE', className: 'text-emerald-400' };
  return { label: 'UNKNOWN', className: 'text-slate-500' };
}

export function ProvidersHealthPage() {
  const [providers, setProviders] = useState<ProviderStatus[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [testing, setTesting] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, string>>({});

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    listProviders()
      .then(setProviders)
      .catch((err) => setError(err.friendlyMessage ?? 'Failed to load provider status.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleTest = async (name: string) => {
    setTesting(name);
    try {
      const result = await testProviderConnection(name);
      setTestResults((prev) => ({ ...prev, [name]: result.detail }));
    } catch (err: any) {
      setTestResults((prev) => ({ ...prev, [name]: err.friendlyMessage ?? 'Test failed.' }));
    } finally {
      setTesting(null);
      load();
    }
  };

  if (loading) return <LoadingState label="Loading system health…" />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">System Health</h1>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Card>
          <p className="text-xs text-slate-500">Backend</p>
          <p className="mt-1 font-semibold text-emerald-400">ONLINE</p>
        </Card>
        <Card>
          <p className="text-xs text-slate-500">Database</p>
          <p className="mt-1 font-semibold text-emerald-400">ONLINE</p>
        </Card>
      </div>

      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-300">Provider status</h2>
        <div className="space-y-3">
          {(providers ?? []).map((p) => {
            const status = statusLabel(p);
            return (
              <div key={p.provider} className="rounded-md border border-slate-800 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{p.provider}</span>
                  <span className={`text-xs font-semibold ${status.className}`}>{status.label}</span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Records received: {p.records_received} · Last success: {p.last_success_at ? new Date(p.last_success_at).toLocaleString() : '—'}
                </p>
                {p.last_error && <p className="mt-1 text-xs text-red-400">Last error: {p.last_error}</p>}
                <button
                  onClick={() => handleTest(p.provider)}
                  disabled={testing === p.provider}
                  className="mt-2 rounded-md border border-slate-700 px-3 py-1 text-xs hover:bg-slate-800 disabled:opacity-50"
                >
                  {testing === p.provider ? 'Testing…' : 'Test connection'}
                </button>
                {testResults[p.provider] && (
                  <p className="mt-1 text-xs text-slate-400">{testResults[p.provider]}</p>
                )}
              </div>
            );
          })}
        </div>
      </Card>
    </div>
  );
}
