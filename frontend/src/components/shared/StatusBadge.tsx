import type { CaseStatus } from "@/types/receiving";

const CASE_STATUS_STYLES: Record<CaseStatus, string> = {
  OPEN: "bg-slate-100 border-slate-300 text-slate-800",
  PENDING_REVIEW: "bg-amber-50 border-amber-300 text-amber-900",
  APPROVED: "bg-teal-50 border-teal-300 text-teal-900",
  REJECTED: "bg-red-50 border-red-300 text-red-900",
  COMMITTED: "bg-emerald-50 border-emerald-300 text-emerald-900",
};

export function CaseStatusBadge({ status }: { status: CaseStatus }) {
  const style = CASE_STATUS_STYLES[status] || CASE_STATUS_STYLES.OPEN;
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded border text-[11px] font-mono font-semibold whitespace-nowrap ${style}`}
    >
      {status}
    </span>
  );
}

const AUDIT_EVENT_STYLES: Record<string, string> = {
  CASE_CREATED: "bg-slate-100 border-slate-300 text-slate-800",
  OBSERVATION_ADDED: "bg-sky-50 border-sky-200 text-sky-900",
  OBSERVATION_CORRECTED: "bg-amber-50 border-amber-300 text-amber-900",
  CASE_VERSION_INCREMENTED: "bg-slate-50 border-slate-200 text-slate-700",
  EVIDENCE_UPLOADED: "bg-indigo-50 border-indigo-200 text-indigo-900",
  APPROVAL_GRANTED: "bg-teal-50 border-teal-300 text-teal-900",
  APPROVAL_REJECTED: "bg-red-50 border-red-300 text-red-900",
  INVENTORY_COMMITTED: "bg-emerald-50 border-emerald-300 text-emerald-900",
};

export function AuditEventBadge({ eventType }: { eventType: string }) {
  const style =
    AUDIT_EVENT_STYLES[eventType] ||
    "bg-slate-100 border-slate-300 text-slate-800";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded border text-[11px] font-mono font-semibold whitespace-nowrap ${style}`}
    >
      {eventType}
    </span>
  );
}
