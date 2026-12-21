#!/usr/bin/env python3
"""Record NativeAOT builds and create deterministic ICS firmware packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath


FORMAT_VERSION = 1
BUILD_RECORD_KIND = "IcsFirmwareBuild"
PACKAGE_KIND = "IcsFirmwarePackage"
MANIFEST_NAME = "manifest.json"
ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
CONFIGURATIONS = ("Debug", "Release")
EXECUTION_MODES = ("RAM", "XIP")
IMAGE_KINDS = ("Full", "FrozenCore", "UserApp")
PACKAGE_KINDS = ("Full", "FrozenCore", "UserApp", "Combined")


class PackageError(RuntimeError):
    pass


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_path_list(path: Path | None) -> list[Path]:
    if path is None:
        return []
    if not path.is_file():
        raise PackageError(f"Input list not found: {path}")

    paths: list[Path] = []
    seen: set[str] = set()
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        value = line.strip().strip('"')
        if not value:
            continue
        candidate = Path(value).resolve()
        key = str(candidate).casefold()
        if key not in seen:
            paths.append(candidate)
            seen.add(key)
    return paths


def split_assembly_names(value: str) -> set[str]:
    return {
        part.strip().removesuffix(".dll").casefold()
        for part in value.split(";")
        if part.strip()
    }


def canonical_configuration(value: str, field: str) -> str:
    for candidate in CONFIGURATIONS:
        if value.casefold() == candidate.casefold():
            return candidate
    raise PackageError(f"Invalid {field} '{value}'. Expected Debug or Release")


def canonical_execution_mode(value: str, field: str) -> str:
    normalized = value.upper()
    if normalized not in EXECUTION_MODES:
        raise PackageError(f"Invalid {field} '{value}'. Expected RAM or XIP")
    return normalized


def file_record(path: Path) -> dict[str, object]:
    resolved = path.resolve()
    if not resolved.is_file():
        raise PackageError(f"Firmware build input not found: {resolved}")
    data = resolved.read_bytes()
    return {
        "name": resolved.name,
        "path": str(resolved),
        "size": len(data),
        "sha256": sha256_bytes(data),
    }


def verify_file_record(record: dict[str, object], description: str) -> Path:
    path_value = record.get("path")
    if not isinstance(path_value, str):
        raise PackageError(f"Invalid {description} path in firmware build record")
    path = Path(path_value)
    if not path.is_file():
        raise PackageError(f"Recorded {description} no longer exists: {path}")
    data = path.read_bytes()
    if len(data) != record.get("size") or sha256_bytes(data) != record.get("sha256"):
        raise PackageError(
            f"Recorded {description} changed after the native image was built: {path}. "
            "Rebuild that image before packaging."
        )
    return path


def select_managed_assemblies(
    candidates: list[Path], scope: str, user_assemblies: set[str]
) -> list[Path]:
    selected: dict[str, Path] = {}
    for candidate in candidates:
        if candidate.suffix.casefold() != ".dll" or not candidate.is_file():
            continue
        is_user = candidate.stem.casefold() in user_assemblies
        if scope == "frozen" and is_user:
            continue
        if scope == "user" and not is_user:
            continue
        key = candidate.name.casefold()
        existing = selected.get(key)
        if existing is not None and existing.read_bytes() != candidate.read_bytes():
            raise PackageError(
                f"Ambiguous managed assembly '{candidate.name}': {existing}, {candidate}"
            )
        selected.setdefault(key, candidate)
    return [selected[key] for key in sorted(selected)]


def validate_native_build_inputs(kind: str, artifact_names: set[str]) -> None:
    lowered = {name.casefold() for name in artifact_names}
    required: list[str] = []
    for name in (f"{kind}.elf", f"{kind}.bin", f"{kind}.payload.s19"):
        if name.casefold() not in lowered:
            required.append(name)
    pack_bin = f"{kind}.pack.bin".casefold() in lowered
    pack_s19 = f"{kind}.pack.s19".casefold() in lowered
    if pack_bin != pack_s19:
        required.append(f"{kind}.pack.bin/.pack.s19 pair")
    if required:
        raise PackageError(
            f"{kind} build record is missing required inputs: {', '.join(required)}"
        )


def write_json_atomic(path: Path, value: dict[str, object]) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def record_build(args: argparse.Namespace) -> None:
    configuration = canonical_configuration(args.configuration, "configuration")
    execution_mode = canonical_execution_mode(args.execution_mode, "execution mode")
    frozen_configuration = ""
    frozen_execution_mode = ""
    frozen_build_record_sha256 = ""
    if args.kind == "FrozenCore":
        if args.contract is None:
            raise PackageError("FrozenCore build record requires its Contract")
        frozen_configuration = configuration
        frozen_execution_mode = execution_mode
    elif args.kind == "UserApp":
        if args.frozen_core_build_record is None:
            raise PackageError("UserApp build record requires its FrozenCore build record")
        frozen_configuration = canonical_configuration(
            args.frozen_core_configuration, "FrozenCore configuration"
        )
        frozen_execution_mode = canonical_execution_mode(
            args.frozen_core_execution_mode, "FrozenCore execution mode"
        )
        frozen_record = load_build_record(args.frozen_core_build_record)
        if frozen_record.get("imageKind") != "FrozenCore":
            raise PackageError("UserApp dependency is not a FrozenCore build record")
        assert_record_identity(
            frozen_record,
            frozen_configuration,
            frozen_execution_mode,
            "FrozenCore dependency",
        )
        verify_recorded_inputs(frozen_record)
        frozen_build_record_sha256 = str(frozen_record["_buildRecordSha256"])

    artifacts = read_path_list(args.artifact_list)
    validate_native_build_inputs(args.kind, {path.name for path in artifacts})
    user_assemblies = split_assembly_names(args.user_assemblies)
    managed = select_managed_assemblies(
        read_path_list(args.managed_list), args.managed_scope, user_assemblies
    )
    if not managed:
        raise PackageError(f"{args.kind} build record has no managed project assemblies")

    record = {
        "formatVersion": FORMAT_VERSION,
        "recordKind": BUILD_RECORD_KIND,
        "imageKind": args.kind,
        "runtimeIdentifier": args.runtime_identifier,
        "platform": args.platform,
        "targetFramework": args.target_framework,
        "configuration": configuration,
        "executionMode": execution_mode,
        "frozenCoreConfiguration": frozen_configuration,
        "frozenCoreExecutionMode": frozen_execution_mode,
        "frozenCoreBuildRecordSha256": frozen_build_record_sha256,
        "userAssemblies": sorted(user_assemblies),
        "artifacts": [file_record(path) for path in artifacts],
        "managedAssemblies": [file_record(path) for path in managed],
        "contract": file_record(args.contract) if args.contract is not None else None,
    }
    write_json_atomic(args.output, record)
    print(f"Firmware build recorded: {args.output.resolve()} ({args.kind})")


def load_build_record(path: Path) -> dict[str, object]:
    resolved = path.resolve()
    if not resolved.is_file():
        raise PackageError(f"Firmware build record not found: {resolved}")
    try:
        record = json.loads(resolved.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PackageError(f"Invalid firmware build record: {resolved}: {error}") from error
    if record.get("formatVersion") != FORMAT_VERSION:
        raise PackageError(f"Unsupported firmware build record: {resolved}")
    if record.get("recordKind") != BUILD_RECORD_KIND:
        raise PackageError(f"Not an ICS firmware build record: {resolved}")
    if record.get("imageKind") not in IMAGE_KINDS:
        raise PackageError(f"Invalid image kind in firmware build record: {resolved}")
    record["_buildRecordSha256"] = sha256_bytes(resolved.read_bytes())
    return record


def assert_record_identity(
    record: dict[str, object], configuration: str, execution_mode: str, label: str
) -> None:
    expected_configuration = canonical_configuration(configuration, f"{label} configuration")
    expected_mode = canonical_execution_mode(execution_mode, f"{label} execution mode")
    if record.get("configuration") != expected_configuration or record.get("executionMode") != expected_mode:
        raise PackageError(
            f"Selected {label} {expected_configuration}/{expected_mode} does not match "
            f"the recorded build {record.get('configuration')}/{record.get('executionMode')}"
        )


def verify_recorded_inputs(record: dict[str, object]) -> None:
    for item in record.get("artifacts", []):
        if not isinstance(item, dict):
            raise PackageError("Invalid artifact in firmware build record")
        verify_file_record(item, "native artifact")
    for item in record.get("managedAssemblies", []):
        if not isinstance(item, dict):
            raise PackageError("Invalid managed assembly in firmware build record")
        verify_file_record(item, "managed assembly")
    contract = record.get("contract")
    if contract is not None:
        if not isinstance(contract, dict):
            raise PackageError("Invalid Contract in firmware build record")
        verify_file_record(contract, "FrozenCore Contract")


def zip_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, ZIP_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    return info


def add_bytes(entries: dict[str, bytes], entry_name: str, data: bytes) -> None:
    key = entry_name.casefold()
    for existing_name, existing_data in entries.items():
        if existing_name.casefold() == key:
            if existing_data == data:
                return
            raise PackageError(f"Conflicting firmware package entry: {entry_name}")
    entries[entry_name] = data


def add_record_entries(
    entries: dict[str, bytes], record: dict[str, object], include_boot_manifest: bool
) -> None:
    verify_recorded_inputs(record)
    for item in record.get("artifacts", []):
        if not isinstance(item, dict):
            raise PackageError("Invalid artifact in firmware build record")
        path = Path(str(item["path"]))
        if path.name.casefold() == "bootmanifest.bin" and not include_boot_manifest:
            continue
        add_bytes(entries, f"images/{path.name}", path.read_bytes())
    for item in record.get("managedAssemblies", []):
        if not isinstance(item, dict):
            raise PackageError("Invalid managed assembly in firmware build record")
        path = Path(str(item["path"]))
        add_bytes(entries, f"assemblies/{path.name}", path.read_bytes())


def validate_package_images(kind: str, entry_names: set[str]) -> None:
    image_names = {
        PurePosixPath(name).name for name in entry_names if name.startswith("images/")
    }
    lowered = {name.casefold() for name in image_names}
    required: list[str] = []
    for image_kind in (
        ("Full",) if kind == "Full" else
        ("FrozenCore",) if kind == "FrozenCore" else
        ("UserApp",) if kind == "UserApp" else
        ("FrozenCore", "UserApp")
    ):
        for name in (
            f"{image_kind}.elf",
            f"{image_kind}.bin",
            f"{image_kind}.payload.s19",
        ):
            if name.casefold() not in lowered:
                required.append(name)
        pack_bin = f"{image_kind}.pack.bin".casefold() in lowered
        pack_s19 = f"{image_kind}.pack.s19".casefold() in lowered
        if pack_bin != pack_s19:
            required.append(f"{image_kind}.pack.bin/.pack.s19 pair")
    if kind in ("Full", "Combined") and "bootmanifest.bin" not in lowered:
        required.append("bootmanifest.bin")
    if required:
        raise PackageError(
            f"{kind} firmware package is missing required inputs: {', '.join(required)}"
        )


def create_package(args: argparse.Namespace) -> None:
    records: dict[str, dict[str, object]] = {}
    for record_path in args.build_record:
        record = load_build_record(record_path)
        image_kind = str(record["imageKind"])
        if image_kind in records:
            raise PackageError(f"Duplicate {image_kind} firmware build record")
        records[image_kind] = record

    required_kinds = {
        "Full": {"Full"},
        "FrozenCore": {"FrozenCore"},
        "UserApp": {"UserApp"},
        "Combined": {"FrozenCore", "UserApp"},
    }[args.kind]
    if set(records) != required_kinds:
        raise PackageError(
            f"{args.kind} package requires build records: {', '.join(sorted(required_kinds))}"
        )

    full_configuration = ""
    full_execution_mode = ""
    user_configuration = ""
    user_execution_mode = ""
    frozen_configuration = ""
    frozen_execution_mode = ""

    if args.kind == "Full":
        assert_record_identity(
            records["Full"], args.full_configuration, args.full_execution_mode, "Full"
        )
        full_configuration = str(records["Full"]["configuration"])
        full_execution_mode = str(records["Full"]["executionMode"])
    if args.kind in ("UserApp", "Combined"):
        user = records["UserApp"]
        assert_record_identity(
            user, args.user_app_configuration, args.user_app_execution_mode, "UserApp"
        )
        user_configuration = str(user["configuration"])
        user_execution_mode = str(user["executionMode"])
        frozen_configuration = canonical_configuration(
            args.frozen_core_configuration, "FrozenCore configuration"
        )
        frozen_execution_mode = canonical_execution_mode(
            args.frozen_core_execution_mode, "FrozenCore execution mode"
        )
        if (
            user.get("frozenCoreConfiguration") != frozen_configuration
            or user.get("frozenCoreExecutionMode") != frozen_execution_mode
        ):
            raise PackageError(
                "Selected FrozenCore does not match the FrozenCore dependency recorded "
                "when UserApp was built"
            )
    if args.kind in ("FrozenCore", "Combined"):
        frozen = records["FrozenCore"]
        assert_record_identity(
            frozen,
            args.frozen_core_configuration,
            args.frozen_core_execution_mode,
            "FrozenCore",
        )
        frozen_configuration = str(frozen["configuration"])
        frozen_execution_mode = str(frozen["executionMode"])
        if args.kind == "Combined" and records["UserApp"].get("frozenCoreBuildRecordSha256") != frozen.get("_buildRecordSha256"):
            raise PackageError(
                "The selected FrozenCore build is not the exact FrozenCore build "
                "recorded when UserApp was built"
            )

    runtime_values = {str(record.get("runtimeIdentifier", "")) for record in records.values()}
    platform_values = {str(record.get("platform", "")) for record in records.values()}
    framework_values = {str(record.get("targetFramework", "")) for record in records.values()}
    if len(runtime_values) != 1 or len(platform_values) != 1 or len(framework_values) != 1:
        raise PackageError("Firmware build records target different runtimes, platforms, or frameworks")

    entries: dict[str, bytes] = {}
    for record in records.values():
        add_record_entries(
            entries, record, include_boot_manifest=args.kind in ("Full", "Combined")
        )
    validate_package_images(args.kind, set(entries))

    files = [
        {"path": name, "size": len(data), "sha256": sha256_bytes(data)}
        for name, data in sorted(entries.items())
    ]
    manifest = {
        "formatVersion": FORMAT_VERSION,
        "packageKind": PACKAGE_KIND,
        "firmwarePackageKind": args.kind,
        "version": args.version,
        "runtimeIdentifier": next(iter(runtime_values)),
        "platform": next(iter(platform_values)),
        "targetFramework": next(iter(framework_values)),
        "fullConfiguration": full_configuration,
        "fullExecutionMode": full_execution_mode,
        "userAppConfiguration": user_configuration,
        "userAppExecutionMode": user_execution_mode,
        "frozenCoreConfiguration": frozen_configuration,
        "frozenCoreExecutionMode": frozen_execution_mode,
        "frozenCoreBuildRecordSha256": (
            records["UserApp"].get("frozenCoreBuildRecordSha256", "")
            if "UserApp" in records
            else records.get("FrozenCore", {}).get("_buildRecordSha256", "")
        ),
        "files": files,
    }
    manifest_data = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(f".{output.name}.tmp")
    try:
        with zipfile.ZipFile(
            temporary, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9
        ) as archive:
            archive.writestr(zip_info(MANIFEST_NAME), manifest_data)
            for name, data in sorted(entries.items()):
                archive.writestr(zip_info(name), data)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Firmware package created: {output} ({args.kind})")


def validate_archive_path(name: str) -> None:
    path = PurePosixPath(name)
    if (
        not name
        or "\\" in name
        or path.is_absolute()
        or any(part in ("", ".", "..") for part in path.parts)
    ):
        raise PackageError(f"Unsafe path in firmware package: {name!r}")


def verify_package(args: argparse.Namespace) -> None:
    package = args.package.resolve()
    if not package.is_file():
        raise PackageError(f"Firmware package not found: {package}")
    try:
        with zipfile.ZipFile(package, "r") as archive:
            names = archive.namelist()
            if len(names) != len({name.casefold() for name in names}):
                raise PackageError("Firmware package contains duplicate paths")
            for name in names:
                validate_archive_path(name)
            if MANIFEST_NAME not in names:
                raise PackageError("Firmware package has no manifest.json")
            manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
            if manifest.get("formatVersion") != FORMAT_VERSION:
                raise PackageError("Unsupported firmware package format")
            if manifest.get("packageKind") != PACKAGE_KIND:
                raise PackageError("The specified ZIP is not an ICS firmware package")
            firmware_kind = manifest.get("firmwarePackageKind")
            if firmware_kind not in PACKAGE_KINDS:
                raise PackageError("Firmware package has an invalid kind")

            expected = {MANIFEST_NAME}
            for record in manifest.get("files", []):
                name = record.get("path")
                if not isinstance(name, str):
                    raise PackageError("Firmware package manifest has an invalid file record")
                validate_archive_path(name)
                expected.add(name)
                if name not in names:
                    raise PackageError(f"Firmware package file is missing: {name}")
                data = archive.read(name)
                if len(data) != record.get("size") or sha256_bytes(data) != record.get("sha256"):
                    raise PackageError(f"Firmware package file failed integrity check: {name}")
            if set(names) != expected:
                raise PackageError("Firmware package contains untracked files")
            validate_package_images(str(firmware_kind), set(names))
    except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PackageError(f"Invalid firmware ZIP package: {package}: {error}") from error
    print(f"Firmware package verified: {package}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    record = subparsers.add_parser("record", help="Record one completed native build")
    record.add_argument("--output", type=Path, required=True)
    record.add_argument("--kind", choices=IMAGE_KINDS, required=True)
    record.add_argument("--runtime-identifier", required=True)
    record.add_argument("--platform", required=True)
    record.add_argument("--target-framework", required=True)
    record.add_argument("--configuration", required=True)
    record.add_argument("--execution-mode", required=True)
    record.add_argument("--frozen-core-configuration", default="")
    record.add_argument("--frozen-core-execution-mode", default="")
    record.add_argument("--frozen-core-build-record", type=Path)
    record.add_argument("--contract", type=Path)
    record.add_argument("--artifact-list", type=Path, required=True)
    record.add_argument("--managed-list", type=Path, required=True)
    record.add_argument("--managed-scope", choices=("frozen", "user", "all"), required=True)
    record.add_argument("--user-assemblies", default="")
    record.set_defaults(handler=record_build)

    create = subparsers.add_parser("create", help="Create a firmware ZIP from build records")
    create.add_argument("--output", type=Path, required=True)
    create.add_argument("--kind", choices=PACKAGE_KINDS, required=True)
    create.add_argument("--version", required=True)
    create.add_argument("--build-record", type=Path, action="append", required=True)
    create.add_argument("--full-configuration", default="")
    create.add_argument("--full-execution-mode", default="")
    create.add_argument("--user-app-configuration", default="")
    create.add_argument("--user-app-execution-mode", default="")
    create.add_argument("--frozen-core-configuration", default="")
    create.add_argument("--frozen-core-execution-mode", default="")
    create.set_defaults(handler=create_package)

    verify = subparsers.add_parser("verify", help="Verify a firmware ZIP")
    verify.add_argument("--package", type=Path, required=True)
    verify.set_defaults(handler=verify_package)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.handler(args)
        return 0
    except PackageError as error:
        print(f"Firmware package error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
