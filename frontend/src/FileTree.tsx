import { FileEntry } from "./api";

export type TreeNode =
  | { type: "dir"; name: string; path: string; children: TreeNode[] }
  | { type: "file"; name: string; path: string; file: FileEntry };

export function buildFileTree(files: FileEntry[]): TreeNode[] {
  const root: TreeNode[] = [];

  for (const file of files) {
    const parts = file.path.split("/");
    let siblings = root;
    let pathSoFar = "";

    for (let index = 0; index < parts.length - 1; index += 1) {
      const name = parts[index];
      pathSoFar = pathSoFar ? `${pathSoFar}/${name}` : name;
      let dir = siblings.find((node): node is TreeNode & { type: "dir" } =>
        node.type === "dir" && node.name === name,
      );
      if (!dir) {
        dir = { type: "dir", name, path: pathSoFar, children: [] };
        siblings.push(dir);
      }
      siblings = dir.children;
    }

    const name = parts[parts.length - 1];
    siblings.push({ type: "file", name, path: file.path, file });
  }

  sortTree(root);
  return root;
}

function sortTree(nodes: TreeNode[]): void {
  nodes.sort((a, b) => {
    if (a.type !== b.type) return a.type === "dir" ? -1 : 1;
    return a.name.localeCompare(b.name);
  });
  for (const node of nodes) {
    if (node.type === "dir") sortTree(node.children);
  }
}

export function filterFileTree(nodes: TreeNode[], query: string): TreeNode[] {
  const lowered = query.toLowerCase();
  const filtered: TreeNode[] = [];

  for (const node of nodes) {
    if (node.type === "file") {
      if (node.path.toLowerCase().includes(lowered)) filtered.push(node);
      continue;
    }

    const matchingChildren = filterFileTree(node.children, query);
    if (matchingChildren.length > 0) {
      filtered.push({ ...node, children: matchingChildren });
    } else if (node.path.toLowerCase().includes(lowered)) {
      filtered.push(node);
    }
  }

  return filtered;
}

export function collectDirectoryPaths(nodes: TreeNode[]): string[] {
  const paths: string[] = [];
  for (const node of nodes) {
    if (node.type !== "dir") continue;
    paths.push(node.path);
    paths.push(...collectDirectoryPaths(node.children));
  }
  return paths;
}

export function ancestorDirectoryPaths(filePath: string): string[] {
  const parts = filePath.split("/");
  const ancestors: string[] = [];
  let pathSoFar = "";
  for (let index = 0; index < parts.length - 1; index += 1) {
    pathSoFar = pathSoFar ? `${pathSoFar}/${parts[index]}` : parts[index];
    ancestors.push(pathSoFar);
  }
  return ancestors;
}

type FileTreeProps = {
  nodes: TreeNode[];
  depth?: number;
  selectedPath: string | null;
  expandedDirs: ReadonlySet<string>;
  onToggleDir: (path: string) => void;
  onSelectFile: (file: FileEntry) => void;
};

export function FileTree({
  nodes,
  depth = 0,
  selectedPath,
  expandedDirs,
  onToggleDir,
  onSelectFile,
}: FileTreeProps) {
  return (
    <>
      {nodes.map((node) => {
        if (node.type === "dir") {
          const expanded = expandedDirs.has(node.path);
          return (
            <div key={node.path}>
              <button
                className="tree-row tree-dir"
                type="button"
                style={{ paddingLeft: 10 + depth * 14 }}
                onClick={() => onToggleDir(node.path)}
              >
                <span className={`tree-chevron ${expanded ? "expanded" : ""}`}>▸</span>
                {node.name}
              </button>
              {expanded && (
                <FileTree
                  nodes={node.children}
                  depth={depth + 1}
                  selectedPath={selectedPath}
                  expandedDirs={expandedDirs}
                  onToggleDir={onToggleDir}
                  onSelectFile={onSelectFile}
                />
              )}
            </div>
          );
        }

        return (
          <button
            className={`tree-row tree-file ${selectedPath === node.path ? "selected" : ""}`}
            key={node.path}
            type="button"
            style={{ paddingLeft: 10 + depth * 14 }}
            onClick={() => onSelectFile(node.file)}
          >
            {node.name}
          </button>
        );
      })}
    </>
  );
}
