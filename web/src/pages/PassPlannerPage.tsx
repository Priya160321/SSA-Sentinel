import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Card, ErrorState, LoadingState } from '../components/ui';
import { DopplerChart } from '../components/DopplerChart';
import { createGroundStation, createLabJob, createLabProfile, createPassPrediction, getLabJob, listGroundStations, listOrbitalRecords, type GroundStation, type LabJob, type LabProfile, type OrbitalRecordSummary, type PassPrediction } from '../services/apiClient';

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
  const [labProfile, setLabProfile] = useState<LabProfile | null>(null);
  const [labProfilePassIndex, setLabProfilePassIndex] = useState<number | null>(null);
  const [labJob, setLabJob] = useState<LabJob | null>(null);
  const [labScenario, setLabScenario] = useState<'baseline' | 'constant_offset' | 'curve_distortion'>('baseline');
  const [labBaseHz, setLabBaseHz] = useState('1000000');
  const [ddsReferenceHz, setDdsReferenceHz] = useState('25000000');
  const [offsetHz, setOffsetHz] = useState('100');
  const [distortionHz, setDistortionHz] = useState('100');
  const [gateMs, setGateMs] = useState('1000');
  const [jobMode, setJobMode] = useState<LabJob['mode']>('software_synthetic');
  const [ddsPort, setDdsPort] = useState('');
  const [counterPort, setCounterPort] = useState('');
  const [labError, setLabError] = useState<string | null>(null);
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
  useEffect(() => {
    if (!labJob || !['QUEUED', 'RUNNING'].includes(labJob.status)) return;
    const timer = window.setTimeout(() => getLabJob(labJob.id).then(setLabJob).catch((err) => setLabError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Could not refresh job status.')), 1000);
    return () => window.clearTimeout(timer);
  }, [labJob]);

  async function addStation(event: FormEvent) {
    event.preventDefault(); setError(null);
    try {
      const station = await createGroundStation({ name: stationName, latitude_deg: Number(latitude), longitude_deg: Number(longitude), altitude_m: Number(altitude) });
      setStations((current) => [...current, station]); setStationId(String(station.id)); setStationName('');
    } catch (err) { setError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Could not save station.'); }
  }

  async function plan() {
    setError(null); setPrediction(null); setLabProfile(null); setLabJob(null); setLabError(null);
    try {
      const result = await createPassPrediction({ record_id: Number(recordId), station_id: Number(stationId),
        start: new Date(start).toISOString(), end: new Date(end).toISOString(), nominal_downlink_hz: Number(frequency),
        transmitter_reference: transmitterReference, minimum_elevation_deg: Number(minimumElevation), sample_seconds: 30 });
      setPrediction(result);
    } catch (err) { setError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Prediction failed.'); }
  }

  async function makeLabProfile(passIndex: number) {
    if (!prediction) return;
    setLabError(null); setLabJob(null);
    try {
      setLabProfile(await createLabProfile({ prediction_id: prediction.id, pass_index: passIndex,
        lab_base_hz: Number(labBaseHz), dds_reference_hz: Number(ddsReferenceHz), scenario: labScenario,
        offset_hz: Number(offsetHz), distortion_hz: Number(distortionHz) }));
      setLabProfilePassIndex(passIndex);
    } catch (err) { setLabError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Could not create profile.'); }
  }

  async function runLab() {
    if (!labProfile) return;
    setLabError(null);
    try { setLabJob(await createLabJob({ profile_id: labProfile.id, mode: jobMode, gate_ms: Number(gateMs),
      ...(jobMode === 'lab_hardware_simulation' ? { dds_port: ddsPort, counter_port: counterPort } : {}) })); }
    catch (err) { setLabError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Could not start lab job.'); }
  }

  if (loading) return <LoadingState label="Loading pass planner…" />;
  if (error && !records.length && !stations.length) return <ErrorState message={error} onRetry={refresh} />;
  const selected = records.find((item) => String(item.id) === recordId);
  const labResult = labJob?.result;
  const labSamples = Array.isArray(labResult?.raw_counts) ? labResult.raw_counts as Array<Record<string, unknown>> : [];
  const labDevices = typeof labResult?.devices === 'object' && labResult.devices ? labResult.devices as Record<string, unknown> : {};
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
      {prediction.results.passes.map((pass, index) => <Card key={pass.rise}><h2 className="mb-3 font-semibold">Pass {index + 1}: {new Date(pass.rise).toLocaleString()} – {new Date(pass.set).toLocaleString()}</h2><p className="mb-3 text-xs text-slate-500">Maximum elevation time: {pass.culmination ? new Date(pass.culmination).toLocaleString() : 'unavailable'} · {pass.samples.length} samples</p><DopplerChart points={pass.samples} /><div className="mt-3 overflow-x-auto"><table className="w-full text-left text-xs"><thead className="text-slate-500"><tr><th>UTC</th><th>Elevation °</th><th>Range km</th><th>Range rate km/s</th><th>Doppler Hz</th></tr></thead><tbody>{pass.samples.filter((_, sampleIndex) => sampleIndex === 0 || sampleIndex === pass.samples.length - 1 || sampleIndex % Math.max(1, Math.floor(pass.samples.length / 8)) === 0).map((sample) => <tr key={sample.time} className="border-t border-slate-800"><td>{new Date(sample.time).toISOString()}</td><td>{sample.elevation_deg.toFixed(2)}</td><td>{sample.range_km.toFixed(1)}</td><td>{sample.range_rate_km_s.toFixed(4)}</td><td>{sample.doppler_hz.toFixed(2)}</td></tr>)}</tbody></table></div>
        <section className="mt-5 border-t border-slate-800 pt-4" aria-label={`Lab profile for pass ${index + 1}`}><h3 className="font-semibold">Doppler lab simulator</h3><p className="mt-1 text-xs text-slate-400">The profile maps signed Doppler offset onto a low-frequency DDS signal. Software results are synthetic and do not represent hardware measurements.</p>
          <div className="mt-3 grid gap-3 md:grid-cols-3"><label className="text-sm">Scenario<select value={labScenario} onChange={(e) => setLabScenario(e.target.value as typeof labScenario)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2"><option value="baseline">Baseline</option><option value="constant_offset">Constant offset</option><option value="curve_distortion">Curve distortion</option></select></label>
            <label className="text-sm">Lab base (Hz)<input type="number" min="1" value={labBaseHz} onChange={(e) => setLabBaseHz(e.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
            <label className="text-sm">DDS reference clock (Hz)<input type="number" min="1000000" max="100000000" value={ddsReferenceHz} onChange={(e) => setDdsReferenceHz(e.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
            {labScenario === 'constant_offset' && <label className="text-sm">Injected offset (Hz)<input type="number" step="any" value={offsetHz} onChange={(e) => setOffsetHz(e.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>}
            {labScenario === 'curve_distortion' && <label className="text-sm">Distortion (Hz)<input type="number" step="any" value={distortionHz} onChange={(e) => setDistortionHz(e.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>}
          </div><button onClick={() => makeLabProfile(index)} className="mt-3 rounded border border-slate-700 px-3 py-2">Freeze profile</button>
          {labProfile?.prediction_id === prediction.id && labProfilePassIndex === index && <div className="mt-3 rounded border border-slate-800 p-3"><p className="text-sm">Frozen profile #{labProfile.id} · {labProfile.points.length} setpoints · {labProfile.scenario}</p><div className="mt-3 max-h-56 overflow-auto"><table className="w-full text-left text-xs"><thead className="sticky top-0 bg-slate-900 text-slate-400"><tr><th>Sequence</th><th>Expected UTC</th><th>Signed Doppler (Hz)</th><th>Mapped setpoint (Hz)</th></tr></thead><tbody>{labProfile.points.map((point) => <tr key={point.sequence} className="border-t border-slate-800"><td>{point.sequence}</td><td>{new Date(point.expected_time).toISOString()}</td><td>{point.doppler_offset_hz.toFixed(3)}</td><td>{point.setpoint_hz.toFixed(3)}</td></tr>)}</tbody></table></div><div className="mt-3 grid gap-3 md:grid-cols-3"><label className="text-sm">Run mode<select value={jobMode} onChange={(e) => setJobMode(e.target.value as LabJob['mode'])} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2"><option value="software_synthetic">Software synthetic</option><option value="lab_hardware_simulation">Hardware via serial</option></select></label><label className="text-sm">Gate (ms)<input type="number" min="10" max="10000" value={gateMs} onChange={(e) => setGateMs(e.target.value)} className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
            {jobMode === 'lab_hardware_simulation' && <><label className="text-sm">DDS serial port<input required value={ddsPort} onChange={(e) => setDdsPort(e.target.value)} placeholder="COM3" className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label><label className="text-sm">Counter serial port<input required value={counterPort} onChange={(e) => setCounterPort(e.target.value)} placeholder="COM4" className="mt-1 block w-full rounded border border-slate-700 bg-slate-950 p-2" /></label></>}</div>
            <button onClick={runLab} disabled={!!labJob && ['QUEUED', 'RUNNING'].includes(labJob.status)} className="mt-3 rounded bg-sky-700 px-3 py-2 disabled:opacity-40">{labJob && ['QUEUED', 'RUNNING'].includes(labJob.status) ? `${labJob.status}…` : 'Run profile'}</button>
            {labJob && <><p role="status" className="mt-3 text-sm">{labJob.mode === 'software_synthetic' ? 'Software synthetic result' : 'Lab hardware simulation'} · job #{labJob.id} · {labJob.status}</p>{labJob.error && <p role="alert" className="mt-2 text-sm text-rose-400">{labJob.error}</p>}{labJob.result && <><p className="mt-2 text-xs text-slate-400">Devices: {Object.entries(labDevices).map(([role, value]) => { const device = value as Record<string, unknown>; return `${role}: ${device.device_id ?? 'unknown'} · ${device.firmware_version ?? 'unknown'}${device.reference_clock_hz ? ` · ${device.reference_clock_hz} Hz` : ''}`; }).join(' | ') || 'none (synthetic run)'}</p>{labSamples.length ? <div className="mt-2 max-h-64 overflow-auto"><table className="w-full text-left text-xs"><thead className="sticky top-0 bg-slate-900 text-slate-400"><tr><th>Gate (actual ms)</th><th>Raw count</th><th>Measured (Hz)</th><th>Expected (Hz)</th><th>Quality flags</th></tr></thead><tbody>{labSamples.map((sample, sampleIndex) => <tr key={String(sample.seq ?? sampleIndex)} className="border-t border-slate-800"><td>{typeof sample.gate_us === 'number' ? (sample.gate_us / 1000).toFixed(3) : 'unavailable'}</td><td>{String(sample.count ?? 'unavailable')}</td><td>{typeof sample.measured_hz === 'number' ? sample.measured_hz.toFixed(3) : 'unavailable'}</td><td>{typeof sample.expected_setpoint_hz === 'number' ? sample.expected_setpoint_hz.toFixed(3) : 'unavailable'}</td><td>{Array.isArray(sample.quality_flags) && sample.quality_flags.length ? sample.quality_flags.join(', ') : 'none'}</td></tr>)}</tbody></table></div> : <p className="mt-2 text-xs text-amber-300">No counter samples were recorded.</p>}<details className="mt-2"><summary className="cursor-pointer text-xs text-slate-500">Raw run evidence</summary><pre className="mt-2 max-h-96 overflow-auto rounded bg-slate-950 p-3 text-xs text-slate-300">{JSON.stringify(labJob.result, null, 2)}</pre></details></>}</>}
          </div>}{labError && <p role="alert" className="mt-2 text-sm text-rose-400">{labError}</p>}
        </section></Card>)}
    </>}
  </div>;
}
