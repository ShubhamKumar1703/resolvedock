/**
 * Pure state-guard and case-scoped reset helpers for the Receiving Dock UI
 * and Gemini Live streaming sessions.
 */

export interface SessionGuardSnapshot {
  sessionSeq: number;
  activeCaseId: string | null;
}

export function isCurrentLiveSession(
  current: SessionGuardSnapshot,
  expectedSeq: number,
  expectedCaseId: string
): boolean {
  return (
    current.sessionSeq === expectedSeq && current.activeCaseId === expectedCaseId
  );
}

export interface EmptyCaseUiState {
  selectedFile: null;
  localPreviewUrl: null;
  photoCaption: string;
  photoError: null;
  photoSuccess: null;
  voiceTextInput: string;
  manualNotes: string;
  manualError: null;
  manualStatus: null;
}

export function createEmptyCaseUiState(): EmptyCaseUiState {
  return {
    selectedFile: null,
    localPreviewUrl: null,
    photoCaption: "",
    photoError: null,
    photoSuccess: null,
    voiceTextInput: "",
    manualNotes: "",
    manualError: null,
    manualStatus: null,
  };
}

export function deriveManualQuantityInputs(
  latestPhysicalQty: number | null,
  latestDamagedQty: number | null
): { physical: string; damaged: string } {
  return {
    physical: latestPhysicalQty !== null ? String(latestPhysicalQty) : "",
    damaged: latestDamagedQty !== null ? String(latestDamagedQty) : "",
  };
}

export function shouldShowStickyVoiceBar(
  status: string | null | undefined
): boolean {
  return Boolean(status) && status !== "COMMITTED";
}

export interface PurchaseOrderSortLike {
  po_id: string;
}

export function sortDemoPurchaseOrdersFirst<T extends PurchaseOrderSortLike>(
  orders: readonly T[]
): T[] {
  return [...orders].sort((a, b) => {
    const aIsDemo = a.po_id.startsWith("PO-DEMO-");
    const bIsDemo = b.po_id.startsWith("PO-DEMO-");
    if (aIsDemo !== bIsDemo) {
      return aIsDemo ? -1 : 1;
    }
    return a.po_id.localeCompare(b.po_id);
  });
}
