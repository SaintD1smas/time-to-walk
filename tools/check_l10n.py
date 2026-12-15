#!/usr/bin/env python3
"""Checks the Swift translations (there is no Swift compiler on CI runners that only run Python).

  * every tr("…") / L10n.plural(…) key has an English entry in notifier/L10nEnglish.swift;
  * the entry uses the same {0}, {1}, … placeholders and has no Cyrillic letters;
  * no entry is unused (a typo in a key would silently show the Ukrainian text);
  * no Ukrainian string literal is left outside tr() (add "// l10n-skip" to a line that must stay as is).

Needs: pip install tree-sitter tree-sitter-swift.  Run from the repository root:  python tools/check_l10n.py
"""
import pathlib
import re
import sys

import tree_sitter_swift as tss
from tree_sitter import Language, Parser

ROOT = pathlib.Path(__file__).resolve().parent.parent / "notifier"
CYR = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")
PARSER = Parser(Language(tss.language()))
LITERALS = ("line_string_literal", "multi_line_string_literal")
# Code that deliberately stays Ukrainian: file/folder names, diagnostics, and the self-test of the Ukrainian texts.
SKIP_FILES = {"Paths.swift", "L10n.swift", "L10nEnglish.swift"}
SKIP_FUNCS = {"selftestInsights", "dump"}
SKIP_CALLS = {"print"}


def text(node, src):
    return src[node.start_byte:node.end_byte].decode()


def key_of(node, src):
    out, index = [], 0
    for child in node.children:
        if child.type in ("line_str_text", "str_escaped_char", "multi_line_str_text"):
            out.append(text(child, src))
        elif child.type == "interpolated_expression":
            out.append("{%d}" % index)
            index += 1
    return "".join(out)


def callee(node, src):
    return text(node.children[0], src).split("\n")[0].strip()


def scan(path):
    """-> (keys used by tr/plural, [(line, text)] of Cyrillic literals left outside tr)."""
    src = path.read_bytes()
    lines = src.decode().split("\n")
    used, bare = set(), []

    def walk(node, mode):
        if node.type == "function_declaration":
            name = next((c for c in node.children if c.type == "simple_identifier"), None)
            if name is not None and text(name, src) in SKIP_FUNCS:
                mode = "skip"
        if node.type == "call_expression":
            fn = callee(node, src)
            if fn in ("tr", "L10n.plural", "L10n.lookup"):
                mode = "key"
            elif fn in SKIP_CALLS:
                mode = "skip"
        if node.type in LITERALS:
            raw = text(node, src)
            if CYR.search(raw):
                if mode == "key":
                    used.add(key_of(node, src))
                elif mode != "skip" and "l10n-skip" not in lines[node.start_point[0]]:
                    bare.append((node.start_point[0] + 1, raw[:70]))
            return
        for child in node.children:
            walk(child, mode)

    walk(Parser.parse(PARSER, src).root_node, "bare")
    return used, bare


def table():
    path = ROOT / "L10nEnglish.swift"
    src = path.read_bytes()
    entries, dups = {}, []

    def walk(node):
        if node.type == "dictionary_literal":
            literals = [n for n in node.children if n.type in LITERALS]
            # children alternate key, value inside dictionary_literal (with ':' and ',' tokens between them)
            for key, value in zip(literals[0::2], literals[1::2]):
                k = key_of(key, src)
                if k in entries:
                    dups.append(k)
                entries[k] = key_of(value, src)
            return
        for child in node.children:
            walk(child)

    walk(Parser.parse(PARSER, src).root_node)
    return entries, dups


def main():
    errors = []
    used, bare = set(), []
    for path in sorted(ROOT.glob("*.swift")):
        if path.name in SKIP_FILES:
            continue
        keys, leftovers = scan(path)
        used |= keys
        bare += [(path.name, line, snippet) for line, snippet in leftovers]
    entries, dups = table()
    if not entries:
        errors.append("could not read any entry from L10nEnglish.swift")
    errors += [f"duplicate key in the table (it crashes at launch): {k!r}" for k in dups]
    errors += [f"no English text for {k!r}" for k in sorted(used - set(entries))]
    errors += [f"unused English entry (typo in the key?): {k!r}" for k in sorted(set(entries) - used)]
    for key, value in entries.items():
        if sorted(re.findall(r"\{\d+\}", key)) != sorted(re.findall(r"\{\d+\}", value)):
            errors.append(f"placeholders differ: {key!r} -> {value!r}")
        if CYR.search(value):
            errors.append(f"Cyrillic in the English text: {value!r}")
    errors += [f"{name}:{line}: Ukrainian literal outside tr(): {snippet!r}" for name, line, snippet in bare]
    if errors:
        print("\n".join(errors))
        print(f"\n{len(errors)} problem(s)")
        return 1
    print(f"ok: {len(used)} keys, {len(entries)} English entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
