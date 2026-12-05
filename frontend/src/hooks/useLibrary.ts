import { useCallback, useEffect, useState } from "react";
import { listLibrary } from "../api/client";
import type { LibraryCard, LibraryFilters } from "../api/types";

interface Result {
  key: string;
  cards: LibraryCard[];
  error: string | null;
}

export interface UseLibrary {
  cards: LibraryCard[];
  loading: boolean;
  error: string | null;
  refresh(): void;
}

export function useLibrary(filters: LibraryFilters): UseLibrary {
  const { mode, source, q } = filters;
  const [nonce, setNonce] = useState(0);
  const [result, setResult] = useState<Result | null>(null);
  const key = JSON.stringify([mode, source, q, nonce]);

  useEffect(() => {
    let cancelled = false;
    listLibrary({ mode, source, q })
      .then((cards) => {
        if (!cancelled) setResult({ key, cards, error: null });
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const error = err instanceof Error ? err.message : "Could not load the library";
          setResult({ key, cards: [], error });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [mode, source, q, key]);

  const refresh = useCallback(() => setNonce((n) => n + 1), []);

  const current = result?.key === key ? result : null;
  return {
    cards: current?.cards ?? result?.cards ?? [],
    loading: current === null,
    error: current?.error ?? null,
    refresh,
  };
}
