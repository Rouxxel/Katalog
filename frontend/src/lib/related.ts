import type { LibraryCard, LibraryCardDetail } from "../api/types.ts";

/**
 * Resolves related card ids to cards, keeping the order of `ids`. Cards already
 * loaded are reused; the rest are fetched. Ids that cannot be fetched are skipped,
 * as are duplicates and the id of the card itself.
 */
export async function resolveRelated(
  ids: string[],
  known: LibraryCard[],
  fetchCard: (id: string) => Promise<LibraryCardDetail>,
  selfId?: string,
): Promise<LibraryCard[]> {
  const byId = new Map(known.map((card) => [card.id, card]));
  const unique = ids.filter((id, i) => id !== selfId && ids.indexOf(id) === i);
  const resolved = await Promise.all(
    unique.map(async (id): Promise<LibraryCard | null> => {
      const hit = byId.get(id);
      if (hit) return hit;
      try {
        return (await fetchCard(id)).card;
      } catch {
        return null;
      }
    }),
  );
  return resolved.filter((card): card is LibraryCard => card !== null);
}
