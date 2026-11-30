"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAudioCapture } from "@/hooks/useAudioCapture";
import { WS_BASE_URL, type TokenProvider } from "@/lib/api";
import { isCurrentLiveSession } from "@/lib/liveSessionState";
import type {
  AddObservationResponse,
  LiveServerMessage,
  TranscriptItem,
} from "@/types/receiving";

export type LiveConnectionState =
  | "disconnected"
  | "connecting"
  | "connected"
  | "error";

export type AgentResponseStatus =
  | "idle"
  | "speaking"
  | "interrupted"
  | "responded"
  | "error";

interface UseGeminiLiveOptions {
  caseId: string | null;
  getIdToken: TokenProvider;
  pushToTalk?: boolean;
  onObservationSaved?: (saved: AddObservationResponse) => void;
}

export function useGeminiLive({
  caseId,
  getIdToken,
  pushToTalk = false,
  onObservationSaved,
}: UseGeminiLiveOptions) {
  const [connectionState, setConnectionState] =
    useState<LiveConnectionState>("disconnected");
  const [liveError, setLiveError] = useState<string | null>(null);
  const [activeModel, setActiveModel] = useState<string | null>(null);
  const [transcripts, setTranscripts] = useState<TranscriptItem[]>([]);
  const [audioChunksSent, setAudioChunksSent] = useState<number>(0);
  const [agentResponseStatus, setAgentResponseStatus] =
    useState<AgentResponseStatus>("idle");

  const wsRef = useRef<WebSocket | null>(null);
  const readyRef = useRef<boolean>(false);
  const audioChunksSentRef = useRef<number>(0);
  const sessionSeqRef = useRef<number>(0);
  const activeCaseIdRef = useRef<string | null>(caseId);
  activeCaseIdRef.current = caseId;
  const prevCaseIdRef = useRef<string | null>(caseId);
  const onSavedRef = useRef(onObservationSaved);
  onSavedRef.current = onObservationSaved;

  const appendTranscript = useCallback(
    (speaker: "operator" | "agent" | "system", text: string) => {
      const cleaned = text.trim();
      if (!cleaned) return;
      setTranscripts((prev) => {
        const last = prev[prev.length - 1];
        // Merge streaming incremental fragments from the same speaker
        if (last && last.speaker === speaker && speaker !== "system") {
          const updated = [...prev];
          const needsSpace =
            last.text.length > 0 &&
            !/\s$/.test(last.text) &&
            !/^[,.;!?]/.test(cleaned);
          updated[updated.length - 1] = {
            ...last,
            text: `${last.text}${needsSpace ? " " : ""}${cleaned}`,
          };
          return updated;
        }
        return [
          ...prev,
          {
            id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
            speaker,
            text: cleaned,
            timestamp: new Date().toLocaleTimeString(),
          },
        ];
      });
    },
    []
  );

  const sendJsonSafe = useCallback((payload: Record<string, unknown>): boolean => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN || !readyRef.current) {
      return false;
    }
    // Guard against excessive outbound buffering
    if (ws.bufferedAmount > 512 * 1024) {
      return false;
    }
    ws.send(JSON.stringify(payload));
    return true;
  }, []);

  const {
    permissionState,
    isCapturing,
    isOperatorSpeaking,
    isAgentSpeaking,
    pttActive,
    setPttActive,
    startCapture,
    stopCapture,
    enqueuePlaybackPcm24k,
    stopPlayback,
  } = useAudioCapture({
    pushToTalk,
    onPcm16Chunk: (base64Pcm) => {
      const sent = sendJsonSafe({
        type: "audio",
        mime_type: "audio/pcm;rate=16000",
        data: base64Pcm,
      });
      if (sent) {
        audioChunksSentRef.current += 1;
        if (
          audioChunksSentRef.current === 1 ||
          audioChunksSentRef.current % 8 === 0
        ) {
          setAudioChunksSent(audioChunksSentRef.current);
        }
      }
    },
  });

  const stopSession = useCallback(() => {
    sessionSeqRef.current += 1;
    readyRef.current = false;
    audioChunksSentRef.current = 0;
    setAudioChunksSent(0);
    setAgentResponseStatus("idle");
    stopCapture();
    stopPlayback();

    const ws = wsRef.current;
    wsRef.current = null;
    if (ws) {
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      if (ws.readyState === WebSocket.OPEN) {
        try {
          ws.send(JSON.stringify({ type: "stop" }));
        } catch {
          // Ignore send failure on close
        }
      }
      ws.close();
    }
    setConnectionState("disconnected");
  }, [stopCapture, stopPlayback]);

  useEffect(() => {
    activeCaseIdRef.current = caseId;
    if (prevCaseIdRef.current === caseId) {
      return;
    }
    prevCaseIdRef.current = caseId;
    stopSession();
    setTranscripts([]);
    setLiveError(null);
    setActiveModel(null);
  }, [caseId, stopSession]);

  const startSession = useCallback(async () => {
    if (!caseId) {
      setLiveError("Create or select a receiving case before starting voice.");
      return;
    }
    if (
      wsRef.current &&
      (wsRef.current.readyState === WebSocket.OPEN ||
        wsRef.current.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    const targetCaseId = caseId;
    const seq = ++sessionSeqRef.current;
    const isStale = (socket?: WebSocket) =>
      !isCurrentLiveSession(
        {
          sessionSeq: sessionSeqRef.current,
          activeCaseId: activeCaseIdRef.current,
        },
        seq,
        targetCaseId
      ) ||
      (socket !== undefined && wsRef.current !== socket);

    setLiveError(null);
    setConnectionState("connecting");
    setAgentResponseStatus("idle");
    audioChunksSentRef.current = 0;
    setAudioChunksSent(0);
    readyRef.current = false;

    const token = await getIdToken(false);
    if (isStale()) {
      return;
    }
    if (!token) {
      setConnectionState("error");
      setLiveError("Authentication token unavailable. Please sign in again.");
      return;
    }

    const ws = new WebSocket(`${WS_BASE_URL}/api/v1/live/ws`);
    wsRef.current = ws;

    ws.onopen = () => {
      if (isStale(ws)) {
        ws.close();
        return;
      }
      ws.send(
        JSON.stringify({
          type: "auth",
          token,
          case_id: targetCaseId,
        })
      );
    };

    ws.onmessage = async (event: MessageEvent<string>) => {
      if (isStale(ws)) {
        return;
      }

      let msg: LiveServerMessage;
      try {
        msg = JSON.parse(event.data) as LiveServerMessage;
      } catch {
        return;
      }

      if (msg.type === "session_ready") {
        if (msg.case_id !== targetCaseId || isStale(ws)) {
          ws.close();
          return;
        }
        readyRef.current = true;
        setActiveModel(msg.model);
        setConnectionState("connected");
        appendTranscript(
          "system",
          `Connected to ${msg.model} for case ${msg.case_id} (v${msg.case_version}).`
        );
        const micOk = await startCapture();
        if (isStale(ws)) {
          stopCapture();
          return;
        }
        if (!micOk) {
          appendTranscript(
            "system",
            "Microphone unavailable or denied — you can type Hinglish/English turns below or use the manual observation form."
          );
        }
        return;
      }

      if (msg.type === "audio") {
        setAgentResponseStatus("speaking");
        enqueuePlaybackPcm24k(msg.data);
        return;
      }

      if (msg.type === "interrupted") {
        stopPlayback();
        setAgentResponseStatus("interrupted");
        appendTranscript("system", "Agent interrupted by operator.");
        return;
      }

      if (msg.type === "transcript") {
        appendTranscript(msg.speaker, msg.text);
        return;
      }

      if (msg.type === "observation_saved") {
        if (msg.payload.case.case_id !== targetCaseId || isStale(ws)) {
          return;
        }
        const obs = msg.payload.observation;
        appendTranscript(
          "system",
          `Backend persisted observation #${obs.sequence_number} (v${obs.case_version}): ${obs.physical_qty} physical, ${obs.damaged_qty} damaged, ${msg.payload.reconciliation.good_qty} good.`
        );
        onSavedRef.current?.(msg.payload);
        return;
      }

      if (msg.type === "tool_rejected") {
        appendTranscript(
          "system",
          `Observation not saved (${msg.error_code || "REJECTED"}): ${msg.detail || "Validation error"}`
        );
        return;
      }

      if (msg.type === "turn_complete") {
        setAgentResponseStatus((prev) =>
          prev === "interrupted" ? "interrupted" : "responded"
        );
        return;
      }

      if (msg.type === "error") {
        setLiveError(msg.detail || "Gemini Live session error.");
        setConnectionState("error");
        setAgentResponseStatus("error");
      }
    };

    ws.onerror = () => {
      if (isStale(ws)) {
        return;
      }
      setLiveError("WebSocket connection error. Verify backend is running.");
      setConnectionState("error");
      setAgentResponseStatus("error");
    };

    ws.onclose = (ev) => {
      if (isStale(ws)) {
        return;
      }
      readyRef.current = false;
      stopCapture();
      stopPlayback();
      wsRef.current = null;
      if (ev.code === 4401 || ev.code === 4403) {
        setLiveError("Voice session rejected: authentication or role check failed.");
        setConnectionState("error");
        setAgentResponseStatus("error");
      } else {
        setConnectionState((prev) => (prev === "error" ? "error" : "disconnected"));
      }
    };
  }, [
    appendTranscript,
    caseId,
    enqueuePlaybackPcm24k,
    getIdToken,
    startCapture,
    stopCapture,
    stopPlayback,
  ]);

  const sendTextTurn = useCallback(
    (text: string) => {
      const trimmed = text.trim();
      if (!trimmed) return;
      appendTranscript("operator", trimmed);
      sendJsonSafe({ type: "text", text: trimmed });
    },
    [appendTranscript, sendJsonSafe]
  );

  const notifyEvidenceAttached = useCallback(
    (evidenceId: string) => {
      sendJsonSafe({ type: "evidence_attached", evidence_id: evidenceId });
      appendTranscript(
        "system",
        `Uploaded photo evidence ${evidenceId} attached to session.`
      );
    },
    [appendTranscript, sendJsonSafe]
  );

  const signalAudioTurnEnd = useCallback(() => {
    sendJsonSafe({ type: "audio_stream_end" });
  }, [sendJsonSafe]);

  useEffect(() => {
    return () => {
      stopSession();
    };
  }, [stopSession]);

  return {
    connectionState,
    liveError,
    activeModel,
    transcripts,
    permissionState,
    isCapturing,
    isOperatorSpeaking,
    isAgentSpeaking,
    audioChunksSent,
    agentResponseStatus,
    pttActive,
    setPttActive,
    startSession,
    stopSession,
    sendTextTurn,
    notifyEvidenceAttached,
    signalAudioTurnEnd,
  };
}
