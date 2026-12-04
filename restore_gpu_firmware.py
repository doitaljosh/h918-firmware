#!/usr/bin/env python3

from pathlib import Path
import subprocess
import shutil
import re
import hashlib

root = Path.home() / "h918-mainline"
config = root / "build-h918-native/.config"
source = config.read_text()

def config_string(name):
    match = re.search(
        rf'^{name}="([^"]*)"$',
        source,
        re.M
    )
    if not match:
        raise SystemExit(f"Missing {name}")
    return match.group(1)

required = config_string(
    "CONFIG_EXTRA_FIRMWARE"
).split()

destination = Path(config_string(
    "CONFIG_EXTRA_FIRMWARE_DIR"
))

destination.mkdir(parents=True, exist_ok=True)

search_roots = [
    root,
    Path("/usr/lib/firmware"),
    Path("/lib/firmware"),
]

def valid(path):
    return path.is_file() and path.stat().st_size > 0

def digest(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()

def candidates(relative):
    relative = Path(relative)
    result = []

    for directory in search_roots:
        if not directory.exists():
            continue

        for suffix in ("", ".xz", ".zst", ".gz"):
            name = relative.name + suffix

            for p in directory.rglob(name):
                try:
                    if not valid(p):
                        continue

                    if destination.resolve() in \
                            p.resolve().parents:
                        continue

                    # Preserve exact OEM firmware identity.
                    if "lg/h918" in str(relative):
                        if not str(p).endswith(
                            str(relative) + suffix
                        ):
                            continue

                    # Do not substitute OEM ZAP firmware
                    # for the generic ZAP firmware.
                    if relative == Path("qcom/a530_zap.mdt"):
                        if "lg/h918" in str(p):
                            continue

                    result.append(p)

                except (OSError, PermissionError):
                    continue

    return result

def restore(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)

    tmp = dst.with_name(dst.name + ".tmp")

    commands = {
        ".xz": ["xz", "-dc"],
        ".zst": ["zstd", "-dc"],
        ".gz": ["gzip", "-dc"],
    }

    try:
        if src.suffix in commands:
            with tmp.open("wb") as output:
                subprocess.run(
                    commands[src.suffix] + [str(src)],
                    stdout=output,
                    check=True
                )
        else:
            shutil.copyfile(src, tmp)

        if not valid(tmp):
            raise RuntimeError("Empty firmware")

        tmp.replace(dst)
    finally:
        if tmp.exists():
            tmp.unlink()

missing = []

print("Firmware directory:", destination)

for name in required:
    dst = destination / name

    print(f"\n===== {name} =====")

    if valid(dst):
        print("Already present:", dst)
    else:
        found = candidates(name)

        if not found:
            print("MISSING")
            missing.append(name)
            continue

        # Prefer candidates with the exact relative path.
        found.sort(
            key=lambda p: (
                not any(
                    str(p).endswith(name + s)
                    for s in ("", ".xz", ".zst", ".gz")
                ),
                len(str(p))
            )
        )

        src = found[0]

        print("Restoring from:", src)
        restore(src, dst)

    print("Size:", dst.stat().st_size)
    print("SHA256:", digest(dst))

print("\n===== RESULT =====")

if missing:
    print("Missing firmware:")
    for name in missing:
        print(" ", name)
    raise SystemExit(1)

print("PASS: all configured firmware files exist")
