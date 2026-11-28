#!/usr/bin/env python3
"""ctx.py - compact codebase context builder for AI coding agents.

Scans a directory (or single file) and emits a condensed, structured
summary: file tree with line counts, imports, constants, classes and
functions (with signatures), and TODO/FIXME markers. Designed to give
an AI agent (or a human) a fast, token-efficient overview of a codebase.

Usage:
    py ctx.py <path> [--json] [--ext .py,.js] [--max-files 50]
               [--max-symbols 40]

Examples:
    py ctx.py ..\\my-project
    py ctx.py . --json
    py ctx.py . --ext .ts,.tsx --max-files 20
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from typing import List, Optional

IGNORED_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv", "venv",
    "env", "dist", "build", "out", ".next", ".cache", ".idea", ".vscode",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "target", "vendor",
    "coverage", ".tox", "bin", "obj",
}
IGNORED_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Cargo.lock",
    "go.sum", "composer.lock", "poetry.lock",
}

LANG_BY_EXT = {
    ".py": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript",
    ".rs": "rust", ".go": "go",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp",
    ".hpp": "cpp",
    ".java": "java", ".rb": "ruby", ".php": "php", ".cs": "csharp",
    ".swift": "swift", ".kt": "kotlin", ".scala": "scala",
    ".sh": "shell", ".ps1": "powershell",
    ".md": "markdown", ".txt": "text", ".rst": "text",
    ".json": "json", ".yml": "yaml", ".yaml": "yaml", ".toml": "toml",
    ".html": "html", ".css": "css", ".scss": "scss", ".less": "less",
    ".sql": "sql", ".xml": "xml", ".ini": "ini",
}

GENERIC_LANGS = {
    "javascript", "typescript", "rust", "go", "c", "cpp", "java",
    "ruby", "csharp", "kotlin", "php", "swift", "scala",
}

TODO_RE = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b")

# Heuristic symbol extraction for non-Python languages.
GENERIC = {
    "imports": [
        re.compile(r"^\s*import\s+.*?from\s+['\"]([^'\"]+)['\"]"),
        re.compile(r"^\s*import\s+['\"]([^'\"]+)['\"]"),
        re.compile(r"^\s*use\s+([\w:]+)\s*;"),
        re.compile(r"^\s*#include\s*[<\"]([^>\"]+)[>\"]"),
    ],
    "functions": [
        re.compile(r"^\s*(?:export\s+default\s+)?(?:async\s+)?function\s+(\w+)"),
        re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(?.*\)?\s*=>"),
        re.compile(r"^\s*(?:pub\s+(?:async\s+)?(?:const\s+)?)?fn\s+(\w+)"),
        re.compile(r"^\s*func\s+(\w+)"),
        re.compile(r"^\s*def\s+(\w+)"),
    ],
    "classes": [
        re.compile(r"^\s*(?:export\s+)?(?:abstract\s+)?class\s+(\w+)"),
        re.compile(r"^\s*(?:pub\s+)?(?:struct|enum|trait)\s+(\w+)"),
        re.compile(r"^\s*type\s+(\w+)\s+(?:struct|interface)"),
        re.compile(r"^\s*(?:export\s+)?interface\s+(\w+)"),
    ],
}


def _first_line(doc: Optional[str]) -> Optional[str]:
    if not doc:
        return None
    return " ".join(doc.split())[:100]


def _sig(node) -> str:
    a = node.args

    def ann(x) -> str:
        if not x.annotation:
            return ""
        try:
            return ": " + ast.unparse(x.annotation)
        except Exception:
            return ""

    def dv(v) -> str:
        try:
            return "=" + ast.unparse(v)
        except Exception:
            return ""

    pos = list(a.posonlyargs) + list(a.args)
    parts = []
    off = len(pos) - len(a.defaults)
    for i, x in enumerate(pos):
        d = dv(a.defaults[i - off]) if i >= off else ""
        parts.append(x.arg + ann(x) + d)
    if a.vararg:
        parts.append("*" + a.vararg.arg + ann(a.vararg))
    elif a.kwonlyargs:
        parts.append("*")
    for j, x in enumerate(a.kwonlyargs):
        d = dv(a.kw_defaults[j]) if a.kw_defaults and a.kw_defaults[j] else ""
        parts.append(x.arg + ann(x) + d)
    if a.kwarg:
        parts.append("**" + a.kwarg.arg)
    ret = ""
    if node.returns is not None:
        try:
            ret = " -> " + ast.unparse(node.returns)
        except Exception:
            pass
    prefix = "async def " if isinstance(node, ast.AsyncFunctionDef) else "def "
    return prefix + node.name + "(" + ", ".join(parts) + ")" + ret


def _val(node: ast.expr) -> str:
    try:
        v = ast.unparse(node)
    except Exception:
        v = "?"
    return v if len(v) <= 40 else v[:37] + "..."



def analyze_python(src: str) -> dict:
    """AST-based analysis: exact imports, classes, functions, constants."""
    info: dict = {"imports": [], "constants": {}, "classes": [],
                  "functions": [], "todos": []}
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        info["error"] = f"SyntaxError line {e.lineno}: {e.msg}"
        return info

    for node in tree.body:
        if isinstance(node, ast.Import):
            info["imports"].extend(a.asname or a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            names = [a.asname or a.name for a in node.names]
            info["imports"].append(f"{mod}.{{{','.join(names)}}}"
                                   if mod else ", ".join(names))
        elif isinstance(node, ast.ClassDef):
            bases = []
            for b in node.bases:
                try:
                    bases.append(ast.unparse(b))
                except Exception:
                    bases.append("?")
            cls = {"name": node.name, "line": node.lineno, "bases": bases,
                   "doc": _first_line(ast.get_docstring(node)), "methods": []}
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    kind = []
                    for d in m.decorator_list:
                        try:
                            dn = ast.unparse(d)
                        except Exception:
                            dn = "?"
                        if dn in ("staticmethod", "classmethod", "property"):
                            kind.append(dn)
                    cls["methods"].append({"name": m.name, "line": m.lineno,
                                           "sig": _sig(m),
                                           "kind": "+".join(kind)})
            info["classes"].append(cls)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info["functions"].append({"name": node.name,
                                      "line": node.lineno, "sig": _sig(node)})
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    info["constants"][t.id] = _val(node.value)
        elif (isinstance(node, ast.AnnAssign)
              and isinstance(node.target, ast.Name)):
            info["constants"][node.target.id] = (
                _val(node.value) if node.value else "?")

    for i, line in enumerate(src.splitlines(), 1):
        m = TODO_RE.search(line)
        if m:
            info["todos"].append({"line": i, "tag": m.group(1),
                                  "text": " ".join(line.split())[:80]})
    return info


def analyze_generic(src: str) -> dict:
    """Regex-based analysis for other languages (heuristic)."""
    info: dict = {"imports": [], "classes": [], "functions": [], "todos": []}
    seen_imp, seen_cls, seen_fn = set(), set(), set()
    for i, line in enumerate(src.splitlines(), 1):
        for key, seen in (("imports", seen_imp), ("functions", seen_fn),
                          ("classes", seen_cls)):
            for pat in GENERIC[key]:
                m = pat.match(line)
                if m:
                    name = m.group(1)
                    if name not in seen:
                        seen.add(name)
                        if key == "imports":
                            info[key].append(name)
                        else:
                            info[key].append({"name": name, "line": i})
                    break
        m = TODO_RE.search(line)
        if m:
            info["todos"].append({"line": i, "tag": m.group(1),
                                  "text": " ".join(line.split())[:80]})
    return info


def count_lines(src: str) -> int:
    return src.count("\n") + (0 if (not src or src.endswith("\n")) else 1)


def build_report(path: str, exts: Optional[List[str]] = None,
                 max_files: int = 50) -> dict:
    root = os.path.abspath(path)
    entries = []
    if os.path.isfile(root):
        entries.append((root, os.path.basename(root)))
    else:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            for fn in sorted(filenames):
                if fn in IGNORED_FILES:
                    continue
                full = os.path.join(dirpath, fn)
                entries.append((full, os.path.relpath(full, root)))

    ext_set = set()
    for e in exts or []:
        ext_set.add(e if e.startswith(".") else "." + e.lower())

    out_files = []
    total_lines = 0
    for full, rel in entries:
        ext = os.path.splitext(rel)[1].lower()
        if ext_set and ext not in ext_set:
            continue
        try:
            with open(full, "r", encoding="utf-8", errors="replace") as f:
                src = f.read()
        except OSError:
            continue
        lines = count_lines(src)
        total_lines += lines
        lang = LANG_BY_EXT.get(ext, "unknown")
        entry = {"path": rel.replace(os.sep, "/"), "lines": lines,
                 "lang": lang}
        if lang == "python":
            entry.update(analyze_python(src))
        elif lang in GENERIC_LANGS:
            entry.update(analyze_generic(src))
        else:
            todos = []
            for i, line in enumerate(src.splitlines(), 1):
                m = TODO_RE.search(line)
                if m:
                    todos.append({"line": i, "tag": m.group(1),
                                  "text": " ".join(line.split())[:80]})
            entry["todos"] = todos
        out_files.append(entry)
        if len(out_files) >= max_files:
            break

    return {"root": root, "file_count": len(out_files),
            "total_lines": total_lines,
            "truncated": len(entries) > len(out_files),
            "files": out_files}



def render_text(rep: dict, max_symbols: int = 40) -> str:
    L = [f"=== CONTEXT: {rep['root']} ===",
         f"files: {rep['file_count']} | lines: {rep['total_lines']}"
         + (" | (truncated)" if rep["truncated"] else ""),
         "", "TREE"]
    for f in rep["files"]:
        L.append(f"  {f['path']} ({f['lines']} L)")
    for f in rep["files"]:
        L.append("")
        L.append(f"FILE: {f['path']} [{f['lang']}]")
        if f.get("error"):
            L.append(f"  error: {f['error']}")
        imp = f.get("imports") or []
        if imp:
            L.append("  imports: " + ", ".join(imp[:30]))
        const = f.get("constants") or {}
        if const:
            L.append("  constants: "
                     + ", ".join(f"{k}={v}"
                                 for k, v in list(const.items())[:20]))
        syms = 0
        for c in f.get("classes", []):
            if syms >= max_symbols:
                L.append("  ... (more symbols, use --max-symbols)")
                break
            bases = f"({', '.join(c['bases'])})" if c.get("bases") else ""
            doc = f"  # {c['doc']}" if c.get("doc") else ""
            L.append(f"  class {c['name']}{bases} @L{c['line']}{doc}")
            for m in c.get("methods", []):
                if syms >= max_symbols:
                    break
                kind = f" [{m['kind']}]" if m.get("kind") else ""
                L.append(f"    {m['sig']}{kind}")
                syms += 1
        for fn in f.get("functions", []):
            if syms >= max_symbols:
                L.append("  ... (more symbols, use --max-symbols)")
                break
            if "sig" in fn:
                L.append(f"  {fn['sig']} @L{fn['line']}")
            else:
                L.append(f"  fn {fn['name']}() @L{fn['line']}")
            syms += 1
        for t in (f.get("todos") or [])[:10]:
            L.append(f"  {t['tag']} L{t['line']}: {t['text']}")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Compact codebase context builder for AI agents.")
    ap.add_argument("path", help="directory or file to analyze")
    ap.add_argument("--json", action="store_true",
                    help="emit machine-readable JSON")
    ap.add_argument("--ext", default="",
                    help="comma-separated extensions, e.g. .py,.js")
    ap.add_argument("--max-files", type=int, default=50,
                    help="cap on number of files analyzed (default 50)")
    ap.add_argument("--max-symbols", type=int, default=40,
                    help="cap on symbols per file in text mode (default 40)")
    args = ap.parse_args(argv)

    if not os.path.exists(args.path):
        print(f"error: path not found: {args.path}", file=sys.stderr)
        return 1

    exts = [e.strip() for e in args.ext.split(",") if e.strip()]
    rep = build_report(args.path, exts=exts, max_files=args.max_files)
    if args.json:
        print(json.dumps(rep, indent=2))
    else:
        print(render_text(rep, max_symbols=args.max_symbols))
    return 0


if __name__ == "__main__":
    sys.exit(main())
