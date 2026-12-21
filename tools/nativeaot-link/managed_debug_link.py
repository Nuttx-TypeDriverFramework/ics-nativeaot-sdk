#!/usr/bin/env python3
"""
managed_debug_link.py
=====================
把 managed_debug_index.ilc.json 与最终 ELF / map 关联，生成 managed_debug_index.linked.json。

第一版职责：
1. 方法符号 -> startAddress
2. startAddress + size -> endAddress
3. EEType 符号 -> eeTypeAddress
4. symbols[].address / source / resolutionState
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

try:
    from elftools.elf.elffile import ELFFile
except ImportError as exc:
    print("[linked_tool] ERROR: missing Python dependency 'pyelftools'.", file=sys.stderr)
    print("[linked_tool] Install it with: pip install pyelftools", file=sys.stderr)
    raise


@dataclass
class SymbolInfo:
    name: str
    address: int
    size: Optional[int]
    source: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Link managed debug index with ELF/map symbol addresses")
    parser.add_argument("--input-json", required=True, help="Input managed_debug_index.ilc.json")
    parser.add_argument("--input-elf", required=True, help="Input ELF path")
    parser.add_argument("--input-map", required=False, help="Optional linker map path")
    parser.add_argument("--output-json", required=True, help="Output managed_debug_index.linked.json")
    return parser.parse_args()


def load_json(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: str, data: dict) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def build_symbol_table(elf_path: str, map_path: Optional[str]) -> Dict[str, SymbolInfo]:
    symbols: Dict[str, SymbolInfo] = {}

    with open(elf_path, "rb") as f:
        elf = ELFFile(f)
        for section in elf.iter_sections():
            if section.name not in (".symtab", ".dynsym"):
                continue
            if not hasattr(section, "iter_symbols"):
                continue
            for symbol in section.iter_symbols():
                name = symbol.name
                if not name:
                    continue
                address = int(symbol["st_value"])
                size = int(symbol["st_size"])
                symbols[name] = SymbolInfo(name=name, address=address, size=size, source="elf")

    if map_path and os.path.exists(map_path):
        for line in Path(map_path).read_text(encoding="utf-8", errors="ignore").splitlines():
            parsed = try_parse_map_line(line)
            if parsed is None:
                continue
            if parsed.name not in symbols:
                symbols[parsed.name] = parsed

    return symbols


_MAP_LINE_RE = re.compile(r"^\s*(0x)?([0-9A-Fa-f]+)\s+(.+?)\s*$")


def try_parse_map_line(line: str) -> Optional[SymbolInfo]:
    m = _MAP_LINE_RE.match(line)
    if not m:
        return None

    addr_hex = m.group(2)
    tail = m.group(3).strip()
    if not tail:
        return None

    parts = tail.split()
    if not parts:
        return None

    name = parts[-1]
    if name.startswith("0x"):
        return None

    try:
        address = int(addr_hex, 16)
    except ValueError:
        return None

    return SymbolInfo(name=name, address=address, size=None, source="map")


def to_hex(value: int) -> str:
    return f"0x{value:X}"


def patch_methods(root: dict, symbol_table: Dict[str, SymbolInfo]) -> None:
    for method in root.get("methods", []):
        symbol_name = method.get("nativeMethodSymbol")
        if not symbol_name:
            continue
        symbol = symbol_table.get(symbol_name)
        if symbol is None:
            continue

        size = method.get("size")
        if size is None:
            size = symbol.size
            if size is not None:
                method["size"] = size

        method["startAddress"] = to_hex(symbol.address)
        if size is not None:
            method["endAddress"] = to_hex(symbol.address + int(size))
        method["resolutionState"] = "resolved"
        method["unresolvedReason"] = None


def patch_types(root: dict, symbol_table: Dict[str, SymbolInfo]) -> None:
    for type_record in root.get("types", []):
        symbol_name = type_record.get("eeTypeSymbol")
        if not symbol_name:
            continue
        symbol = symbol_table.get(symbol_name)
        if symbol is None:
            continue
        type_record["eeTypeAddress"] = to_hex(symbol.address)


def patch_symbols(root: dict, symbol_table: Dict[str, SymbolInfo]) -> None:
    for symbol_record in root.get("symbols", []):
        symbol_name = symbol_record.get("symbolName")
        if not symbol_name:
            continue
        symbol = symbol_table.get(symbol_name)
        if symbol is None:
            continue

        symbol_record["address"] = to_hex(symbol.address)
        if symbol_record.get("size") is None and symbol.size is not None:
            symbol_record["size"] = symbol.size
        symbol_record["resolutionState"] = "resolved"
        symbol_record["source"] = symbol.source


def main() -> int:
    args = parse_args()
    root = load_json(args.input_json)
    symbol_table = build_symbol_table(args.input_elf, args.input_map)
    patch_methods(root, symbol_table)
    patch_types(root, symbol_table)
    patch_symbols(root, symbol_table)
    save_json(args.output_json, root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
