#!/usr/bin/env python3
"""Generate the fixed 28-byte ICS Boot Manifest from final S-record images."""

from __future__ import annotations

import argparse
import json
import os
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from boot_manifest_format import (
    MAGIC,
    ROLE_VALUES,
    SOURCE_VALUES,
    VERSION,
    encode_manifest,
)

ADDRESS_BYTES = {
    "0": 2,
    "1": 2,
    "2": 3,
    "3": 4,
    "5": 2,
    "6": 3,
    "7": 4,
    "8": 3,
    "9": 2,
}


class ManifestError(ValueError):
    """Raised when configuration or S-record input is invalid."""


@dataclass(frozen=True)
class SRecordImage:
    path: Path
    start: int
    end: int
    data_bytes: int


@dataclass(frozen=True)
class ImageConfig:
    name: str
    role_name: str
    role: int
    source_name: str
    source: int


def _parse_srecord_line(line: str, path: Path, line_number: int) -> tuple[str, int, bytes] | None:
    text = line.strip()
    if not text:
        return None
    if len(text) < 4 or text[0].upper() != "S":
        raise ManifestError(f"{path}:{line_number}: invalid S-record line")

    record_type = text[1].upper()
    address_bytes = ADDRESS_BYTES.get(record_type)
    if address_bytes is None:
        raise ManifestError(f"{path}:{line_number}: unsupported S-record type S{record_type}")

    try:
        raw = bytes.fromhex(text[2:])
    except ValueError as exc:
        raise ManifestError(f"{path}:{line_number}: invalid hexadecimal data") from exc

    if not raw:
        raise ManifestError(f"{path}:{line_number}: missing byte count")
    byte_count = raw[0]
    if len(raw) != byte_count + 1:
        raise ManifestError(
            f"{path}:{line_number}: byte count is {byte_count}, "
            f"but record contains {len(raw) - 1} bytes"
        )
    if len(raw) < 1 + address_bytes + 1:
        raise ManifestError(f"{path}:{line_number}: record is too short")
    if sum(raw) & 0xFF != 0xFF:
        raise ManifestError(f"{path}:{line_number}: checksum mismatch")

    address = int.from_bytes(raw[1 : 1 + address_bytes], "big")
    data = raw[1 + address_bytes : -1]
    return record_type, address, data


def parse_srecord(path: Path) -> SRecordImage:
    if not path.is_file():
        raise ManifestError(f"S19 file not found: {path}")

    ranges: list[tuple[int, int, int]] = []
    data_bytes = 0
    with path.open("r", encoding="ascii") as stream:
        for line_number, line in enumerate(stream, 1):
            parsed = _parse_srecord_line(line, path, line_number)
            if parsed is None:
                continue
            record_type, address, data = parsed
            if record_type not in {"1", "2", "3"}:
                continue
            if data:
                ranges.append((address, address + len(data), line_number))
                data_bytes += len(data)

    if not ranges:
        raise ManifestError(f"S19 file contains no S1/S2/S3 data records: {path}")

    ranges.sort()
    _, previous_end, previous_line = ranges[0]
    for current_start, current_end, current_line in ranges[1:]:
        if current_start < previous_end:
            raise ManifestError(
                f"{path}:{current_line}: data range 0x{current_start:08X}.."
                f"0x{current_end:08X} overlaps line {previous_line}"
            )
        previous_end, previous_line = current_end, current_line

    start = ranges[0][0]
    end = max(item[1] for item in ranges)
    return SRecordImage(path.resolve(), start, end, data_bytes)


def _normalize_name(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{field} must be a non-empty string")
    return value.strip().lower()


def _load_image_config(document: dict[str, object], name: str) -> ImageConfig:
    raw = document.get(name)
    if not isinstance(raw, dict):
        raise ManifestError(f"configuration must contain object '{name}'")

    role_name = _normalize_name(raw.get("role"), f"{name}.role")
    source_name = _normalize_name(raw.get("source", "None"), f"{name}.source")
    if role_name not in ROLE_VALUES:
        raise ManifestError(f"unsupported {name}.role: {raw.get('role')!r}")
    if source_name not in SOURCE_VALUES:
        raise ManifestError(f"unsupported {name}.source: {raw.get('source')!r}")

    role = ROLE_VALUES[role_name]
    source = SOURCE_VALUES[source_name]
    if role == ROLE_VALUES["none"] and source != SOURCE_VALUES["none"]:
        raise ManifestError(f"{name}.source must be None when role is None")
    if role != ROLE_VALUES["none"] and source == SOURCE_VALUES["none"]:
        raise ManifestError(f"{name}.source is required for an active image")

    return ImageConfig(name, role_name, role, source_name, source)


def load_config(path: Path) -> tuple[ImageConfig, ImageConfig]:
    if not path.is_file():
        raise ManifestError(f"Boot Manifest configuration not found: {path}")
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path}:{exc.lineno}:{exc.colno}: {exc.msg}") from exc
    if not isinstance(document, dict):
        raise ManifestError("Boot Manifest configuration root must be an object")

    image1 = _load_image_config(document, "image1")
    image2 = _load_image_config(document, "image2")
    pair = (image1.role, image2.role)
    valid_pairs = {
        (ROLE_VALUES["full"], ROLE_VALUES["none"]),
        (ROLE_VALUES["frozencore"], ROLE_VALUES["userapp"]),
    }
    if pair not in valid_pairs:
        raise ManifestError(
            "images must describe either Full + None or FrozenCore + UserApp"
        )
    return image1, image2


