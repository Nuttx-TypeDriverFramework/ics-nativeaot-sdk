#!/usr/bin/env python3
"""Generate Full, FrozenCore, and UserApp linker scripts from a board layout."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any


VALID_EXECUTION_MODES = ("RAM", "XIP")
VALID_IMAGE_KINDS = ("Full", "FrozenCore", "UserApp")
ROOT_FIELDS = {
    "alignment",
    "image_header_size",
    "regions",
    "fullapp",
    "frozencore",
    "userapp",
}
REGION_FIELDS = {"origin", "limit"}
FROZENCORE_BOUNDARY_SYMBOLS = {
    "ICS_NATIVEAOT_RAM_ORIGIN",
    "ICS_NATIVEAOT_RAM_LIMIT",
    "ICS_NATIVEAOT_XIP_ORIGIN",
    "ICS_NATIVEAOT_XIP_LIMIT",
    "ICS_USERAPP_RAM_ORIGIN",
    "ICS_USERAPP_XIP_ORIGIN",
    "ICS_USERAPP_RAM_IMAGE_ORIGIN",
    "ICS_USERAPP_XIP_IMAGE_ORIGIN",
    "ICS_FROZENCORE_EXECUTION_MODE_RAM",
    "ICS_FROZENCORE_EXECUTION_MODE_XIP",
}


class LayoutError(Exception):
    """Raised when the board layout or matching FrozenCore ELF is unsafe."""


@dataclass(frozen=True)
class MemoryRegion:
    origin: int
    limit: int

    @property
    def length(self) -> int:
        return self.limit - self.origin


@dataclass(frozen=True)
class NativeAotLayout:
    path: Path
    alignment: int
    image_header_size: int
    regions: dict[str, MemoryRegion]
    supported_modes: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class ImagePlacement:
    code: MemoryRegion
    data: MemoryRegion
    image_origin: int
    frozencore_mode: str | None = None


def parse_integer(value: Any, field: str) -> int:
    if isinstance(value, bool):
        raise LayoutError(f"{field} must be an integer or integer string")
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        raise LayoutError(f"{field} must be an integer or integer string")
    try:
        return int(value.strip(), 0)
    except ValueError as error:
        raise LayoutError(f"{field} contains an invalid integer: {value!r}") from error


def validate_mode_list(value: Any, field: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value:
        raise LayoutError(f"{field} must be a non-empty array of RAM/XIP modes")

    modes: list[str] = []
    for item in value:
        if not isinstance(item, str):
            raise LayoutError(f"{field} entries must be strings")
        mode = item.upper()
        if mode not in VALID_EXECUTION_MODES:
            raise LayoutError(f"{field} contains unsupported mode {item!r}")
        if mode in modes:
            raise LayoutError(f"{field} contains duplicate mode {mode}")
        modes.append(mode)
    return tuple(modes)


def load_layout(path: Path) -> NativeAotLayout:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise LayoutError(f"board NativeAOT layout not found: {path}") from error
    except json.JSONDecodeError as error:
        raise LayoutError(
            f"invalid JSON in {path} at line {error.lineno}, column {error.colno}: "
            f"{error.msg}"
        ) from error

    if not isinstance(document, dict):
        raise LayoutError("board manifest root must be a JSON object (module.icsmod)")
    kind = document.get("kind")
    if kind != "runtime-board":
        raise LayoutError(
            f"board manifest {path} must declare kind='runtime-board', got {kind!r}"
        )
    runtime_board = document.get("runtimeBoard")
    if not isinstance(runtime_board, dict) or not isinstance(runtime_board.get("layout"), dict):
        raise LayoutError(
            "board manifest must contain a 'runtimeBoard.layout' object (module.icsmod)"
        )
    document = runtime_board["layout"]
    missing = ROOT_FIELDS - document.keys()
    extra = document.keys() - ROOT_FIELDS
    if missing:
        raise LayoutError(f"layout is missing fields: {', '.join(sorted(missing))}")
    if extra:
        raise LayoutError(f"layout contains unknown fields: {', '.join(sorted(extra))}")

    alignment = parse_integer(document["alignment"], "alignment")
    if alignment < 4 or alignment & (alignment - 1):
        raise LayoutError("alignment must be a power of two and at least 4 bytes")

    image_header_size = parse_integer(
        document["image_header_size"], "image_header_size"
    )
    if image_header_size < 0 or image_header_size % alignment:
        raise LayoutError(
            "image_header_size must be non-negative and aligned to alignment"
        )

    raw_regions = document["regions"]
    if not isinstance(raw_regions, dict):
        raise LayoutError("regions must be a JSON object")
    normalized_regions = {str(name).upper(): value for name, value in raw_regions.items()}
    if set(normalized_regions) != set(VALID_EXECUTION_MODES):
        raise LayoutError("regions must contain exactly RAM and XIP")

    regions: dict[str, MemoryRegion] = {}
    for mode in VALID_EXECUTION_MODES:
        raw_region = normalized_regions[mode]
        if not isinstance(raw_region, dict):
            raise LayoutError(f"regions.{mode} must be a JSON object")
        missing_region = REGION_FIELDS - raw_region.keys()
        extra_region = raw_region.keys() - REGION_FIELDS
        if missing_region:
            raise LayoutError(
                f"regions.{mode} is missing fields: {', '.join(sorted(missing_region))}"
            )
        if extra_region:
            raise LayoutError(
                f"regions.{mode} contains unknown fields: {', '.join(sorted(extra_region))}"
            )

        origin = parse_integer(raw_region["origin"], f"regions.{mode}.origin")
        limit = parse_integer(raw_region["limit"], f"regions.{mode}.limit")
        if origin < 0 or limit > (1 << 32) or limit <= origin:
            raise LayoutError(f"regions.{mode} must be a non-empty 32-bit address range")
        if (origin | limit) & 0x3:
            raise LayoutError(f"regions.{mode} origin and limit must be 4-byte aligned")
        regions[mode] = MemoryRegion(origin, limit)

    ram = regions["RAM"]
    xip = regions["XIP"]
    if ram.origin < xip.limit and xip.origin < ram.limit:
        raise LayoutError("RAM and XIP regions must not overlap")

    supported_modes = {
        "Full": validate_mode_list(document["fullapp"], "fullapp"),
        "FrozenCore": validate_mode_list(document["frozencore"], "frozencore"),
        "UserApp": validate_mode_list(document["userapp"], "userapp"),
    }
    if image_header_size >= min(region.length for region in regions.values()):
        raise LayoutError("image_header_size must fit inside both RAM and XIP regions")

    return NativeAotLayout(
        path.resolve(), alignment, image_header_size, regions, supported_modes
    )


def read_elf_symbols(elf: Path, nm: str) -> dict[str, int]:
    try:
        result = subprocess.run(
            [nm, "--defined-only", str(elf)],
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as error:
        raise LayoutError(f"nm tool not found: {nm}") from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() or str(error)
        raise LayoutError(f"nm failed for {elf}: {detail}") from error

    symbols: dict[str, int] = {}
    for line in result.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) < 3 or parts[2] not in FROZENCORE_BOUNDARY_SYMBOLS:
            continue
        try:
            address = int(parts[0], 16)
        except ValueError:
            continue
        name = parts[2]
        previous = symbols.get(name)
        if previous is not None and previous != address:
            raise LayoutError(
                f"FrozenCore ELF symbol {name} has conflicting values: "
                f"{previous:#x} and {address:#x}"
            )
        symbols[name] = address

    missing = FROZENCORE_BOUNDARY_SYMBOLS - symbols.keys()
    if missing:
        raise LayoutError(
            "FrozenCore ELF is missing layout symbols: " + ", ".join(sorted(missing))
        )
    return symbols


def validate_requested_mode(
    layout: NativeAotLayout, image_kind: str, execution_mode: str
) -> None:
    if execution_mode not in layout.supported_modes[image_kind]:
        supported = ", ".join(layout.supported_modes[image_kind])
        raise LayoutError(
            f"{image_kind} execution mode {execution_mode} is not supported by this board; "
            f"supported modes: {supported}"
        )


def resolve_placement(
    layout: NativeAotLayout,
    image_kind: str,
    execution_mode: str,
    *,
    frozencore_elf: Path | None,
    nm: str | None,
) -> ImagePlacement:
    validate_requested_mode(layout, image_kind, execution_mode)
    ram = layout.regions["RAM"]
    xip = layout.regions["XIP"]

    if image_kind == "Full":
        code_region = ram if execution_mode == "RAM" else xip
        code = MemoryRegion(
            code_region.origin + layout.image_header_size, code_region.limit
        )
        return ImagePlacement(
            code=code,
            data=code if execution_mode == "RAM" else ram,
            image_origin=code_region.origin,
        )

    if image_kind == "FrozenCore":
        code_region = ram if execution_mode == "RAM" else xip
        code = MemoryRegion(
            code_region.origin + layout.image_header_size, code_region.limit
        )
        return ImagePlacement(
            code=code,
            data=code if execution_mode == "RAM" else ram,
            image_origin=code_region.origin,
        )

    if frozencore_elf is None or not frozencore_elf.is_file():
        raise LayoutError(f"matching FrozenCore ELF not found: {frozencore_elf}")
    if not nm:
        raise LayoutError("--nm is required for UserApp")

    symbols = read_elf_symbols(frozencore_elf, nm)
    expected_boundaries = {
        "ICS_NATIVEAOT_RAM_ORIGIN": ram.origin,
        "ICS_NATIVEAOT_RAM_LIMIT": ram.limit,
        "ICS_NATIVEAOT_XIP_ORIGIN": xip.origin,
        "ICS_NATIVEAOT_XIP_LIMIT": xip.limit,
    }
    for symbol, expected in expected_boundaries.items():
        if symbols[symbol] != expected:
            raise LayoutError(
                f"FrozenCore ELF layout does not match {layout.path}: "
                f"{symbol} is {symbols[symbol]:#x}, expected {expected:#x}"
            )

    ram_image_origin = symbols["ICS_USERAPP_RAM_IMAGE_ORIGIN"]
    xip_image_origin = symbols["ICS_USERAPP_XIP_IMAGE_ORIGIN"]
    ram_origin = symbols["ICS_USERAPP_RAM_ORIGIN"]
    xip_origin = symbols["ICS_USERAPP_XIP_ORIGIN"]
    expected_payload_origins = {
        "ICS_USERAPP_RAM_ORIGIN": ram_image_origin + layout.image_header_size,
        "ICS_USERAPP_XIP_ORIGIN": xip_image_origin + layout.image_header_size,
    }
    for symbol, expected in expected_payload_origins.items():
        if symbols[symbol] != expected:
            raise LayoutError(
                f"FrozenCore ELF {symbol} is {symbols[symbol]:#x}, expected {expected:#x}"
            )
    if not ram.origin <= ram_image_origin <= ram_origin < ram.limit:
        raise LayoutError(
            f"FrozenCore leaves no valid RAM image range for UserApp: "
            f"{ram_image_origin:#x} .. {ram_origin:#x}"
        )
    if not xip.origin <= xip_image_origin <= xip_origin < xip.limit:
        raise LayoutError(
            f"FrozenCore leaves no valid XIP image range for UserApp: "
            f"{xip_image_origin:#x} .. {xip_origin:#x}"
        )

    frozen_mode_flags = {
        "RAM": symbols["ICS_FROZENCORE_EXECUTION_MODE_RAM"],
        "XIP": symbols["ICS_FROZENCORE_EXECUTION_MODE_XIP"],
    }
    selected_frozen_modes = [mode for mode, enabled in frozen_mode_flags.items() if enabled]
    if len(selected_frozen_modes) != 1:
        raise LayoutError(
            "FrozenCore ELF has invalid execution-mode markers: "
            f"RAM={frozen_mode_flags['RAM']}, XIP={frozen_mode_flags['XIP']}"
        )
    frozencore_mode = selected_frozen_modes[0]
    return ImagePlacement(
        code=MemoryRegion(xip_origin, xip.limit)
        if execution_mode == "XIP"
        else MemoryRegion(ram_origin, ram.limit),
        data=MemoryRegion(
            ram_image_origin if execution_mode == "XIP" else ram_origin,
            ram.limit,
        ),
        image_origin=xip_image_origin if execution_mode == "XIP" else ram_image_origin,
        frozencore_mode=frozencore_mode,
    )


def generate_linker_script(
    *,
    layout: NativeAotLayout,
    image_kind: str,
    execution_mode: str,
    placement: ImagePlacement,
) -> str:
    prefix = {
        "Full": "full",
        "FrozenCore": "frozencore",
        "UserApp": "userapp",
    }[image_kind]
    entrypoint = "__managed__Startup" if image_kind == "FrozenCore" else "__managed__Main"
    keep = image_kind != "UserApp"

    def retain(pattern: str) -> str:
        return f"KEEP(*({pattern}))" if keep else f"*({pattern})"

    if execution_mode == "RAM":
        memory_regions = (
            f"    memory (rwx) : ORIGIN = {placement.code.origin:#010x}, "
            f"LENGTH = {placement.code.length:#010x}"
        )
        code_region = "memory"
        data_region = "memory"
        data_placement = "> memory"
        data_load_start = "0"
        image_end = "(ADDR(.data) + SIZEOF(.data))"
    else:
        memory_regions = (
            f"    code (rx) : ORIGIN = {placement.code.origin:#010x}, "
            f"LENGTH = {placement.code.length:#010x}\n"
            f"    data (rw) : ORIGIN = {placement.data.origin:#010x}, "
            f"LENGTH = {placement.data.length:#010x}"
        )
        code_region = "code"
        data_region = "data"
        data_placement = "> data AT > code"
        data_load_start = "LOADADDR(.data)"
        image_end = "(LOADADDR(.data) + SIZEOF(.data))"

    mode_context = f" * FrozenCore   : {placement.frozencore_mode}\n" if placement.frozencore_mode else ""
    layout_symbols = ""
    if image_kind == "FrozenCore":
        ram = layout.regions["RAM"]
        xip = layout.regions["XIP"]
        frozen_xip_end = (
            f"ALIGN(__ics_{prefix}_image_end, {layout.alignment})"
            if execution_mode == "XIP"
            else f"{xip.origin:#010x}"
        )
        layout_symbols = f"""
    ICS_FROZENCORE_IMAGE_ORIGIN = {placement.image_origin:#010x};
    ICS_FROZENCORE_PAYLOAD_ORIGIN = {placement.code.origin:#010x};
    ICS_NATIVEAOT_IMAGE_HEADER_SIZE = {layout.image_header_size:#x};
    ICS_NATIVEAOT_RAM_ORIGIN = {ram.origin:#010x};
    ICS_NATIVEAOT_RAM_LIMIT = {ram.limit:#010x};
    ICS_NATIVEAOT_XIP_ORIGIN = {xip.origin:#010x};
    ICS_NATIVEAOT_XIP_LIMIT = {xip.limit:#010x};
    ICS_FROZENCORE_EXECUTION_MODE_RAM = {1 if execution_mode == 'RAM' else 0};
    ICS_FROZENCORE_EXECUTION_MODE_XIP = {1 if execution_mode == 'XIP' else 0};
    ICS_FROZENCORE_IMAGE_END = ALIGN(__ics_{prefix}_image_end, {layout.alignment});
    ICS_FROZENCORE_RAM_END = ALIGN(__ics_{prefix}_bss_end, {layout.alignment});
    ICS_FROZENCORE_XIP_END = {frozen_xip_end};
    ICS_USERAPP_RAM_IMAGE_ORIGIN = ICS_FROZENCORE_RAM_END;
    ICS_USERAPP_XIP_IMAGE_ORIGIN = ICS_FROZENCORE_XIP_END;
    ICS_USERAPP_RAM_ORIGIN =
        ICS_USERAPP_RAM_IMAGE_ORIGIN + ICS_NATIVEAOT_IMAGE_HEADER_SIZE;
    ICS_USERAPP_XIP_ORIGIN =
        ICS_USERAPP_XIP_IMAGE_ORIGIN + ICS_NATIVEAOT_IMAGE_HEADER_SIZE;

    /* Compatibility aliases for existing board tooling. */
    SDRAM_END = ICS_NATIVEAOT_RAM_LIMIT;
    ICS_FROZENCORE_MEMORY_ORIGIN = ICS_NATIVEAOT_RAM_ORIGIN;
    ICS_FROZENCORE_MEMORY_END = ICS_FROZENCORE_RAM_END;
    ICS_FROZENCORE_MEMORY_LENGTH =
        ICS_FROZENCORE_MEMORY_END - ICS_FROZENCORE_MEMORY_ORIGIN;
    ICS_USERAPP_MEMORY_ORIGIN = ICS_USERAPP_RAM_ORIGIN;

    ASSERT(ICS_FROZENCORE_RAM_END <= ICS_NATIVEAOT_RAM_LIMIT,
           "FrozenCore runtime image exceeds RAM")
    ASSERT(ICS_FROZENCORE_XIP_END <= ICS_NATIVEAOT_XIP_LIMIT,
           "FrozenCore storage image exceeds XIP")
    ASSERT(ICS_USERAPP_RAM_ORIGIN < ICS_NATIVEAOT_RAM_LIMIT,
           "No RAM remains for a packaged UserApp")
    ASSERT(ICS_USERAPP_XIP_ORIGIN < ICS_NATIVEAOT_XIP_LIMIT,
           "No XIP space remains for a packaged UserApp")
"""
    elif image_kind == "UserApp":
        layout_symbols = f"""
    ICS_USERAPP_IMAGE_ORIGIN = {placement.image_origin:#010x};
    ICS_USERAPP_PAYLOAD_ORIGIN = {placement.code.origin:#010x};
    ICS_NATIVEAOT_IMAGE_HEADER_SIZE = {layout.image_header_size:#x};
    ICS_USERAPP_MEMORY_END = ALIGN(__ics_{prefix}_bss_end, {layout.alignment});
    ASSERT(ICS_USERAPP_MEMORY_END <= {placement.data.limit:#010x},
           "UserApp runtime image exceeds RAM")
    ASSERT(__ics_{prefix}_image_end <= {placement.code.limit:#010x},
           "UserApp storage image exceeds its code region")
"""
    else:
        layout_symbols = f"""
    ICS_FULL_IMAGE_ORIGIN = {placement.image_origin:#010x};
    ICS_FULL_PAYLOAD_ORIGIN = {placement.code.origin:#010x};
    ICS_NATIVEAOT_IMAGE_HEADER_SIZE = {layout.image_header_size:#x};
    ICS_FULL_MEMORY_END = ALIGN(__ics_{prefix}_bss_end, {layout.alignment});
    ASSERT(ICS_FULL_MEMORY_END <= {placement.data.limit:#010x},
           "Full runtime image exceeds RAM")
    ASSERT(__ics_{prefix}_image_end <= {placement.code.limit:#010x},
           "Full storage image exceeds its code region")
"""

    return f"""/*
 * ics_{prefix}.ld - generated by gen_nativeaot_link_script.py; do not edit.
 *
 * Board layout : {layout.path}
 * Image kind   : {image_kind}
 * Execution    : {execution_mode}
{mode_context} * Code region : [{placement.code.origin:#010x}, {placement.code.limit:#010x})
 * Data region : [{placement.data.origin:#010x}, {placement.data.limit:#010x})
 * Package head: [{placement.image_origin:#010x}, {placement.code.origin:#010x})
 */

MEMORY
{{
{memory_regions}
}}

OUTPUT_ARCH(arm)
ENTRY({entrypoint})

SECTIONS
{{
    . = ORIGIN({code_region});

    .ics_nativeaot_user_header :
    {{
        __ics_{prefix}_image_start = ABSOLUTE(.);
        {retain('.ics_nativeaot_user_header')}
    }} > {code_region}

    .text :
    {{
        __ics_{prefix}_text_start = ABSOLUTE(.);
        __start___managedcode = .;
        *(__managedcode)
        __stop___managedcode = .;
        __start___unbox = .;
        *(__unbox)
        __stop___unbox = .;
        *(.text .text.*)
        *(.rodata .rodata.*)
        *(.gnu.linkonce.t.*)
        *(.gnu.linkonce.r.*)
        *(.fixup)
        *(.gnu.warning)
        *(.glue_7)
        *(.glue_7t)
        *(.got)
        *(.gcc_except_table)
        . = ALIGN(4);
        __start___modules = .;
        {retain('__modules')}
        __stop___modules = .;
        . = ALIGN(4);
        __ics_{prefix}_text_end = ABSOLUTE(.);
    }} > {code_region}

    .ARM.extab :
    {{
        __ics_{prefix}_extab_start = ABSOLUTE(.);
        *(.ARM.extab* .gnu.linkonce.armextab.*)
        __ics_{prefix}_extab_end = ABSOLUTE(.);
    }} > {code_region}

    .ARM.exidx :
    {{
        __ics_{prefix}_exidx_start = ABSOLUTE(.);
        *(.ARM.exidx* .gnu.linkonce.armexidx.*)
        __ics_{prefix}_exidx_end = ABSOLUTE(.);
    }} > {code_region}

    .preinit_array :
    {{
        . = ALIGN(4);
        PROVIDE_HIDDEN(__ics_{prefix}_preinit_array_start = .);
        {retain('.preinit_array*')}
        PROVIDE_HIDDEN(__ics_{prefix}_preinit_array_end = .);
    }} > {code_region}

    .init_array :
    {{
        . = ALIGN(4);
        PROVIDE_HIDDEN(__ics_{prefix}_init_array_start = .);
        {retain('SORT(.init_array.*)')}
        {retain('.init_array')}
        PROVIDE_HIDDEN(__ics_{prefix}_init_array_end = .);
    }} > {code_region}

    .fini_array :
    {{
        . = ALIGN(4);
        PROVIDE_HIDDEN(__ics_{prefix}_fini_array_start = .);
        {retain('SORT(.fini_array.*)')}
        {retain('.fini_array')}
        PROVIDE_HIDDEN(__ics_{prefix}_fini_array_end = .);
    }} > {code_region}

    .eh_frame :
    {{
        __ics_{prefix}_eh_frame_start = .;
        {retain('.eh_frame')}
        __ics_{prefix}_eh_frame_end = .;
    }} > {code_region}

    .data :
    {{
        __ics_{prefix}_data_run_start = ABSOLUTE(.);
        *(.data .data.*)
        *(.gnu.linkonce.d.*)
        CONSTRUCTORS
        . = ALIGN(4);
        __ics_{prefix}_data_run_end = ABSOLUTE(.);
    }} {data_placement}

    .bss (NOLOAD) :
    {{
        __ics_{prefix}_bss_start = ABSOLUTE(.);
        __ics_{prefix}_hydrated_start = .;
        *(.hydrated)
        __ics_{prefix}_hydrated_end = .;
        *(.bss .bss.*)
        *(.gnu.linkonce.b.*)
        *(COMMON)
        . = ALIGN(4);
        __ics_{prefix}_bss_end = ABSOLUTE(.);
    }} > {data_region}

    __ics_{prefix}_data_load_start = {data_load_start};
    __ics_{prefix}_image_end = {image_end};
{layout_symbols}
    /DISCARD/ :
    {{
        *(.note.*)
        *(.comment)
    }}
}}
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a Full, FrozenCore, or UserApp linker script from a board layout"
    )
    parser.add_argument("--layout", required=True, type=Path)
    parser.add_argument("--image-kind", required=True, choices=VALID_IMAGE_KINDS)
    parser.add_argument("--execution-mode", required=True, type=str.upper,
                        choices=VALID_EXECUTION_MODES)
    parser.add_argument("--frozencore-elf", type=Path,
                        help="matching FrozenCore ELF; required for UserApp")
    parser.add_argument("--nm", help="arm-none-eabi-nm; required for UserApp")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    try:
        layout = load_layout(args.layout)
        placement = resolve_placement(
            layout,
            args.image_kind,
            args.execution_mode,
            frozencore_elf=args.frozencore_elf,
            nm=args.nm,
        )
        script = generate_linker_script(
            layout=layout,
            image_kind=args.image_kind,
            execution_mode=args.execution_mode,
            placement=placement,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        previous = args.output.read_text(encoding="utf-8") if args.output.exists() else None
        if previous != script:
            with args.output.open("w", encoding="utf-8", newline="\n") as out_f:
                out_f.write(script)

        print(f"[INFO] Board layout: {layout.path}")
        print(f"[INFO] Image: {args.image_kind} {args.execution_mode}")
        if placement.frozencore_mode:
            print(f"[INFO] Matching FrozenCore mode: {placement.frozencore_mode}")
        print(
            f"[INFO] Code: {placement.code.origin:#010x} .. {placement.code.limit:#010x}"
        )
        print(
            f"[INFO] Data: {placement.data.origin:#010x} .. {placement.data.limit:#010x}"
        )
        print(f"[OK] Generated linker script: {args.output}")
        return 0
    except LayoutError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
