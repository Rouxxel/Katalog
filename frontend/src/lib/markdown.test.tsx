// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Markdown } from "./markdown.tsx";
import { expandInlineLists, parseBlocks } from "./markdownBlocks.ts";

afterEach(cleanup);

function html(text: string): string {
  const { container } = render(<Markdown text={text} />);
  return container.innerHTML;
}

describe("Markdown", () => {
  it("renders paragraphs and single line breaks", () => {
    expect(html("One\nTwo\n\nThree")).toBe("<p>One<br>Two</p><p>Three</p>");
  });

  it("renders bold, italic (both forms) and inline code", () => {
    expect(html("a **b** *c* _d_ `e`")).toBe("<p>a <strong>b</strong> <em>c</em> <em>d</em> <code>e</code></p>");
  });

  it("leaves snake_case and lone asterisks alone", () => {
    expect(html("use snake_case_name and 2 * 3")).toBe("<p>use snake_case_name and 2 * 3</p>");
  });

  it("renders numbered and bulleted lists", () => {
    expect(html("1. a\n2) b")).toBe('<ol start="1"><li>a</li><li>b</li></ol>');
    expect(html("- a\n* b")).toBe("<ul><li>a</li><li>b</li></ul>");
  });

  it("keeps the start number of a list that continues from an earlier page", () => {
    expect(html("3. c\n4. d")).toBe('<ol start="3"><li>c</li><li>d</li></ol>');
  });

  it("renders ### headings as subheads", () => {
    expect(html("### Part\nBody")).toBe('<p class="md-subhead">Part</p><p>Body</p>');
  });

  it("splits list items that arrive inline on one line", () => {
    const text = "1. **Light** – NADPH [1] [3]. 2. **Calvin cycle** – stroma [2]. 3. **Overall** – 6 CO2 + 6 H2O.";
    const [block] = parseBlocks(text);
    expect(block).toEqual({
      type: "ol",
      start: 1,
      items: ["**Light** – NADPH [1] [3].", "**Calvin cycle** – stroma [2].", "**Overall** – 6 CO2 + 6 H2O."],
    });
  });

  it("does not split ordinary numbers in a sentence", () => {
    expect(expandInlineLists("Use 6 CO2 and version 2. Then 3. more")).toBe("Use 6 CO2 and version 2. Then 3. more");
    expect(parseBlocks("Step 1. Mix. 2. Stir.")).toEqual([{ type: "p", text: "Step 1. Mix. 2. Stir." }]);
    expect(expandInlineLists("1. only one item. See 3. below")).toBe("1. only one item. See 3. below");
  });

  it("passes leaf text through renderText, including inside bold and list items", () => {
    const { container } = render(
      <Markdown text={"**A [1]**\n\n1. x [2]"} renderText={(s) => <span className="leaf">{s.replace(/\[(\d)\]/g, "<$1>")}</span>} />,
    );
    expect(container.querySelector("strong .leaf")?.textContent).toBe("A <1>");
    expect(container.querySelector("li .leaf")?.textContent).toBe("x <2>");
  });

  it("shows HTML as text and never creates elements from it", () => {
    const { container } = render(<Markdown text={"<img src=x onerror=alert(1)> and <b>hi</b>"} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toBe("<img src=x onerror=alert(1)> and <b>hi</b>");
  });
});