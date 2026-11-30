import type { ActorProfile } from "@/types/auth";
import type { BackendHealth } from "@/types/health";
import type {
  AddObservationResponse,
  ApprovalDecision,
  AuditEvent,
  CaseDetailResponse,
  CommitReceipt,
  EvidenceRecord,
  InventoryBalance,
  ObservationSource,
  PurchaseOrder,
  PurchaseOrderWithASN,
  ReceivingCase,
  SupervisorApproval,
} from "@/types/receiving";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") ||
  "http://localhost:8000";

export const WS_BASE_URL = API_BASE_URL.replace(/^http:/i, "ws:").replace(
  /^https:/i,
  "wss:"
);

export class ApiError extends Error {
  status: number;
  errorCode?: string;

  constructor(status: number, message: string, errorCode?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export type TokenProvider = (forceRefresh?: boolean) => Promise<string | null>;

export async function fetchBackendHealth(): Promise<BackendHealth> {
  const response = await fetch(`${API_BASE_URL}/api/v1/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new ApiError(
      response.status,
      `Health check failed with HTTP ${response.status}`
    );
  }

  return (await response.json()) as BackendHealth;
}

async function parseErrorBody(
  response: Response
): Promise<{ detail: string; errorCode?: string }> {
  try {
    const data = (await response.json()) as {
      detail?: string;
      error_code?: string;
    };
    return {
      detail: data.detail || `Request failed with HTTP ${response.status}`,
      errorCode: data.error_code,
    };
  } catch {
    return { detail: `Request failed with HTTP ${response.status}` };
  }
}

async function fetchWithBearerRetry(
  path: string,
  getIdToken: TokenProvider,
  options: RequestInit = {}
): Promise<Response> {
  const execute = async (forceRefresh: boolean): Promise<Response> => {
    const token = await getIdToken(forceRefresh);
    if (!token) {
      throw new ApiError(401, "Session expired. Please sign in again.");
    }

    const headers = new Headers(options.headers);
    headers.set("Authorization", `Bearer ${token}`);
    if (
      options.body &&
      !(options.body instanceof FormData) &&
      !headers.has("Content-Type")
    ) {
      headers.set("Content-Type", "application/json");
    }

    return fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      cache: "no-store",
    });
  };

  let response = await execute(false);
  if (response.status === 401) {
    response = await execute(true);
  }

  if (!response.ok) {
    const parsed = await parseErrorBody(response);
    throw new ApiError(response.status, parsed.detail, parsed.errorCode);
  }

  return response;
}

export async function authenticatedFetch<T>(
  path: string,
  getIdToken: TokenProvider,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  const response = await fetchWithBearerRetry(path, getIdToken, {
    ...options,
    headers,
  });
  return (await response.json()) as T;
}

export async function fetchCurrentActor(
  getIdToken: TokenProvider
): Promise<ActorProfile> {
  return authenticatedFetch<ActorProfile>("/api/v1/auth/me", getIdToken, {
    method: "GET",
  });
}

export async function listPurchaseOrders(
  getIdToken: TokenProvider
): Promise<PurchaseOrder[]> {
  return authenticatedFetch<PurchaseOrder[]>(
    "/api/v1/purchase-orders",
    getIdToken
  );
}

export async function fetchPurchaseOrder(
  poId: string,
  getIdToken: TokenProvider
): Promise<PurchaseOrderWithASN> {
  return authenticatedFetch<PurchaseOrderWithASN>(
    `/api/v1/purchase-orders/${encodeURIComponent(poId)}`,
    getIdToken
  );
}

export async function listReceivingCases(
  getIdToken: TokenProvider
): Promise<ReceivingCase[]> {
  return authenticatedFetch<ReceivingCase[]>("/api/v1/cases", getIdToken);
}

export async function createReceivingCase(
  poId: string,
  getIdToken: TokenProvider,
  asnId?: string
): Promise<ReceivingCase> {
  return authenticatedFetch<ReceivingCase>("/api/v1/cases", getIdToken, {
    method: "POST",
    body: JSON.stringify({ po_id: poId, asn_id: asnId ?? null }),
  });
}

export async function fetchCaseDetail(
  caseId: string,
  getIdToken: TokenProvider
): Promise<CaseDetailResponse> {
  return authenticatedFetch<CaseDetailResponse>(
    `/api/v1/cases/${encodeURIComponent(caseId)}`,
    getIdToken
  );
}

export async function submitObservation(
  caseId: string,
  payload: {
    physical_qty: number;
    damaged_qty: number;
    expected_case_version?: number;
    source?: ObservationSource;
    transcript_excerpt?: string;
    notes?: string;
    evidence_ids?: string[];
  },
  getIdToken: TokenProvider
): Promise<AddObservationResponse> {
  return authenticatedFetch<AddObservationResponse>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/observations`,
    getIdToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function uploadEvidencePhoto(
  caseId: string,
  file: File,
  getIdToken: TokenProvider,
  options?: { observationId?: string; caption?: string }
): Promise<EvidenceRecord> {
  const formData = new FormData();
  formData.append("file", file);
  if (options?.observationId) {
    formData.append("observation_id", options.observationId);
  }
  if (options?.caption) {
    formData.append("caption", options.caption);
  }

  return authenticatedFetch<EvidenceRecord>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/evidence`,
    getIdToken,
    {
      method: "POST",
      body: formData,
    }
  );
}

export async function fetchEvidenceBlobUrl(
  caseId: string,
  evidenceId: string,
  getIdToken: TokenProvider
): Promise<string> {
  const response = await fetchWithBearerRetry(
    `/api/v1/cases/${encodeURIComponent(caseId)}/evidence/${encodeURIComponent(evidenceId)}/content`,
    getIdToken,
    { method: "GET" }
  );
  const blob = await response.blob();
  return URL.createObjectURL(blob);
}

export async function fetchInventoryBalance(
  warehouseId: string,
  sku: string,
  getIdToken: TokenProvider
): Promise<InventoryBalance> {
  return authenticatedFetch<InventoryBalance>(
    `/api/v1/inventory/balances/${encodeURIComponent(warehouseId)}/${encodeURIComponent(sku)}`,
    getIdToken
  );
}

export async function fetchCaseAuditEvents(
  caseId: string,
  getIdToken: TokenProvider
): Promise<AuditEvent[]> {
  return authenticatedFetch<AuditEvent[]>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/audit-events`,
    getIdToken
  );
}

export async function fetchCommitReceipt(
  caseId: string,
  getIdToken: TokenProvider
): Promise<CommitReceipt> {
  return authenticatedFetch<CommitReceipt>(
    `/api/v1/cases/${encodeURIComponent(caseId)}/commit-receipt`,
    getIdToken
  );
}

export async function submitSupervisorApproval(
  caseId: string,
  payload: {
    case_version: number;
    decision: ApprovalDecision;
    reason?: string;
  },
  getIdToken: TokenProvider
): Promise<SupervisorApproval> {
  return authenticatedFetch<SupervisorApproval>(
    `/api/v1/supervisor/cases/${encodeURIComponent(caseId)}/approvals`,
    getIdToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function commitCaseInventory(
  caseId: string,
  payload: {
    case_version: number;
    approval_id: string;
    idempotency_key: string;
  },
  getIdToken: TokenProvider
): Promise<CommitReceipt> {
  return authenticatedFetch<CommitReceipt>(
    `/api/v1/supervisor/cases/${encodeURIComponent(caseId)}/commit`,
    getIdToken,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}
