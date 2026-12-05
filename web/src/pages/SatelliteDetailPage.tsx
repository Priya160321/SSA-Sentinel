import { useEffect, useState, useCallback } from 'react';
import { useParams } from 'react-router-dom';
import {
  getSatellite, getSatelliteHistory, getSatelliteAllAnomalies, getSatelliteComparisons,
  getSatelliteLatestPosition, type LatestPosition,
} from '../services/apiClient';
import type { SatelliteDetail, RiskAssessment, AnomalyEvent } from '../types/api';
import { Card, LoadingState, ErrorState, EmptyState, RiskBadge, SeverityBadge } from '../components/ui';
import { RiskHistoryChart } from '../components/RiskHistoryChart';
import { Map2D } from '../components/Map2D';
import { GlobeView } from '../components/GlobeView';

type Comparison = {
  source_a: string; source_b: string; observation_time: string;
  position_difference_km: number | null; velocity_difference_km_s: number | null;
  comparable: boolean; reason: string | null;
};

export function SatelliteDetailPage() {
  const { noradId } = useParams<{ noradId: string }>();
  const id = Number(noradId);

  const [detail, setDetail] = useState<SatelliteDetail | null>(null);
  const [history, setHistory] = useState<RiskAssessment[]>([]);
  const [allAnomalies, setAllAnomalies] = useState<AnomalyEvent[]>([]);
  const [comparisons, setComparisons] = useState<Comparison[]>([]);
  const [position, setPosition] = useState<LatestPosition | null>(null);
  const [selectedAnomaly, setSelectedAnomaly] = useState<AnomalyEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      getSatellite(id),
      getSatelliteHistory(id),
      getSatelliteAllAnomalies(id),
      getSatelliteComparisons(id),
      getSatelliteLatestPosition(id),
    ])
      .then(([d, h, a, c, p]) => {
        setDetail(d);
        setHistory(h);
        setAllAnomalies(a);
        setComparisons(c);
        setPosition(p);
      })
      .catch((err) => setError(err.friendlyMessage ?? 'Failed to load satellite.'))
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <LoadingState label="Loading satellite…" />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (!detail) return null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold">{detail.name}</h1>
        <p className="text-sm text-slate-500">NORAD ID {detail.norad_id}</p>
      </div>

      {/* Risk + explainability */}
      <Card>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-300">Current risk</h2>
          <RiskBadge classification={detail.latest_risk?.classification ?? null} />
        </div>
        {detail.latest_risk ? (
          <>
            <p className="mb-3 text-3xl font-bold">{detail.latest_risk.score.toFixed(1)} <span className="text-sm font-normal text-slate-500">/ 100</span></p>
            <div className="space-y-2">
              {detail.latest_risk.contributions.map((c) => (
                <div key={c.category} className="rounded-md border border-slate-800 bg-slate-950/40 p-2 text-sm">
                  <div className="flex justify-between">
                    <span className="font-medium capitalize">{c.category.replace(/_/g, ' ')}</span>
                    <span>+{c.contribution.toFixed(1)} (weight {c.weight})</span>
                  </div>
                  <ul className="mt-1 list-disc pl-5 text-xs text-slate-500">
                    {c.triggering_events.map((ev, i) => <li key={i}>{ev}</li>)}
                  </ul>
                </div>
              ))}
              {detail.latest_risk.contributions.length === 0 && (
                <p className="text-sm text-slate-500">No contributing anomalies -- this satellite is currently SAFE.</p>
              )}
            </div>
          </>
        ) : (
          <EmptyState title="No risk assessment yet" />
        )}
      </Card>

      {/* Risk history chart */}
      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-300">Risk score history</h2>
        {history.length > 1 ? (
          <RiskHistoryChart history={history} />
        ) : (
          <EmptyState title="Not enough history yet" hint="Run more ingestion cycles to build a trend." />
        )}
      </Card>

      {/* Map + Globe */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-300">Sub-satellite point (2D)</h2>
          {position ? (
            <Map2D satelliteName={detail.name} latitudeDeg={position.latitude_deg} longitudeDeg={position.longitude_deg} />
          ) : (
            <EmptyState title="No propagated position available" />
          )}
        </Card>
        <Card>
          <h2 className="mb-3 text-sm font-semibold text-slate-300">3D orbit view</h2>
          {position ? (
            <GlobeView
              satelliteName={detail.name}
              latitudeDeg={position.latitude_deg}
              longitudeDeg={position.longitude_deg}
              altitudeKm={position.altitude_km}
            />
          ) : (
            <EmptyState title="No propagated position available" />
          )}
        </Card>
      </div>

      {/* Cross-source comparisons */}
      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-300">Cross-source comparison</h2>
        {comparisons.length === 0 ? (
          <EmptyState title="No comparisons yet" hint="Need at least two sources for the same satellite." />
        ) : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2">Source A</th><th>Source B</th><th>Position diff (km)</th><th>Velocity diff (km/s)</th>
              </tr>
            </thead>
            <tbody>
              {comparisons.map((c, i) => (
                <tr key={i} className="border-t border-slate-800/60">
                  <td className="py-2">{c.source_a}</td>
                  <td>{c.source_b}</td>
                  <td>{c.comparable ? c.position_difference_km?.toFixed(2) : `n/a (${c.reason})`}</td>
                  <td>{c.comparable ? c.velocity_difference_km_s?.toFixed(4) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {/* Historical anomalies / Investigation */}
      <Card>
        <h2 className="mb-3 text-sm font-semibold text-slate-300">Anomaly history</h2>
        {allAnomalies.length === 0 ? (
          <EmptyState title="No anomalies recorded" />
        ) : (
          <ul className="space-y-2">
            {allAnomalies.map((a) => (
              <li key={a.id}>
                <button
                  onClick={() => setSelectedAnomaly(a)}
                  className="flex w-full items-center justify-between rounded-md border border-slate-800 bg-slate-950/40 p-2 text-left text-sm hover:border-sky-600"
                >
                  <span>
                    <SeverityBadge severity={a.severity} /> <span className="ml-2">{a.message}</span>
                  </span>
                  <span className="text-xs text-slate-500">{new Date(a.detected_at).toLocaleString()}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {selectedAnomaly && (
        <InvestigationModal anomaly={selectedAnomaly} onClose={() => setSelectedAnomaly(null)} />
      )}
    </div>
  );
}

function InvestigationModal({ anomaly, onClose }: { anomaly: AnomalyEvent; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true">
      <div className="max-h-[80vh] w-full max-w-lg overflow-y-auto rounded-xl border border-slate-700 bg-slate-900 p-6">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-bold">Investigation: {anomaly.type}</h3>
          <button onClick={onClose} className="text-slate-500 hover:text-slate-200" aria-label="Close">✕</button>
        </div>
        <dl className="space-y-3 text-sm">
          <div><dt className="text-xs uppercase text-slate-500">What happened?</dt><dd>{anomaly.message}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">When?</dt><dd>{new Date(anomaly.detected_at).toLocaleString()}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Which source(s)?</dt><dd>{anomaly.sources.join(', ')}</dd></div>
          <div><dt className="text-xs uppercase text-slate-500">Severity</dt><dd><SeverityBadge severity={anomaly.severity} /></dd></div>
          <div>
            <dt className="text-xs uppercase text-slate-500">Evidence</dt>
            <dd>
              <pre className="mt-1 overflow-x-auto rounded-md bg-slate-950 p-2 text-xs text-slate-300">
                {JSON.stringify(anomaly.evidence, null, 2)}
              </pre>
            </dd>
          </div>
          <div><dt className="text-xs uppercase text-slate-500">Status</dt><dd>{anomaly.resolved ? 'Resolved' : 'Active'}</dd></div>
        </dl>
      </div>
    </div>
  );
}
