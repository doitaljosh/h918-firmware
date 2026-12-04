#!/usr/bin/env python3
"""Stage H918 OEM firmware without writing phone storage or modifying kernel config."""
import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def elf_segments(data):
    if data[:4] != b'\x7fELF' or len(data) < 16 or data[5] != 1:
        raise ValueError('not a little-endian ELF image')
    klass = data[4]
    if klass == 1:
        eh, ph = '<HHIIIIIHHHHHH', '<IIIIIIII'
    elif klass == 2:
        eh, ph = '<HHIQQQIHHHHHH', '<IIQQQQQQ'
    else:
        raise ValueError(f'unsupported ELF class {klass}')
    hdr = struct.unpack_from(eh, data, 16)
    off, entsize, count = hdr[4], hdr[8], hdr[9]
    if not count or count > 100 or entsize != struct.calcsize(ph) or off + count * entsize > len(data):
        raise ValueError('invalid or unsupported program header table')
    segments = []
    for i in range(count):
        p = struct.unpack_from(ph, data, off + i * entsize)
        if klass == 1:
            po, size, flags = p[1], p[4], p[6]
        else:
            po, size, flags = p[2], p[5], p[1]
        segments.append((po, size, flags))
    return segments, off + count * entsize


def expected_segments(mdt):
    data = mdt.read_bytes()
    segments, header_end = elf_segments(data)
    hash_off = segments[0][1]
    expected = []
    for i, (offset, size, flags) in enumerate(segments):
        if not size:
            continue
        if offset + size > 512 * 1024 * 1024:
            raise ValueError(f'segment {i} exceeds 512 MiB output bound')
        payload = b''
        if (flags >> 24) & 7 == 2:
            payload = data[hash_off:hash_off + size]
            hash_off += size
            if payload and len(payload) != size:
                raise ValueError(f'truncated embedded hash segment {i}')
        if not payload:
            seg = mdt.with_suffix(f'.b{i:02d}')
            if not seg.is_file():
                raise ValueError(f'missing required segment {seg.name}')
            payload = seg.read_bytes()
            if len(payload) != size:
                raise ValueError(f'{seg.name}: {len(payload)} bytes, expected {size}')
        expected.append((i, offset, payload))
    return data[:header_end], expected


def verify(out, header, expected):
    with out.open('rb') as f:
        if f.read(len(header)) != header:
            raise ValueError('output ELF header/program table differs from input')
        for i, offset, payload in expected:
            f.seek(offset)
            if f.read(len(payload)) != payload:
                raise ValueError(f'output segment {i} differs from source')


def archive_target(name):
    parts = PurePosixPath(name).parts
    if name.startswith('/') or '..' in parts:
        raise ValueError(f'unsafe archive member {name!r}')
    for i in range(len(parts)-2):
        pair = parts[i:i+2]
        if pair == ('firmware','image'):
            return Path('image', *parts[i+2:])
        if pair == ('vendor','firmware'):
            return Path('vendor', *parts[i+2:])
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--squasher', type=Path, required=True)
    a = ap.parse_args()
    a.archive, a.out, a.squasher = (p.resolve() for p in (a.archive, a.out, a.squasher))
    if not a.archive.is_file() or not a.squasher.is_file():
        ap.error('archive or pil-squasher missing')
    if a.out.exists():
        ap.error('output already exists; use a new directory to preserve prior results')
    split, squashed = a.out/'split', a.out/'squashed'
    split.mkdir(parents=True)
    squashed.mkdir()
    report = {'archive': str(a.archive), 'archive_sha256': sha(a.archive),
              'squasher_sha256': sha(a.squasher), 'copied': [], 'skipped_links': [], 'groups': []}
    seen = set()
    with tarfile.open(a.archive, 'r:*') as tar:
        for member in tar:
            rel = archive_target(member.name)
            if rel is None:
                continue
            if member.issym() or member.islnk():
                report['skipped_links'].append(member.name)
            if not member.isfile():
                continue
            if rel in seen:
                raise ValueError(f'duplicate archive destination: {rel}')
            seen.add(rel)
            dst = split/rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, dst.open('xb') as f:
                shutil.copyfileobj(src, f)
            dst.chmod(0o644)
            report['copied'].append(str(rel))
    if not (split/'image').is_dir():
        raise ValueError('archive has no firmware/image regular files')
    errors = 0
    for mdt in sorted(split.rglob('*.mdt')):
        rel = mdt.relative_to(split)
        dest = (squashed/rel).with_suffix('.mbn')
        item = {'input': str(rel), 'output': str(dest.relative_to(a.out))}
        report['groups'].append(item)
        try:
            header, expected = expected_segments(mdt)
            dest.parent.mkdir(parents=True, exist_ok=True)
            cp = subprocess.run([str(a.squasher), str(dest), str(mdt)], capture_output=True, text=True)
            if cp.returncode or cp.stderr.strip():
                raise ValueError(f'pil-squasher exit={cp.returncode}: {cp.stderr.strip()}')
            verify(dest, header, expected)
            item.update(status='verified', size=dest.stat().st_size, sha256=sha(dest))
            print(f'PASS {rel} -> {dest.relative_to(a.out)}', flush=True)
        except (OSError, ValueError, struct.error) as e:
            dest.unlink(missing_ok=True)
            item.update(status='failed', reason=str(e))
            errors += 1
            print(f'FAIL {rel}: {e}', file=sys.stderr, flush=True)
    for name in ('adsp','slpi','modem','venus','cpe_9335'):
        if not any(p['status']=='verified' and Path(p['input']).stem==name for p in report['groups']):
            print(f'CHECK: no verified {name}.mbn conversion', file=sys.stderr)
            report.setdefault('missing_expected_groups', []).append(name)
    report['mba_candidates'] = [str(p.relative_to(a.out)) for p in split.rglob('mba.mbn')]
    report['conversion_failures'] = errors
    (a.out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    with (a.out/'SHA256SUMS').open('w') as f:
        for p in sorted(list(split.rglob('*')) + list(squashed.rglob('*'))):
            if p.is_file():
                f.write(f'{sha(p)}  {p.relative_to(a.out)}\n')
    print(f"Extracted {len(seen)} files; verified {len(report['groups'])-errors} groups; failed {errors}.")
    print(f'Report: {a.out / "report.json"}')
    return int(bool(errors or report.get('missing_expected_groups') or not report['mba_candidates']))


if __name__ == '__main__':
    sys.exit(main())
