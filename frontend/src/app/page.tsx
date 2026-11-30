import Link from "next/link";
import { ArrowRight, ClipboardCheck, FileSearch, ShieldCheck } from "lucide-react";
import { BackendStatusCard } from "@/components/shared/BackendStatusCard";

const WORKSPACES = [
  {
    href: "/receiving",
    title: "Receiving Dock (Operator)",
    description:
      "Select a Purchase Order or demo scenario, stream Hinglish voice counts via Gemini Live, upload damage photo evidence, and submit structured observations.",
    phase: "Voice & Evidence",
    icon: ClipboardCheck,
  },
  {
    href: "/supervisor",
    title: "Supervisor Review",
    description:
      "Compare PO, ASN, and physical counts, inspect damage evidence, and execute version-bound approvals and idempotent inventory commits.",
    phase: "Approval & Commit",
    icon: ShieldCheck,
  },
  {
    href: "/cases",
    title: "Exception Cases & Audit Trail",
    description:
      "Inspect structured reconciliation breakdowns, observation versions, commit receipts, and append-only audit timelines.",
    phase: "History & Receipts",
    icon: FileSearch,
  },
];

export default function HomePage() {
  return (
    <div className="space-y-6">
      <section className="bg-[#0b192c] text-white rounded-lg p-6 border border-[#1b3557]">
        <div className="text-xs font-mono uppercase tracking-wider text-[#6fd3dc]">
          ResolveDock &middot; Live Operations
        </div>
        <h1 className="text-2xl font-semibold mt-1 tracking-tight">
          ResolveDock Operations Console
        </h1>
        <p className="text-sm text-slate-300 mt-2 max-w-3xl leading-relaxed">
          Evidence-to-Resolution orchestration for warehouse receiving exceptions.
          Connects Purchase Orders, Supplier ASNs, voice-captured physical counts,
          damage photo evidence, version-bound supervisor approvals, and atomic
          inventory commits.
        </p>
      </section>

      <BackendStatusCard />

      <section className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {WORKSPACES.map(({ href, title, description, phase, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className="group bg-white border border-[#d8e0e8] hover:border-[#1e6f78] rounded-lg p-5 flex flex-col justify-between transition-colors"
          >
            <div>
              <div className="flex items-center justify-between gap-2 mb-3">
                <div className="h-9 w-9 rounded-md bg-[#eaf3f4] text-[#165a62] flex items-center justify-center">
                  <Icon className="h-5 w-5" />
                </div>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#f4f6f8] border border-[#d8e0e8] text-[#4b5d73]">
                  {phase}
                </span>
              </div>
              <h2 className="text-base font-semibold text-[#0b192c] group-hover:text-[#165a62]">
                {title}
              </h2>
              <p className="text-xs text-[#4b5d73] mt-1.5 leading-relaxed">
                {description}
              </p>
            </div>
            <div className="mt-4 inline-flex items-center gap-1 text-xs font-medium text-[#1e6f78]">
              <span>Open workspace</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </div>
          </Link>
        ))}
      </section>
    </div>
  );
}
