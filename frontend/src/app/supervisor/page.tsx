"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  Loader2,
  Package,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { ProtectedRoute } from "@/components/shared/ProtectedRoute";
import { CaseStatusBadge } from "@/components/shared/StatusBadge";
import { CaseReviewPanel } from "@/components/supervisor/CaseReviewPanel";
import {
  fetchCaseDetail,
  fetchInventoryBalance,
  listReceivingCases,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  CaseDetailResponse,
  CaseStatus,
  InventoryBalance,
  ReceivingCase,
} from "@/types/receiving";

const STATUS_SORT_ORDER: Record<CaseStatus, number> = {
  PENDING_REVIEW: 0,
  APPROVED: 1,
  OPEN: 2,
  REJECTED: 3,
  COMMITTED: 4,
};

function SupervisorDashboardContent() {
  const { profile, getIdToken } = useAuth();

  const [cases, setCases] = useState<ReceivingCase[]>([]);
  const [balance, setBalance] = useState<InventoryBalance | null>(null);
  const [balanceTarget, setBalanceTarget] = useState<{
    warehouseId: string;
    sku: string;
  }>({ warehouseId: "WH-BLR-01", sku: "SKU-001" });
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] =
    useState<CaseDetailResponse | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(
    async (preferredCaseId?: string | null) => {
      setLoadingList(true);
      setError(null);
      try {
        const caseList = await listReceivingCases(getIdToken);

        const sorted = [...caseList].sort((a, b) => {
          const rankDiff =
            STATUS_SORT_ORDER[a.status] - STATUS_SORT_ORDER[b.status];
          if (rankDiff !== 0) return rankDiff;
          return (b.updated_at || "").localeCompare(a.updated_at || "");
        });

        setCases(sorted);

        const targetCase =
          (preferredCaseId &&
            sorted.find((c) => c.case_id === preferredCaseId)) ||
          sorted[0] ||
          null;

        const targetWarehouse = targetCase?.warehouse_id ?? "WH-BLR-01";
        const targetSku = targetCase?.sku ?? "SKU-001";
        setBalanceTarget({ warehouseId: targetWarehouse, sku: targetSku });
        setSelectedCaseId(targetCase?.case_id ?? null);

        if (targetCase) {
          setLoadingDetail(true);
          const [detail, bal] = await Promise.all([
            fetchCaseDetail(targetCase.case_id, getIdToken),
            fetchInventoryBalance(targetWarehouse, targetSku, getIdToken).catch(
              () => null
            ),
          ]);
          setSelectedDetail(detail);
          setBalance(bal);
        } else {
          setSelectedDetail(null);
          const bal = await fetchInventoryBalance(
            targetWarehouse,
            targetSku,
            getIdToken
          ).catch(() => null);
          setBalance(bal);
        }
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load supervisor dashboard."
        );
      } finally {
        setLoadingList(false);
        setLoadingDetail(false);
      }
    },
    [getIdToken]
  );

  useEffect(() => {
    void loadDashboard(null);
  }, [loadDashboard]);

  const handleSelectCase = async (caseId: string) => {
    setSelectedCaseId(caseId);
    setLoadingDetail(true);
    setError(null);
    try {
      const detail = await fetchCaseDetail(caseId, getIdToken);
      setSelectedDetail(detail);
      const nextWh = detail.case.warehouse_id;
      const nextSku = detail.case.sku;
      setBalanceTarget({ warehouseId: nextWh, sku: nextSku });
      const bal = await fetchInventoryBalance(nextWh, nextSku, getIdToken).catch(
        () => null
      );
      setBalance(bal);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load case details."
      );
    } finally {
      setLoadingDetail(false);
    }
  };

  const counts = useMemo(() => {
    return {
      open: cases.filter((c) => c.status === "OPEN").length,
      pending: cases.filter((c) => c.status === "PENDING_REVIEW").length,
      approved: cases.filter((c) => c.status === "APPROVED").length,
      committed: cases.filter((c) => c.status === "COMMITTED").length,
    };
  }, [cases]);

  return (
    <div className="space-y-5">
      {/* Header */}
      <section className="bg-[#0b192c] text-white rounded-lg p-5 border border-[#1b3557] space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-1.5 text-xs font-mono uppercase tracking-wider text-[#6fd3dc]">
              <ShieldCheck className="h-4 w-4" />
              <span>Supervisor Review Workspace &middot; Verified {profile?.role}</span>
            </div>
            <h1 className="text-xl font-semibold mt-0.5">
              Warehouse Receiving Exceptions
            </h1>
            <p className="text-xs text-slate-300 mt-1">
              Signed in as <span className="font-mono">{profile?.email}</span>{" "}
              (UID: <span className="font-mono">{profile?.uid}</span>)
            </p>
          </div>

          <button
            type="button"
            onClick={() => void loadDashboard(selectedCaseId)}
            disabled={loadingList}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md bg-[#132843] hover:bg-[#1e6f78] border border-[#24436b] text-xs font-medium text-white disabled:opacity-60 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingList ? "animate-spin" : ""}`} />
            <span>Refresh Cases &amp; Balances</span>
          </button>
        </div>

        {/* Live Firestore Inventory Balance Projection */}
        <div className="p-3 rounded-md bg-[#132843] border border-[#1b3557] flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex items-center gap-2">
              <Package className="h-4 w-4 text-[#6fd3dc]" />
              <span className="font-medium">
                Live Warehouse Balance ({balanceTarget.warehouseId} / {balanceTarget.sku}):
              </span>
            </div>
          {balance ? (
            <div className="flex flex-wrap items-center gap-4 font-mono">
              <span>
                AVAILABLE:{" "}
                <strong className="text-emerald-300">
                  {balance.available_qty} {balance.unit}
                </strong>
              </span>
              <span>
                QUALITY_HOLD:{" "}
                <strong className="text-amber-300">
                  {balance.quality_hold_qty} {balance.unit}
                </strong>
              </span>
              <span>
                MISSING:{" "}
                <strong className="text-slate-200">
                  {balance.missing_qty} {balance.unit}
                </strong>
              </span>
            </div>
          ) : (
            <span className="text-slate-300 font-mono">Balance record unavailable</span>
          )}
        </div>
      </section>

      {error && (
        <div className="flex items-start gap-2 p-3 rounded-md bg-red-50 border border-red-200 text-red-800 text-xs">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Summary Cards (real backend counts) */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white border border-[#d8e0e8] rounded-lg p-4">
          <div className="text-xs text-[#4b5d73]">Open Receiving Cases</div>
          <div className="text-2xl font-mono font-semibold text-[#0b192c] mt-1">
            {counts.open}
          </div>
        </div>
        <div className="bg-white border border-amber-300 rounded-lg p-4">
          <div className="text-xs text-amber-800">Pending Supervisor Review</div>
          <div className="text-2xl font-mono font-semibold text-amber-900 mt-1">
            {counts.pending}
          </div>
        </div>
        <div className="bg-white border border-teal-300 rounded-lg p-4">
          <div className="text-xs text-teal-800">Approved (Ready to Commit)</div>
          <div className="text-2xl font-mono font-semibold text-teal-900 mt-1">
            {counts.approved}
          </div>
        </div>
        <div className="bg-white border border-emerald-300 rounded-lg p-4">
          <div className="text-xs text-emerald-800">Committed Cases</div>
          <div className="text-2xl font-mono font-semibold text-emerald-900 mt-1">
            {counts.committed}
          </div>
        </div>
      </section>

      {/* Receiving Exception Queue Table */}
      <section className="bg-white border border-[#d8e0e8] rounded-lg overflow-hidden">
        <div className="px-5 py-3 border-b border-[#e6ecf2] flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[#0b192c]">
            Receiving Exception Queue ({cases.length})
          </h2>
          <span className="text-[11px] text-[#4b5d73]">
            Sorted with pending review cases first
          </span>
        </div>

        {loadingList ? (
          <div className="p-6 flex items-center gap-2 text-xs text-[#4b5d73]">
            <Loader2 className="h-4 w-4 animate-spin text-[#1e6f78]" />
            <span>Loading receiving cases from Firestore...</span>
          </div>
        ) : cases.length === 0 ? (
          <div className="p-6 text-xs text-[#4b5d73]">
            No receiving cases found. Operators can start a receiving session from{" "}
            <span className="font-mono">/receiving</span>.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-[#f4f6f8] border-b border-[#d8e0e8] text-[#4b5d73]">
                  <th className="py-2.5 px-3 font-medium">Case ID</th>
                  <th className="py-2.5 px-3 font-medium">PO / ASN</th>
                  <th className="py-2.5 px-3 font-medium">Warehouse</th>
                  <th className="py-2.5 px-3 font-medium">Version</th>
                  <th className="py-2.5 px-3 font-medium">Phys / Dmg / Good</th>
                  <th className="py-2.5 px-3 font-medium">Discrepancy Summary</th>
                  <th className="py-2.5 px-3 font-medium">Status</th>
                  <th className="py-2.5 px-3 font-medium">Updated</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((c) => {
                  const selected = c.case_id === selectedCaseId;
                  const r = c.reconciliation;
                  return (
                    <tr
                      key={c.case_id}
                      onClick={() => void handleSelectCase(c.case_id)}
                      className={`border-b border-[#e6ecf2] cursor-pointer transition-colors ${
                        selected ? "bg-[#eaf3f4]" : "hover:bg-[#f8fafc]"
                      }`}
                    >
                      <td className="py-2.5 px-3 font-mono font-semibold text-[#0b192c]">
                        {c.case_id}
                      </td>
                      <td className="py-2.5 px-3 font-mono">
                        <div>
                          PO #{c.po_snapshot.po_number} / {c.asn_id}
                        </div>
                        <div className="font-sans text-[11px] text-[#4b5d73] truncate max-w-[240px]">
                          {c.po_snapshot.sku_name}
                        </div>
                      </td>
                      <td className="py-2.5 px-3 font-mono">{c.warehouse_id}</td>
                      <td className="py-2.5 px-3 font-mono">v{c.case_version}</td>
                      <td className="py-2.5 px-3 font-mono">
                        {r
                          ? `${r.physical_qty} / ${r.damaged_qty} / ${r.good_qty}`
                          : "—"}
                      </td>
                      <td className="py-2.5 px-3 text-[#334155]">
                        {r
                          ? `PO-ASN: ${r.po_asn_variance}, ASN-Phys: ${r.asn_receipt_discrepancy}, Dmg: ${r.damaged_qty}`
                          : "Awaiting observation"}
                      </td>
                      <td className="py-2.5 px-3">
                        <CaseStatusBadge status={c.status} />
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px] text-[#4b5d73]">
                        {c.updated_at
                          ? new Date(c.updated_at).toLocaleString()
                          : c.created_at
                          ? new Date(c.created_at).toLocaleString()
                          : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Selected Case Detailed Review */}
      {loadingDetail ? (
        <div className="bg-white border border-[#d8e0e8] rounded-lg p-6 flex items-center gap-2 text-xs text-[#4b5d73]">
          <Loader2 className="h-4 w-4 animate-spin text-[#1e6f78]" />
          <span>Loading full case details, evidence, and audit events...</span>
        </div>
      ) : selectedDetail ? (
        <CaseReviewPanel
          detail={selectedDetail}
          getIdToken={getIdToken}
          onCaseUpdated={() => loadDashboard(selectedDetail.case.case_id)}
        />
      ) : null}
    </div>
  );
}

export default function SupervisorPage() {
  return (
    <ProtectedRoute allowedRoles={["SUPERVISOR"]}>
      <SupervisorDashboardContent />
    </ProtectedRoute>
  );
}
