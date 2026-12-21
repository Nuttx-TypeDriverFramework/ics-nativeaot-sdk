#!/usr/bin/env python3
"""Prune linker-GC-discarded FrozenCore type assets from an ILC contract."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import xml.etree.ElementTree as ET


CONTRACT_NS = "urn:ics:nativeaot:frozen-contract:1"
NS = {"fc": CONTRACT_NS}
JSON_DOCUMENT_TYPE = "FrozenContract"
JSON_FORMAT_VERSION = 3


def read_defined_symbols(nm: str, elf: str) -> set[str]:
    result = subprocess.run(
        [nm, "-P", "--defined-only", elf],
        check=True,
        capture_output=True,
        text=True,
        errors="replace",
    )
    symbols: set[str] = set()
    for line in result.stdout.splitlines():
        fields = line.split()
        if fields:
            symbols.add(fields[0])
    return symbols


def _prune_xml(contract: str, defined_symbols: set[str]) -> tuple[int, int]:
    ET.register_namespace("", CONTRACT_NS)
    tree = ET.parse(contract)
    root = tree.getroot()
    if root.tag != f"{{{CONTRACT_NS}}}FrozenContract":
        raise ValueError(f"not a FrozenCore contract: {contract}")

    type_contracts = root.find("fc:TypeContracts", NS)
    if type_contracts is None:
        raise ValueError("FrozenCore contract has no TypeContracts section")

    removed_type_refs: set[str] = set()
    removed_assets = 0
    eetypes = type_contracts.find("fc:EETypes", NS)
    if eetypes is not None:
        for asset in list(eetypes):
            symbol = asset.get("nativeSymbol")
            if symbol and symbol not in defined_symbols:
                removed_type_refs.add(asset.get("typeRef", ""))
                eetypes.remove(asset)
                removed_assets += 1

    statics = type_contracts.find("fc:Statics", NS)
    if statics is not None:
        for asset in list(statics):
            symbol = asset.get("nativeSymbol")
            if symbol and symbol not in defined_symbols:
                statics.remove(asset)
                removed_assets += 1

    slices = type_contracts.find("fc:VTableSlices", NS)
    if slices is not None:
        for asset in list(slices):
            if asset.get("typeRef") in removed_type_refs:
                slices.remove(asset)
                removed_assets += 1

    generic_contracts = root.find("fc:GenericContracts", NS)
    if generic_contracts is not None:
        layouts = generic_contracts.find("fc:DictionaryLayouts", NS)
        if layouts is not None:
            for asset in list(layouts):
                if asset.get("ownerRef") in removed_type_refs:
                    layouts.remove(asset)
                    removed_assets += 1

        lazy = generic_contracts.find("fc:ForcedLazyLookups", NS)
        if lazy is not None:
            for asset in list(lazy):
                if asset.get("ref") in removed_type_refs:
                    lazy.remove(asset)
                    removed_assets += 1

        dictionaries = generic_contracts.find("fc:Dictionaries", NS)
        if dictionaries is not None:
            for asset in list(dictionaries):
                if asset.get("kind") == "Type" and (
                    asset.get("ownerRef") in removed_type_refs
                    or asset.get("layoutOwnerRef") in removed_type_refs
                ):
                    dictionaries.remove(asset)
                    removed_assets += 1

    directory = os.path.dirname(os.path.abspath(contract))
    fd, temporary = tempfile.mkstemp(prefix="FrozenCore.contract.", suffix=".tmp", dir=directory)
    os.close(fd)
    try:
        tree.write(temporary, encoding="utf-8", xml_declaration=True)
        os.replace(temporary, contract)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

    return len(removed_type_refs), removed_assets


def _json_asset_list(
    section: dict,
    name: str,
    *,
    required: bool = False,
    objects_only: bool = True,
) -> list:
    """Return an asset list, rejecting malformed sections instead of guessing."""
    if name not in section:
        if required:
            raise ValueError(f"FrozenCore contract has no {name} section")
        return []
    assets = section[name]
    if not isinstance(assets, list):
        raise ValueError(f"FrozenCore contract section {name} is not an array")
    if objects_only and not all(isinstance(asset, dict) for asset in assets):
        raise ValueError(f"FrozenCore contract section {name} contains a non-object asset")
    return assets


def _validate_asset(
    asset: dict,
    section: str,
    required: tuple[str, ...],
    optional: tuple[str, ...] = (),
) -> None:
    for key in required:
        value = asset.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError(f"FrozenCore contract {section} asset has invalid {key}")
    for key in optional:
        if key in asset and (not isinstance(asset[key], str) or not asset[key]):
            raise ValueError(f"FrozenCore contract {section} asset has invalid {key}")


def _prune_json(contract: str, document: dict, defined_symbols: set[str]) -> tuple[int, int]:
    """Prune physical assets from a FrozenContract v3 JSON document.

    Authority-bearing sections are intentionally not traversed.  This keeps the
    linker-GC pass from creating, upgrading, or deleting capabilities; it only
    removes physical assets proven absent from the final ELF.
    """
    if document.get("documentType") != JSON_DOCUMENT_TYPE:
        raise ValueError(f"not a FrozenContract document: {contract}")
    if (
        type(document.get("formatVersion")) is not int
        or document.get("formatVersion") != JSON_FORMAT_VERSION
    ):
        raise ValueError(
            f"unsupported FrozenContract formatVersion: {document.get('formatVersion')!r}"
        )

    type_contracts = document.get("typeContracts")
    if not isinstance(type_contracts, dict):
        raise ValueError("FrozenCore contract has no typeContracts section")

    removed_type_refs: set[str] = set()
    removed_assets = 0

    eetypes = _json_asset_list(type_contracts, "eeTypes", required=True)
    kept_eetypes = []
    for asset in eetypes:
        _validate_asset(asset, "eeTypes", ("typeRef",), ("nativeSymbol",))
        symbol = asset.get("nativeSymbol")
        if symbol and symbol not in defined_symbols:
            type_ref = asset.get("typeRef")
            if isinstance(type_ref, str) and type_ref:
                removed_type_refs.add(type_ref)
            removed_assets += 1
        else:
            kept_eetypes.append(asset)
    if "eeTypes" in type_contracts:
        type_contracts["eeTypes"] = kept_eetypes

    statics = _json_asset_list(type_contracts, "statics", required=True)
    kept_statics = []
    for asset in statics:
        _validate_asset(
            asset,
            "statics",
            ("typeRef", "kind"),
            ("nativeSymbol", "helperNativeSymbol"),
        )
        symbol = asset.get("nativeSymbol")
        if symbol and symbol not in defined_symbols:
            removed_assets += 1
        else:
            kept_statics.append(asset)
    if "statics" in type_contracts:
        type_contracts["statics"] = kept_statics

    slices = _json_asset_list(type_contracts, "vtableSlices", required=True)
    kept_slices = []
    for asset in slices:
        _validate_asset(asset, "vtableSlices", ("typeRef",))
        if asset.get("typeRef") in removed_type_refs:
            removed_assets += 1
        else:
            kept_slices.append(asset)
    if "vtableSlices" in type_contracts:
        type_contracts["vtableSlices"] = kept_slices

    generic_contracts = document.get("genericContracts")
    if not isinstance(generic_contracts, dict):
        raise ValueError("FrozenCore contract has no genericContracts section")

    layouts = _json_asset_list(generic_contracts, "dictionaryLayouts", required=True)
    for asset in layouts:
        _validate_asset(asset, "dictionaryLayouts", ("ownerRef",))
    generic_contracts["dictionaryLayouts"] = [
        asset for asset in layouts if asset.get("ownerRef") not in removed_type_refs
    ]
    removed_assets += sum(asset.get("ownerRef") in removed_type_refs for asset in layouts)

    lazy = _json_asset_list(
        generic_contracts, "forcedLazyLookups", required=True, objects_only=False
    )
    kept_lazy = []
    for asset in lazy:
        if not isinstance(asset, str):
            raise ValueError("FrozenCore contract forcedLazyLookups contains a non-string")
        if asset in removed_type_refs:
            removed_assets += 1
        else:
            kept_lazy.append(asset)
    generic_contracts["forcedLazyLookups"] = kept_lazy

    dictionaries = _json_asset_list(generic_contracts, "dictionaries", required=True)
    kept_dictionaries = []
    for asset in dictionaries:
        _validate_asset(asset, "dictionaries", ("ownerRef", "kind"), ("layoutOwnerRef",))
        remove = asset.get("kind") == "Type" and (
            asset.get("ownerRef") in removed_type_refs
            or asset.get("layoutOwnerRef") in removed_type_refs
        )
        if remove:
            removed_assets += 1
        else:
            kept_dictionaries.append(asset)
    generic_contracts["dictionaries"] = kept_dictionaries

    directory = os.path.dirname(os.path.abspath(contract))
    fd, temporary = tempfile.mkstemp(prefix="FrozenCore.contract.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(document, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
        os.replace(temporary, contract)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

    return len(removed_type_refs), removed_assets


def prune(contract: str, defined_symbols: set[str]) -> tuple[int, int]:
    """Prune either legacy XML or the current FrozenContract v3 JSON.

    The producer historically used an XML namespace; the current producer keeps
    the ``FrozenCore.contract.xml`` filename while writing JSON.  Content sniffing
    is deliberate so a JSON document is never silently handed to the XML parser.
    """
    with open(contract, "r", encoding="utf-8") as stream:
        content = stream.read()
    if content.lstrip().startswith(("{", "[")):
        try:
            document = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid FrozenCore contract JSON: {contract}") from exc
        if not isinstance(document, dict):
            raise ValueError(f"FrozenCore contract JSON root is not an object: {contract}")
        return _prune_json(contract, document, defined_symbols)
    return _prune_xml(contract, defined_symbols)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract", required=True)
    parser.add_argument("--elf", required=True)
    parser.add_argument("--nm", required=True)
    args = parser.parse_args()

    removed_types, removed_assets = prune(
        os.path.abspath(args.contract),
        read_defined_symbols(os.path.abspath(args.nm), os.path.abspath(args.elf)),
    )
    print(
        f"[OK] FrozenCore contract pruned against final ELF: "
        f"removed types={removed_types}, assets={removed_assets}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
