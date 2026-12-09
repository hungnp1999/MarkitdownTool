#!/usr/bin/env python3
"""Fail when a comment, docstring or docs header gives orders instead of explaining why.

Comments say why the code has its shape (and may point to an ADR, issue or spec). They do not
say who decided, what an agent may or may not do, or what state a thing is in; those rules live in
CLAUDE.md, the policy files and the ADRs. Person names are covered by the forbidden-terms
scan of the whole tree, so they are not listed here.

Exceptions go in .github/comment-orders-allow.txt, one per line: path-glob | phrase | reason.
"""

from __future__ import annotations

import ast
import fnmatch
import io
import re
import subprocess
import sys
import tokenize
from pathlib import Path

PHRASES = re.compile(
    r"\b(?:do\s+not|don'?t|never)\s+(?:modify|edit)\b"
    r"|(?<![-_=])\bfrozen\b(?!\s+(?:tests?|dataclass(?:es)?|set)\b|[_=])"
    r"|\bowner[- ]approved\b|\bapproved\s+by\s+(?:the\s+)?owner\b"
    r"|\bper\s+(?:the\s+)?owner\b"
    r"|\bowner\s+copies\b|\bowner'?s\s+cop(?:y|ies)\b",
    re.IGNORECASE,
)
# Spec headers use this word about the subject (the core freeze), not as an order.
FROZEN = re.compile(r"\bfrozen\b", re.IGNORECASE)
SCRIPT_SUFFIXES = {".ps1", ".sh", ".yml", ".yaml", ".toml"}
HEADER_LINES = 12
ALLOW_FILE = ".github/comment-orders-allow.txt"


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], capture_output=True, text=True, check=True, cwd=root
    ).stdout
    return out.splitlines()


def load_allow(root: Path) -> list[tuple[str, str]]:
    path = root / ALLOW_FILE
    rules: list[tuple[str, str]] = []
    if not path.exists():
        return rules
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 3 or not all(parts):
            sys.exit(f"{ALLOW_FILE}: need 'path-glob | phrase | reason': {raw!r}")
        rules.append((parts[0], parts[1].lower()))
    return rules


def python_texts(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type == tokenize.COMMENT:
                found.append((tok.start[0], tok.string))
        for node in ast.walk(ast.parse(text)):
            if isinstance(
                node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                first = node.body[0] if node.body else None
                if isinstance(first, ast.Expr) and isinstance(
                    first.value, ast.Constant
                ):
                    if isinstance(first.value.value, str):
                        found.append((first.lineno, first.value.value))
    except (SyntaxError, tokenize.TokenError):
        return found
    return found


def candidate_texts(path: str, text: str) -> list[tuple[int, str]]:
    suffix = Path(path).suffix.lower()
    if suffix == ".py":
        return python_texts(text)
    if suffix in SCRIPT_SUFFIXES:
        return [
            (n, ln)
            for n, ln in enumerate(text.splitlines(), 1)
            if ln.lstrip().startswith("#")
        ]
    if suffix == ".md" and path.startswith("docs/"):
        lines = text.splitlines()[:HEADER_LINES]
        return [(n, FROZEN.sub("", ln)) for n, ln in enumerate(lines, 1)]
    return []


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return ""


def find_hits(root: Path, files: list[str]) -> list[tuple[str, int, str]]:
    allow = load_allow(root)
    hits: list[tuple[str, int, str]] = []
    for path in files:
        if path == ALLOW_FILE or not (root / path).is_file():
            continue
        for line_no, chunk in candidate_texts(path, read_text(root / path)):
            for match in PHRASES.finditer(chunk):
                phrase = match.group(0).lower()
                if any(fnmatch.fnmatch(path, g) and p in phrase for g, p in allow):
                    continue
                hits.append(
                    (path, line_no + chunk.count("\n", 0, match.start()), phrase)
                )
    return hits


def main() -> int:
    root = Path.cwd()
    hits = find_hits(root, tracked_files(root))
    for path, line, phrase in hits:
        print(
            f"::error file={path},line={line}::Order-giving comment ({phrase!r}); "
            "say why the code has this shape, or add a reasoned exception."
        )
    if hits:
        print(f"{len(hits)} order-giving comment(s) found.")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
