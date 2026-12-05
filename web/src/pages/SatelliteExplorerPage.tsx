import { useEffect, useMemo, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { listSatellites } from '../services/apiClient';
import type { SatelliteSummary } from '../types/api';
import { Card, LoadingState, ErrorState, EmptyState, RiskBadge } from '../components/ui';

const PAGE_SIZE = 10;

export function SatelliteExplorerPage() {
  const [satellites, setSatellites] = useState<SatelliteSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [classFilter, setClassFilter] = useState<string>('ALL');
  const [page, setPage] = useState(0);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    listSatellites()
      .then(setSatellites)
      .catch((err) => setError(err.friendlyMessage ?? 'Failed to load satellites.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const filtered = useMemo(() => {
    if (!satellites) return [];
    return satellites.filter((s) => {
      const matchesSearch =
        search.trim() === '' ||
        s.name.toLowerCase().includes(search.toLowerCase()) ||
        String(s.norad_id).includes(search);
      const matchesClass = classFilter === 'ALL' || s.latest_classification === classFilter;
      return matchesSearch && matchesClass;
    });
  }, [satellites, search, classFilter]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const pageItems = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  if (loading) return <LoadingState label="Loading satellites…" />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Satellite Explorer</h1>

      <div className="flex flex-wrap gap-2">
        <input
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(0); }}
          placeholder="Search by name or NORAD ID…"
          className="w-64 rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        />
        <select
          value={classFilter}
          onChange={(e) => { setClassFilter(e.target.value); setPage(0); }}
          className="rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
        >
          {['ALL', 'SAFE', 'CAUTION', 'WARNING', 'CRITICAL'].map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
      </div>

      {filtered.length === 0 ? (
        <EmptyState title="No satellites found" hint="Run a demo ingestion scenario from the Dashboard to populate this list." />
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Satellite</th>
                <th className="px-4 py-3">NORAD ID</th>
                <th className="px-4 py-3">Risk</th>
                <th className="px-4 py-3">Sources</th>
                <th className="px-4 py-3">Active anomalies</th>
              </tr>
            </thead>
            <tbody>
              {pageItems.map((s) => (
                <tr key={s.norad_id} className="border-b border-slate-800/60 hover:bg-slate-800/30">
                  <td className="px-4 py-3">
                    <Link to={`/satellites/${s.norad_id}`} className="font-medium text-sky-400 hover:underline">
                      {s.name}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-slate-400">{s.norad_id}</td>
                  <td className="px-4 py-3"><RiskBadge classification={s.latest_classification} /></td>
                  <td className="px-4 py-3 text-slate-400">{s.sources_available.join(', ') || '—'}</td>
                  <td className="px-4 py-3">{s.active_anomaly_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}

      {filtered.length > 0 && (
        <div className="flex items-center justify-between text-sm text-slate-500">
          <span>Page {page + 1} of {pageCount}</span>
          <div className="flex gap-2">
            <button
              disabled={page === 0}
              onClick={() => setPage((p) => p - 1)}
              className="rounded-md border border-slate-700 px-3 py-1 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              disabled={page >= pageCount - 1}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-md border border-slate-700 px-3 py-1 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
