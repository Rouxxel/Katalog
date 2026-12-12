import { useCallback, useEffect, useState } from "react";
import { listLibrary } from "../api/client";
import type { LibraryCard, LibraryFilters } from "../api/types";

type Load = (limit: number, offset: number) => Promise<LibraryCard[]>;

export function usePagedCards(load: Load, size: number) {
  const [page, setPage] = useState(0);
  const [revision, setRevision] = useState(0);
  const [previousLoad, setPreviousLoad] = useState(() => load);
  const [result, setResult] = useState<{
    page: number; revision: number; cards: LibraryCard[]; more: boolean; error: string | null;
  } | null>(null);
  if (previousLoad !== load) {
    setPreviousLoad(() => load);
    setPage(0);
    setResult(null);
  }
  useEffect(() => {
    let active = true;
    load(size, size * page).then((batch) => {
      if (!active) return;
      setResult((old) => {
        const cards = page === 0 ? [] : old?.cards ?? [];
        const seen = new Set(cards.map((card) => card.id));
        return { page, revision, cards: [...cards, ...batch.filter((card) => !seen.has(card.id))],
          more: batch.length === size, error: null };
      });
    }).catch((err: unknown) => {
      if (active) setResult((old) => ({ page, revision, cards: old?.cards ?? [], more: false,
        error: err instanceof Error ? err.message : "Could not load books." }));
    });
    return () => { active = false; };
  }, [load, page, revision, size]);
  const refresh = useCallback(() => { setPage(0); setRevision((n) => n + 1); }, []);
  const loading = result?.page !== page || result.revision !== revision;
  return { cards: result?.cards ?? [], error: result?.error ?? null, loading, refresh,
    more: !!result?.more,
    loadMore: () => { if (!loading && result?.more) setPage(page + 1); } };
}

export function useLibrary({ mode, source, q }: LibraryFilters) {
  const load = useCallback((limit: number, offset: number) =>
    listLibrary({ mode, source, q }, limit, offset), [mode, source, q]);
  return usePagedCards(load, 50);
}
