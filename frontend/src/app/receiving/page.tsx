"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  Loader2,
  Mic,
  MicOff,
  PhoneOff,
  RefreshCw,
  Send,
  Upload,
  Volume2,
} from "lucide-react";
import { ProtectedRoute } from "@/components/shared/ProtectedRoute";
import { useGeminiLive } from "@/hooks/useGeminiLive";
import {
  ApiError,
  createReceivingCase,
  fetchCaseDetail,
  fetchEvidenceBlobUrl,
  fetchPurchaseOrder,
  listPurchaseOrders,
  listReceivingCases,
  submitObservation,
  uploadEvidencePhoto,
} from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  createEmptyCaseUiState,
  deriveManualQuantityInputs,
  shouldShowStickyVoiceBar,
  sortDemoPurchaseOrdersFirst,
} from "@/lib/liveSessionState";
import type {
  AddObservationResponse,
  CaseDetailResponse,
  EvidenceRecord,
  PurchaseOrder,
  PurchaseOrderWithASN,
  ReceivingCase,
} from "@/types/receiving";

const DEFAULT_PO_ID = "PO-7842";

function ReceivingDockContent() {
  const { profile, getIdToken } = useAuth();

  const [purchaseOrders, setPurchaseOrders] = useState<PurchaseOrder[]>([]);
  const [selectedPoId, setSelectedPoId] = useState<string>(DEFAULT_PO_ID);
  const [poData, setPoData] = useState<PurchaseOrderWithASN | null>(null);
  const [allCases, setAllCases] = useState<ReceivingCase[]>([]);
  const [cases, setCases] = useState<ReceivingCase[]>([]);
  const [activeCaseDetail, setActiveCaseDetail] =
    useState<CaseDetailResponse | null>(null);
  const [loadingInit, setLoadingInit] = useState(true);
  const [creatingCase, setCreatingCase] = useState(false);
  const [pageError, setPageError] = useState<string | null>(null);

  // Voice settings & text turn fallback
  const [pushToTalk, setPushToTalk] = useState(false);
  const [voiceTextInput, setVoiceTextInput] = useState("");

  // Manual observation confirmation fallback
  const [manualPhysical, setManualPhysical] = useState("");
  const [manualDamaged, setManualDamaged] = useState("");
  const [manualNotes, setManualNotes] = useState("");
  const [submittingManual, setSubmittingManual] = useState(false);
  const [manualStatus, setManualStatus] = useState<string | null>(null);
  const [manualError, setManualError] = useState<string | null>(null);

  // Damage photo evidence state (strictly separates local preview vs persisted GCS)
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [localPreviewUrl, setLocalPreviewUrl] = useState<string | null>(null);
  const [photoCaption, setPhotoCaption] = useState("");
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const [photoSuccess, setPhotoSuccess] = useState<string | null>(null);
  const [evidenceBlobUrls, setEvidenceBlobUrls] = useState<
    Record<string, string>
  >({});
  const [caseOrigin, setCaseOrigin] = useState<
    "resumed" | "created" | "selected" | null
  >(null);
  const blobUrlsRef = useRef<Record<string, string>>({});
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const localPreviewUrlRef = useRef<string | null>(null);

  const activeCase = activeCaseDetail?.case ?? null;

  const resetCaseScopedUi = useCallback(() => {
    if (localPreviewUrlRef.current) {
      URL.revokeObjectURL(localPreviewUrlRef.current);
      localPreviewUrlRef.current = null;
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
    const clean = createEmptyCaseUiState();
    setSelectedFile(clean.selectedFile);
    setLocalPreviewUrl(clean.localPreviewUrl);
    setPhotoCaption(clean.photoCaption);
    setPhotoError(clean.photoError);
    setPhotoSuccess(clean.photoSuccess);
    setVoiceTextInput(clean.voiceTextInput);
    setManualNotes(clean.manualNotes);
    setManualError(clean.manualError);
    setManualStatus(clean.manualStatus);
  }, []);

  const refreshCase = useCallback(
    async (caseId: string) => {
      const detail = await fetchCaseDetail(caseId, getIdToken);
      setActiveCaseDetail(detail);
      const nextInputs = deriveManualQuantityInputs(
        detail.case.latest_physical_qty,
        detail.case.latest_damaged_qty
      );
      setManualPhysical(nextInputs.physical);
      setManualDamaged(nextInputs.damaged);
    },
    [getIdToken]
  );

  const handleVoiceObservationSaved = useCallback(
    (saved: AddObservationResponse) => {
      void refreshCase(saved.case.case_id);
      setManualStatus(
        `Voice observation saved (v${saved.case.case_version}): ${saved.observation.physical_qty} physical, ${saved.observation.damaged_qty} damaged, ${saved.reconciliation.good_qty} good.`
      );
    },
    [refreshCase]
  );

  const live = useGeminiLive({
    caseId: activeCase?.case_id ?? null,
    getIdToken,
    pushToTalk,
    onObservationSaved: handleVoiceObservationSaved,
  });

  // Load available POs/scenarios and existing cases on mount
  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoadingInit(true);
      setPageError(null);
      try {
        const [poListRaw, caseList] = await Promise.all([
          listPurchaseOrders(getIdToken),
          listReceivingCases(getIdToken),
        ]);
        if (!active) return;

        const sortedPos = sortDemoPurchaseOrdersFirst(poListRaw);
        setPurchaseOrders(sortedPos);
        setAllCases(caseList);

        const initialPoId =
          sortedPos.find((item) => item.po_id === "PO-DEMO-01")?.po_id ||
          sortedPos.find((item) => item.po_id === DEFAULT_PO_ID)?.po_id ||
          sortedPos[0]?.po_id ||
          DEFAULT_PO_ID;
        setSelectedPoId(initialPoId);

        const poRes = await fetchPurchaseOrder(initialPoId, getIdToken);
        if (!active) return;
        setPoData(poRes);

        const poCases = caseList.filter((c) => c.po_id === initialPoId);
        setCases(poCases);
        const openCase =
          poCases.find((c) => c.status !== "COMMITTED") || poCases[0];
        if (openCase) {
          const detail = await fetchCaseDetail(openCase.case_id, getIdToken);
          if (active) {
            setActiveCaseDetail(detail);
            setCaseOrigin("resumed");
            const nextInputs = deriveManualQuantityInputs(
              detail.case.latest_physical_qty,
              detail.case.latest_damaged_qty
            );
            setManualPhysical(nextInputs.physical);
            setManualDamaged(nextInputs.damaged);
          }
        } else {
          setActiveCaseDetail(null);
          setCaseOrigin(null);
        }
      } catch (err) {
        if (!active) return;
        setPageError(
          err instanceof Error
            ? err.message
            : "Failed to load receiving scenarios and Purchase Orders."
        );
      } finally {
        if (active) setLoadingInit(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [getIdToken]);

  // Fetch authenticated private image previews for saved GCS evidence records
  useEffect(() => {
    const records = activeCaseDetail?.evidence ?? [];
    if (!activeCase || records.length === 0) return;

    let cancelled = false;
    for (const ev of records) {
      if (blobUrlsRef.current[ev.evidence_id]) continue;
      void fetchEvidenceBlobUrl(activeCase.case_id, ev.evidence_id, getIdToken)
        .then((url) => {
          if (cancelled) {
            URL.revokeObjectURL(url);
            return;
          }
          blobUrlsRef.current[ev.evidence_id] = url;
          setEvidenceBlobUrls((prev) => ({
            ...prev,
            [ev.evidence_id]: url,
          }));
        })
        .catch(() => {
          // Non-fatal preview load failure
        });
    }
    return () => {
      cancelled = true;
    };
  }, [activeCase, activeCaseDetail?.evidence, getIdToken]);

  useEffect(() => {
    return () => {
      if (localPreviewUrlRef.current) {
        URL.revokeObjectURL(localPreviewUrlRef.current);
        localPreviewUrlRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    const urls = blobUrlsRef.current;
    return () => {
      Object.values(urls).forEach((u) => URL.revokeObjectURL(u));
    };
  }, []);

  const handleSelectPo = async (nextPoId: string) => {
    setPageError(null);
    resetCaseScopedUi();
    setSelectedPoId(nextPoId);
    setManualPhysical("");
    setManualDamaged("");

    try {
      const [poRes, latestCases] = await Promise.all([
        fetchPurchaseOrder(nextPoId, getIdToken),
        listReceivingCases(getIdToken),
      ]);
      setPoData(poRes);
      setAllCases(latestCases);
      const poCases = latestCases.filter((c) => c.po_id === nextPoId);
      setCases(poCases);

      const targetCase =
        poCases.find((c) => c.status !== "COMMITTED") || poCases[0];
      if (targetCase) {
        await refreshCase(targetCase.case_id);
        setCaseOrigin("selected");
      } else {
        setActiveCaseDetail(null);
        setCaseOrigin(null);
      }
    } catch (err) {
      setPageError(
        err instanceof Error
          ? err.message
          : `Failed to switch to PO '${nextPoId}'.`
      );
    }
  };

  const handleCreateCase = async () => {
    setCreatingCase(true);
    setPageError(null);
    resetCaseScopedUi();
    const targetPoId = selectedPoId || DEFAULT_PO_ID;
    try {
      const created = await createReceivingCase(
        targetPoId,
        getIdToken,
        poData?.supplier_asn?.asn_id
      );
      setAllCases((prev) => [...prev, created]);
      setCases((prev) => [...prev, created]);
      await refreshCase(created.case_id);
      setCaseOrigin("created");
    } catch (err) {
      setPageError(
        err instanceof Error ? err.message : "Failed to create receiving case."
      );
    } finally {
      setCreatingCase(false);
    }
  };

  const handleSelectFile = (file: File | null) => {
    if (localPreviewUrlRef.current) {
      URL.revokeObjectURL(localPreviewUrlRef.current);
      localPreviewUrlRef.current = null;
    }
    setPhotoError(null);
    setPhotoSuccess(null);
    setSelectedFile(file);
    const nextUrl = file ? URL.createObjectURL(file) : null;
    localPreviewUrlRef.current = nextUrl;
    setLocalPreviewUrl(nextUrl);
  };

  const handleUploadPhoto = async () => {
    if (!activeCase || !selectedFile) return;
    setUploadingPhoto(true);
    setPhotoError(null);
    setPhotoSuccess(null);
    try {
      const saved: EvidenceRecord = await uploadEvidencePhoto(
        activeCase.case_id,
        selectedFile,
        getIdToken,
        {
          observationId: activeCase.latest_observation_id ?? undefined,
          caption: photoCaption.trim() || undefined,
        }
      );
      setPhotoSuccess(
        `Uploaded to private GCS: ${saved.evidence_id} (${saved.size_bytes} bytes, SHA-256 ${saved.sha256?.slice(0, 12)}...)`
      );
      setSelectedFile(null);
      if (localPreviewUrlRef.current) {
        URL.revokeObjectURL(localPreviewUrlRef.current);
        localPreviewUrlRef.current = null;
      }
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      setLocalPreviewUrl(null);
      setPhotoCaption("");
      await refreshCase(activeCase.case_id);
      if (live.connectionState === "connected") {
        live.notifyEvidenceAttached(saved.evidence_id);
      }
    } catch (err) {
      setPhotoError(
        err instanceof Error
          ? err.message
          : "Photo upload to Cloud Storage failed. Please retry."
      );
    } finally {
      setUploadingPhoto(false);
    }
  };

  const handleManualSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!activeCase) return;
    setManualError(null);
    setManualStatus(null);

    const physical = Number.parseInt(manualPhysical, 10);
    const damaged = Number.parseInt(manualDamaged, 10);
    if (!Number.isInteger(physical) || physical < 0 || !Number.isInteger(damaged) || damaged < 0) {
      setManualError("Enter non-negative whole numbers for physical and damaged cartons.");
      return;
    }

    setSubmittingManual(true);
    try {
      const evidenceIds = (activeCaseDetail?.evidence ?? []).map(
        (ev) => ev.evidence_id
      );
      const res = await submitObservation(
        activeCase.case_id,
        {
          physical_qty: physical,
          damaged_qty: damaged,
          expected_case_version: activeCase.case_version,
          source: "MANUAL_UI",
          notes: manualNotes.trim() || "Confirmed via operator console",
          evidence_ids: evidenceIds,
        },
        getIdToken
      );
      await refreshCase(activeCase.case_id);
      setManualNotes("");
      setManualStatus(
        `Persisted observation #${res.observation.sequence_number} (v${res.case.case_version}): ${res.reconciliation.good_qty} good, ${res.reconciliation.damaged_qty} damaged. Pending supervisor review.`
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        await refreshCase(activeCase.case_id).catch(() => undefined);
      }
      setManualError(
        err instanceof Error ? err.message : "Failed to save observation."
      );
    } finally {
      setSubmittingManual(false);
    }
  };

  const handleSendVoiceText = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!voiceTextInput.trim()) return;
    live.sendTextTurn(voiceTextInput);
    setVoiceTextInput("");
  };

  if (loadingInit) {
    return (
      <div className="bg-white border border-[#d8e0e8] rounded-lg p-8 flex items-center gap-3 text-sm text-[#4b5d73]">
        <Loader2 className="h-4 w-4 animate-spin text-[#1e6f78]" />
        <span>Loading receiving scenarios and Purchase Orders...</span>
      </div>
    );
  }

  const po = poData?.purchase_order;
  const asn = poData?.supplier_asn;
  const rec = activeCase?.reconciliation;
  const showStickyVoiceBar = shouldShowStickyVoiceBar(activeCase?.status);

  return (
    <div className={showStickyVoiceBar ? "space-y-5 pb-28" : "space-y-5"}>
      {pageError && (
        <div className="flex items-start gap-2 p-3 rounded-md bg-red-50 border border-red-200 text-red-800 text-xs">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{pageError}</span>
        </div>
      )}

      {/* Receiving Session Header */}
      <section className="bg-[#0b192c] text-white rounded-lg p-5 border border-[#1b3557] space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-mono uppercase tracking-wider text-[#6fd3dc]">
              <span>Receiving Dock &middot; Operator: {profile?.email}</span>
              {po?.po_id.startsWith("PO-DEMO-") && (
                <span className="px-1.5 py-0.5 rounded bg-[#1e6f78] text-white text-[10px]">
                  DEMO SCENARIO
                </span>
              )}
            </div>
            <h1 className="text-xl font-semibold mt-0.5">
              PO #{po?.po_number || selectedPoId} &mdash; {po?.sku_name || "Select Scenario"}
            </h1>
            <p className="text-xs text-slate-300 mt-1">
              Warehouse <span className="font-mono">{po?.warehouse_id || "—"}</span>{" "}
              &middot; Supplier: {po?.supplier_name || "—"} &middot; Challan:{" "}
              <span className="font-mono">{asn?.challan_number || "—"}</span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {purchaseOrders.length > 0 && (
              <select
                aria-label="Select demo scenario or purchase order"
                value={selectedPoId}
                onChange={(e) => void handleSelectPo(e.target.value)}
                className="bg-[#132843] border border-[#24436b] text-white text-xs rounded-md px-2.5 py-2 max-w-[320px]"
              >
                {purchaseOrders.map((item) => {
                  const poCaseCount = allCases.filter(
                    (c) => c.po_id === item.po_id
                  ).length;
                  return (
                    <option key={item.po_id} value={item.po_id}>
                      {item.sku_name} ({item.ordered_qty} {item.unit}
                      {poCaseCount > 0 ? ` · ${poCaseCount} case` : ""})
                    </option>
                  );
                })}
              </select>
            )}
            {cases.length > 0 && (
              <select
                aria-label="Select receiving case"
                value={activeCase?.case_id || ""}
                onChange={(e) => {
                  resetCaseScopedUi();
                  setCaseOrigin("selected");
                  void refreshCase(e.target.value);
                }}
                className="bg-[#132843] border border-[#24436b] text-white text-xs rounded-md px-2.5 py-2 font-mono"
              >
                {cases.map((c) => (
                  <option key={c.case_id} value={c.case_id}>
                    {c.case_id} (v{c.case_version} &middot; {c.status})
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={() => void handleCreateCase()}
              disabled={creatingCase}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md bg-[#1e6f78] hover:bg-[#165a62] text-white text-xs font-medium disabled:opacity-60 cursor-pointer"
            >
              {creatingCase && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>New Receiving Case</span>
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div className="p-2.5 rounded bg-[#132843] border border-[#1b3557]">
            <div className="text-slate-300">PO Ordered</div>
            <div className="text-lg font-semibold font-mono mt-0.5">
              {po ? `${po.ordered_qty} ${po.unit}` : "—"}
            </div>
          </div>
          <div className="p-2.5 rounded bg-[#132843] border border-[#1b3557]">
            <div className="text-slate-300">ASN Declared</div>
            <div className="text-lg font-semibold font-mono mt-0.5">
              {asn ? `${asn.declared_qty} ${asn.unit}` : "—"}
            </div>
          </div>
          <div className="p-2.5 rounded bg-[#132843] border border-[#1b3557]">
            <div className="text-slate-300">Active Case</div>
            <div className="text-xs font-mono font-semibold mt-1.5 truncate">
              {activeCase ? activeCase.case_id : "None created"}
            </div>
          </div>
          <div className="p-2.5 rounded bg-[#132843] border border-[#1b3557]">
            <div className="text-slate-300">Case Version</div>
            <div className="text-lg font-semibold font-mono mt-0.5">
              {activeCase ? `v${activeCase.case_version}` : "—"}
            </div>
          </div>
          <div className="p-2.5 rounded bg-[#132843] border border-[#1b3557]">
            <div className="text-slate-300">Status</div>
            <div className="text-xs font-mono font-semibold text-[#6fd3dc] mt-1.5">
              {activeCase ? activeCase.status : "SELECT / CREATE CASE"}
            </div>
          </div>
        </div>
      </section>

      {activeCase && caseOrigin === "resumed" && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-md bg-amber-50 border border-amber-200 text-amber-950 text-xs">
          <span>
            Resumed existing case{" "}
            <strong className="font-mono">{activeCase.case_id}</strong> (v
            {activeCase.case_version} &middot; {activeCase.status}). Click{" "}
            <strong>New Receiving Case</strong> above to start a fresh case.
          </span>
        </div>
      )}

      {activeCase && caseOrigin === "created" && (
        <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-md bg-emerald-50 border border-emerald-200 text-emerald-950 text-xs">
          <span>
            Started fresh receiving case{" "}
            <strong className="font-mono">{activeCase.case_id}</strong> (v
            {activeCase.case_version}). Ready for operator counts and photo evidence.
          </span>
        </div>
      )}

      {!activeCase ? (
        <div className="bg-white border border-[#d8e0e8] rounded-lg p-6 text-sm text-[#4b5d73]">
          Click <strong className="text-[#0b192c]">New Receiving Case</strong> above to
          start receiving PO #{po?.po_number || selectedPoId}.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left Column: Gemini Live Voice Session */}
          <section className="lg:col-span-7 bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e6ecf2] pb-3">
              <div>
                <h2 className="text-base font-semibold text-[#0b192c]">
                  Gemini Live Hinglish Voice Session
                </h2>
                <p className="text-xs text-[#4b5d73]">
                  Speak naturally in Hinglish or English. Mid-sentence corrections are confirmed before saving.
                </p>
              </div>
              <div className="flex items-center gap-2 text-xs font-mono">
                <span
                  className={`px-2 py-0.5 rounded border ${
                    live.connectionState === "connected"
                      ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                      : live.connectionState === "error"
                      ? "bg-red-50 border-red-200 text-red-800"
                      : "bg-[#f4f6f8] border-[#d8e0e8] text-[#4b5d73]"
                  }`}
                >
                  WS: {live.connectionState}
                </span>
                <span className="px-2 py-0.5 rounded bg-[#f4f6f8] border border-[#d8e0e8] text-[#4b5d73]">
                  Mic: {live.permissionState}
                </span>
                <span
                  className={`px-2 py-0.5 rounded border ${
                    live.connectionState === "connected" && live.isCapturing
                      ? pushToTalk && !live.pttActive
                        ? "bg-amber-50 border-amber-200 text-amber-800"
                        : "bg-teal-50 border-teal-200 text-teal-800"
                      : "bg-[#f4f6f8] border-[#d8e0e8] text-[#4b5d73]"
                  }`}
                >
                  {live.connectionState === "connected" && live.isCapturing
                    ? pushToTalk && !live.pttActive
                      ? `Audio: PTT gated (${live.audioChunksSent})`
                      : `Audio: streaming (${live.audioChunksSent})`
                    : "Audio: inactive"}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {live.connectionState !== "connected" ? (
                <button
                  type="button"
                  onClick={() => void live.startSession()}
                  disabled={
                    live.connectionState === "connecting" ||
                    activeCase.status === "COMMITTED"
                  }
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-[#1e6f78] hover:bg-[#165a62] text-white text-xs font-medium disabled:opacity-60 cursor-pointer"
                >
                  {live.connectionState === "connecting" ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Mic className="h-4 w-4" />
                  )}
                  <span>
                    {live.connectionState === "connecting"
                      ? "Connecting..."
                      : "Start Voice Session"}
                  </span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={live.stopSession}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md bg-red-600 hover:bg-red-700 text-white text-xs font-medium cursor-pointer"
                >
                  <PhoneOff className="h-4 w-4" />
                  <span>Stop Voice Session</span>
                </button>
              )}

              {live.connectionState === "error" && (
                <button
                  type="button"
                  onClick={() => void live.startSession()}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md border border-[#d8e0e8] text-xs font-medium text-[#0b192c] hover:bg-[#f4f6f8] cursor-pointer"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  <span>Reconnect</span>
                </button>
              )}

              <label className="inline-flex items-center gap-1.5 text-xs text-[#4b5d73] ml-auto cursor-pointer">
                <input
                  type="checkbox"
                  checked={pushToTalk}
                  onChange={(e) => setPushToTalk(e.target.checked)}
                />
                <span>Push-to-talk (noisy dock mode)</span>
              </label>
            </div>

            {pushToTalk && live.connectionState === "connected" && live.isCapturing && (
              <button
                type="button"
                onMouseDown={() => live.setPttActive(true)}
                onMouseUp={() => {
                  live.setPttActive(false);
                  live.signalAudioTurnEnd();
                }}
                onMouseLeave={() => {
                  if (live.pttActive) {
                    live.setPttActive(false);
                    live.signalAudioTurnEnd();
                  }
                }}
                onTouchStart={() => live.setPttActive(true)}
                onTouchEnd={() => {
                  live.setPttActive(false);
                  live.signalAudioTurnEnd();
                }}
                className={`w-full py-2.5 rounded-md text-xs font-semibold border cursor-pointer ${
                  live.pttActive
                    ? "bg-[#1e6f78] text-white border-[#165a62]"
                    : "bg-[#f4f6f8] text-[#0b192c] border-[#d8e0e8]"
                }`}
              >
                {live.pttActive ? "Listening... Release when done" : "Hold to Speak (Push-to-Talk)"}
              </button>
            )}

            {/* Speaking indicators */}
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div
                className={`flex items-center gap-2 p-2 rounded border ${
                  live.isOperatorSpeaking
                    ? "bg-teal-50 border-teal-300 text-teal-900 font-medium"
                    : "bg-[#f4f6f8] border-[#e6ecf2] text-[#4b5d73]"
                }`}
              >
                {live.isCapturing ? (
                  <Mic className="h-3.5 w-3.5" />
                ) : (
                  <MicOff className="h-3.5 w-3.5" />
                )}
                <span>
                  {live.isOperatorSpeaking
                    ? "Operator speaking..."
                    : "Operator mic idle"}
                </span>
              </div>
              <div
                className={`flex items-center gap-2 p-2 rounded border ${
                  live.isAgentSpeaking
                    ? "bg-indigo-50 border-indigo-300 text-indigo-900 font-medium"
                    : "bg-[#f4f6f8] border-[#e6ecf2] text-[#4b5d73]"
                }`}
              >
                <Volume2 className="h-3.5 w-3.5" />
                <span>
                  {live.isAgentSpeaking
                    ? "ResolveDock speaking..."
                    : live.agentResponseStatus === "interrupted"
                    ? "Agent interrupted"
                    : "Agent audio idle"}
                </span>
              </div>
            </div>

            {live.liveError && (
              <div className="flex items-start gap-2 p-3 rounded bg-amber-50 border border-amber-200 text-amber-900 text-xs">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold">Voice Session Notice</div>
                  <div>{live.liveError}</div>
                </div>
              </div>
            )}

            {/* Live Transcript Feed */}
            <div className="border border-[#d8e0e8] rounded-md bg-[#f8fafc] h-64 overflow-y-auto p-3 space-y-2 text-xs">
              {live.transcripts.length === 0 ? (
                <div className="text-[#4b5d73]">
                  Start speaking naturally. ResolveDock will listen and ask for clarification when needed.
                </div>
              ) : (
                live.transcripts.map((item) => (
                  <div
                    key={item.id}
                    className={`p-2 rounded border ${
                      item.speaker === "operator"
                        ? "bg-white border-[#d8e0e8] ml-6"
                        : item.speaker === "agent"
                        ? "bg-[#eaf3f4] border-[#bfe0e4] mr-6"
                        : "bg-slate-100 border-slate-200 text-[#4b5d73] font-mono text-[11px]"
                    }`}
                  >
                    <div className="flex justify-between text-[10px] uppercase tracking-wide text-[#4b5d73] mb-0.5">
                      <span className="font-semibold">{item.speaker}</span>
                      <span>{item.timestamp}</span>
                    </div>
                    <div className="text-[#0b192c]">{item.text}</div>
                  </div>
                ))
              )}
            </div>

            {/* Text turn fallback into Live Session */}
            <form onSubmit={handleSendVoiceText} className="flex gap-2">
              <input
                type="text"
                value={voiceTextInput}
                onChange={(e) => setVoiceTextInput(e.target.value)}
                disabled={live.connectionState !== "connected"}
                placeholder={
                  live.connectionState === "connected"
                    ? "Type Hinglish/English turn into live Gemini session..."
                    : "Start voice session to send live conversational turns"
                }
                className="flex-1 px-3 py-2 rounded-md border border-[#d8e0e8] text-xs text-[#0b192c] disabled:bg-[#f4f6f8]"
              />
              <button
                type="submit"
                disabled={live.connectionState !== "connected" || !voiceTextInput.trim()}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-md bg-[#0b192c] text-white text-xs font-medium disabled:opacity-50 cursor-pointer"
              >
                <Send className="h-3.5 w-3.5" />
                <span>Send</span>
              </button>
            </form>
          </section>

          {/* Right Column: Observation Summary, Photo Evidence, Manual Fallback */}
          <div className="lg:col-span-5 space-y-5">
            {/* Persisted Observation & Reconciliation Summary */}
            <section className="bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
              <div className="flex items-center justify-between border-b border-[#e6ecf2] pb-2">
                <h2 className="text-base font-semibold text-[#0b192c]">
                  Persisted Observation &amp; Reconciliation
                </h2>
                <span className="text-xs font-mono text-[#4b5d73]">
                  v{activeCase.case_version}
                </span>
              </div>

              {rec ? (
                <div className="space-y-3 text-xs">
                  <div className="grid grid-cols-3 gap-2">
                    <div className="p-2.5 rounded bg-[#f4f6f8] border border-[#e6ecf2]">
                      <div className="text-[#4b5d73]">Physical</div>
                      <div className="text-base font-mono font-semibold text-[#0b192c]">
                        {rec.physical_qty}
                      </div>
                    </div>
                    <div className="p-2.5 rounded bg-amber-50 border border-amber-200">
                      <div className="text-amber-800">Damaged</div>
                      <div className="text-base font-mono font-semibold text-amber-900">
                        {rec.damaged_qty}
                      </div>
                    </div>
                    <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200">
                      <div className="text-emerald-800">Good (Avail)</div>
                      <div className="text-base font-mono font-semibold text-emerald-900">
                        {rec.good_qty}
                      </div>
                    </div>
                  </div>

                  <div className="p-2.5 rounded bg-[#f8fafc] border border-[#e6ecf2] space-y-1">
                    <div>
                      PO vs ASN Variance:{" "}
                      <span className="font-mono font-semibold">{rec.po_asn_variance}</span>{" "}
                      ({rec.po_asn_discrepancy_type})
                    </div>
                    <div>
                      ASN vs Physical Discrepancy:{" "}
                      <span className="font-mono font-semibold">{rec.asn_receipt_discrepancy}</span>{" "}
                      ({rec.asn_receipt_discrepancy_type})
                    </div>
                    <div>
                      Proposed Missing Movement:{" "}
                      <span className="font-mono font-semibold">
                        {rec.inventory_proposal.missing_qty}
                      </span>{" "}
                      (Not yet committed; requires supervisor approval)
                    </div>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-[#4b5d73]">
                  No observation persisted yet. Confirm via Gemini Live or submit manually below.
                </div>
              )}

              {(activeCaseDetail?.observations.length ?? 0) > 0 && (
                <div className="space-y-1.5 pt-1">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#4b5d73]">
                    Observation History (Append-Only)
                  </div>
                  <ul className="space-y-1 text-xs max-h-32 overflow-y-auto">
                    {activeCaseDetail?.observations.map((obs) => (
                      <li
                        key={obs.observation_id}
                        className="p-2 rounded bg-[#f4f6f8] border border-[#e6ecf2] flex items-center justify-between gap-2"
                      >
                        <div>
                          <span className="font-mono font-semibold">
                            #{obs.sequence_number} (v{obs.case_version})
                          </span>{" "}
                          &middot; {obs.physical_qty} physical, {obs.damaged_qty} damaged{" "}
                          <span className="text-[#4b5d73]">[{obs.source}]</span>
                        </div>
                        {obs.is_correction && (
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                            CORRECTION
                          </span>
                        )}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {activeCase.status === "COMMITTED" && activeCaseDetail?.commit_receipt && (
                <div className="p-3 rounded-md bg-emerald-50 border border-emerald-300 text-xs space-y-1">
                  <div className="font-semibold text-emerald-900">
                    Inventory Committed by Supervisor
                  </div>
                  <div className="font-mono text-[11px] text-emerald-950">
                    Receipt: {activeCaseDetail.commit_receipt.commit_receipt_id} &middot; +
                    {activeCaseDetail.commit_receipt.available_delta} AVAILABLE, +
                    {activeCaseDetail.commit_receipt.quality_hold_delta} QUALITY_HOLD,{" "}
                    {activeCaseDetail.commit_receipt.missing_delta} MISSING
                  </div>
                  <Link
                    href={`/cases?caseId=${encodeURIComponent(activeCase.case_id)}`}
                    className="inline-block text-[#165a62] font-medium underline"
                  >
                    View Case &amp; Audit Trail &rarr;
                  </Link>
                </div>
              )}
            </section>

            {/* Damage Photo Evidence Upload (Private GCS) */}
            <section className="bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
              <div className="flex items-center gap-2 border-b border-[#e6ecf2] pb-2">
                <Camera className="h-4 w-4 text-[#1e6f78]" />
                <h2 className="text-base font-semibold text-[#0b192c]">
                  Damage Photo Evidence (Private GCS)
                </h2>
              </div>

              <input
                ref={fileInputRef}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                onChange={(e) => handleSelectFile(e.target.files?.[0] || null)}
                className="block w-full text-xs text-[#4b5d73] file:mr-3 file:py-1.5 file:px-3 file:rounded-md file:border file:border-[#d8e0e8] file:text-xs file:font-medium file:bg-[#f4f6f8] file:text-[#0b192c] hover:file:bg-[#e8eef4]"
              />

              {localPreviewUrl && selectedFile && (
                <div className="p-2.5 rounded border border-amber-300 bg-amber-50 space-y-2">
                  <div className="text-[11px] font-medium text-amber-900">
                    Local preview only ({selectedFile.name}) &mdash; NOT uploaded to GCS yet
                  </div>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={localPreviewUrl}
                    alt="Local damage preview"
                    className="max-h-36 rounded border border-amber-200 object-contain"
                  />
                  <input
                    type="text"
                    value={photoCaption}
                    onChange={(e) => setPhotoCaption(e.target.value)}
                    placeholder="Optional caption (e.g. torn outer box near dock door)"
                    className="w-full px-2.5 py-1.5 rounded border border-[#d8e0e8] bg-white text-xs text-[#0b192c]"
                  />
                  <button
                    type="button"
                    onClick={() => void handleUploadPhoto()}
                    disabled={uploadingPhoto}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#1e6f78] hover:bg-[#165a62] text-white text-xs font-medium disabled:opacity-60 cursor-pointer"
                  >
                    {uploadingPhoto ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Upload className="h-3.5 w-3.5" />
                    )}
                    <span>{uploadingPhoto ? "Uploading to GCS..." : "Upload Evidence Photo"}</span>
                  </button>
                </div>
              )}

              {photoError && (
                <div className="p-2.5 rounded bg-red-50 border border-red-200 text-red-800 text-xs">
                  {photoError}
                </div>
              )}

              {photoSuccess && (
                <div className="flex items-start gap-2 p-2.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs">
                  <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                  <span>{photoSuccess}</span>
                </div>
              )}

              {(activeCaseDetail?.evidence.length ?? 0) > 0 && (
                <div className="space-y-2 pt-1">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#4b5d73]">
                    Saved GCS Evidence ({activeCaseDetail?.evidence.length})
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {activeCaseDetail?.evidence.map((ev) => (
                      <div
                        key={ev.evidence_id}
                        className="p-2 rounded border border-[#d8e0e8] bg-[#f8fafc] space-y-1.5 text-[11px]"
                      >
                        <div className="font-mono font-semibold text-[#0b192c]">
                          {ev.evidence_id}
                        </div>
                        {evidenceBlobUrls[ev.evidence_id] && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={evidenceBlobUrls[ev.evidence_id]}
                            alt={ev.caption || ev.evidence_id}
                            className="h-24 w-full object-cover rounded border border-[#d8e0e8]"
                          />
                        )}
                        <div className="text-[#4b5d73] truncate">
                          SHA-256: {ev.sha256?.slice(0, 16)}...
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>

            {/* Manual Confirmation & Submission Fallback */}
            <section className="bg-white border border-[#d8e0e8] rounded-lg p-5 space-y-3">
              <h2 className="text-sm font-semibold text-[#0b192c] border-b border-[#e6ecf2] pb-2">
                Manual Observation Confirmation (Fallback)
              </h2>

              {manualError && (
                <div className="p-2.5 rounded bg-red-50 border border-red-200 text-red-800 text-xs">
                  {manualError}
                </div>
              )}
              {manualStatus && (
                <div className="p-2.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs">
                  {manualStatus}
                </div>
              )}

              <form onSubmit={(e) => void handleManualSubmit(e)} className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="manual-physical"
                      className="block text-xs font-medium text-[#0b192c] mb-1"
                    >
                      Physical Cartons
                    </label>
                    <input
                      id="manual-physical"
                      type="number"
                      min={0}
                      required
                      value={manualPhysical}
                      onChange={(e) => setManualPhysical(e.target.value)}
                      placeholder="Enter physical count"
                      className="w-full px-2.5 py-1.5 rounded border border-[#d8e0e8] text-sm font-mono text-[#0b192c]"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="manual-damaged"
                      className="block text-xs font-medium text-[#0b192c] mb-1"
                    >
                      Damaged Cartons
                    </label>
                    <input
                      id="manual-damaged"
                      type="number"
                      min={0}
                      required
                      value={manualDamaged}
                      onChange={(e) => setManualDamaged(e.target.value)}
                      placeholder="Enter damaged count"
                      className="w-full px-2.5 py-1.5 rounded border border-[#d8e0e8] text-sm font-mono text-[#0b192c]"
                    />
                  </div>
                </div>
                <input
                  type="text"
                  value={manualNotes}
                  onChange={(e) => setManualNotes(e.target.value)}
                  placeholder="Optional observation note"
                  className="w-full px-2.5 py-1.5 rounded border border-[#d8e0e8] text-xs text-[#0b192c]"
                />
                <button
                  type="submit"
                  disabled={submittingManual || activeCase.status === "COMMITTED"}
                  className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-md bg-[#0b192c] hover:bg-[#132843] text-white text-xs font-medium disabled:opacity-60 cursor-pointer"
                >
                  {submittingManual && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  <span>
                    Confirm &amp; Submit Observation (v{activeCase.case_version})
                  </span>
                </button>
              </form>
            </section>
          </div>
        </div>
      )}

      {showStickyVoiceBar && activeCase && (
        <div
          role="region"
          aria-label="Persistent voice session controls"
          className="fixed bottom-0 inset-x-0 z-30 bg-[#0b192c]/95 backdrop-blur border-t border-[#1b3557] text-white shadow-lg"
        >
          <div className="max-w-7xl mx-auto px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-2.5">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-mono text-[#6fd3dc] font-semibold">
                {activeCase.case_id} &middot; v{activeCase.case_version}
              </span>
              <span
                className={`font-mono px-2 py-0.5 rounded border text-[11px] ${
                  live.connectionState === "connected"
                    ? "bg-emerald-950/70 border-emerald-500/60 text-emerald-200"
                    : live.connectionState === "connecting"
                    ? "bg-amber-950/70 border-amber-500/60 text-amber-200"
                    : live.connectionState === "error"
                    ? "bg-red-950/70 border-red-500/60 text-red-200"
                    : "bg-[#132843] border-[#24436b] text-slate-200"
                }`}
              >
                WS: {live.connectionState}
              </span>
              <span className="font-mono px-2 py-0.5 rounded bg-[#132843] border border-[#24436b] text-slate-200 text-[11px]">
                Mic: {live.permissionState}
              </span>
              <span className="hidden sm:inline-flex items-center gap-1.5 text-[11px] text-slate-300">
                {live.isOperatorSpeaking
                  ? "Operator speaking..."
                  : live.isAgentSpeaking
                  ? "ResolveDock speaking..."
                  : live.connectionState === "connected"
                  ? "Streaming idle"
                  : "Session inactive"}
              </span>
            </div>

            <div className="flex items-center gap-2 ml-auto">
              {pushToTalk &&
                live.connectionState === "connected" &&
                live.isCapturing && (
                  <button
                    type="button"
                    onMouseDown={() => live.setPttActive(true)}
                    onMouseUp={() => {
                      live.setPttActive(false);
                      live.signalAudioTurnEnd();
                    }}
                    onMouseLeave={() => {
                      if (live.pttActive) {
                        live.setPttActive(false);
                        live.signalAudioTurnEnd();
                      }
                    }}
                    onTouchStart={() => live.setPttActive(true)}
                    onTouchEnd={() => {
                      live.setPttActive(false);
                      live.signalAudioTurnEnd();
                    }}
                    className={`min-h-[44px] px-3.5 py-2 rounded-md text-xs font-semibold border cursor-pointer ${
                      live.pttActive
                        ? "bg-[#1e6f78] text-white border-[#6fd3dc]"
                        : "bg-[#132843] text-slate-100 border-[#24436b]"
                    }`}
                  >
                    {live.pttActive ? "Listening..." : "Hold to Speak"}
                  </button>
                )}

              {live.connectionState !== "connected" ? (
                <button
                  type="button"
                  onClick={() => void live.startSession()}
                  disabled={live.connectionState === "connecting"}
                  className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-[#1e6f78] hover:bg-[#165a62] text-white text-xs font-semibold disabled:opacity-60 cursor-pointer"
                >
                  {live.connectionState === "connecting" ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Mic className="h-4 w-4" />
                  )}
                  <span>
                    {live.connectionState === "connecting"
                      ? "Connecting..."
                      : live.connectionState === "error"
                      ? "Reconnect Voice Session"
                      : "Start Voice Session"}
                  </span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={live.stopSession}
                  className="min-h-[44px] inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-red-600 hover:bg-red-700 text-white text-xs font-semibold cursor-pointer"
                >
                  <PhoneOff className="h-4 w-4" />
                  <span>Stop Voice Session</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ReceivingPage() {
  return (
    <ProtectedRoute allowedRoles={["OPERATOR", "SUPERVISOR"]}>
      <ReceivingDockContent />
    </ProtectedRoute>
  );
}
