import { useCallback, useEffect, useRef, useState } from "react";
import { transcribeAudio } from "../api/client.ts";

export const MAX_RECORDING_MS = 60_000;

export type RecorderState = "idle" | "recording" | "transcribing";

const PREFERRED_TYPES = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];

/** True when the browser can capture audio. Safe to call during render. */
export function isRecordingSupported(): boolean {
  return (
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function" &&
    typeof MediaRecorder !== "undefined"
  );
}

function pickMimeType(): string | undefined {
  if (typeof MediaRecorder.isTypeSupported !== "function") return undefined;
  return PREFERRED_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
}

function describeMicError(err: unknown): string {
  const name = err instanceof Error || err instanceof DOMException ? err.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") {
    return "Microphone access was denied. Allow it in the browser's site settings and try again.";
  }
  if (name === "NotFoundError" || name === "OverconstrainedError") {
    return "No microphone was found. Connect one and try again.";
  }
  if (name === "NotReadableError") {
    return "The microphone is in use by another application.";
  }
  return "Could not start recording.";
}

function describeTranscribeError(err: unknown): string {
  const detail = err instanceof Error && err.message ? ` ${err.message}` : "";
  return `Transcription failed.${detail}`;
}

interface UseRecorderOptions {
  onTranscript: (transcript: string) => void;
}

export interface Recorder {
  supported: boolean;
  state: RecorderState;
  error: string | null;
  start: () => Promise<void>;
  stop: () => void;
  toggle: () => void;
}

export function useRecorder({ onTranscript }: UseRecorderOptions): Recorder {
  const [state, setState] = useState<RecorderState>("idle");
  const [error, setError] = useState<string | null>(null);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const aliveRef = useRef(true);
  const startingRef = useRef(false);
  const onTranscriptRef = useRef(onTranscript);

  useEffect(() => {
    onTranscriptRef.current = onTranscript;
  }, [onTranscript]);

  const releaseStream = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
      const recorder = recorderRef.current;
      recorderRef.current = null;
      if (recorder && recorder.state !== "inactive") {
        recorder.ondataavailable = null;
        recorder.onstop = null;
        try {
          recorder.stop();
        } catch {
          // already stopped
        }
      }
      releaseStream();
    };
  }, [releaseStream]);

  const stop = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
  }, []);

  const start = useCallback(async () => {
    if (!isRecordingSupported() || recorderRef.current || startingRef.current) return;
    startingRef.current = true;
    setError(null);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      startingRef.current = false;
      if (aliveRef.current) setError(describeMicError(err));
      return;
    }
    startingRef.current = false;
    if (!aliveRef.current) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }

    let recorder: MediaRecorder;
    try {
      const mimeType = pickMimeType();
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    } catch {
      stream.getTracks().forEach((track) => track.stop());
      setError("Could not start recording.");
      return;
    }

    streamRef.current = stream;
    recorderRef.current = recorder;
    chunksRef.current = [];

    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data && event.data.size > 0) chunksRef.current.push(event.data);
    };
    recorder.onstop = () => {
      const type = recorder.mimeType || "audio/webm";
      const blob = new Blob(chunksRef.current, { type });
      chunksRef.current = [];
      recorderRef.current = null;
      releaseStream();
      if (!aliveRef.current) return;
      if (blob.size === 0) {
        setState("idle");
        setError("No audio was captured. Try again.");
        return;
      }
      setState("transcribing");
      transcribeAudio(blob)
        .then((res) => {
          if (!aliveRef.current) return;
          const transcript = res.transcript.trim();
          if (transcript === "") {
            setError("No speech was detected. Try again.");
          } else {
            onTranscriptRef.current(transcript);
          }
        })
        .catch((err: unknown) => {
          if (aliveRef.current) setError(describeTranscribeError(err));
        })
        .finally(() => {
          if (aliveRef.current) setState("idle");
        });
    };

    recorder.start();
    setState("recording");
    timerRef.current = setTimeout(stop, MAX_RECORDING_MS);
  }, [releaseStream, stop]);

  const toggle = useCallback(() => {
    if (state === "recording") stop();
    else if (state === "idle") void start();
  }, [state, start, stop]);

  return { supported: isRecordingSupported(), state, error, start, stop, toggle };
}
