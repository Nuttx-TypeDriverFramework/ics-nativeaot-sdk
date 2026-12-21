#!/usr/bin/env python3
"""Validate and print an ICS bootmanifest.bin file."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from boot_manifest_format import (
    BootManifestFormatError,
    ROLE_NAMES,
    SOURCE_NAMES,
    decode_manifest,
)


def _display_name(names: dict[int, str], value: int) -> str:
    return names.get(value, "unknown")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and print bootmanifest.bin")
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()

    try:
        data = args.manifest.read_bytes()
        manifest = decode_manifest(data)
    except (OSError, BootManifestFormatError) as exc:
        print(f"boot-manifest: error: {exc}", file=sys.stderr)
        return 1

    print(f"file={args.manifest.resolve()}")
    print(f"size={len(data)}")
    print(f"magic=0x{manifest.magic:08X}")
    print(f"version={manifest.version}")
    print(f"reserved=0x{manifest.reserved:04X}")
    print(f"crc32=0x{manifest.crc32:08X} (OK)")
    for index, image in enumerate(manifest.images, 1):
        role = _display_name(ROLE_NAMES, image.role)
        source = _display_name(SOURCE_NAMES, image.source)
        print(
            f"image{index}: role={role}({image.role}) "
            f"source={source}({image.source}) "
            f"storage_locator=0x{image.storage_locator:08X} "
            f"reserved=0x{image.reserved:04X}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
