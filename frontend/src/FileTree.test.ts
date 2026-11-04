import { describe, expect, it } from "vitest";

import { FileEntry } from "./api";
import { ancestorDirectoryPaths, buildFileTree, collectDirectoryPaths } from "./FileTree";

function entry(path: string): FileEntry {
  return { path, kind: "source", language: "python", size: 10 };
}

describe("buildFileTree", () => {
  it("nests files under their directories and sorts folders before files", () => {
    const tree = buildFileTree([
      entry("README.md"),
      entry("src/app.py"),
      entry("src/utils/helpers.py"),
    ]);

    expect(tree.map((node) => node.name)).toEqual(["src", "README.md"]);
    const src = tree[0];
    if (src.type !== "dir") throw new Error("expected dir");
    expect(src.children.map((node) => node.name)).toEqual(["utils", "app.py"]);
  });

  it("groups files that share a directory under the same node", () => {
    const tree = buildFileTree([entry("src/a.py"), entry("src/b.py")]);

    expect(tree).toHaveLength(1);
    const src = tree[0];
    if (src.type !== "dir") throw new Error("expected dir");
    expect(src.children.map((node) => node.name)).toEqual(["a.py", "b.py"]);
  });
});

describe("collectDirectoryPaths", () => {
  it("returns every directory path in the tree", () => {
    const tree = buildFileTree([entry("src/utils/helpers.py"), entry("docs/guide.md")]);

    expect(collectDirectoryPaths(tree).sort()).toEqual(["docs", "src", "src/utils"]);
  });
});

describe("ancestorDirectoryPaths", () => {
  it("returns each ancestor directory for a nested file", () => {
    expect(ancestorDirectoryPaths("src/utils/helpers.py")).toEqual(["src", "src/utils"]);
  });

  it("returns an empty list for a top-level file", () => {
    expect(ancestorDirectoryPaths("README.md")).toEqual([]);
  });
});
