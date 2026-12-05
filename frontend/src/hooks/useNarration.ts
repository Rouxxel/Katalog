import { useCallback, useEffect, useRef, useState } from "react";
import { narrateCard } from "../api/client.ts";
import { audioUrl } from "../api/config.ts";

export type NarrationStatus = "idle" | "loading" | "playing" | "error";

export const NARRATION_ERROR = "Narration unavailable";

interface NarrationSubject {
  id: string;
  audio_url?: string;
}

interface ActiveNarration {
  audio: HTMLAudioElement;
  setStatus: (status: NarrationStatus) => void;
}

/** Only one narration plays at a time across the app. */
let active: ActiveNarration | null = null;

function claim(next: ActiveNarration): void {
  if (active && active !== next) {
    active.audio.pause();
    active.setStatus("idle");
  }
  active = next;
}

function release(current: ActiveNarration): void {
  if (active === current) active = null;
}

export function useNarration(card: NarrationSubject) {
  const [status, setStatus] = useState<NarrationStatus>("idle");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const entryRef = useRef<ActiveNarration | null>(null);
  const loadingRef = useRef(false);
  const mountedRef = useRef(true);

  const updateStatus = useCallback((next: NarrationStatus) => {
    if (mountedRef.current) setStatus(next);
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      const entry = entryRef.current;
      if (entry) {
        entry.audio.pause();
        release(entry);
      }
    };
  }, []);

  const play = useCallback(
    async (audio: HTMLAudioElement, entry: ActiveNarration) => {
      claim(entry);
      try {
        await audio.play();
        if (active === entry) updateStatus("playing");
      } catch {
        release(entry);
        updateStatus("error");
      }
    },
    [updateStatus],
  );

  const toggle = useCallback(async () => {
    if (loadingRef.current) return;

    const current = audioRef.current;
    const entry = entryRef.current;
    if (current && entry && status === "playing") {
      current.pause();
      release(entry);
      updateStatus("idle");
      return;
    }
    if (current && entry) {
      await play(current, entry);
      return;
    }

    let url = card.audio_url;
    if (!url) {
      loadingRef.current = true;
      updateStatus("loading");
      try {
        url = (await narrateCard(card.id)).audio_url;
      } catch {
        loadingRef.current = false;
        updateStatus("error");
        return;
      }
      loadingRef.current = false;
      if (!mountedRef.current) return;
    }

    const audio = new Audio(audioUrl(url));
    const created: ActiveNarration = { audio, setStatus: updateStatus };
    audio.addEventListener("ended", () => {
      release(created);
      updateStatus("idle");
    });
    audio.addEventListener("error", () => {
      release(created);
      updateStatus("error");
    });
    audioRef.current = audio;
    entryRef.current = created;
    await play(audio, created);
  }, [card.audio_url, card.id, play, status, updateStatus]);

  return {
    status,
    error: status === "error" ? NARRATION_ERROR : null,
    toggle,
  };
}
