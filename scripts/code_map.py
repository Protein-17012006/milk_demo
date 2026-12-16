"""Where things are, read from the code itself: one line per module, or the outline of one file.

    python scripts/code_map.py                     every folder: modules and lines
    python scripts/code_map.py backend ops         one line per module of these folders
    python scripts/code_map.py backend/shelf.py    the file's functions and classes with their line ranges

Read the outline first, then only the lines you need. Python files are parsed; of a TypeScript file the exported
names are listed. Only files git knows are shown.
"""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CODE = (".py", ".ts", ".tsx")
EXPORT = re.compile(r"^export\s+(?:default\s+)?(?:async\s+)?(function|const|class|type|interface)\s+(\w+)")


def tracked(*paths: str) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "--", *paths], check=True, capture_output=True, encoding="utf-8"
    )
    return [name for name in out.stdout.splitlines() if name.endswith(CODE)]


def first_sentence(text: str | None, width: int = 150) -> str:
    line = " ".join((text or "").strip().split("\n\n")[0].split())
    line = re.split(r"(?<=\.)\s", line)[0]
    return line if len(line) <= width else line[: width - 3] + "..."


def about(name: str, text: str) -> str:
    """What a module says about itself: its docstring, or the comment at the top of a TypeScript file."""
    if name.endswith(".py"):
        return first_sentence(ast.get_docstring(ast.parse(text)))
    comment = []
    for line in text.splitlines():
        if line.startswith("//"):
            comment.append(line[2:].strip())
        elif comment or (line and not line.startswith(('"use', "import", "}", " "))):
            break
    return first_sentence(" ".join(comment))


def outline(name: str, text: str) -> list[str]:
    if not name.endswith(".py"):
        found = [(i, EXPORT.match(line)) for i, line in enumerate(text.splitlines(), 1)]
        return [f"{i:5}  {m.group(1)} {m.group(2)}" for i, m in found if m]
    rows = []
    for node in ast.parse(text).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            rows.append(_row(node, ""))
            if isinstance(node, ast.ClassDef):
                rows += [_row(m, "  ") for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return rows


def _row(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, indent: str) -> str:
    kind = "class " if isinstance(node, ast.ClassDef) else ""
    said = first_sentence(ast.get_docstring(node), 90)
    return f"{node.lineno:5}-{node.end_lineno:<5} {indent}{kind}{node.name}" + (f"  # {said}" if said else "")


def main(argv: list[str]) -> None:
    if not argv:
        count, lines = Counter(), Counter()
        for name in tracked():
            folder = "frontend/app" if name.startswith("frontend/app/") else Path(name).parent.as_posix()
            count[folder] += 1
            lines[folder] += len((REPO / name).read_text(encoding="utf-8").splitlines())
        for folder in sorted(count):
            print(f"{folder:45} {count[folder]:3} files {lines[folder]:6} lines")
        return
    for path in argv:
        names = tracked(path)
        if not names:
            raise SystemExit(f"no tracked code under {path}")
        for name in names:
            text = (REPO / name).read_text(encoding="utf-8")
            print(f"{name} [{len(text.splitlines())}] {about(name, text)}")
            if names == [path.replace("\\", "/")]:
                print("\n".join(outline(name, text)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
