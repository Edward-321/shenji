#!/usr/bin/env python3
"""Same-standard Mach-O audit of an iOS static install tree.

Usage: audit_macho.py <root> [out.json]

For every static archive (framework binaries + plain *.a): unpack all ar members,
verify each Mach-O member is arm64 / platform IOS(2) / minos 17.0.0.
Pure-Python ar + Mach-O parsing (no external tool dependency).
Correctness notes (calibrated against llvm-readobj):
  - LC_BUILD_VERSION command code is 0x32 (0x25 is LC_VERSION_MIN_IPHONEOS)
  - minos/sdk are u32 packed 16.8.8 (17.0.0 -> 0x00110000)
  - Apple ar may contain space-padded member names (__.SYMDEF SORTED) -> filter
"""
import json, struct, sys, hashlib, os

ROOT = sys.argv[1]
OUT  = sys.argv[2] if len(sys.argv) > 2 else None

MACHO_MAGICS = {0xFEEDFACF, 0xCFFAEDFE, 0xFEEDFACE, 0xCEFAEDFE}
LC_BUILD_VERSION = 0x32
CPU_ARM64 = 0x0100000C
PLATFORM_IOS = 2

def parse_ar(data: bytes):
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("not an ar archive")
    off = 8
    while off + 60 <= len(data):
        hdr = data[off:off+60]
        if hdr[58:60] != b"\x60\x0a":
            raise ValueError("bad ar header at %d" % off)
        raw = hdr[0:16].decode("ascii", "replace")
        size = int(hdr[48:58].decode("ascii").strip())
        body = data[off+60 : off+60+size]
        off += 60 + size
        if size % 2: off += 1
        name = None
        if raw.startswith("#1/"):
            ln = int(raw[3:].strip())
            name = body[:ln].rstrip(b"\x00").decode("ascii", "replace")
            body = body[ln:]
        elif raw.startswith("/"):
            name = raw.rstrip()
        else:
            name = raw.rstrip().rstrip("/")
        yield name, body

def parse_macho(payload: bytes):
    magic = struct.unpack_from("<I", payload, 0)[0]
    if magic == 0xFEEDFACF:
        e = "<"
    elif magic == 0xCFFAEDFE:
        e = ">"
    else:
        raise ValueError("not Mach-O (magic 0x%x)" % magic)
    cputype, _cpusub, _ftype, ncmds, _sz, _fl, _res = struct.unpack_from(e + "7I", payload, 4)
    off = 32
    platform, minos = None, None
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from(e + "2I", payload, off)
        if cmd == LC_BUILD_VERSION:
            platform = struct.unpack_from(e + "I", payload, off+8)[0]
            minos_v, _sdk = struct.unpack_from(e + "2I", payload, off+12)
            minos = "%d.%d.%d" % (minos_v >> 16, (minos_v >> 8) & 0xFF, minos_v & 0xFF)
        off += cmdsize
        if off > len(payload): break
    if platform is None:
        raise ValueError("no LC_BUILD_VERSION")
    return cputype, platform, minos

def iter_archives():
    for dirpath, _dirs, files in os.walk(ROOT):
        for f in files:
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, ROOT)
            base = os.path.basename(dirpath)
            if f.endswith(".a"):
                yield rel, p
            elif base.endswith(".framework") and f == base[:-len(".framework")]:
                yield rel, p

results = {"archives": 0, "members_total": 0, "macho_total": 0, "skipped": 0,
           "bad": [], "errors": [], "frameworks": {}}
for rel, p in sorted(iter_archives()):
    data = open(p, "rb").read()
    results["archives"] += 1
    fw_dir = rel if rel.endswith(".a") else os.path.dirname(rel)
    fw_entry = results["frameworks"].setdefault(fw_dir, {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "members": 0})
    try:
        for mname, payload in parse_ar(data):
            mname = mname.strip()
            if not mname or mname.startswith("__") or mname.startswith("/"):
                results["skipped"] += 1
                continue
            results["members_total"] += 1
            fw_entry["members"] += 1
            try:
                cputype, platform, minos = parse_macho(payload)
                results["macho_total"] += 1
                ok = (cputype == CPU_ARM64 and platform == PLATFORM_IOS and minos == "17.0.0")
                if not ok:
                    results["bad"].append("%s :: %s cputype=0x%x platform=%s minos=%s" % (rel, mname, cputype, platform, minos))
            except ValueError as ex:
                results["bad"].append("%s :: %s %s" % (rel, mname, ex))
    except ValueError as ex:
        results["errors"].append("%s :: %s" % (rel, ex))

summary = {
    "root": ROOT,
    "archives": results["archives"],
    "members_total": results["members_total"],
    "macho_members": results["macho_total"],
    "skipped_non_object": results["skipped"],
    "bad_count": len(results["bad"]) + len(results["errors"]),
    "bad_samples": (results["bad"] + results["errors"])[:20],
    "frameworks_count": len(results["frameworks"]),
}
payload = {"summary": summary, "frameworks": results["frameworks"],
           "bad": results["bad"], "errors": results["errors"]}
if OUT:
    json.dump(payload, open(OUT, "w"), indent=1)
print(json.dumps(summary, indent=1, ensure_ascii=False))
sys.exit(1 if summary["bad_count"] else 0)
