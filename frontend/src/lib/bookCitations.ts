import type { LibraryCard, SourceCitation } from "../api/types";

export function citationMetadata(source: SourceCitation): string[] {
  const { publication_type, publication_year, venue, doi, evidence_level } = source;
  return [
    publication_type?.replaceAll("-", " "),
    publication_year?.toString(),
    venue,
    doi && `DOI ${doi}`,
    evidence_level === "abstract" ? "Abstract-only evidence" : evidence_level === "web_excerpt" ? "Web excerpt" : undefined,
  ].filter((value): value is string => Boolean(value));
}

/** Number sources in reading order while keeping each published card's own IDs untouched. */
export function collectBookCitations(root: LibraryCard, child?: LibraryCard | null) {
  const sources: SourceCitation[] = [];
  const byUrl = new Map<string, number>();
  function mapCard(card: LibraryCard): LibraryCard {
    const ids = new Map<number, number>();
    for (const citation of card.citations) {
      let key: string;
      try {
        const url = new URL(citation.url);
        if (!["https:", "http:"].includes(url.protocol) || url.username || url.password) continue;
        key = url.href;
      } catch { continue; }
      // The same URL can be used as different evidence in the book and its follow-up.
      const evidenceKey = `${key}\n${citation.evidence_level ?? ""}`;
      let number = byUrl.get(evidenceKey);
      if (number === undefined) {
        number = sources.length + 1;
        byUrl.set(evidenceKey, number);
        sources.push({ ...citation, url: key, id: number });
      }
      ids.set(citation.id, number);
    }
    const prose = (s: string) => s.replace(/\[(\d+)\]/g, (_, n: string) =>
      ids.has(Number(n)) ? `[${ids.get(Number(n))}]` : "");
    const e = card.explanation_sections;
    const v = card.verification_report;
    return { ...card, summary: prose(card.summary), citations: [],
      explanation_sections: e && { mental_model: prose(e.mental_model), deep_dive: prose(e.deep_dive),
        nuances_and_misconceptions: prose(e.nuances_and_misconceptions), curiosity_prompt: prose(e.curiosity_prompt) },
      verification_report: v && { ...v, confidence_note: prose(v.confidence_note), missing_context: prose(v.missing_context),
        claims: v.claims.map((claim) => ({ ...claim, claim: prose(claim.claim), explanation: prose(claim.explanation),
          citation_ids: [...new Set(claim.citation_ids.flatMap((id) => ids.has(id) ? [ids.get(id)!] : []))] })) },
    };
  }
  const book = mapCard(root);
  const answer = child ? mapCard(child) : null;
  return { book, answer, sources };
}
