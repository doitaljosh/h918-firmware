#!/usr/bin/env python3

import sys
import zipfile
import tarfile
from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit(
        "Usage: extract_oem_gpu_stage2.py OEM.zip"
    )

out = Path("h918-oem-gpu-stage2")
out.mkdir(exist_ok=True)

patterns = [
    b"qcom,gfxfreq-speedbin",
    b"qcom,gfxfreq-mx-speedbin",
    b"vdd_gpu_mx-supply",
    b"vdd_gfx-supply",
    b"qcom,gpucc-8996",
    b"qcom,gpu-pwrlevels",
    b"qcom,gpu-pwrlevel-bins",
    b"qcom,cpr3-msm8996-mmss-regulator",
    b"gfx_mem_acc_vreg",
    b"624000000",
    b"qcom,msm-bus,vectors-KBps",
]

count = 0

with zipfile.ZipFile(sys.argv[1]) as z:
    for entry in z.infolist():

        if entry.is_dir():
            continue

        if not entry.filename.endswith(
            (".dts", ".dtsi")
        ):
            continue

        path = Path(entry.filename)

        if path.is_absolute() or ".." in path.parts:
            continue

        data = z.read(entry)

        hits = [
            p.decode()
            for p in patterns
            if p in data
        ]

        if not hits:
            continue

        dst = out / path
        dst.parent.mkdir(
            parents=True, exist_ok=True
        )

        dst.write_bytes(data)

        print(entry.filename)
        print("  Matches:", ", ".join(hits))

        count += 1

with tarfile.open(
    "h918-oem-gpu-stage2.tar.gz", "w:gz"
) as t:
    t.add(out, arcname=out.name)

print()
print("Files extracted:", count)
print("Created h918-oem-gpu-stage2.tar.gz")
