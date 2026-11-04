import hljs from "highlight.js/lib/core";
import cpp from "highlight.js/lib/languages/cpp";
import csharp from "highlight.js/lib/languages/csharp";
import go from "highlight.js/lib/languages/go";
import java from "highlight.js/lib/languages/java";
import javascript from "highlight.js/lib/languages/javascript";
import kotlin from "highlight.js/lib/languages/kotlin";
import python from "highlight.js/lib/languages/python";
import rust from "highlight.js/lib/languages/rust";
import typescript from "highlight.js/lib/languages/typescript";

hljs.registerLanguage("cpp", cpp);
hljs.registerLanguage("csharp", csharp);
hljs.registerLanguage("go", go);
hljs.registerLanguage("java", java);
hljs.registerLanguage("javascript", javascript);
hljs.registerLanguage("kotlin", kotlin);
hljs.registerLanguage("python", python);
hljs.registerLanguage("rust", rust);
hljs.registerLanguage("typescript", typescript);

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

/**
 * Highlights a single line of source independently of the rest of the file.
 * This loses cross-line token context (e.g. multi-line strings render
 * unhighlighted) but keeps rendering safe and fast for files with thousands
 * of lines, and avoids coupling to a DOM-based highlighting plugin.
 */
export function highlightLine(line: string, language: string | null): string {
  if (!language || !hljs.getLanguage(language)) return escapeHtml(line);
  try {
    return hljs.highlight(line, { language }).value;
  } catch {
    return escapeHtml(line);
  }
}
