import { useCallback, useEffect, useState } from 'react';
import { Card, ErrorState, LoadingState } from '../components/ui';
import { fetchCelestrak, getRawRetrieval, importOmm, importTle, listOrbitalRecords, type OrbitalRecordSummary } from '../services/apiClient';

const PAGE_NOW = Date.now();

export function OrbitalRecordsPage() {
  const [records, setRecords] = useState<OrbitalRecordSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ids, setIds] = useState('');
  const [format, setFormat] = useState<'OMM' | 'TLE'>('OMM');
  const [raw, setRaw] = useState('');
  const [notice, setNotice] = useState('');
  const [fetching, setFetching] = useState(false);
  const [rawView, setRawView] = useState<{ retrievalId: number; text: string } | null>(null);

  const refresh = useCallback(() => {
    setLoading(true); setError(null);
    listOrbitalRecords().then(setRecords).catch((err) => setError(err.friendlyMessage ?? 'Could not load records.'))
      .finally(() => setLoading(false));
  }, []);
  useEffect(refresh, [refresh]);

  async function retrieve() {
    setNotice(''); setError(null); setFetching(true);
    try {
      const result = await fetchCelestrak(ids.split(/[\s,]+/).filter(Boolean));
      setNotice(`Retrieved or reused ${result.length} record(s).`); refresh();
    } catch (err) { setError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Retrieval failed.'); }
    finally { setFetching(false); }
  }

  async function archive() {
    setNotice(''); setError(null);
    try {
      if (format === 'OMM') await importOmm(raw); else await importTle(raw);
      setNotice('Archived the source response.'); setRaw(''); refresh();
    } catch (err) { setError((err as Error & { friendlyMessage?: string }).friendlyMessage ?? 'Could not archive this record.'); }
  }

  if (loading) return <LoadingState label="Loading orbital records…" />;
  if (error && records.length === 0) return <ErrorState message={error} onRetry={refresh} />;
  return <div className="space-y-5">
    <div><h1 className="text-xl font-bold">Orbital record investigation</h1><p className="mt-1 text-sm text-slate-400">OMM-field JSON and legacy TLE archive. Epoch age uses the element epoch; retrieval time is shown separately.</p></div>
    <Card>
      <h2 className="mb-2 font-semibold">Retrieve CelesTrak GP JSON</h2>
      <p className="mb-3 text-xs text-slate-500">At most 10 catalogue IDs per request, with one-hour cache reuse and a ten-object daily cap.</p>
      <div className="flex flex-wrap gap-2"><input aria-label="Catalogue IDs" value={ids} onChange={(event) => setIds(event.target.value)} placeholder="25544, 100001" className="min-w-64 flex-1 rounded border border-slate-700 bg-slate-950 px-3 py-2" />
        <button onClick={retrieve} disabled={!ids.trim() || fetching} className="rounded bg-sky-700 px-4 py-2 disabled:opacity-40">{fetching ? 'Retrieving…' : 'Retrieve'}</button></div>
    </Card>
    <Card>
      <h2 className="mb-2 font-semibold">Archive a provider response</h2>
      <div className="mb-2 flex gap-3"><label className="text-sm"><input type="radio" checked={format === 'OMM'} onChange={() => setFormat('OMM')} /> OMM JSON</label><label className="text-sm"><input type="radio" checked={format === 'TLE'} onChange={() => setFormat('TLE')} /> TLE text</label></div>
      <textarea aria-label="Raw provider response" value={raw} onChange={(event) => setRaw(event.target.value)} rows={5} className="w-full rounded border border-slate-700 bg-slate-950 p-3 font-mono text-xs" placeholder={format === 'OMM' ? '{"OBJECT_ID":"...","NORAD_CAT_ID":"...", ...}' : 'Name (optional)\n1 ...\n2 ...'} />
      <button onClick={archive} disabled={!raw.trim()} className="mt-2 rounded border border-slate-700 px-3 py-2 disabled:opacity-40">Archive response</button>
    </Card>
    {notice && <p role="status" className="text-sm text-emerald-400">{notice}</p>}{error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
    <div className="space-y-3">{records.map((record) => {
      const age = record.epoch ? Math.max(0, (PAGE_NOW - new Date(record.epoch).getTime()) / 3_600_000) : null;
      return <Card key={record.id}>
        <div className="flex flex-wrap items-start justify-between gap-2"><div><h2 className="font-semibold">{record.name || `Object ${record.object_id}`} <span className="font-normal text-slate-500">({record.object_id})</span></h2><p className="text-xs text-slate-500">{record.format} · {record.provider} · v{record.version} · retrieved {new Date(record.retrieved_at).toLocaleString()}</p></div><span className={record.valid ? 'text-emerald-400' : 'text-rose-400'}>{record.valid ? 'Valid for prediction' : 'Prediction blocked'}</span></div>
        <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-2"><div><dt className="text-xs text-slate-500">Record epoch</dt><dd>{record.epoch ? new Date(record.epoch).toLocaleString() : 'Unknown'}</dd></div><div><dt className="text-xs text-slate-500">Epoch age</dt><dd>{age === null ? 'Unknown' : `${age.toFixed(1)} hours`}</dd></div><div><dt className="text-xs text-slate-500">Raw provider response</dt><dd>{record.raw_response_available ? `Available · SHA-256 ${record.raw_sha256}` : 'Unavailable (legacy row)'}</dd></div></dl>
        <div className="mt-3 text-xs text-slate-400"><h3 className="mb-1 text-slate-500">Retrieval history</h3>{record.retrievals.length ? <ul className="space-y-1">{record.retrievals.map((item) => <li key={item.retrieval_id} className="flex flex-wrap items-center gap-2">{new Date(item.retrieved_at).toLocaleString()} · {item.raw_response_available ? `SHA-256 ${item.raw_sha256}` : 'raw response unavailable'}{item.raw_response_available && <button onClick={() => getRawRetrieval(item.retrieval_id).then((text) => setRawView({ retrievalId: item.retrieval_id, text })).catch((err) => setError(err.friendlyMessage ?? 'Could not load the archived response.'))} className="text-sky-400 underline">View raw</button>}</li>)}</ul> : 'No retrieval events'}</div>
        {record.validation_errors.length > 0 && <ul className="mt-3 list-disc pl-5 text-xs text-amber-300">{record.validation_errors.map((reason) => <li key={reason}>{reason}</li>)}</ul>}
      </Card>;
    })}{records.length === 0 && <Card>No orbital records yet. Retrieve a GP record or archive a saved response.</Card>}</div>
    {rawView && <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true"><div className="max-h-[85vh] w-full max-w-3xl overflow-auto rounded-lg border border-slate-700 bg-slate-900 p-5"><div className="mb-3 flex justify-between"><h2 className="font-semibold">Archived response · retrieval {rawView.retrievalId}</h2><button onClick={() => setRawView(null)} aria-label="Close raw response">Close</button></div><pre className="whitespace-pre-wrap break-all text-xs">{rawView.text}</pre></div></div>}
  </div>;
}
