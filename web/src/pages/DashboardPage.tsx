import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { getDashboardSummary, runDemoIngestion } from '../services/apiClient';
import type { DashboardSummary } from '../types/api';
import { DEMO_SCENARIOS } from '../types/api';
import { Card, LoadingState, ErrorState } from '../components/ui';

export function DashboardPage() {
  const [data, setData] = useState<DashboardSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [scenario, setScenario] = useState<string>('healthy');
  const [runningDemo, setRunningDemo] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    getDashboardSummary()
      .then(setData)
      .catch((err) => setError(err.friendlyMessage ?? 'Failed to load dashboard.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleRunDemo = async () => {
    setRunningDemo(true);
    try {
      await runDemoIngestion(scenario);
      load();
    } catch (err: any) {
      setError(err.friendlyMessage ?? 'Failed to run demo scenario.');
    } finally {
      setRunningDemo(false);
    }
  };

  if (loading) return <LoadingState label="Loading dashboard…" />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!data) return null;

  const modeLabel = data.mode_available.live ? 'LIVE DATA AVAILABLE' : 'DEMO / SIMULATED DATA ONLY';
  const modeClass = data.mode_available.live
    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300'
    : 'border-amber-500/40 bg-amber-500/10 text-amber-300';

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Dashboard</h1>
        <span className={`rounded-full border px-3 py-1 text-xs font-semibold ${modeClass}`}>{modeLabel}</span>
      </div>

      <div role="note" className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-300">
        Legacy orbital-data diagnostics: displayed risk scores are heuristic indicators, not attack probabilities,
        hardware measurements, or the planned orbital-to-frequency comparison results.
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <p className="text-xs text-slate-500">Tracked satellites</p>
          <p className="mt-1 text-2xl font-bold">{data.total_tracked_satellites}</p>
        </Card>
        <Card>
          <p className="text-xs text-slate-500">Active anomalies</p>
          <p className="mt-1 text-2xl font-bold">{data.active_anomaly_count}</p>
        </Card>
        {(['SAFE', 'WARNING'] as const).map((cls) => (
          <Card key={cls}>
            <p className="text-xs text-slate-500">{cls}</p>
            <p className="mt-1 text-2xl font-bold">{data.classification_counts[cls] ?? 0}</p>
          </Card>
        ))}
      </div>

      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-300">Run a Demo Mode scenario</h2>
        <p className="mb-3 text-xs text-slate-500">
          Runs the full real pipeline (validate → propagate → compare → detect → score) against deterministic,
          clearly-labeled simulated data. No network access required.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
          >
            {DEMO_SCENARIOS.map((s) => (
              <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
            ))}
          </select>
          <button
            onClick={handleRunDemo}
            disabled={runningDemo}
            className="rounded-md bg-sky-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-sky-400 disabled:opacity-50"
          >
            {runningDemo ? 'Running…' : 'Run scenario'}
          </button>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-300">Source health</h2>
          {data.provider_status.length === 0 ? (
            <p className="text-sm text-slate-500">No provider activity yet. Run a demo scenario or configure live providers.</p>
          ) : (
            <ul className="space-y-2">
              {data.provider_status.map((p) => (
                <li key={p.provider} className="flex items-center justify-between text-sm">
                  <span>{p.provider}</span>
                  <span className={p.last_error ? 'text-red-400' : 'text-emerald-400'}>
                    {!p.configured ? 'NOT CONFIGURED' : p.last_error ? 'OFFLINE' : 'ONLINE'}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-300">Recent ingestion</h2>
          {data.latest_ingestion_run ? (
            <div className="text-sm">
              <p>Mode: <span className="font-medium">{data.latest_ingestion_run.mode}</span></p>
              <p>Status: <span className="font-medium">{data.latest_ingestion_run.status}</span></p>
              <p>Records: {data.latest_ingestion_run.records_received} received, {data.latest_ingestion_run.records_valid} valid</p>
              <p>Anomalies: {data.latest_ingestion_run.anomalies_generated}</p>
            </div>
          ) : (
            <p className="text-sm text-slate-500">No ingestion runs yet.</p>
          )}
        </Card>
      </div>

      <Link to="/satellites" className="inline-block text-sm text-sky-400 hover:underline">
        View satellite explorer →
      </Link>
    </div>
  );
}
