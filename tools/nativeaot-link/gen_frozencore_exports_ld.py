#!/usr/bin/env python3
"""Generate the FrozenCore linker-contract script from ILC-owned symbols."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


NM_POSIX_LINE = re.compile(
    r"^(?P<name>.+?)\s+(?P<type>[A-Za-z?])"
    r"(?:\s+(?P<value>[0-9A-Fa-f]+)(?:\s+(?P<size>[0-9A-Fa-f]+))?)?\s*$"
)


@dataclass(frozen=True)
class ElfSymbol:
    symbol_type: str
    value: int


@dataclass(frozen=True)
class ConsumerSymbols:
    defined: frozenset[str]
    undefined: frozenset[str]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_export_names(path: Path) -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        name = line.strip()
        if not name:
            raise ValueError(f"Empty FrozenCore export at line {line_number} of {path}")
        if any(character in name for character in ('"', "\r", "\n")):
            raise ValueError(f"Invalid FrozenCore export at line {line_number}: {name!r}")
        if name in seen:
            raise ValueError(f"Duplicate FrozenCore export at line {line_number}: {name}")
        seen.add(name)
        names.append(name)
    if not names:
        raise ValueError(f"No FrozenCore exports were emitted by ILC: {path}")
    return names


def read_elf_symbols(
    nm: Path,
    elf: Path,
    export_names: set[str],
) -> dict[str, ElfSymbol]:
    result = subprocess.run(
        [str(nm), "--defined-only", "--format=posix", str(elf)],
        check=True,
        capture_output=True,
        text=True,
        errors="replace",
    )
    symbols: dict[str, ElfSymbol] = {}
    for line in result.stdout.splitlines():
        match = NM_POSIX_LINE.match(line)
        if match is None or match.group("value") is None:
            continue
        symbol = ElfSymbol(match.group("type"), int(match.group("value"), 16))
        name = match.group("name")
        if name not in export_names:
            continue
        previous = symbols.get(name)
        if previous is not None and previous != symbol:
            raise ValueError(
                f"FrozenCore ELF contains conflicting definitions for {name}: "
                f"{previous} and {symbol}"
            )
        symbols[name] = symbol
    return symbols


def read_consumer_symbols(nm: Path, objects: list[Path]) -> ConsumerSymbols:
    defined: set[str] = set()
    undefined: set[str] = set()
    for object_path in objects:
        result = subprocess.run(
            [str(nm), "--format=posix", str(object_path)],
            check=True,
            capture_output=True,
            text=True,
            errors="replace",
        )
        for line in result.stdout.splitlines():
            match = NM_POSIX_LINE.match(line)
            if match is None:
                continue
            name = match.group("name")
            symbol_type = match.group("type")
            if symbol_type in {"U", "w", "v"}:
                undefined.add(name)
            elif symbol_type.isupper():
                defined.add(name)
    return ConsumerSymbols(frozenset(defined), frozenset(undefined))


def quote_symbol(name: str) -> str:
    return name.replace("\\", "\\\\").replace('"', '\\"')


def generate_linker_script(
    export_names: list[str],
    elf_symbols: dict[str, ElfSymbol],
    elf_digest: str,
    export_digest: str,
    consumer_symbols: ConsumerSymbols | None = None,
) -> str:
    missing = {name for name in export_names if name not in elf_symbols}
    local = {
        name
        for name in export_names
        if name in elf_symbols
        and elf_symbols[name].symbol_type.islower()
        and elf_symbols[name].symbol_type != "a"
    }
    absolute = {
        name
        for name in export_names
        if name in elf_symbols and elf_symbols[name].symbol_type in {"A", "a"}
    }
    available = set(export_names).difference(missing, local, absolute)
    consumer_definitions: set[str] = set()
    consumer_unreferenced: set[str] = set()
    if consumer_symbols is not None:
        unresolved = consumer_symbols.undefined.difference(consumer_symbols.defined)
        consumer_definitions = available.intersection(consumer_symbols.defined)
        consumer_unreferenced = available.difference(unresolved)
        if consumer_definitions:
            details = "\n  ".join(sorted(consumer_definitions))
            raise ValueError(
                "UserApp defines native assets already owned by FrozenCore; "
                "split-image ownership is invalid:\n  " + details
            )

    lines = [
        "/* Auto-generated FrozenCore ABI symbol contract. Do not edit. */",
        f"/* FrozenCore ELF SHA-256: {elf_digest} */",
        f"/* ILC export list SHA-256: {export_digest} */",
        f"/* Linker-GC-discarded ILC symbols: {len(missing)} */",
        f"/* Final local symbols not exported: {len(local)} */",
        f"/* Absolute symbols not exported: {len(absolute)} */",
        f"/* Consumer definitions resolved locally: {len(consumer_definitions)} */",
        f"/* Consumer-unreferenced symbols not imported: {len(consumer_unreferenced)} */",
        "",
    ]
    exported = 0
    for name in export_names:
        if (
            name in missing
            or name in local
            or name in absolute
            or name in consumer_unreferenced
        ):
            continue
        symbol = elf_symbols[name]
        # GNU nm normalizes ARM Thumb FUNC values by clearing bit zero. A
        # linker-script assignment has no ELF STO_ARM_SYM_THUMB metadata, so
        # encode the state explicitly in the published function address.
        value = symbol.value | 1 if symbol.symbol_type == "T" else symbol.value
        lines.append(
            f'PROVIDE_HIDDEN("{quote_symbol(name)}" = {value:#010x});'
        )
        exported += 1
    if exported == 0:
        raise ValueError("FrozenCore ELF contains no global ILC-defined symbols")
    lines.append("")
    return "\n".join(lines)


def write_if_changed(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f"{path.name}.", suffix=".tmp", dir=path.parent
    )
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as out_f:
            out_f.write(content)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--elf", required=True, type=Path)
    parser.add_argument("--symbols", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--nm", required=True, type=Path)
    parser.add_argument("--consumer", action="append", default=[], type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()

    export_names = read_export_names(args.symbols)
    elf_symbols = read_elf_symbols(args.nm, args.elf, set(export_names))
    consumer_symbols = read_consumer_symbols(args.nm, args.consumer) if args.consumer else None
    consumer_definitions = 0 if consumer_symbols is None else len(
        set(export_names).intersection(elf_symbols, consumer_symbols.defined)
    )
    content = generate_linker_script(
        export_names,
        elf_symbols,
        sha256(args.elf),
        sha256(args.symbols),
        consumer_symbols,
    )
    exported = content.count("PROVIDE_HIDDEN(")
    if args.verify:
        if not args.output.exists():
            raise ValueError(f"FrozenCore exports LD does not exist: {args.output}")
        if args.output.read_text(encoding="utf-8") != content:
            raise ValueError(
                "FrozenCore exports LD does not match its ELF and ILC symbol list; "
                "rebuild the selected FrozenCore suite"
            )
        print(
            f"[OK] FrozenCore exports LD verified: {exported}/{len(export_names)} "
            f"final ILC symbols, consumer-definitions={consumer_definitions}"
        )
        return 0

    write_if_changed(args.output, content)
    print(
        f"[OK] FrozenCore exports LD: {exported}/{len(export_names)} "
        f"final ILC symbols, consumer-definitions={consumer_definitions} -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
