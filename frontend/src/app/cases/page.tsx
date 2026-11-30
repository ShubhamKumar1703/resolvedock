"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileSearch,
  Loader2,
  RefreshCw,
  Search,
} from "lucide-react";
import { EvidenceGallery } from "@/components/evidence/EvidenceGallery";
import { ProtectedRoute } from "@/components/shared/ProtectedRoute";
import { AuditEventBadge, CaseStatusBadge } from "@/components/shared/StatusBadge";
import {
  fetchCaseAuditEvents,
  fetchCaseDetail,
  listReceivingCases,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type {
  AuditEvent,
  CaseDetailResponse,
  ReceivingCase,
} from "@/types/receiving";

function CasesAuditContent() {
  const { profile, getIdToken } = useAuth();
  const searchParams = useSearchParams();
  const initialCaseParam = searchParams.get("caseId");

  const [cases, setCases] = useState<ReceivingCase[]>([]);
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(
    initialCaseParam
  );
  const [caseDetail, setCaseDetail] = useState<CaseDetailResponse | null>(null);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadCaseById = useCallback(
    async (caseId: string) => {
      setSelectedCaseId(caseId);
      setLoadingDetail(true);
      setError(null);
      try {
        const [detail, events] = await Promise.all([
          fetchCaseDetail(caseId, getIdToken),
          fetchCaseAuditEvents(caseId, getIdToken),
        ]);
        setCaseDetail(detail);
        setAuditEvents(events);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load case audit trail."
        );
      } finally {
        setLoadingDetail(false);
      }
    },
    [getIdToken]
  );

  const loadCases = useCallback(
    async (preferredId?: string | null) => {
      setLoadingList(true);
      setError(null);
      try {
        const list = await listReceivingCases(getIdToken);
        const sorted = [...list].sort((a, b) =>
          (b.updated_at || "").localeCompare(a.updated_at || "")
        );
        setCases(sorted);

        const targetId =
          preferredId && sorted.some((c) => c.case_id === preferredId)
            ? preferredId
            : sorted[0]?.case_id ?? null;

        if (targetId) {
          await loadCaseById(targetId);
        } else {
          setSelectedCaseId(null);
          setCaseDetail(null);
          setAuditEvents([]);
        }
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load receiving cases."
        );
      } finally {
        setLoadingList(false);
      }
    },
    [getIdToken, loadCaseById]
  );

  useEffect(() => {
    void loadCases(initialCaseParam);
  }, [initialCaseParam, loadCases]);

  const filteredCases = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    if (!q) return cases;
    return cases.filter(
      (c) =>
        c.case_id.toLowerCase().includes(q) ||
        c.po_snapshot.po_number.toLowerCase().includes(q) ||
        c.asn_id.toLowerCase().includes(q) ||
        c.status.toLowerCase().includes(q)
    );
  }, [cases, searchTerm]);

  return (
    <div className="space-y-5">
      {/* Header */}
      <section className="bg-[#0b192c] text-white rounded-lg p-5 border border-[#1b3557] flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-mono uppercase tracking-wider text-[#6fd3dc]">
            <FileSearch className="h-4 w-4" />
            <span>Cases &amp; Append-Only Application Audit Trail ({profile?.role})</span>
          </div>
          <h1 className="text-xl font-semibold mt-0.5">
            Receiving Case Directory &amp; Event Timeline
          </h1>
          <p className="text-xs text-slate-300 mt-1">
            Trace initial count &rarr; corrected count &rarr; damage photo upload &rarr;
            version-bound approval &rarr; atomic inventory commit.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadCases(selectedCaseId)}
          disabled={loadingList}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md bg-[#132843] hover:bg-[#1e6f78] border border-[#24436b] text-xs font-medium text-white disabled:opacity-60 cursor-pointer"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loadingList ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </section>

      {error && (
        <div className="flex items-start gap-2 p-3 rounded-md bg-red-50 border border-red-200 text-red-800 text-xs">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Search + Cases Table */}
      <section className="bg-white border border-[#d8e0e8] rounded-lg overflow-hidden">
        <div className="px-5 py-3 border-b border-[#e6ecf2] flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-[#0b192c]">
            Receiving Cases ({filteredCases.length})
          </h2>
          <div className="relative w-full sm:w-72">
            <Search className="h-3.5 w-3.5 text-[#4b5d73] absolute left-2.5 top-2.5" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Filter by Case ID, PO #, ASN, or status..."
              className="w-full pl-8 pr-3 py-1.5 rounded-md border border-[#d8e0e8] text-xs text-[#0b192c]"
            />
          </div>
        </div>

        {loadingList ? (
          <div className="p-6 flex items-center gap-2 text-xs text-[#4b5d73]">
            <Loader2 className="h-4 w-4 animate-spin text-[#1e6f78]" />
            <span>Loading receiving cases...</span>
          </div>
        ) : filteredCases.length === 0 ? (
          <div className="p-6 text-xs text-[#4b5d73]">
            No matching receiving cases found.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="bg-[#f4f6f8] border-b border-[#d8e0e8] text-[#4b5d73]">
                  <th className="py-2.5 px-3 font-medium">Case ID</th>
                  <th className="py-2.5 px-3 font-medium">PO Number</th>
                  <th className="py-2.5 px-3 font-medium">ASN</th>
                  <th className="py-2.5 px-3 font-medium">Warehouse</th>
                  <th className="py-2.5 px-3 font-medium">Version</th>
                  <th className="py-2.5 px-3 font-medium">Status</th>
                  <th className="py-2.5 px-3 font-medium">Commit Status</th>
                  <th className="py-2.5 px-3 font-medium">Last Activity</th>
                </tr>
              </thead>
              <tbody>
                {filteredCases.map((c) => {
                  const selected = c.case_id === selectedCaseId;
                  return (
                    <tr
                      key={c.case_id}
                      onClick={() => void loadCaseById(c.case_id)}
                      className={`border-b border-[#e6ecf2] cursor-pointer ${
                        selected ? "bg-[#eaf3f4]" : "hover:bg-[#f8fafc]"
                      }`}
                    >
                      <td className="py-2.5 px-3 font-mono font-semibold text-[#0b192c]">
                        {c.case_id}
                      </td>
                      <td className="py-2.5 px-3 font-mono">
                        PO #{c.po_snapshot.po_number}
                      </td>
                      <td className="py-2.5 px-3 font-mono">{c.asn_id}</td>
                      <td className="py-2.5 px-3 font-mono">{c.warehouse_id}</td>
                      <td className="py-2.5 px-3 font-mono">v{c.case_version}</td>
                      <td className="py-2.5 px-3">
                        <CaseStatusBadge status={c.status} />
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px]">
                        {c.commit_receipt_id ? (
                          <span className="text-emerald-800">
                            {c.commit_receipt_id}
                          </span>
                        ) : (
                          <span className="text-[#4b5d73]">Not committed</span>
                        )}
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

      {/* Selected Case Chronological Audit Timeline */}
      {loadingDetail ? (
        <div className="bg-white border border-[#d8e0e8] rounded-lg p-6 flex items-center gap-2 text-xs text-[#4b5d73]">
          <Loader2 className="h-4 w-4 animate-spin text-[#1e6f78]" />
          <span>Loading chronological audit events...</span>
        </div>
      ) : caseDetail ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <section className="lg:col-span-7 bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
            <div className="border-b border-[#e6ecf2] pb-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-[#0b192c]">
                  Audit Timeline &mdash; {caseDetail.case.case_id} ({auditEvents.length}{" "}
                  events)
                </h2>
                <CaseStatusBadge status={caseDetail.case.status} />
              </div>
              <p className="text-[11px] text-[#4b5d73] mt-0.5">
                Append-only application audit trail ordered chronologically by case
                version and timestamp.
              </p>
            </div>

            <ol className="space-y-3 text-xs">
              {auditEvents.map((ev) => (
                <li
                  key={ev.event_id}
                  className="p-3 rounded-md border border-[#d8e0e8] bg-[#f8fafc] space-y-1.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <AuditEventBadge eventType={ev.event_type} />
                      <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-white border border-[#d8e0e8]">
                        v{ev.case_version}
                      </span>
                    </div>
                    <span className="font-mono text-[11px] text-[#4b5d73]">
                      {ev.timestamp
                        ? new Date(ev.timestamp).toLocaleString()
                        : "Pending"}
                    </span>
                  </div>

                  <div className="text-[11px] text-[#334155]">
                    Actor: <span className="font-mono text-[#0b192c]">{ev.actor_uid}</span>{" "}
                    ({ev.actor_role}) &middot; Event ID:{" "}
                    <span className="font-mono">{ev.event_id}</span>
                  </div>

                  {Object.keys(ev.source_references).length > 0 && (
                    <div className="text-[11px] font-mono text-[#4b5d73] bg-white border border-[#e2e8f0] rounded p-2 break-all">
                      source_references: {JSON.stringify(ev.source_references)}
                    </div>
                  )}

                  {Object.keys(ev.transaction_references).length > 0 && (
                    <div className="text-[11px] font-mono text-emerald-900 bg-emerald-50 border border-emerald-200 rounded p-2 break-all">
                      transaction_references:{" "}
                      {JSON.stringify(ev.transaction_references)}
                    </div>
                  )}

                  {Object.keys(ev.details).length > 0 && (
                    <div className="text-[11px] font-mono text-[#4b5d73] break-all">
                      details: {JSON.stringify(ev.details)}
                    </div>
                  )}
                </li>
              ))}
            </ol>
          </section>

          <div className="lg:col-span-5 space-y-5">
            {caseDetail.commit_receipt && (
              <section className="bg-emerald-50 border border-emerald-300 rounded-lg p-5 space-y-2 text-xs">
                <div className="flex items-center gap-2 font-semibold text-emerald-900 text-sm">
                  <CheckCircle2 className="h-4 w-4 text-emerald-700" />
                  <span>Committed Inventory Receipt</span>
                </div>
                <div className="font-mono text-[11px] space-y-1 text-emerald-950">
                  <div>
                    Receipt ID: <strong>{caseDetail.commit_receipt.commit_receipt_id}</strong>
                  </div>
                  <div>
                    Version / Approval: v{caseDetail.commit_receipt.case_version} &middot;{" "}
                    {caseDetail.commit_receipt.approval_id}
                  </div>
                  <div>
                    Deltas: +{caseDetail.commit_receipt.available_delta} AVAILABLE, +
                    {caseDetail.commit_receipt.quality_hold_delta} QUALITY_HOLD,{" "}
                    {caseDetail.commit_receipt.missing_delta} MISSING
                  </div>
                  <div>
                    Movements: {caseDetail.commit_receipt.movement_ids.join(", ")}
                  </div>
                </div>
              </section>
            )}

            <section className="bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
              <h2 className="text-sm font-semibold text-[#0b192c] border-b border-[#e6ecf2] pb-2">
                Evidence Artifacts ({caseDetail.evidence.length})
              </h2>
              <EvidenceGallery
                caseId={caseDetail.case.case_id}
                evidence={caseDetail.evidence}
                getIdToken={getIdToken}
              />
            </section>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function CasesPage() {
  return (
    <ProtectedRoute allowedRoles={["OPERATOR", "SUPERVISOR"]}>
      <Suspense
        fallback={
          <div className="bg-white border border-[#d8e0e8] rounded-lg p-6 text-xs text-[#4b5d73]">
            Loading cases...
          </div>
        }
      >
        <CasesAuditContent />
      </Suspense>
    </ProtectedRoute>
  );
}
