"use client";

import { useCallback, useEffect, useState } from "react";
import { Activity, AlertCircle, CheckCircle2, RefreshCw } from "lucide-react";
import { API_BASE_URL, fetchBackendHealth } from "@/lib/api";
import type { BackendHealth } from "@/types/health";

export function BackendStatusCard() {
  const [health, setHealth] = useState<BackendHealth | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const checkHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchBackendHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setError(
        err instanceof Error ? err.message : "Unable to reach backend API"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  return (
    <section className="bg-white border border-[#d8e0e8] rounded-lg p-5">
      <div className="flex items-center justify-between gap-4 border-b border-[#e6ecf2] pb-3 mb-4">
        <div className="flex items-center gap-2">
          <Activity className="h-5 w-5 text-[#1e6f78]" />
          <h2 className="text-base font-semibold text-[#0b192c]">
            Backend API Connectivity
          </h2>
        </div>
        <button
          type="button"
          onClick={() => void checkHealth()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md border border-[#d8e0e8] bg-[#f4f6f8] text-[#0b192c] hover:bg-[#e8eef4] disabled:opacity-60 cursor-pointer"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Re-check
        </button>
      </div>

      <div className="text-xs text-[#4b5d73] mb-3">
        Endpoint: <code className="font-mono text-[#0b192c]">{API_BASE_URL}/api/v1/health</code>
      </div>

      {loading && (
        <div className="text-sm text-[#4b5d73]">Checking backend status...</div>
      )}

      {!loading && health && (
        <div className="space-y-3">
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-medium">
            <CheckCircle2 className="h-4 w-4" />
            <span>Online &middot; {health.service} v{health.version}</span>
          </div>
          <dl className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div className="p-2.5 rounded bg-[#f4f6f8] border border-[#e6ecf2]">
              <dt className="text-[#4b5d73]">Environment</dt>
              <dd className="font-mono font-medium text-[#0b192c] mt-0.5">
                {health.environment}
              </dd>
            </div>
            <div className="p-2.5 rounded bg-[#f4f6f8] border border-[#e6ecf2]">
              <dt className="text-[#4b5d73]">GCP Project</dt>
              <dd className="font-mono font-medium text-[#0b192c] mt-0.5">
                {health.gcp_project_id}
              </dd>
            </div>
            <div className="p-2.5 rounded bg-[#f4f6f8] border border-[#e6ecf2]">
              <dt className="text-[#4b5d73]">Region</dt>
              <dd className="font-mono font-medium text-[#0b192c] mt-0.5">
                {health.gcp_region}
              </dd>
            </div>
          </dl>
        </div>
      )}

      {!loading && error && (
        <div className="flex items-start gap-2.5 p-3 rounded bg-amber-50 border border-amber-200 text-amber-900 text-xs">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <div className="font-medium">Backend unreachable</div>
            <div className="mt-0.5 text-amber-800">{error}</div>
          </div>
        </div>
      )}
    </section>
  );
}
