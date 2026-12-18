#!/usr/bin/env python3
"""Check that Sources/PartIDs.swift and Sources/PartIDs.metal agree.

The mesh stores part IDs; Swift uses the enum for interaction and the shader
uses the mirrored constants for visibility and shading. A mismatch silently
breaks clicks or rendering, so keep both declarations in lockstep.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def swift_constants() -> tuple[dict[str, int], dict[str, tuple[int, int]]]:
    text = (ROOT / "Sources/PartIDs.swift").read_text(encoding="utf-8")
    scalars: dict[str, int] = {}
    ranges: dict[str, tuple[int, int]] = {}
    for name, low, high in re.findall(
        r"static let (\w+): ClosedRange<Int> = (\d+)\.\.\.(\d+)", text
    ):
        ranges[name] = (int(low), int(high))
    for name, value in re.findall(r"static let (\w+) = (\d+)\s*$", text, re.M):
        scalars[name] = int(value)
    return scalars, ranges


def metal_constants() -> dict[str, int]:
    text = (ROOT / "Sources/PartIDs.metal").read_text(encoding="utf-8")
    return {name: int(value) for name, value in re.findall(
        r"constant uint (\w+) = (\d+);", text
    )}


def main() -> int:
    swift_scalars, swift_ranges = swift_constants()
    metal = metal_constants()
    expected: dict[str, int] = {}
    for name, (low, high) in swift_ranges.items():
        expected[f"{name}First"] = low
        expected[f"{name}Last"] = high
    expected.update(swift_scalars)

    errors: list[str] = []
    for name, value in expected.items():
        if name not in metal:
            errors.append(f"missing Metal constant: {name} (expected {value})")
        elif metal[name] != value:
            errors.append(f"mismatch: {name} Swift={value} Metal={metal[name]}")
    for name in sorted(set(metal) - set(expected)):
        errors.append(f"Metal constant without a Swift counterpart: {name}")

    if errors:
        print("PartID table mismatch", file=sys.stderr)
        print("\n".join(f"  {error}" for error in errors), file=sys.stderr)
        return 1
    print(f"PartIDs passed: {len(expected)} constants in sync")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
