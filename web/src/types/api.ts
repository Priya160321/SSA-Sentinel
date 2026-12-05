export interface RiskContribution {
  category: string;
  weight: number;
  contribution: number;
  triggering_events: string[];
}

export interface RiskAssessment {
  score: number;
  classification: 'SAFE' | 'CAUTION' | 'WARNING' | 'CRITICAL';
  assessed_at: string;
  contributions: RiskContribution[];
}

export interface AnomalyEvent {
  id: number;
  satellite_norad_id: number;
  type: string;
  severity: 'info' | 'warning' | 'critical';
  sources: string[];
  evidence: Record<string, unknown>;
  message: string;
  detected_at: string;
  resolved: boolean;
}

export interface SatelliteSummary {
  norad_id: number;
  name: string;
  latest_risk_score: number | null;
  latest_classification: string | null;
  active_anomaly_count: number;
  sources_available: string[];
}

export interface SatelliteDetail {
  norad_id: number;
  name: string;
  is_tracked: boolean;
  latest_risk: RiskAssessment | null;
  active_anomalies: AnomalyEvent[];
}

export interface IngestionRun {
  id: number;
  started_at: string;
  finished_at: string | null;
  mode: 'DEMO' | 'LIVE';
  status: 'RUNNING' | 'SUCCESS' | 'PARTIAL_SUCCESS' | 'FAILED';
  providers_attempted: string[];
  providers_successful: string[];
  providers_failed: string[];
  records_received: number;
  records_valid: number;
  records_invalid: number;
  anomalies_generated: number;
  error_summary: string | null;
}

export interface ProviderStatus {
  provider: string;
  enabled: boolean;
  configured: boolean;
  last_success_at: string | null;
  last_failure_at: string | null;
  last_error: string | null;
  records_received: number;
}

export interface DashboardSummary {
  mode_available: { live: boolean; demo: boolean };
  total_tracked_satellites: number;
  classification_counts: Record<string, number>;
  active_anomaly_count: number;
  provider_status: ProviderStatus[];
  latest_ingestion_run: IngestionRun | null;
}

export interface Thresholds {
  stale_warning_hours: number;
  stale_critical_hours: number;
  position_warning_km: number;
  position_critical_km: number;
  velocity_warning_km_s: number;
  velocity_critical_km_s: number;
  drift_warning_inclination_deg: number;
  drift_critical_inclination_deg: number;
  drift_warning_eccentricity: number;
  drift_critical_eccentricity: number;
  drift_warning_mean_motion: number;
  drift_critical_mean_motion: number;
  expected_update_interval_hours: number;
  missing_update_grace_hours: number;
  risk_safe_max: number;
  risk_caution_max: number;
  risk_warning_max: number;
  risk_weights: Record<string, number>;
}

export const DEMO_SCENARIOS = [
  'healthy',
  'stale_data',
  'missing_update',
  'invalid_tle',
  'position_variance',
  'velocity_difference',
  'orbital_drift',
  'multiple_indicators',
] as const;
export type DemoScenario = (typeof DEMO_SCENARIOS)[number];
