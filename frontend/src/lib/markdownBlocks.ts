// UI-only: block-level parsing for the markdown subset in markdown.tsx. Pure text in, blocks out.

export type Block =
  | { type: "p"; text: string }
  | { type: "h"; text: string }
  | { type: "ol"; start: number; items: string[] }
  | { type: "ul"; items: string[] };

const OL_ITEM = /^\s{0,3}(\d{1,3})[.)]\s+(\S.*)$/;
const UL_ITEM = /^\s{0,3}[-*\u2022]\s+(\S.*)$/;
const HEADING = /^\s{0,3}#{1,6}\s+(\S.*?)\s*#*\s*$/;

/**
 * Splits list items that arrived run together on one line ("1. A. 2. B. 3. C") onto their own lines.
 * Conservative: the line must start with "1. " and the markers must then count up in order.
 */
export function expandInlineLists(text: string): string {
  return text
    .split("\n")
    .map((line) => {
      const first = /^(\s{0,3})1[.)]\s+\S/.exec(line);
      if (!first) return line;
      let out = line;
      let from = first[0].length;
      let n = 2;
      for (;;) {
        const marker = new RegExp(`\\s${n}([.)])\\s+(?=\\S)`, "g");
        marker.lastIndex = from;
        const found = marker.exec(out);
        if (!found) break;
        const prefix = out.slice(0, found.index).replace(/\s+$/, "");
        const replacement = `\n${n}${found[1]} `;
        out = prefix + replacement + out.slice(found.index + found[0].length);
        from = prefix.length + replacement.length;
        n += 1;
      }
      return out;
    })
    .join("\n");
}

/** Parses text into paragraphs, subheads and lists. Continuation lines of a list item must be indented. */
export function parseBlocks(input: string): Block[] {
  const lines = expandInlineLists(input.replace(/\r\n?/g, "\n")).split("\n");
  const blocks: Block[] = [];
  let para: string[] = [];
  const flush = () => {
    if (para.length) blocks.push({ type: "p", text: para.join("\n") });
    para = [];
  };
  const lastList = () => {
    const last = blocks[blocks.length - 1];
    return last && (last.type === "ol" || last.type === "ul") ? last : undefined;
  };

  let inItem = false;
  for (const line of lines) {
    if (!line.trim()) {
      flush();
      inItem = false;
      continue;
    }
    const ol = OL_ITEM.exec(line);
    const ul = ol ? null : UL_ITEM.exec(line);
    const heading = ol || ul ? null : HEADING.exec(line);
    if (ol || ul) {
      flush();
      const type = ol ? "ol" : "ul";
      const text = (ol ? ol[2] : ul?.[1]) ?? "";
      const list = lastList();
      if (list && list.type === type) {
        list.items.push(text);
      } else if (ol) {
        blocks.push({ type: "ol", start: Number(ol[1]), items: [text] });
      } else {
        blocks.push({ type: "ul", items: [text] });
      }
      inItem = true;
    } else if (heading) {
      flush();
      blocks.push({ type: "h", text: heading[1] ?? "" });
      inItem = false;
    } else if (inItem && /^\s+/.test(line)) {
      const list = lastList();
      if (list) list.items[list.items.length - 1] += `\n${line.trim()}`;
    } else {
      inItem = false;
      para.push(line.trim());
    }
  }
  flush();
  return blocks;
}
