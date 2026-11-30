export interface BackendHealth {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  gcp_project_id: string;
  gcp_region: string;
  timestamp_utc: string;
}
