"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  base64ToInt16,
  computeRmsLevel,
  downsampleFloat32ToInt16Pcm,
  int16ToBase64,
  int16ToFloat32,
} from "@/lib/audio";

export type MicPermissionState = "idle" | "requesting" | "granted" | "denied" | "unsupported";

interface UseAudioCaptureOptions {
  onPcm16Chunk: (base64Pcm: string) => void;
  pushToTalk?: boolean;
}

export function useAudioCapture({
  onPcm16Chunk,
  pushToTalk = false,
}: UseAudioCaptureOptions) {
  const [permissionState, setPermissionState] = useState<MicPermissionState>("idle");
  const [isCapturing, setIsCapturing] = useState(false);
  const [isOperatorSpeaking, setIsOperatorSpeaking] = useState(false);
  const [isAgentSpeaking, setIsAgentSpeaking] = useState(false);
  const [pttActive, setPttActive] = useState(false);

  const onChunkRef = useRef(onPcm16Chunk);
  onChunkRef.current = onPcm16Chunk;

  const pushToTalkRef = useRef(pushToTalk);
  pushToTalkRef.current = pushToTalk;

  const pttActiveRef = useRef(pttActive);
  pttActiveRef.current = pttActive;

  const streamRef = useRef<MediaStream | null>(null);
  const captureCtxRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const sourceRef = useRef<MediaStreamAudioSourceNode | null>(null);
  const silentGainRef = useRef<GainNode | null>(null);

  const playbackCtxRef = useRef<AudioContext | null>(null);
  const nextPlayTimeRef = useRef<number>(0);
  const activeSourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());

  const stopPlayback = useCallback(() => {
    for (const src of activeSourcesRef.current) {
      try {
        src.stop();
      } catch {
        // Ignore already-stopped buffer sources
      }
    }
    activeSourcesRef.current.clear();
    if (playbackCtxRef.current) {
      nextPlayTimeRef.current = playbackCtxRef.current.currentTime;
    }
    setIsAgentSpeaking(false);
  }, []);

  const stopCapture = useCallback(() => {
    if (processorRef.current) {
      processorRef.current.onaudioprocess = null;
      try {
        processorRef.current.disconnect();
      } catch {
        // Ignore disconnect errors
      }
      processorRef.current = null;
    }
    if (sourceRef.current) {
      try {
        sourceRef.current.disconnect();
      } catch {
        // Ignore disconnect errors
      }
      sourceRef.current = null;
    }
    if (silentGainRef.current) {
      try {
        silentGainRef.current.disconnect();
      } catch {
        // Ignore
      }
      silentGainRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (captureCtxRef.current) {
      void captureCtxRef.current.close().catch(() => undefined);
      captureCtxRef.current = null;
    }
    setIsCapturing(false);
    setIsOperatorSpeaking(false);
    setPttActive(false);
  }, []);

  const startCapture = useCallback(async (): Promise<boolean> => {
    if (
      typeof window === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      setPermissionState("unsupported");
      return false;
    }

    stopCapture();
    setPermissionState("requesting");

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });

      const ctx = new AudioContext();
      if (ctx.state === "suspended") {
        await ctx.resume();
      }

      const source = ctx.createMediaStreamSource(stream);
      const processor = ctx.createScriptProcessor(2048, 1, 1);
      const silentGain = ctx.createGain();
      silentGain.gain.value = 0;

      processor.onaudioprocess = (event: AudioProcessingEvent) => {
        const input = event.inputBuffer.getChannelData(0);
        const rms = computeRmsLevel(input);

        if (pushToTalkRef.current && !pttActiveRef.current) {
          setIsOperatorSpeaking(false);
          return;
        }

        setIsOperatorSpeaking(rms > 0.015);
        const pcm16 = downsampleFloat32ToInt16Pcm(input, ctx.sampleRate, 16000);
        if (pcm16.length > 0) {
          onChunkRef.current(int16ToBase64(pcm16));
        }
      };

      source.connect(processor);
      processor.connect(silentGain);
      silentGain.connect(ctx.destination);

      streamRef.current = stream;
      captureCtxRef.current = ctx;
      sourceRef.current = source;
      processorRef.current = processor;
      silentGainRef.current = silentGain;

      setPermissionState("granted");
      setIsCapturing(true);
      return true;
    } catch {
      setPermissionState("denied");
      stopCapture();
      return false;
    }
  }, [stopCapture]);

  const enqueuePlaybackPcm24k = useCallback((base64Pcm: string) => {
    if (typeof window === "undefined" || !base64Pcm) return;

    const pcm16 = base64ToInt16(base64Pcm);
    if (pcm16.length === 0) return;

    if (!playbackCtxRef.current) {
      playbackCtxRef.current = new AudioContext({ sampleRate: 24000 });
      nextPlayTimeRef.current = playbackCtxRef.current.currentTime;
    }
    const ctx = playbackCtxRef.current;
    if (ctx.state === "suspended") {
      void ctx.resume().catch(() => undefined);
    }

    const float32 = int16ToFloat32(pcm16);
    const buffer = ctx.createBuffer(1, float32.length, 24000);
    buffer.getChannelData(0).set(float32);

    const src = ctx.createBufferSource();
    src.buffer = buffer;
    src.connect(ctx.destination);

    const startAt = Math.max(ctx.currentTime + 0.015, nextPlayTimeRef.current);
    nextPlayTimeRef.current = startAt + buffer.duration;

    activeSourcesRef.current.add(src);
    setIsAgentSpeaking(true);
    src.onended = () => {
      activeSourcesRef.current.delete(src);
      if (activeSourcesRef.current.size === 0) {
        setIsAgentSpeaking(false);
      }
    };
    src.start(startAt);
  }, []);

  useEffect(() => {
    return () => {
      stopCapture();
      stopPlayback();
      if (playbackCtxRef.current) {
        void playbackCtxRef.current.close().catch(() => undefined);
        playbackCtxRef.current = null;
      }
    };
  }, [stopCapture, stopPlayback]);

  return {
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
  };
}
