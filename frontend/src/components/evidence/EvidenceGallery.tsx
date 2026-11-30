"use client";

import { useEffect, useRef, useState } from "react";
import { AlertCircle, Camera, Loader2 } from "lucide-react";
import { fetchEvidenceBlobUrl, type TokenProvider } from "@/lib/api";
import type { EvidenceRecord } from "@/types/receiving";

interface EvidenceGalleryProps {
  caseId: string;
  evidence: EvidenceRecord[];
  getIdToken: TokenProvider;
}

export function EvidenceGallery({
  caseId,
  evidence,
  getIdToken,
}: EvidenceGalleryProps) {
  const [blobUrls, setBlobUrls] = useState<Record<string, string>>({});
  const [failedIds, setFailedIds] = useState<Record<string, boolean>>({});
  const [loadingIds, setLoadingIds] = useState<Record<string, boolean>>({});
  const urlsRef = useRef<Record<string, string>>({});

  useEffect(() => {
    let cancelled = false;

    for (const ev of evidence) {
      if (urlsRef.current[ev.evidence_id]) continue;

      setLoadingIds((prev) => ({ ...prev, [ev.evidence_id]: true }));
      void fetchEvidenceBlobUrl(caseId, ev.evidence_id, getIdToken)
        .then((url) => {
          if (cancelled) {
            URL.revokeObjectURL(url);
            return;
          }
          urlsRef.current[ev.evidence_id] = url;
          setBlobUrls((prev) => ({ ...prev, [ev.evidence_id]: url }));
        })
        .catch(() => {
          if (!cancelled) {
            setFailedIds((prev) => ({ ...prev, [ev.evidence_id]: true }));
          }
        })
        .finally(() => {
          if (!cancelled) {
            setLoadingIds((prev) => ({ ...prev, [ev.evidence_id]: false }));
          }
        });
    }

    return () => {
      cancelled = true;
    };
  }, [caseId, evidence, getIdToken]);

  useEffect(() => {
    const urls = urlsRef.current;
    return () => {
      Object.values(urls).forEach((u) => URL.revokeObjectURL(u));
    };
  }, []);

  if (evidence.length === 0) {
    return (
      <div className="p-4 rounded border border-dashed border-[#cbd5e1] bg-[#f8fafc] text-xs text-[#4b5d73] flex items-center gap-2">
        <Camera className="h-4 w-4 shrink-0" />
        <span>No photo evidence uploaded for this receiving case yet.</span>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      {evidence.map((ev) => {
        const imgUrl = blobUrls[ev.evidence_id];
        const isLoading = loadingIds[ev.evidence_id];
        const hasError = failedIds[ev.evidence_id];

        return (
          <div
            key={ev.evidence_id}
            className="border border-[#d8e0e8] rounded-md bg-[#f8fafc] p-3 space-y-2 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono font-semibold text-[#0b192c]">
                {ev.evidence_id}
              </span>
              <span className="font-mono text-[11px] text-[#4b5d73]">
                {ev.content_type} &middot; {(ev.size_bytes / 1024).toFixed(1)} KB
              </span>
            </div>

            <div className="h-44 rounded border border-[#e2e8f0] bg-white flex items-center justify-center overflow-hidden">
              {imgUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={imgUrl}
                  alt={ev.caption || ev.evidence_id}
                  className="max-h-full max-w-full object-contain"
                />
              ) : isLoading ? (
                <div className="flex items-center gap-1.5 text-[#4b5d73]">
                  <Loader2 className="h-4 w-4 animate-spin text-[#1e6f78]" />
                  <span>Loading private image...</span>
                </div>
              ) : hasError ? (
                <div className="flex items-center gap-1.5 text-amber-800 px-3 text-center">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>Unable to load image bytes from authenticated endpoint.</span>
                </div>
              ) : null}
            </div>

            {ev.caption && (
              <div className="text-[#0b192c] font-medium">{ev.caption}</div>
            )}

            <dl className="grid grid-cols-1 gap-1 text-[11px] text-[#4b5d73]">
              <div>
                Uploaded by:{" "}
                <span className="font-mono text-[#0b192c]">
                  {ev.uploaded_by_uid} ({ev.uploaded_by_role})
                </span>
              </div>
              <div>
                Timestamp:{" "}
                <span className="font-mono text-[#0b192c]">
                  {ev.uploaded_at
                    ? new Date(ev.uploaded_at).toLocaleString()
                    : "Pending"}
                </span>
              </div>
              {ev.sha256 && (
                <div className="truncate">
                  SHA-256:{" "}
                  <span className="font-mono text-[#0b192c]">{ev.sha256}</span>
                </div>
              )}
              {ev.observation_id && (
                <div>
                  Observation:{" "}
                  <span className="font-mono text-[#0b192c]">
                    {ev.observation_id}
                  </span>
                </div>
              )}
            </dl>
          </div>
        );
      })}
    </div>
  );
}
