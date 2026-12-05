import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Card, ErrorState, LoadingState } from '../components/ui';
import { DopplerChart } from '../components/DopplerChart';
import { createGroundStation, createPassPrediction, listGroundStations, listOrbitalRecords, type GroundStation, type OrbitalRecordSummary, type PassPrediction } from '../services/apiClient';

const localInput = (date: Date) => new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
const DEFAULT_START = localInput(new Date());
const DEFAULT_END = localInput(new Date(Date.now() + 24 * 3600000));

export function PassPlannerPage() {
  const [records, setRecords] = useState<OrbitalRecordSummary[]>([]);
  const [stations, setStations] = useState<GroundStation[]>([]);
  const [recordId, setRecordId] = useState('');
  const [stationId, setStationId] = useState('');
  const [start, setStart] = useState(DEFAULT_START);
  const [end, setEnd] = useState(DEFAULT_END);
  const [frequency, setFrequency] = useState('145800000');
  const [transmitterReference, setTransmitterReference] = useState('User-specified downlink');
  const [minimumElevation, setMinimumElevation] = useState('10');
  const [stationName, setStationName] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [altitude, setAltitude] = useState('0');
  const [prediction, setPrediction] = useState<PassPrediction | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(() => {
    setLoading(true);
    Promise.all([listOrbitalRecords(), listGroundStations()]).then(([foundRecords, foundStations]) => {
      setRecords(foundRecords); setStations(foundStations);
      setRecordId((old) => old || String(foundRecords.find((item) => item.valid)?.id ?? ''));
      setStationId((old) => old || String(foundStations[0]?.id ?? ''));
    }).catch((err) => setError(err.friendlyMessage ?? 'Could not load prediction inputs.')).finally(() => setLoading(false));
  }, []);
  useEffect(refresh, [refresh]);

  async function addStation(event: FormEvent) {
    event.preventDefault(); setError(null);
    try {
      const station = await createGroundStation({ name: stationName, latitude_deg: Number(latitude), longitude_deg: Number(longitude), altitude_m: Number(altitude) });
      setStations((current) => [...current, station]); setStationId(String(station.id)); setStationName('');
    } catch (err) { setError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Could not save station.'); }
  }

  async function plan() {
    setError(null); setPrediction(null);
    try {
      const result = await createPassPrediction({ record_id: Number(recordId), station_id: Number(stationId),
        start: new Date(start).toISOString(), end: new Date(end).toISOString(), nominal_downlink_hz: Number(frequency),
        transmitter_reference: transmitterReference, minimum_elevation_deg: Number(minimumElevation), sample_seconds: 30 });
      setPrediction(result);
    } catch (err) { setError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Prediction failed.'); }
  }

  if (loading) return <LoadingState label="Loading pass planner…" />;
  if (error && !records.length && !stations.length) return <ErrorState message={error} onRetry={refresh} />;
  const selected = records.find((item) => String(item.id) === recordId);
  return <div className="space-y-5">
    <div><h1 className="text-xl font-bold">Pass and Doppler planner</h1><p className="mt-1 text-sm text-slate-400">Predictions use a frozen validated GP record and the saved station coordinates. Doppler is a classical range-rate calculation, not a received signal.</p></div>
    <Card><h2 className="mb-3 font-semibold">Prediction inputs</h2>
      {!records.some((item) => item.valid) && <p className="mb-3 text-sm text-amber-300">No valid orbital records are available. Import or retrieve one from Orbital Records first.</p>}
      <div className="grid gap-3 md:grid-cols-2">
        <label className="text-sm">Orbital record<select value={recordId} onChange={(event) => setRecordId(event.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2"><option value="">Select validated record</option>{records.filter((item) => item.valid).map((item) => <option key={item.id} value={item.id}>{item.object_id} · {item.format} · {item.provider} · epoch {item.epoch ? new Date(item.epoch).toLocaleString() : 'unknown'}</option>)}</select></label>
        <label className="text-sm">Ground station<select value={stationId} onChange={(event) => setStationId(event.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2"><option value="">Select station</option>{stations.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.latitude_deg}, {item.longitude_deg})</option>)}</select></label>
        <label className="text-sm">Start (local time)<input type="datetime-local" value={start} onChange={(event) => setStart(event.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
        <label className="text-sm">End (local time)<input type="datetime-local" value={end} onChange={(event) => setEnd(event.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
        <label className="text-sm">Nominal downlink (Hz)<input type="number" min="1" value={frequency} onChange={(event) => setFrequency(event.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
        <label className="text-sm">Transmitter / frequency reference<input value={transmitterReference} onChange={(event) => setTransmitterReference(event.target.value)} maxLength={128} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
        <label className="text-sm">Minimum elevation (degrees)<input type="number" min="0" max="89.9" value={minimumElevation} onChange={(event) => setMinimumElevation(event.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
      </div>
      <button disabled={!selected || !selected.valid || !stationId || !transmitterReference.trim()} onClick={plan} className="mt-4 rounded bg-sky-700 px-4 py-2 disabled:opacity-40">Calculate passes</button>
    </Card>
    <Card><h2 className="mb-3 font-semibold">Add a station</h2><form onSubmit={addStation} className="grid gap-2 md:grid-cols-5">
      <input required aria-label="Station name" value={stationName} onChange={(event) => setStationName(event.target.value)} placeholder="Station name" className="rounded border border-slate-700 bg-slate-950 p-2" />
      <input required aria-label="Latitude degrees" type="number" min="-90" max="90" step="any" value={latitude} onChange={(event) => setLatitude(event.target.value)} placeholder="Latitude °" className="rounded border border-slate-700 bg-slate-950 p-2" />
      <input required aria-label="Longitude degrees" type="number" min="-180" max="180" step="any" value={longitude} onChange={(event) => setLongitude(event.target.value)} placeholder="Longitude °" className="rounded border border-slate-700 bg-slate-950 p-2" />
      <input required aria-label="Altitude metres" type="number" min="-500" max="10000" step="any" value={altitude} onChange={(event) => setAltitude(event.target.value)} placeholder="Altitude m" className="rounded border border-slate-700 bg-slate-950 p-2" />
      <button className="rounded border border-slate-700 px-3 py-2">Save station</button>
    </form></Card>
    {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
    {prediction && <>
      <Card><h2 className="mb-2 font-semibold">Frozen prediction inputs · #{prediction.id}</h2><pre className="overflow-auto text-xs text-slate-400">{JSON.stringify(prediction.inputs, null, 2)}</pre></Card>
      {prediction.results.passes.length === 0 && <Card>No pass met the selected elevation threshold in this interval.</Card>}
      {prediction.results.passes.map((pass, index) => <Card key={pass.rise}><h2 className="mb-3 font-semibold">Pass {index + 1}: {new Date(pass.rise).toLocaleString()} – {new Date(pass.set).toLocaleString()}</h2><p className="mb-3 text-xs text-slate-500">Maximum elevation time: {pass.culmination ? new Date(pass.culmination).toLocaleString() : 'unavailable'} · {pass.samples.length} samples</p><DopplerChart points={pass.samples} /><div className="mt-3 overflow-x-auto"><table className="w-full text-left text-xs"><thead className="text-slate-500"><tr><th>UTC</th><th>Elevation °</th><th>Range km</th><th>Range rate km/s</th><th>Doppler Hz</th></tr></thead><tbody>{pass.samples.filter((_, sampleIndex) => sampleIndex === 0 || sampleIndex === pass.samples.length - 1 || sampleIndex % Math.max(1, Math.floor(pass.samples.length / 8)) === 0).map((sample) => <tr key={sample.time} className="border-t border-slate-800"><td>{new Date(sample.time).toISOString()}</td><td>{sample.elevation_deg.toFixed(2)}</td><td>{sample.range_km.toFixed(1)}</td><td>{sample.range_rate_km_s.toFixed(4)}</td><td>{sample.doppler_hz.toFixed(2)}</td></tr>)}</tbody></table></div></Card>)}
    </>}
  </div>;
}
