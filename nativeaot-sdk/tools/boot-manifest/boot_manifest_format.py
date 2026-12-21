"""Shared wire-format definitions for the ICS Boot Manifest tools."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass


MAGIC = 0x4E414D42  # "BMAN" when serialized little-endian
VERSION = 1
MANIFEST_SIZE = 28
PAYLOAD_SIZE = 24
PAYLOAD_FORMAT = "<IHHBBHIBBHI"

ROLE_VALUES = {
    "none": 0,
    "full": 1,
    "frozencore": 2,
    "userapp": 3,
}
SOURCE_VALUES = {
    "none": 0,
    "nor": 1,
    "sd": 2,
    "sdram": 3,
}
ROLE_NAMES = {value: name for name, value in ROLE_VALUES.items()}
SOURCE_NAMES = {value: name for name, value in SOURCE_VALUES.items()}


class BootManifestFormatError(ValueError):
    pass


@dataclass(frozen=True)
class DecodedImage:
    role: int
    source: int
    reserved: int
    storage_locator: int


@dataclass(frozen=True)
class DecodedManifest:
    magic: int
    version: int
    reserved: int
    images: tuple[DecodedImage, DecodedImage]
    crc32: int
    computed_crc32: int


def encode_manifest(
    image1_role: int,
    image1_source: int,
    image1_locator: int,
    image2_role: int,
    image2_source: int,
    image2_locator: int,
) -> bytes:
    payload = struct.pack(
        PAYLOAD_FORMAT,
        MAGIC,
        VERSION,
        0,
        image1_role,
        image1_source,
        0,
        image1_locator,
        image2_role,
        image2_source,
        0,
        image2_locator,
    )
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    manifest = payload + struct.pack("<I", crc)
    if len(manifest) != MANIFEST_SIZE:
        raise AssertionError(f"internal error: manifest size is {len(manifest)}")
    return manifest


def decode_manifest(data: bytes) -> DecodedManifest:
    if len(data) != MANIFEST_SIZE:
        raise BootManifestFormatError(
            f"record size is {len(data)} bytes; expected {MANIFEST_SIZE}"
        )

    values = struct.unpack(PAYLOAD_FORMAT, data[:PAYLOAD_SIZE])
    stored_crc = struct.unpack_from("<I", data, PAYLOAD_SIZE)[0]
    computed_crc = zlib.crc32(data[:PAYLOAD_SIZE]) & 0xFFFFFFFF
    magic, version, reserved = values[:3]
    if magic != MAGIC:
        raise BootManifestFormatError(
            f"Magic is 0x{magic:08X}; expected 0x{MAGIC:08X}"
        )
    if version != VERSION:
        raise BootManifestFormatError(
            f"Version is {version}; expected {VERSION}"
        )
    if stored_crc != computed_crc:
        raise BootManifestFormatError(
            f"CRC32 is 0x{stored_crc:08X}; computed 0x{computed_crc:08X}"
        )

    image1 = DecodedImage(values[3], values[4], values[5], values[6])
    image2 = DecodedImage(values[7], values[8], values[9], values[10])
    return DecodedManifest(
        magic,
        version,
        reserved,
        (image1, image2),
        stored_crc,
        computed_crc,
    )
