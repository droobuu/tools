# ctx — Codebase Context Builder

A single-file CLI tool that turns any codebase into a compact, structured
summary in one command. Built for AI coding agents (and humans) that need a
fast, token-efficient overview of a project before starting work.

## Why

An agent starting work on an unfamiliar codebase must first gather context —
typically dozens of file reads to learn what exists and how pieces connect.
That orientation step is slow and token-expensive. `ctx` compresses it into
one command: the file tree, imports, classes, and function signatures are
usually enough to plan the work, and targeted reads can follow from there.

```
py ctx.py <path> [--json] [--ext .py,.js] [--max-files 50] [--max-symbols 40]
```

## What it produces

- **File tree** with line counts (skips `.git`, `node_modules`, `__pycache__`, lockfiles, etc.)
- **Per-file analysis:**
  - **Python** — exact AST-based extraction: imports, module constants,
    classes (bases, docstring, methods), functions, full signatures with
    type annotations, defaults, `*args`/`**kwargs`, and decorator kinds
    (`staticmethod`/`classmethod`/`property`)
  - **JS/TS, Rust, Go, C/C++, Java, Ruby, …** — heuristic regex extraction of
    imports, classes/structs/interfaces (with method names), and functions.
    Rust `impl` blocks and Go receiver methods are attributed to their
    struct; Go import blocks are handled.
  - **All files** — `TODO` / `FIXME` / `HACK` / `XXX` markers with line numbers
- **Two output modes:**
  - human/agent-readable text (default)
  - `--json` for machine consumption

## Example

```
=== CONTEXT: C:\dev\pathfinding-visualizer ===
files: 3 | lines: 493

TREE
  .gitignore (4 L)
  README.md (60 L)
  main.py (429 L)

FILE: main.py [python]
  imports: tk, tkinter.{ttk}, heapq, enum.{Enum}, typing.{Tuple,List}, collections.{deque}
  constants: COLS=25, ROWS=15, CELL_SIZE=32, ANIM_MS=8, ...
  class Grid @L45
    def __init__(self, rows: int, cols: int)
    def get_cost(self, row: int, col: int) -> float
    def neighbors(self, row: int, col: int) -> List[Tuple[int, int]]
  class Pathfinder @L85
    def a_star(grid: Grid) [staticmethod]
    def dijkstra(grid: Grid) [staticmethod]
  def main() @L422
```

For non-Python languages, methods are listed by name (no signatures):

```
FILE: src/store.js [javascript]
  imports: ./lib, react
  class Store @L10
    constructor()
    items()
    dispatch()
  fn App() @L6
  TODO L25: // TODO: wire up events

FILE: go/user.go [go]
  imports: fmt, math
  class User @L8
    Greet()
  fn main() @L17
```

## Notes & limitations

- Python analysis is exact (uses `ast`); other languages are heuristic
  (line-based regexes + brace balancing for class bodies) — good enough for
  orientation, not a full parser. Method *names* are extracted for the
  generic languages; signatures only for Python.
- TODO detection is a word-boundary search over all lines, so it can
  occasionally match docstrings or string literals.
- `--max-files` caps analysis to the first N files in sorted order
  (the report is marked `truncated: true` when it applies).
- Requires Python 3.9+ (for `ast.unparse`).