def _storage_locator(config: ImageConfig, image: SRecordImage | None) -> int:
    if config.source in {SOURCE_VALUES["none"], SOURCE_VALUES["sd"]}:
        return 0
    if image is None:
        raise ManifestError(f"{config.name} requires an S19 input")
    if image.start > 0xFFFFFFFF:
        raise ManifestError(f"{config.name} start address does not fit uint32_t")
    return image.start


def _ensure_inputs(
    image1_config: ImageConfig,
    image2_config: ImageConfig,
    image1: SRecordImage | None,
    image2: SRecordImage | None,
) -> None:
    if image1 is None:
        raise ManifestError("image1 S19 input is required")
    if image2_config.role == ROLE_VALUES["none"]:
        if image2 is not None:
            raise ManifestError("image2 S19 input must not be supplied for Full mode")
        return
    if image2 is None:
        raise ManifestError("image2 S19 input is required for FrozenCore + UserApp mode")

    if image1_config.source == image2_config.source:
        if image1.start < image2.end and image2.start < image1.end:
            raise ManifestError(
                "image1 and image2 S19 address ranges overlap: "
                f"0x{image1.start:08X}..0x{image1.end:08X} and "
                f"0x{image2.start:08X}..0x{image2.end:08X}"
            )


def build_manifest(
    image1_config: ImageConfig,
    image2_config: ImageConfig,
    image1: SRecordImage | None,
    image2: SRecordImage | None,
) -> bytes:
    _ensure_inputs(image1_config, image2_config, image1, image2)
    locator1 = _storage_locator(image1_config, image1)
    locator2 = _storage_locator(image2_config, image2)

    return encode_manifest(
        image1_config.role,
        image1_config.source,
        locator1,
        image2_config.role,
        image2_config.source,
        locator2,
    )


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except BaseException:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def _image_report(config: ImageConfig, image: SRecordImage | None, locator: int) -> Iterable[str]:
    yield f"{config.name}.role={config.role_name}"
    yield f"{config.name}.source={config.source_name}"
    yield f"{config.name}.storage_locator=0x{locator:08X}"
    if image is not None:
        yield f"{config.name}.s19={image.path}"
        yield f"{config.name}.s19_start=0x{image.start:08X}"
        yield f"{config.name}.s19_end=0x{image.end:08X}"
        yield f"{config.name}.data_bytes={image.data_bytes}"


def write_report(
    path: Path,
    manifest: bytes,
    image1_config: ImageConfig,
    image2_config: ImageConfig,
    image1: SRecordImage | None,
    image2: SRecordImage | None,
) -> None:
    locator1 = struct.unpack_from("<I", manifest, 12)[0]
    locator2 = struct.unpack_from("<I", manifest, 20)[0]
    crc = struct.unpack_from("<I", manifest, 24)[0]
    lines = [
        "ICS Boot Manifest",
        f"size={len(manifest)}",
        f"magic=0x{MAGIC:08X}",
        f"version={VERSION}",
        f"crc32=0x{crc:08X}",
    ]
    lines.extend(_image_report(image1_config, image1, locator1))
    lines.extend(_image_report(image2_config, image2, locator2))
    _atomic_write(path, ("\n".join(lines) + "\n").encode("utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a 28-byte ICS Boot Manifest from final S19 files"
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--image1", type=Path, required=True)
    parser.add_argument("--image2", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        image1_config, image2_config = load_config(args.config)
        image1 = parse_srecord(args.image1)
        image2 = parse_srecord(args.image2) if args.image2 is not None else None
        manifest = build_manifest(image1_config, image2_config, image1, image2)
        _atomic_write(args.output, manifest)
        report = args.report or args.output.with_suffix(".report.txt")
        write_report(
            report,
            manifest,
            image1_config,
            image2_config,
            image1,
            image2,
        )
    except (ManifestError, OSError) as exc:
        print(f"boot-manifest: error: {exc}", file=os.sys.stderr)
        return 1

    print(f"Boot Manifest: {args.output.resolve()}")
    print(f"Boot Manifest report: {report.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
