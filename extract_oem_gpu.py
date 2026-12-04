#!/usr/bin/env python3

from pathlib import Path
import zipfile
import tarfile
import re
import sys

if len(sys.argv) != 2:
    raise SystemExit(
        "Usage: extract_oem_gpu.py OEM_KERNEL.zip"
    )

archive = Path(sys.argv[1])
out = Path("h918-oem-gpu")

out.mkdir(exist_ok=True)

pattern = re.compile(
    r"(msm8996.*(?:gpu|kgsl|clock|cpr|regulator|thermal)"
    r"|(?:gpu|kgsl|clock|cpr|regulator|thermal).*msm8996"
    r"|adreno.*a5xx"
    r"|kgsl_pwrctrl"
    r"|kgsl_pwrscale"
    r"|cpr3-mmss"
    r"|cpr3-regulator"
    r"|pmi8994.*regulator"
    r"|msm8996.*pmic"
    r"|elsa.*regulator"
    r"|elsa.*thermal)",
    re.I
)

count = 0

with zipfile.ZipFile(archive) as z:
    for entry in z.infolist():
        if entry.is_dir():
            continue

        if not entry.filename.endswith(
            (".c", ".h", ".dts", ".dtsi")
        ):
            continue

        if not pattern.search(entry.filename):
            continue

        relative = Path(entry.filename)

        if relative.is_absolute() or ".." in relative.parts:
            continue

        dst = out / relative
        dst.parent.mkdir(
            parents=True, exist_ok=True
        )

        dst.write_bytes(z.read(entry))
        print(entry.filename)
        count += 1

if not count:
    raise SystemExit("No matching source files found")

with tarfile.open(
    "h918-oem-gpu.tar.gz", "w:gz"
) as t:
    t.add(out, arcname=out.name)

print(f"Extracted {count} files")
print("Created h918-oem-gpu.tar.gz")
