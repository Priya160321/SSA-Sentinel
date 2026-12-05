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
