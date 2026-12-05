import axios, { type AxiosInstance } from 'axios';
import type {
  DashboardSummary, SatelliteSummary, SatelliteDetail, IngestionRun,
  ProviderStatus, AnomalyEvent, Thresholds,
} from '../types/api';

const BASE_URL = import.meta.env.VITE_API_BASE_URL || '/';

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

function createClient(): AxiosInstance {
  const client = axios.create({ baseURL: BASE_URL });

  client.interceptors.request.use((config) => {
    const token = localStorage.getItem('ssa_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  });

  client.interceptors.response.use(
    (resp) => resp,
    (error) => {
      // Never surface raw backend error bodies directly; callers should
      // present error.friendlyMessage. Spec section 77: handle 401/403/
      // 404/422/429/500/503 without leaking raw backend errors.
      const status = error?.response?.status;
      if (status === 401) {
        localStorage.removeItem('ssa_token');
        onUnauthorized?.();
        error.friendlyMessage = 'Your session has expired. Please log in again.';
      } else if (status === 403) {
        error.friendlyMessage = "You don't have permission to do that.";
      } else if (status === 404) {
        error.friendlyMessage = 'The requested resource was not found.';
      } else if (status === 422) {
        const detail = error?.response?.data?.detail;
        error.friendlyMessage = typeof detail === 'string' ? detail : 'The request was invalid.';
      } else if (status === 429) {
        error.friendlyMessage = 'Too many requests. Please slow down.';
      } else if (status === 503) {
        error.friendlyMessage = 'The service is temporarily unavailable.';
      } else if (status >= 500) {
        error.friendlyMessage = 'An internal server error occurred.';
      } else if (!error.response) {
        error.friendlyMessage = 'Could not reach the server. Check your connection.';
      } else {
        error.friendlyMessage = 'Something went wrong.';
      }
      return Promise.reject(error);
    },
  );

  return client;
}

export const api = createClient();

// ---- Auth ----
export async function login(username: string, password: string): Promise<string> {
  const resp = await api.post('/api/auth/login', { username, password });
  return resp.data.access_token as string;
}

export async function getMe(): Promise<{ username: string; role: string }> {
  const resp = await api.get('/api/auth/me');
  return resp.data;
}

// ---- Dashboard ----
export async function getDashboardSummary(): Promise<DashboardSummary> {
  const resp = await api.get('/api/dashboard/summary');
  return resp.data;
}

// ---- Satellites ----
export async function listSatellites(): Promise<SatelliteSummary[]> {
  const resp = await api.get('/api/satellites');
  return resp.data;
}

export async function getSatellite(noradId: number): Promise<SatelliteDetail> {
  const resp = await api.get(`/api/satellites/${noradId}`);
  return resp.data;
}

export async function getSatelliteHistory(noradId: number) {
  const resp = await api.get(`/api/satellites/${noradId}/history`);
  return resp.data as import('../types/api').RiskAssessment[];
}

export async function getSatelliteAllAnomalies(noradId: number) {
  const resp = await api.get(`/api/satellites/${noradId}/anomalies`);
  return resp.data as import('../types/api').AnomalyEvent[];
}

export async function getSatelliteComparisons(noradId: number) {
  const resp = await api.get(`/api/satellites/${noradId}/comparisons`);
  return resp.data as Array<{
    source_a: string; source_b: string; observation_time: string;
    position_difference_km: number | null; velocity_difference_km_s: number | null;
    comparable: boolean; reason: string | null;
  }>;
}

export interface LatestPosition {
  observation_time: string;
  latitude_deg: number; longitude_deg: number; altitude_km: number;
  position_km: [number, number, number];
  velocity_km_s: [number, number, number];
}

export async function getSatelliteLatestPosition(noradId: number): Promise<LatestPosition | null> {
  try {
    const resp = await api.get(`/api/satellites/${noradId}/latest-position`);
    return resp.data;
  } catch (err: any) {
    if (err?.response?.status === 404) return null;
    throw err;
  }
}

// ---- Ingestion ----
export async function runDemoIngestion(scenario: string): Promise<IngestionRun> {
  const resp = await api.post('/api/ingestion/run/demo', { scenario });
  return resp.data;
}

export async function runLiveIngestion(noradIds: number[]): Promise<IngestionRun> {
  const resp = await api.post('/api/ingestion/run/live', { norad_ids: noradIds });
  return resp.data;
}

export async function listIngestionRuns(): Promise<IngestionRun[]> {
  const resp = await api.get('/api/ingestion/runs');
  return resp.data;
}

// ---- Providers ----
export async function listProviders(): Promise<ProviderStatus[]> {
  const resp = await api.get('/api/providers');
  return resp.data;
}

export async function testProviderConnection(name: string) {
  const resp = await api.post(`/api/admin/providers/${name}/test`);
  return resp.data;
}

// ---- Alerts ----
export async function listAlerts(params?: { severity?: string; resolved?: boolean }): Promise<AnomalyEvent[]> {
  const resp = await api.get('/api/alerts', { params });
  return resp.data;
}

// ---- Admin / Config ----
export async function getThresholds(): Promise<Thresholds> {
  const resp = await api.get('/api/config');
  return resp.data;
}

export async function putThresholds(thresholds: Thresholds): Promise<Thresholds> {
  const resp = await api.put('/api/config', thresholds);
  return resp.data;
}

export async function listAuditLogs() {
  const resp = await api.get('/api/admin/audit-logs');
  return resp.data;
}

// ---- Orbital records / pass prediction ----
export interface OrbitalRecordSummary {
  id: number; object_id: string; name: string | null; provider: string; format: 'TLE' | 'OMM';
  epoch: string | null; retrieved_at: string; fingerprint: string; version: number; valid: boolean;
  validation_errors: string[]; raw_response_available: boolean; raw_sha256: string | null;
  retrievals: Array<{ retrieved_at: string; raw_response_available: boolean; raw_sha256: string | null; retrieval_id: number }>;
}
export interface GroundStation { id: number; name: string; latitude_deg: number; longitude_deg: number; altitude_m: number }
export interface PassPrediction {
  id: number; created_at: string; inputs: Record<string, unknown>;
  results: { passes: Array<{ rise: string; culmination: string | null; set: string; samples: Array<{
    time: string; elevation_deg: number; azimuth_deg: number; range_km: number; range_rate_km_s: number; doppler_hz: number;
  }> }> };
}
export interface LabProfile {
  id: number; prediction_id: number; created_at: string; label: string; scenario: string;
  lab_base_hz: number; settings: Record<string, unknown>;
  points: Array<{ sequence: number; offset_seconds: number; setpoint_hz: number; doppler_offset_hz: number; expected_time: string }>;
}
export interface LabJob {
  id: number; profile_id: number; mode: 'software_synthetic' | 'lab_hardware_simulation';
  status: 'QUEUED' | 'RUNNING' | 'SUCCESS' | 'FAILED'; requested: Record<string, unknown>;
  result: Record<string, unknown> | null; error: string | null; created_at: string;
  started_at: string | null; finished_at: string | null;
}
export async function listOrbitalRecords(objectId?: string): Promise<OrbitalRecordSummary[]> {
  const resp = await api.get('/api/orbital/records', { params: objectId ? { object_id: objectId } : undefined });
  return resp.data;
}
export async function getRawRetrieval(retrievalId: number): Promise<string> {
  const resp = await api.get(`/api/orbital/retrievals/${retrievalId}/raw`, { responseType: 'text' });
  return resp.data as string;
}
export async function importOmm(raw: string): Promise<OrbitalRecordSummary[]> {
  const resp = await api.post('/api/orbital/records/omm', raw, { headers: { 'Content-Type': 'application/json' } });
  return resp.data;
}
export async function importTle(raw: string): Promise<OrbitalRecordSummary> {
  const resp = await api.post('/api/orbital/records/tle', raw, { headers: { 'Content-Type': 'text/plain' } });
  return resp.data;
}
export async function fetchCelestrak(objectIds: string[]): Promise<OrbitalRecordSummary[]> {
  const resp = await api.post('/api/orbital/records/fetch/celestrak', { object_ids: objectIds });
  return resp.data;
}
export async function listGroundStations(): Promise<GroundStation[]> {
  const resp = await api.get('/api/orbital/stations'); return resp.data;
}
export async function createGroundStation(station: Omit<GroundStation, 'id'>): Promise<GroundStation> {
  const resp = await api.post('/api/orbital/stations', station); return resp.data;
}
export async function createPassPrediction(input: {
  record_id: number; station_id: number; start: string; end: string; nominal_downlink_hz: number;
  transmitter_reference: string; minimum_elevation_deg: number; sample_seconds: number;
}): Promise<PassPrediction> {
  const resp = await api.post('/api/orbital/predictions', input); return resp.data;
}
export async function createLabProfile(input: {
  prediction_id: number; pass_index: number; lab_base_hz: number; dds_reference_hz: number;
  scenario: 'baseline' | 'constant_offset' | 'curve_distortion'; offset_hz: number; distortion_hz: number;
}): Promise<LabProfile> {
  const resp = await api.post('/api/lab/profiles', input); return resp.data;
}
export async function createLabJob(input: {
  profile_id: number; mode: LabJob['mode']; gate_ms: number; dds_port?: string; counter_port?: string;
}): Promise<LabJob> {
  const resp = await api.post('/api/lab/jobs', input); return resp.data;
}
export async function getLabJob(jobId: number): Promise<LabJob> {
  const resp = await api.get(`/api/lab/jobs/${jobId}`); return resp.data;
}
