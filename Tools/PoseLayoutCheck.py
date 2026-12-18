#!/usr/bin/env python3
"""Guard the hand-maintained ScenePose/Pose ABI shared by Swift and Metal.

The renderer uploads ScenePose as one contiguous value; Sources/Model.metal
reads the same bytes as Pose. Swift and Metal cannot share the declaration, so
this check compares the flattened float4 field order. It fails if a field is
added, removed, renamed, or reordered on one side only.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def struct_body(path: Path, name: str) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"\bstruct\s+{re.escape(name)}(?:\s*:[^{{]+)?\s*\{{(.*?)\n\}}", text, re.S)
    if not match:
        raise SystemExit(f"cannot find struct {name} in {path.relative_to(ROOT)}")
    return re.sub(r"//[^\n]*", "", match.group(1))


def swift_fields(body: str) -> list[tuple[str, str]]:
    """Return (name, type) for each declared property, preserving order."""
    fields: list[tuple[str, str]] = []
    for line in body.splitlines():
        # Only top-level stored properties (indented one level); local lets in
        # helper methods must not look like payload fields.
        if not re.match(r"^    (?:private\s+)?(?:var|let)\s+", line):
            continue
        line = line.strip()
        declaration = re.sub(r"^(?:private\s+)?(?:var|let)\s+", "", line)
        names, _, rest = declaration.partition(":")
        type_name = rest.split("=", 1)[0].strip() if rest else ""
        if not type_name:
            # var x = value
            names, _, _ = declaration.partition("=")
        for name in names.split(","):
            name = name.strip()
            if re.fullmatch(r"[A-Za-z_]\w*", name):
                fields.append((name, type_name or "SIMD4<Float>"))
    return fields


def metal_fields(body: str) -> list[str]:
    fields: list[str] = []
    for statement in body.split(";"):
        statement = " ".join(statement.split())
        match = re.match(r"^float4\s+(.+)$", statement)
        if not match:
            continue
        for part in match.group(1).split(","):
            part = part.strip()
            array = re.fullmatch(r"([A-Za-z_]\w*)\[(\d+)\]", part)
            if array:
                fields.extend(f"{array.group(1)}[{i}]" for i in range(int(array.group(2))))
            else:
                fields.append(part)
    return fields


def main() -> int:
    scene = swift_fields(struct_body(ROOT / "Sources/ToonRenderer.swift", "ScenePose"))
    secondary = swift_fields(struct_body(ROOT / "Sources/CatRig.swift", "CatSecondary"))
    metal = metal_fields(struct_body(ROOT / "Sources/Model.metal", "Pose"))

    expanded: list[str] = []
    for name, type_name in scene:
        if name == "secondary":
            expanded.extend(f"secondary.{field}" for field, _ in secondary)
        elif type_name == "SIMD32<Float>":
            expanded.extend(f"{name}[{i}]" for i in range(8))
        else:
            expanded.append(name)

    aliases = {
        "secondary.ears": "ears",
    }
    for i in range(9):
        aliases[f"secondary.p{i}"] = f"tail[{i}]"
    mapped = [aliases.get(name, name) for name in expanded]

    if mapped != metal:
        print("ScenePose/Pose layout mismatch", file=sys.stderr)
        print(" Swift -> Metal:", file=sys.stderr)
        for index in range(max(len(mapped), len(metal))):
            left = mapped[index] if index < len(mapped) else "<missing>"
            right = metal[index] if index < len(metal) else "<missing>"
            mark = "  " if left == right else "!!"
            print(f"  {mark} {index:2d} {left:<18} {right}", file=sys.stderr)
        return 1

    print(f"Pose layout passed: {len(mapped)} float4 fields in the same order")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
