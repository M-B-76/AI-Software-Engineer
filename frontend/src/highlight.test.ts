import { describe, expect, it } from "vitest";

import { highlightLine } from "./highlight";

describe("highlightLine", () => {
  it("wraps Python keywords in a token span", () => {
    const html = highlightLine("class Service:", "python");

    expect(html).toContain('class="hljs-keyword"');
    expect(html).toContain("class");
  });

  it("escapes HTML-significant characters for an unsupported language", () => {
    const html = highlightLine("if (a < b && b > c) {}", "unknown-language");

    expect(html).toBe("if (a &lt; b &amp;&amp; b &gt; c) {}");
  });

  it("escapes HTML-significant characters when no language is given", () => {
    const html = highlightLine("<script>", null);

    expect(html).toBe("&lt;script&gt;");
  });

  it("highlights TypeScript as well as Python", () => {
    const html = highlightLine("const x: number = 1;", "typescript");

    expect(html).toContain("hljs-");
  });
});
