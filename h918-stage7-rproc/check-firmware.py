#!/usr/bin/env python3

import struct
import hashlib
from pathlib import Path

ROOT = Path.home() / "h918-mainline"
FW = ROOT / "h918-stage6-pmos/firmware-prepared/squashed/image"

PT_LOAD = 1
QCOM_MDT_TYPE_MASK = 7 << 24
QCOM_MDT_TYPE_HASH = 2 << 24
QCOM_MDT_RELOCATABLE = 1 << 27

regions = {
    "adsp":  (0x8E900000, 0x01B00000),
    "slpi":  (0x90400000, 0x00A00000),
    "modem": (0x88000000, 0x06900000),
    "venus": (0x90F00000, 0x00500000),
}

for name, (base, capacity) in regions.items():
    path = FW / (name + ".mbn")
    data = path.read_bytes()

    assert data[:6] == b"\x7fELF\x01\x01", path

    phoff = struct.unpack_from("<I", data, 28)[0]
    phentsize, phnum = struct.unpack_from("<HH", data, 42)

    segments = []

    print(f"\n========== {name.upper()} ==========")
    print("SHA256:", hashlib.sha256(data).hexdigest())

    for i in range(phnum):
        p = struct.unpack_from(
            "<8I", data, phoff + i * phentsize
        )

        typ, off, va, pa, filesz, memsz, flags, align = p

        if typ != PT_LOAD or memsz == 0:
            continue

        if flags & QCOM_MDT_TYPE_MASK == QCOM_MDT_TYPE_HASH:
            continue

        assert filesz <= memsz, (name, i)
        assert not filesz or off + filesz <= len(data), (name, i)

        segments.append((pa, memsz, flags))

        print(
            f"LOAD {i:02d}: "
            f"paddr=0x{pa:08x} "
            f"memsz=0x{memsz:08x} "
            f"flags=0x{flags:08x} "
            f"reloc={bool(flags & QCOM_MDT_RELOCATABLE)}"
        )

    assert segments

    low = min(s[0] for s in segments)
    high = max(s[0] + s[1] for s in segments)
    high = (high + 4095) & ~4095

    reloc = any(s[2] & QCOM_MDT_RELOCATABLE for s in segments)
    required = high - low
    origin = low if reloc else base

    fits = all(
        0 <= pa - origin
        and pa - origin + size <= capacity
        for pa, size, flags in segments
    )

    print(f"Linked base:     0x{low:08x}")
    print(f"Linked end:      0x{high:08x}")
    print(f"Required:        0x{required:08x}")
    print(f"Carveout base:   0x{base:08x}")
    print(f"Carveout size:   0x{capacity:08x}")
    print(f"Relocatable:     {reloc}")
    print(f"Fits allocation: {fits}")

    if reloc:
        print(f"Relocated end:   0x{base + required:08x}")

    print("RESULT:", "PASS" if fits else "FAIL")
