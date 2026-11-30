"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Loader2,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { EvidenceGallery } from "@/components/evidence/EvidenceGallery";
import { AuditEventBadge, CaseStatusBadge } from "@/components/shared/StatusBadge";
import {
  ApiError,
  commitCaseInventory,
  fetchCommitReceipt,
  submitSupervisorApproval,
  type TokenProvider,
} from "@/lib/api";
import type {
  ApprovalDecision,
  CaseDetailResponse,
  CommitReceipt,
  SupervisorApproval,
} from "@/types/receiving";

interface CaseReviewPanelProps {
  detail: CaseDetailResponse;
  getIdToken: TokenProvider;
  onCaseUpdated: () => Promise<void>;
}

export function CaseReviewPanel({
  detail,
  getIdToken,
  onCaseUpdated,
}: CaseReviewPanelProps) {
  const { case: c, observations, approvals, evidence, audit_events, commit_receipt } =
    detail;

  const [decisionReason, setDecisionReason] = useState("");
  const [pendingDecision, setPendingDecision] =
    useState<ApprovalDecision | null>(null);
  const [submittingApproval, setSubmittingApproval] = useState(false);

  const [confirmingCommit, setConfirmingCommit] = useState(false);
  const [submittingCommit, setSubmittingCommit] = useState(false);
  const [activeIdempotencyKey, setActiveIdempotencyKey] = useState<string | null>(
    null
  );
  const [actionError, setActionError] = useState<string | null>(null);
  const [staleWarning, setStaleWarning] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const rec = c.reconciliation;

  const currentVersionApproval: SupervisorApproval | null = useMemo(() => {
    const matching = approvals.filter(
      (a) => a.case_version === c.case_version && a.decision === "APPROVED"
    );
    return matching.length > 0 ? matching[matching.length - 1] : null;
  }, [approvals, c.case_version]);

  useEffect(() => {
    if (currentVersionApproval) {
      setActiveIdempotencyKey(
        `commit-${c.case_id}-v${c.case_version}-${currentVersionApproval.approval_id}`
      );
    } else {
      setActiveIdempotencyKey(null);
    }
  }, [c.case_id, c.case_version, currentVersionApproval]);

  useEffect(() => {
    setDecisionReason("");
    setPendingDecision(null);
    setConfirmingCommit(false);
    setActionError(null);
    setStaleWarning(null);
    setActionSuccess(null);
  }, [c.case_id]);

  useEffect(() => {
    setPendingDecision(null);
    setConfirmingCommit(false);
    setActionError(null);
    setActionSuccess(null);
  }, [c.case_id, c.case_version]);

  const handleConfirmApproval = async () => {
    if (!pendingDecision) return;
    setSubmittingApproval(true);
    setActionError(null);
    setStaleWarning(null);
    setActionSuccess(null);

    try {
      const saved = await submitSupervisorApproval(
        c.case_id,
        {
          case_version: c.case_version,
          decision: pendingDecision,
          reason: decisionReason.trim() || undefined,
        },
        getIdToken
      );
      setPendingDecision(null);
      setDecisionReason("");
      setActionSuccess(
        `Recorded ${saved.decision} (${saved.approval_id}) bound to case version v${saved.case_version}.`
      );
      await onCaseUpdated();
    } catch (err) {
      if (
        err instanceof ApiError &&
        (err.status === 409 ||
          err.errorCode === "CASE_VERSION_MISMATCH" ||
          err.errorCode === "STALE_APPROVAL")
      ) {
        setPendingDecision(null);
        await onCaseUpdated();
        setStaleWarning(
          `${err.message} Case refreshed — please review the updated case version before approving.`
        );
      } else {
        setActionError(
          err instanceof Error ? err.message : "Failed to record supervisor decision."
        );
      }
    } finally {
      setSubmittingApproval(false);
    }
  };

  const handleConfirmCommit = async () => {
    if (!currentVersionApproval) return;
    const idemKey =
      activeIdempotencyKey ||
      `commit-${c.case_id}-v${c.case_version}-${currentVersionApproval.approval_id}`;
    setActiveIdempotencyKey(idemKey);

    setSubmittingCommit(true);
    setActionError(null);
    setStaleWarning(null);
    setActionSuccess(null);

    try {
      const receipt: CommitReceipt = await commitCaseInventory(
        c.case_id,
        {
          case_version: c.case_version,
          approval_id: currentVersionApproval.approval_id,
          idempotency_key: idemKey,
        },
        getIdToken
      );
      setConfirmingCommit(false);
      setActionSuccess(
        `COMMIT SUCCESSFUL — Receipt ${receipt.commit_receipt_id} (+${receipt.available_delta} AVAILABLE, +${receipt.quality_hold_delta} QUALITY_HOLD, ${receipt.missing_delta} MISSING).`
      );
      await onCaseUpdated();
    } catch (err) {
      // If a timeout or network error occurred, check if the receipt was already persisted
      if (!(err instanceof ApiError)) {
        try {
          const existingReceipt = await fetchCommitReceipt(c.case_id, getIdToken);
          setConfirmingCommit(false);
          setActionSuccess(
            `Confirmed existing commit receipt ${existingReceipt.commit_receipt_id} after retry check.`
          );
          await onCaseUpdated();
          return;
        } catch {
          // Receipt not committed yet; keep same idempotency key for safe retry
        }
      }

      if (
        err instanceof ApiError &&
        (err.status === 409 ||
          err.errorCode === "CASE_VERSION_MISMATCH" ||
          err.errorCode === "STALE_APPROVAL")
      ) {
        setConfirmingCommit(false);
        await onCaseUpdated();
        setStaleWarning(
          `${err.message} Case refreshed — stale approval cannot commit updated quantities.`
        );
      } else {
        setActionError(
          err instanceof Error
            ? `${err.message} You may retry safely using the same idempotency key (${idemKey}).`
            : "Inventory commit failed. Retry safely with the same idempotency key."
        );
      }
    } finally {
      setSubmittingCommit(false);
    }
  };

  const canReview =
    c.status !== "COMMITTED" &&
    observations.length > 0 &&
    rec !== null;

  const canCommit =
    c.status === "APPROVED" &&
    currentVersionApproval !== null &&
    commit_receipt === null;

  return (
    <div className="space-y-5">
      {/* Case Header */}
      <div className="bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#e6ecf2] pb-3">
          <div>
            <div className="text-xs font-mono text-[#1e6f78]">
              SUPERVISOR EXCEPTION REVIEW
            </div>
            <h2 className="text-lg font-semibold text-[#0b192c]">
              {c.case_id} &mdash; PO #{c.po_snapshot.po_number} ({c.po_snapshot.sku})
            </h2>
            <p className="text-xs text-[#4b5d73] mt-0.5">
              Warehouse <span className="font-mono">{c.warehouse_id}</span> &middot;
              Supplier: {c.po_snapshot.supplier_name} &middot; Challan:{" "}
              <span className="font-mono">{c.asn_snapshot.challan_number}</span> (
              {c.asn_snapshot.carrier_name}, {c.asn_snapshot.vehicle_number})
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-mono px-2 py-1 rounded bg-[#f4f6f8] border border-[#d8e0e8] text-[#0b192c]">
              case_version: v{c.case_version}
            </span>
            <CaseStatusBadge status={c.status} />
          </div>
        </div>

        {staleWarning && (
          <div
            role="alert"
            className="flex items-start gap-2.5 p-3 rounded-md bg-amber-50 border border-amber-300 text-amber-950 text-xs"
          >
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
            <div>
              <div className="font-semibold">Case Version Changed (Stale Review)</div>
              <div className="mt-0.5">{staleWarning}</div>
            </div>
          </div>
        )}

        {actionError && (
          <div
            role="alert"
            className="flex items-start gap-2.5 p-3 rounded-md bg-red-50 border border-red-200 text-red-800 text-xs"
          >
            <XCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{actionError}</span>
          </div>
        )}

        {actionSuccess && (
          <div className="flex items-start gap-2.5 p-3 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs">
            <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-700" />
            <span>{actionSuccess}</span>
          </div>
        )}

        {/* A. Three-Source Document Comparison */}
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#4b5d73]">
            A. Source Document Comparison ({c.unit})
          </h3>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
            <div className="p-3 rounded bg-[#f4f6f8] border border-[#e6ecf2]">
              <div className="text-[#4b5d73]">PO #{c.po_snapshot.po_number} Ordered</div>
              <div className="text-xl font-mono font-semibold text-[#0b192c] mt-0.5">
                {c.po_snapshot.ordered_qty}
              </div>
            </div>
            <div className="p-3 rounded bg-[#f4f6f8] border border-[#e6ecf2]">
              <div className="text-[#4b5d73]">ASN ({c.asn_id}) Declared</div>
              <div className="text-xl font-mono font-semibold text-[#0b192c] mt-0.5">
                {c.asn_snapshot.declared_qty}
              </div>
            </div>
            <div className="p-3 rounded bg-[#f4f6f8] border border-[#e6ecf2]">
              <div className="text-[#4b5d73]">Physical Received</div>
              <div className="text-xl font-mono font-semibold text-[#0b192c] mt-0.5">
                {rec ? rec.physical_qty : "—"}
              </div>
            </div>
            <div className="p-3 rounded bg-amber-50 border border-amber-200">
              <div className="text-amber-800">Damaged</div>
              <div className="text-xl font-mono font-semibold text-amber-900 mt-0.5">
                {rec ? rec.damaged_qty : "—"}
              </div>
            </div>
            <div className="p-3 rounded bg-emerald-50 border border-emerald-200">
              <div className="text-emerald-800">Good Condition</div>
              <div className="text-xl font-mono font-semibold text-emerald-900 mt-0.5">
                {rec ? rec.good_qty : "—"}
              </div>
            </div>
          </div>

          {rec && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs pt-1">
              <div className="p-3 rounded border border-[#d8e0e8] bg-[#f8fafc]">
                <div className="font-semibold text-[#0b192c]">
                  1. PO vs ASN Variance: {rec.po_asn_variance} {c.unit}
                </div>
                <div className="text-[#4b5d73] font-mono text-[11px] mt-0.5">
                  {rec.po_asn_discrepancy_type}
                </div>
                <div className="text-[#4b5d73] mt-1">
                  {c.po_snapshot.ordered_qty} ordered &minus; {c.asn_snapshot.declared_qty} ASN declared. Separate document investigation item.
                </div>
              </div>
              <div className="p-3 rounded border border-[#d8e0e8] bg-[#f8fafc]">
                <div className="font-semibold text-[#0b192c]">
                  2. ASN vs Physical Discrepancy: {rec.asn_receipt_discrepancy} {c.unit}
                </div>
                <div className="text-[#4b5d73] font-mono text-[11px] mt-0.5">
                  {rec.asn_receipt_discrepancy_type}
                </div>
                <div className="text-[#4b5d73] mt-1">
                  {c.asn_snapshot.declared_qty} ASN declared &minus; {rec.physical_qty} physical. Not booked as missing inventory.
                </div>
              </div>
              <div className="p-3 rounded border border-amber-200 bg-amber-50/60">
                <div className="font-semibold text-amber-950">
                  3. Physical Damage: {rec.damaged_qty} {c.unit}
                </div>
                <div className="text-amber-800 font-mono text-[11px] mt-0.5">
                  {rec.damage_condition_type}
                </div>
                <div className="text-amber-900 mt-1">
                  Routed to QUALITY_HOLD. Liability is not concluded automatically; photos are supporting evidence only.
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* B. Observation History & C. Photo Evidence */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <section className="lg:col-span-6 bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
          <h3 className="text-sm font-semibold text-[#0b192c] border-b border-[#e6ecf2] pb-2">
            B. Append-Only Observation History ({observations.length})
          </h3>

          {observations.length === 0 ? (
            <div className="text-xs text-[#4b5d73]">
              No operator observations submitted yet.
            </div>
          ) : (
            <ol className="space-y-2.5 text-xs">
              {observations.map((obs) => (
                <li
                  key={obs.observation_id}
                  className={`p-3 rounded border ${
                    obs.is_correction
                      ? "bg-amber-50/40 border-amber-200"
                      : "bg-[#f8fafc] border-[#d8e0e8]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-semibold text-[#0b192c]">
                        #{obs.sequence_number} &middot; {obs.observation_id}
                      </span>
                      <span className="font-mono text-[11px] px-1.5 py-0.5 rounded bg-white border border-[#d8e0e8]">
                        v{obs.case_version}
                      </span>
                      {obs.is_correction && (
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-amber-100 border border-amber-300 text-amber-900 font-semibold">
                          CORRECTION
                        </span>
                      )}
                    </div>
                    <span className="font-mono text-[11px] text-[#4b5d73]">
                      {obs.source}
                    </span>
                  </div>

                  <div className="mt-1.5 text-sm font-mono font-semibold text-[#0b192c]">
                    Physical: {obs.physical_qty} &middot; Damaged: {obs.damaged_qty} &middot; Good:{" "}
                    {obs.physical_qty - obs.damaged_qty}
                  </div>

                  {obs.supersedes_observation_id && (
                    <div className="text-[11px] text-amber-900 mt-1">
                      Supersedes observation:{" "}
                      <span className="font-mono">{obs.supersedes_observation_id}</span>
                    </div>
                  )}

                  {obs.transcript_excerpt && (
                    <div className="mt-1.5 p-2 rounded bg-white border border-[#e2e8f0] italic text-[#334155]">
                      &ldquo;{obs.transcript_excerpt}&rdquo;
                    </div>
                  )}

                  {obs.notes && (
                    <div className="text-[#4b5d73] mt-1">Note: {obs.notes}</div>
                  )}

                  <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#4b5d73]">
                    <span>
                      Actor: <span className="font-mono">{obs.actor_uid}</span> ({obs.actor_role})
                    </span>
                    <span>
                      Time:{" "}
                      <span className="font-mono">
                        {obs.created_at
                          ? new Date(obs.created_at).toLocaleString()
                          : "Pending"}
                      </span>
                    </span>
                    {obs.evidence_ids.length > 0 && (
                      <span>
                        Evidence:{" "}
                        <span className="font-mono text-[#0b192c]">
                          {obs.evidence_ids.join(", ")}
                        </span>
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          )}
        </section>

        <section className="lg:col-span-6 bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
          <h3 className="text-sm font-semibold text-[#0b192c] border-b border-[#e6ecf2] pb-2">
            C. Private GCS Photo Evidence ({evidence.length})
          </h3>
          <EvidenceGallery
            caseId={c.case_id}
            evidence={evidence}
            getIdToken={getIdToken}
          />
        </section>
      </div>

      {/* D. Proposed Movements, E. Version-Bound Approval & F. Transactional Inventory Commit */}
      <section className="bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e6ecf2] pb-2">
          <h3 className="text-sm font-semibold text-[#0b192c]">
            D. Reconciliation Movements, Supervisor Approval &amp; Atomic Commit
          </h3>
          <span className="text-xs font-mono text-[#4b5d73]">
            Bound to case_version v{c.case_version}
          </span>
        </div>

        {rec && (
          <div className="p-3.5 rounded-md bg-[#f8fafc] border border-[#d8e0e8] space-y-2 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-[#0b192c]">
                {commit_receipt
                  ? "Committed Inventory Movements"
                  : "Proposed Inventory Movements (Not Committed Yet)"}
              </span>
              <span className="font-mono text-[11px] text-[#4b5d73]">
                Ordered {rec.ordered_qty} &rarr; ASN {rec.asn_declared_qty} &rarr; Physical{" "}
                {rec.physical_qty} &minus; Damaged {rec.damaged_qty} = Good {rec.good_qty}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-3 font-mono">
              <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-900">
                <div className="text-[11px]">AVAILABLE</div>
                <div className="text-base font-semibold">
                  +{rec.inventory_proposal.available_qty}
                </div>
              </div>
              <div className="p-2.5 rounded bg-amber-50 border border-amber-200 text-amber-900">
                <div className="text-[11px]">QUALITY_HOLD</div>
                <div className="text-base font-semibold">
                  +{rec.inventory_proposal.quality_hold_qty}
                </div>
              </div>
              <div className="p-2.5 rounded bg-slate-100 border border-slate-300 text-slate-800">
                <div className="text-[11px]">MISSING</div>
                <div className="text-base font-semibold">
                  {rec.inventory_proposal.missing_qty}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Committed Receipt Display */}
        {commit_receipt && (
          <div className="p-4 rounded-md bg-emerald-50 border border-emerald-300 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-emerald-900 font-semibold text-sm">
                <CheckCircle2 className="h-5 w-5 text-emerald-700" />
                <span>COMMIT SUCCESSFUL</span>
              </div>
              <Link
                href={`/cases?caseId=${encodeURIComponent(c.case_id)}`}
                className="text-xs font-medium text-[#165a62] underline"
              >
                View full audit timeline &rarr;
              </Link>
            </div>
            <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5 font-mono text-[11px]">
              <div className="p-2 rounded bg-white border border-emerald-200">
                <dt className="text-[#4b5d73]">Commit Receipt ID</dt>
                <dd className="font-semibold text-[#0b192c] break-all">
                  {commit_receipt.commit_receipt_id}
                </dd>
              </div>
              <div className="p-2 rounded bg-white border border-emerald-200">
                <dt className="text-[#4b5d73]">Case Version / Approval ID</dt>
                <dd className="font-semibold text-[#0b192c]">
                  v{commit_receipt.case_version} &middot; {commit_receipt.approval_id}
                </dd>
              </div>
              <div className="p-2 rounded bg-white border border-emerald-200">
                <dt className="text-[#4b5d73]">Commit Timestamp</dt>
                <dd className="font-semibold text-[#0b192c]">
                  {commit_receipt.committed_at
                    ? new Date(commit_receipt.committed_at).toLocaleString()
                    : "Committed"}
                </dd>
              </div>
              <div className="p-2 rounded bg-white border border-emerald-200">
                <dt className="text-[#4b5d73]">Deltas Applied</dt>
                <dd className="font-semibold text-emerald-900">
                  +{commit_receipt.available_delta} AVAIL / +{commit_receipt.quality_hold_delta}{" "}
                  HOLD / {commit_receipt.missing_delta} MISSING
                </dd>
              </div>
              <div className="p-2 rounded bg-white border border-emerald-200">
                <dt className="text-[#4b5d73]">Balance Before &rarr; After</dt>
                <dd className="font-semibold text-[#0b192c]">
                  ({commit_receipt.balance_before.available_qty}/
                  {commit_receipt.balance_before.quality_hold_qty}) &rarr; (
                  {commit_receipt.balance_after.available_qty}/
                  {commit_receipt.balance_after.quality_hold_qty})
                </dd>
              </div>
              <div className="p-2 rounded bg-white border border-emerald-200">
                <dt className="text-[#4b5d73]">Movement IDs</dt>
                <dd className="text-[#0b192c] break-all">
                  {commit_receipt.movement_ids.join(", ")}
                </dd>
              </div>
            </dl>
          </div>
        )}

        {/* Approval / Rejection Controls (Pre-Commit) */}
        {canReview && !commit_receipt && (
          <div className="space-y-3 pt-1">
            <div className="space-y-1.5">
              <label
                htmlFor="supervisor-decision-reason"
                className="block text-xs font-medium text-[#0b192c]"
              >
                Supervisor Review Note / Reason (recorded in approval &amp; audit trail)
              </label>
              <input
                id="supervisor-decision-reason"
                type="text"
                value={decisionReason}
                onChange={(e) => setDecisionReason(e.target.value)}
                placeholder="e.g. Verified physical carton count and damage photo evidence against supplier ASN"
                className="w-full px-3 py-2 rounded-md border border-[#d8e0e8] text-xs text-[#0b192c]"
              />
            </div>

            {!pendingDecision ? (
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  onClick={() => {
                    setActionSuccess(null);
                    setActionError(null);
                    setPendingDecision("APPROVED");
                  }}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-[#1e6f78] hover:bg-[#165a62] text-white text-xs font-medium cursor-pointer"
                >
                  <ShieldCheck className="h-4 w-4" />
                  <span>Approve Receiving Exception (v{c.case_version})</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setActionSuccess(null);
                    setActionError(null);
                    setPendingDecision("REJECTED");
                  }}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md border border-red-300 bg-red-50 hover:bg-red-100 text-red-800 text-xs font-medium cursor-pointer"
                >
                  <XCircle className="h-4 w-4" />
                  <span>Reject Receiving Exception (v{c.case_version})</span>
                </button>
              </div>
            ) : (
              <div className="p-4 rounded-md border border-[#1e6f78] bg-[#eaf3f4] space-y-3 text-xs">
                <div className="font-semibold text-[#0b192c]">
                  Confirm Supervisor Decision: {pendingDecision} (bound to case_version v
                  {c.case_version})
                </div>
                {rec && (
                  <div className="text-[#334155]">
                    {pendingDecision === "APPROVED"
                      ? `This authorizes committing +${rec.inventory_proposal.available_qty} AVAILABLE and +${rec.inventory_proposal.quality_hold_qty} QUALITY_HOLD (0 MISSING) for ${c.case_id} v${c.case_version}. Any subsequent observation change will invalidate this approval.`
                      : `This marks ${c.case_id} v${c.case_version} as REJECTED and blocks inventory commit.`}
                  </div>
                )}
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleConfirmApproval()}
                    disabled={submittingApproval}
                    className={`inline-flex items-center gap-1.5 px-4 py-2 rounded-md text-white text-xs font-medium disabled:opacity-60 cursor-pointer ${
                      pendingDecision === "APPROVED"
                        ? "bg-[#1e6f78] hover:bg-[#165a62]"
                        : "bg-red-600 hover:bg-red-700"
                    }`}
                  >
                    {submittingApproval && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    <span>Confirm {pendingDecision}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setPendingDecision(null)}
                    disabled={submittingApproval}
                    className="px-3 py-2 rounded-md border border-[#d8e0e8] bg-white text-xs text-[#0b192c] cursor-pointer"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Atomic Inventory Commit Controls */}
        {canCommit && rec && currentVersionApproval && (
          <div className="p-4 rounded-md border border-[#0b192c] bg-[#f4f6f8] space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-semibold text-[#0b192c] flex items-center gap-1.5">
                <ClipboardCheck className="h-4 w-4 text-[#1e6f78]" />
                <span>
                  Approved for Commit (Approval {currentVersionApproval.approval_id} &middot; v
                  {c.case_version})
                </span>
              </div>
              <span className="font-mono text-[11px] text-[#4b5d73]">
                Idempotency Key: {activeIdempotencyKey}
              </span>
            </div>

            {!confirmingCommit ? (
              <button
                type="button"
                onClick={() => {
                  setActionSuccess(null);
                  setActionError(null);
                  setConfirmingCommit(true);
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-md bg-[#0b192c] hover:bg-[#132843] text-white text-xs font-medium cursor-pointer"
              >
                <CheckCircle2 className="h-4 w-4 text-[#6fd3dc]" />
                <span>Commit Inventory Transaction</span>
              </button>
            ) : (
              <div className="p-3 rounded bg-white border border-[#d8e0e8] space-y-2.5">
                <div className="font-semibold text-[#0b192c]">
                  Confirm Atomic Firestore Ledger Commit
                </div>
                <div className="font-mono text-[11px] text-[#334155]">
                  Physical: {rec.physical_qty} | Damaged: {rec.damaged_qty} | Good:{" "}
                  {rec.good_qty} &rarr; Proposed: +{rec.inventory_proposal.available_qty}{" "}
                  AVAILABLE, +{rec.inventory_proposal.quality_hold_qty} QUALITY_HOLD, 0 MISSING
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleConfirmCommit()}
                    disabled={submittingCommit}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-medium disabled:opacity-60 cursor-pointer"
                  >
                    {submittingCommit && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    <span>
                      {submittingCommit ? "Committing..." : "Execute Inventory Commit"}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmingCommit(false)}
                    disabled={submittingCommit}
                    className="px-3 py-2 rounded-md border border-[#d8e0e8] text-xs text-[#0b192c] cursor-pointer"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Approval History */}
        {approvals.length > 0 && (
          <div className="space-y-1.5 pt-2">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#4b5d73]">
              Supervisor Approval History
            </div>
            <ul className="space-y-1.5 text-xs">
              {approvals.map((a) => {
                const isStale = a.case_version !== c.case_version;
                return (
                  <li
                    key={a.approval_id}
                    className="p-2.5 rounded border border-[#d8e0e8] bg-[#f8fafc] flex flex-wrap items-center justify-between gap-2"
                  >
                    <div>
                      <span className="font-mono font-semibold">{a.approval_id}</span>{" "}
                      &middot; <span className="font-mono">v{a.case_version}</span> &middot;{" "}
                      <span className="font-semibold">{a.decision}</span> by{" "}
                      <span className="font-mono">{a.supervisor_uid}</span>
                      {a.reason && <span className="text-[#4b5d73]"> &mdash; {a.reason}</span>}
                    </div>
                    <div className="flex items-center gap-2 font-mono text-[11px]">
                      {isStale && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-100 border border-amber-300 text-amber-900">
                          STALE (case is v{c.case_version})
                        </span>
                      )}
                      <span className="text-[#4b5d73]">
                        {a.created_at ? new Date(a.created_at).toLocaleString() : ""}
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </section>

      {/* Compact Audit Preview */}
      <section className="bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-2.5">
        <div className="flex items-center justify-between border-b border-[#e6ecf2] pb-2">
          <h3 className="text-sm font-semibold text-[#0b192c]">
            Append-Only Audit Trail ({audit_events.length} events)
          </h3>
          <Link
            href={`/cases?caseId=${encodeURIComponent(c.case_id)}`}
            className="text-xs font-medium text-[#1e6f78] hover:underline"
          >
            Open in Cases &amp; Audit view &rarr;
          </Link>
        </div>
        <div className="space-y-1.5 text-xs max-h-56 overflow-y-auto">
          {audit_events.map((ev) => (
            <div
              key={ev.event_id}
              className="p-2 rounded bg-[#f8fafc] border border-[#e6ecf2] flex flex-wrap items-center justify-between gap-2"
            >
              <div className="flex items-center gap-2">
                <AuditEventBadge eventType={ev.event_type} />
                <span className="font-mono text-[11px] text-[#0b192c]">
                  v{ev.case_version}
                </span>
                <span className="text-[#4b5d73]">
                  by <span className="font-mono">{ev.actor_uid}</span> ({ev.actor_role})
                </span>
              </div>
              <span className="font-mono text-[11px] text-[#4b5d73]">
                {ev.timestamp ? new Date(ev.timestamp).toLocaleString() : "Pending"}
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
