#!/usr/bin/env python3
"""Emit a portable, zero-path .icself manifest for a NativeAOT-linked ELF."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any


VALID_IMAGE_KINDS = {
    "full": "Full",
    "frozencore": "FrozenCore",
    "userapp": "UserApp",
    "monolithic": "Monolithic",
}

CPU_TO_ISA = {
    "cortex-m0": "armv6-m",
    "cortex-m0plus": "armv6-m",
    "cortex-m1": "armv6-m",
    "cortex-m3": "armv7-m",
    "cortex-m4": "armv7e-m",
    "cortex-m7": "armv7e-m",
    "cortex-m23": "armv8-m.base",
    "cortex-m33": "armv8-m.main",
    "cortex-m35p": "armv8-m.main",
    "cortex-m55": "armv8.1-m.main",
    "cortex-m85": "armv8.1-m.main",
}

FPU_TO_PRECISION = {
    "none": "none",
    "softvfp": "none",
    "fpv4-sp-d16": "sp",
    "fpv5-sp-d16": "sp",
    "fp-armv8-sp-d16": "sp",
    "fpv5-d16": "dp",
    "fpv5-d32": "dp",
    "fp-armv8": "dp",
    "fp-armv8-d16": "dp",
    "vfpv3": "dp",
    "vfpv3-d16": "dp",
    "vfpv4": "dp",
    "vfpv4-d16": "dp",
}

VALID_FLOAT_ABIS = ("hard", "softfp", "soft")
VALID_RTOS = ("none", "nuttx", "freertos")
U32_MAX = 0xFFFFFFFF
U64_MAX = 0xFFFFFFFFFFFFFFFF
STRICT_UINT_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|0|[1-9][0-9]*)$")


class ManifestError(Exception):
    """Raised when the board manifest or build arguments are invalid."""


def validate_portable_token(value: str, field: str) -> str:
    if not isinstance(value, str):
        raise ManifestError(f"{field} must be a string")
    if not value or any(ch.isspace() for ch in value):
        raise ManifestError(f"{field} must be a non-empty token without whitespace: {value!r}")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        raise ManifestError(f"{field} must not contain ASCII control characters: {value!r}")
    if "/" in value or "\\" in value or ":" in value or ".." in value:
        raise ManifestError(
            f"{field} must be a portable token without '/', '\\\\', ':', or '..': {value!r}"
        )
    return value


def require_non_empty_str(container: dict[str, Any], key: str, context: str) -> str:
    value = container.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{context}.{key} must be a non-empty string")
    return value


def parse_bool_flag(raw: str, flag_name: str) -> bool:
    normalized = raw.strip().lower()
    if normalized in ("true", "1", "yes"):
        return True
    if normalized in ("false", "0", "no"):
        return False
    raise ManifestError(f"{flag_name} must be true or false, got {raw!r}")


def parse_hex_u64(value: Any, field: str, *, allow_zero: bool) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ManifestError(f"{field} must be an integer or hex string")
    if isinstance(value, int):
        parsed = value
    else:
        if not value or any(ch.isspace() for ch in value):
            raise ManifestError(f"{field} must not be empty or contain whitespace: {value!r}")
        if value[0] in ("+", "-"):
            raise ManifestError(f"{field} must be an unsigned integer without sign: {value!r}")
        if not STRICT_UINT_RE.fullmatch(value):
            raise ManifestError(f"{field} is not a valid unsigned integer or hex string: {value!r}")
        parsed = int(value, 0)
    if parsed < 0 or parsed > U64_MAX:
        raise ManifestError(f"{field} is out of 64-bit range: {value!r}")
    if not allow_zero and parsed == 0:
        raise ManifestError(f"{field} must be non-zero")
    return f"0x{parsed:08X}" if parsed <= U32_MAX else f"0x{parsed:016X}"


def parse_memory_region(memory: dict[str, Any], key: str) -> dict[str, str]:
    region = memory.get(key)
    if not isinstance(region, dict):
        raise ManifestError(f"memory.{key} must be a JSON object")
    base_hex = parse_hex_u64(region.get("base"), f"memory.{key}.base", allow_zero=True)
    size_hex = parse_hex_u64(region.get("size"), f"memory.{key}.size", allow_zero=False)
    if int(base_hex, 16) + int(size_hex, 16) > U64_MAX:
        raise ManifestError(
            f"memory.{key} base + size overflows 64-bit address space: {base_hex} + {size_hex}"
        )
    return {
        "base": base_hex,
        "size": size_hex,
    }


def parse_target(arch_obj: Any) -> dict[str, str]:
    if not isinstance(arch_obj, dict):
        raise ManifestError("arch must be a JSON object")

    arch = validate_portable_token(
        require_non_empty_str(arch_obj, "targetArch", "arch"), "target.arch"
    ).lower()
    cpu_flags = arch_obj.get("cpuFlags")
    if not isinstance(cpu_flags, list) or not cpu_flags:
        raise ManifestError("arch.cpuFlags must be a non-empty string array")

    cpu: str | None = None
    explicit_isa: str | None = None
    raw_fpu: str | None = None
    float_abi: str | None = None

    for item in cpu_flags:
        if not isinstance(item, str):
            raise ManifestError("arch.cpuFlags entries must be strings")
        flag = item.strip()
        if flag.startswith("-mcpu="):
            cpu = flag[len("-mcpu=") :].lower()
        elif flag.startswith("-march="):
            explicit_isa = flag[len("-march=") :].lower()
        elif flag.startswith("-mfpu="):
            raw_fpu = flag[len("-mfpu=") :].lower()
        elif flag.startswith("-mfloat-abi="):
            float_abi = flag[len("-mfloat-abi=") :].lower()

    if not cpu:
        raise ManifestError("arch.cpuFlags is missing -mcpu=<cpu>")

    base_cpu = cpu.split("+", 1)[0]
    isa = explicit_isa or CPU_TO_ISA.get(base_cpu)
    if not isa:
        raise ManifestError(f"cannot derive ISA for unsupported CPU {cpu!r}")

    if raw_fpu is None:
        fpu = "none"
    else:
        fpu = FPU_TO_PRECISION.get(raw_fpu)
        if fpu is None:
            raise ManifestError(f"unsupported -mfpu value {raw_fpu!r} in arch.cpuFlags")

    if float_abi is None:
        float_abi = "soft" if fpu == "none" else "softfp"
    elif float_abi not in VALID_FLOAT_ABIS:
        raise ManifestError(
            f"unsupported -mfloat-abi value {float_abi!r}; expected one of {', '.join(VALID_FLOAT_ABIS)}"
        )

    if fpu == "none" and float_abi != "soft":
        raise ManifestError(
            f"incompatible target flags: -mfloat-abi={float_abi} requires a hardware FPU"
        )

    return {
        "arch": validate_portable_token(arch, "target.arch"),
        "isa": validate_portable_token(isa, "target.isa"),
        "cpu": validate_portable_token(base_cpu, "target.cpu"),
        "fpu": validate_portable_token(fpu, "target.fpu"),
        "floatAbi": validate_portable_token(float_abi, "target.floatAbi"),
    }


def resolve_optimization(optimize: bool, preference: str) -> str:
    if not optimize:
        return "-O0"
    if preference.strip().lower() == "size":
        return "-Os"
    return "-O2"


def build_manifest(
    *,
    board_manifest_path: Path,
    image_kind: str,
    configuration: str,
    optimize: bool,
    debug_info: bool,
    optimization_preference: str,
) -> dict[str, Any]:
    try:
        document = json.loads(board_manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ManifestError(f"board manifest not found: {board_manifest_path}") from error
    except json.JSONDecodeError as error:
        raise ManifestError(
            f"invalid JSON in {board_manifest_path} at line {error.lineno}, column {error.colno}: {error.msg}"
        ) from error

    if not isinstance(document, dict):
        raise ManifestError("board manifest root must be a JSON object")

    kind = document.get("kind")
    if kind != "runtime-board":
        raise ManifestError(
            f"board manifest {board_manifest_path} must declare kind='runtime-board', got {kind!r}"
        )

    runtime_board = document.get("runtimeBoard")
    if not isinstance(runtime_board, dict):
        raise ManifestError(
            "board manifest must contain a 'runtimeBoard' object (module.icsmod)"
        )

    kind_key = image_kind.strip().lower()
    if kind_key not in VALID_IMAGE_KINDS:
        expected = ", ".join(VALID_IMAGE_KINDS.values())
        raise ManifestError(f"invalid --image-kind {image_kind!r}; expected one of {expected}")

    config_clean = validate_portable_token(configuration, "build.configuration")

    board = validate_portable_token(
        require_non_empty_str(runtime_board, "board", "runtimeBoard"), "board"
    )

    chip_raw = runtime_board.get("chip")
    if not isinstance(chip_raw, dict):
        raise ManifestError("board manifest is missing 'runtimeBoard.chip' object")
    chip: dict[str, str] = {
        "part": validate_portable_token(
            require_non_empty_str(chip_raw, "part", "chip"), "chip.part"
        ),
        "family": validate_portable_token(
            require_non_empty_str(chip_raw, "family", "chip"), "chip.family"
        ).lower(),
    }
    if "targetName" in chip_raw and chip_raw["targetName"] is not None:
        target_name = chip_raw["targetName"]
        if not isinstance(target_name, str):
            raise ManifestError("chip.targetName must be a string when present")
        chip["targetName"] = validate_portable_token(target_name, "chip.targetName")

    memory_raw = runtime_board.get("memory")
    if not isinstance(memory_raw, dict):
        raise ManifestError("board manifest is missing 'runtimeBoard.memory' object")
    memory = {
        "flash": parse_memory_region(memory_raw, "flash"),
        "ram": parse_memory_region(memory_raw, "ram"),
    }

    target = parse_target(runtime_board.get("arch"))

    if "rtos" in runtime_board:
        rtos_raw = runtime_board["rtos"]
        if not isinstance(rtos_raw, str):
            raise ManifestError("runtimeBoard.rtos must be a non-empty string when present")
        rtos = validate_portable_token(rtos_raw, "rtos").lower()
    else:
        rtos = "nuttx"
    if rtos not in VALID_RTOS:
        raise ManifestError(
            f"unsupported rtos value {rtos!r}; expected one of {', '.join(VALID_RTOS)}"
        )

    role = "runtime" if kind_key == "frozencore" else "app"

    return {
        "version": 1,
        "producer": "nativeaot",
        "role": role,
        "board": board,
        "chip": chip,
        "target": target,
        "memory": memory,
        "build": {
            "configuration": config_clean,
            "optimization": resolve_optimization(optimize, optimization_preference),
            "debugInfo": debug_info,
        },
        "rtos": rtos,
    }


def write_json_atomic(output_path: Path, payload: dict[str, Any]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, output_path)
    except Exception:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Emit a portable, zero-path .icself manifest beside a NativeAOT ELF."
    )
    parser.add_argument("--board-manifest", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--image-kind", required=True)
    parser.add_argument("--configuration", required=True)
    parser.add_argument("--optimize", required=True)
    parser.add_argument("--debug-info", required=True)
    parser.add_argument("--optimization-preference", default="")
    args = parser.parse_args()

    try:
        optimize = parse_bool_flag(args.optimize, "--optimize")
        debug_info = parse_bool_flag(args.debug_info, "--debug-info")
        manifest = build_manifest(
            board_manifest_path=args.board_manifest,
            image_kind=args.image_kind,
            configuration=args.configuration,
            optimize=optimize,
            debug_info=debug_info,
            optimization_preference=args.optimization_preference,
        )
        write_json_atomic(args.output, manifest)
        print(f"[OK] Emitted ELF manifest: {args.output}")
        return 0
    except ManifestError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
