# NativeAOT link tools

Python linked tool for NativeAOT managed debug index.

Additional SDK tools:

- `firmware_package.py`: records completed Full/FrozenCore/UserApp builds, then
  creates and verifies deterministic Full, FrozenCore, UserApp, or Combined ZIPs.
  Packaging verifies the recorded hashes and configuration without invoking a
  build. ZIPs contain ELF, raw BIN/payload S19, optional PackV13 BIN/S19,
  project-managed assemblies, Boot Manifest when applicable, and a per-file
  SHA-256 manifest; they are deployment artifacts and are never compiler inputs.
- `gen_nativeaot_link_script.py`: generates Full, FrozenCore, and UserApp
  RAM/XIP linker scripts from the board `module.icsmod` (`kind: "runtime-board"`). UserApp generation
  also consumes the matching `FrozenCore.elf` so all four FrozenCore/UserApp
  execution-mode combinations use non-overlapping RAM and XIP ranges. Every image
  reserves the layout's `image_header_size` in its storage region for packaging.
- `post_link_crc.py`: updates the linked image header, emits its flat binary, and
  can emit an addressed payload SREC for BinMake after the CRC fields are patched.
- `dump_readytorun.py`: dumps the linked `__modules` pointer table, each
  `ReadyToRunHeader`, its section rows, and a decoded `DehydratedData` command
  stream to a text report. It simulates hydration, validates the full BSS
  destination range, verifies that decoded writes exactly cover the linked
  `.hydrated` range, and reports both encoded and hydrated SHA-256 values. The
  exact-coverage check catches hydration targets accidentally discarded by
  `--gc-sections`. It uses `arm-none-eabi-readelf` from the SDK toolchain and
  has no `pyelftools` dependency. This is a manual post-build audit tool; normal
  Full, FrozenCore, and UserApp builds never invoke it.

Split-image section GC is driven by exact linker-root response files emitted by
ILC. FrozenCore roots contain its closed physical-asset ledger and hydration
targets; UserApp roots contain its hydration targets. The SDK consumes these
files together with `--gc-sections`, so neither image needs an in-image pointer
anchor; publishing UserApp does not modify or relink FrozenCore.

`gen_frozencore_gc_roots.py` is retained only as a legacy diagnostic tool. It
is not part of the normal FrozenCore/UserApp build.

## Input

- `managed_debug_index.ilc.json`
- final ELF
- optional linker map

## Output

- `managed_debug_index.linked.json`

## Usage

Dependency:

```bash
pip install pyelftools
```

```bash
python managed_debug_link.py \
  --input-json <managed_debug_index.ilc.json> \
  --input-elf <ics_nativeaot_user.elf> \
  [--input-map <ics_nativeaot_user.map>] \
  --output-json <managed_debug_index.linked.json>
```

## Notes

- ELF parsing uses `pyelftools`
- map is only a fallback source

## ReadyToRun module dump

Run this audit only after the matching UserApp build has completed successfully.
Audit both the FrozenCore and UserApp ELFs from that completed pair; a failed or
incomplete UserApp build is not an audit point.

```bash
python dump_readytorun.py \
  --elf <FrozenCore.elf> \
  --output <FrozenCore.readytorun.txt>

python dump_readytorun.py \
  --elf <UserApp.elf> \
  --output <UserApp.readytorun.txt>
```

The script automatically finds `arm-none-eabi-readelf` under the ICS SDK
`toolchains/arm-none-eabi` directory. Use `--readelf <path>` only for an
external toolchain. By default, up to 64 decoded hydration commands are shown
for each module. Pass `--dehydrated-command-limit 0` for summary only or `-1`
to list every command.

For a focused view of reconstructed Hydration resources, inspect one or more
runtime addresses or symbol-name substrings:

```bash
python dump_readytorun.py \
  --elf <FrozenCore.elf> \
  --output <readytorun.txt> \
  --dehydrated-command-limit 0 \
  --inspect-hydrated-address 0xC078F600 \
  --inspect-hydrated-symbol SyncTextWriter
```

The focused report identifies the containing hydrated resource, reconstructed
pointer words, source DehydratedData operation, relocation target, ELF symbol,
and (for ELF32 `_ZTV` resources) EEType header, VTable slots, interface map,
and optional fields. `--hydrated-inspect-word-limit -1` prints the complete
resource; the default limit is 128 pointer words.
