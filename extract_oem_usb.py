#!/usr/bin/env python3

import sys
import zipfile
import tarfile
import re
from pathlib import Path

if len(sys.argv) != 2:
    raise SystemExit(
        "Usage: extract_oem_usb.py OEM_KERNEL.zip"
    )

out = Path("h918-oem-usb")
out.mkdir(exist_ok=True)

name_pattern = re.compile(
    r"anx7688|analogix|slimport|type.?c|usb.?pd|"
    r"usb.?role|dwc3|qusb|qmp.?usb|"
    r"smbcharger|smbchg|smb135|"
    r"extcon|dual.?role|"
    r"mdss.?hdmi|hdmi.?tx|"
    r"fsusb|fusb|tusb|"
    r"usb.?otg|usb.?phy",
    re.I
)

dt_patterns = [
    b"anx7688",
    b"analogix",
    b"slimport",
    b"usb-pd",
    b"type-c",
    b"typec",
    b"qcom,dwc-usb3",
    b"qcom,usb-ssphy",
    b"qcom,qusb",
    b"qcom,smbcharger",
    b"qcom,qpnp-smbcharger",
    b"qcom,msm-hdmi",
    b"qcom,hdmi",
    b"vbus-supply",
    b"usb-otg",
    b"cable-det",
    b"fsusb",
    b"usb3",
]

count = 0

with zipfile.ZipFile(sys.argv[1]) as z:
    for entry in z.infolist():
        if entry.is_dir():
            continue

        path = Path(entry.filename)

        if path.is_absolute() or ".." in path.parts:
            continue

        if path.suffix not in (
            ".c", ".h", ".dts", ".dtsi",
            ".txt", ".yaml"
        ) and path.name not in (
            "Kconfig", "Makefile"
        ):
            continue

        data = z.read(entry)

        match = bool(
            name_pattern.search(entry.filename)
        )

        if path.suffix in (".dts", ".dtsi"):
            lower = data.lower()
            match |= any(
                p in lower for p in dt_patterns
            )

        if not match:
            continue

        dst = out / path

        dst.parent.mkdir(
            parents=True, exist_ok=True
        )

        dst.write_bytes(data)

        print(entry.filename)
        count += 1

with tarfile.open(
    "h918-oem-usb.tar.gz", "w:gz"
) as t:
    t.add(out, arcname=out.name)

print()
print("Extracted files:", count)
print("Created h918-oem-usb.tar.gz")
