#!/usr/bin/env python3
"""Strict post-build verification for Redmi AX6000 512M (hanwckf U-Boot) sysupgrade.bin."""
from __future__ import annotations

import glob
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile


REQUIRED_PACKAGES = [
    "kmod-mt7915e",
    "mt7986-wo-firmware",
    "kmod-sched",
    "kmod-tcp-bbr",
    "kmod-nft-fullcone",
    "kmod-nft-tproxy",
    "kmod-tun",
    "ubi-utils",
    "luci-app-openclash",
    "luci-app-wechatpush",
    "luci-app-nlbwmon",
    "luci-app-wol",
    "luci-app-irqbalance",
    "luci-app-statistics",
    "luci-app-filemanager",
    "luci-app-commands",
    "luci-app-eqos",
    "luci-app-cpufreq",
    "luci-app-ramfree",
    "luci-app-vlmcsd",
    "luci-app-upnp",
    "tcpdump",
    "iperf3",
    "mtr-nojson",
    "open-iscsi",
    "kmod-iscsi-initiator",
    "kmod-fs-ext4",
    "block-mount",
    "e2fsprogs",
    "lsblk",
    "kmod-fs-nfs",
    "kmod-fs-nfs-v3",
    "kmod-fs-nfs-v4",
    "nfs-utils",
]

FORBIDDEN_PACKAGES = [
    "nfs-kernel-server",
    "kmod-fs-nfsd",
]


def parse_fdt_nodes(blob: bytes) -> list[tuple[str, dict[str, bytes]]]:
    """Return list of (path, props) from a raw FDT blob."""
    magic, totalsize, off_struct, off_strings = struct.unpack(">IIII", blob[:16])
    if magic != 0xD00DFEED:
        raise ValueError(f"Bad FDT magic: 0x{magic:x}")

    def get_str(off: int) -> str:
        end = blob.find(b"\x00", off_strings + off)
        return blob[off_strings + off : end].decode("ascii", "replace")

    p = off_struct
    path: list[str] = []
    nodes: list[tuple[str, dict[str, bytes]]] = []
    cur_props: dict[str, bytes] | None = None
    stack: list[tuple[str, dict[str, bytes]]] = []

    while p + 4 <= min(totalsize, len(blob)):
        tok = struct.unpack(">I", blob[p : p + 4])[0]
        p += 4
        if tok == 1:  # FDT_BEGIN_NODE
            end = blob.find(b"\x00", p)
            name = blob[p:end].decode("ascii", "replace")
            p = (end + 4) & ~3
            path.append(name)
            cur_props = {}
            full = "/" + "/".join(x for x in path if x)
            stack.append((full, cur_props))
            nodes.append((full, cur_props))
        elif tok == 2:  # FDT_END_NODE
            if stack:
                stack.pop()
            if path:
                path.pop()
            cur_props = stack[-1][1] if stack else None
        elif tok == 3:  # FDT_PROP
            plen, nameoff = struct.unpack(">II", blob[p : p + 8])
            p += 8
            val = blob[p : p + plen]
            p = (p + plen + 3) & ~3
            if cur_props is not None:
                cur_props[get_str(nameoff)] = val
        elif tok == 4:  # FDT_NOP
            continue
        elif tok == 9:  # FDT_END
            break
        else:
            raise ValueError(f"Unknown FDT token {tok} at offset {p-4}")
    return nodes


def find_embedded_dtbs(kdata: bytes) -> list[bytes]:
    dtbs = []
    pos = 0
    while True:
        idx = kdata.find(b"\xd0\x0d\xfe\xed", pos)
        if idx == -1:
            break
        if idx + 8 <= len(kdata):
            totalsize = struct.unpack(">I", kdata[idx + 4 : idx + 8])[0]
            if 1024 <= totalsize <= len(kdata) - idx:
                if idx > 0:  # skip outer FIT header at offset 0
                    dtbs.append(kdata[idx : idx + totalsize])
        pos = idx + 4
    return dtbs


def parse_apk_installed(path: str) -> dict[str, str]:
    pkgs: dict[str, str] = {}
    name = None
    ver = None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            ln = raw.rstrip("\n")
            if ln.startswith("P:"):
                name = ln[2:]
            elif ln.startswith("V:"):
                ver = ln[2:]
            elif ln == "":
                if name:
                    pkgs[name] = ver or ""
                name = ver = None
        if name:
            pkgs[name] = ver or ""
    return pkgs


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    openwrt_dir = sys.argv[1] if len(sys.argv) > 1 else "/builder/openwrt"
    pattern = os.path.join(
        openwrt_dir,
        "bin/targets/mediatek/filogic/*xiaomi_redmi-router-ax6000-squashfs-sysupgrade.bin",
    )
    matches = sorted(glob.glob(pattern))
    if len(matches) != 1:
        raise SystemExit(f"ERROR: expected exactly 1 sysupgrade.bin matching {pattern}, got {matches}")
    bin_path = matches[0]
    bin_size = os.path.getsize(bin_path)
    bin_sha = sha256_file(bin_path)

    prefix = "sysupgrade-xiaomi_redmi-router-ax6000"
    with tarfile.open(bin_path, "r") as tf:
        names = set(tf.getnames())
        for req in [f"{prefix}/CONTROL", f"{prefix}/kernel", f"{prefix}/root"]:
            if req not in names:
                raise SystemExit(f"ERROR: missing tar member {req}; found={sorted(names)}")
        control_txt = tf.extractfile(f"{prefix}/CONTROL").read().decode("utf-8", "replace")
        if "BOARD=xiaomi_redmi-router-ax6000" not in control_txt:
            raise SystemExit(f"ERROR: bad CONTROL content:\n{control_txt}")
        kdata = tf.extractfile(f"{prefix}/kernel").read()
        rdata = tf.extractfile(f"{prefix}/root").read()

    # Check embedded DTB
    dtbs = find_embedded_dtbs(kdata)
    if not dtbs:
        raise SystemExit("ERROR: no embedded DTB found inside kernel FIT")
    compat_ok = False
    nmbm_ok = False
    ubi_ok = False
    ubi_reg_desc = "NOT_FOUND"
    for dtb in dtbs:
        nodes = parse_fdt_nodes(dtb)
        for path, props in nodes:
            if path == "/":
                compat = props.get("compatible", b"").decode("ascii", "replace")
                if "xiaomi,redmi-router-ax6000" in compat.split("\x00"):
                    compat_ok = True
            if "mediatek,nmbm" in props:
                nmbm_ok = True
            if props.get("label", b"").rstrip(b"\x00") == b"ubi":
                reg = props.get("reg", b"")
                if len(reg) == 8:
                    off, sz = struct.unpack(">II", reg)
                    ubi_reg_desc = f"<0x{off:x} 0x{sz:x}> ({sz // (1024 * 1024)} MiB)"
                    if off == 0x600000 and sz == 0x1EA00000:
                        ubi_ok = True

    if not compat_ok:
        raise SystemExit("ERROR: DTB root compatible missing 'xiaomi,redmi-router-ax6000'")
    if not nmbm_ok:
        raise SystemExit("ERROR: DTB missing 'mediatek,nmbm'")
    if not ubi_ok:
        raise SystemExit(f"ERROR: DTB ubi partition mismatch: {ubi_reg_desc}")

    # Inspect SquashFS rootfs
    extract_dir = "/tmp/verify-root"
    if os.path.exists(extract_dir):
        shutil.rmtree(extract_dir)
    with tempfile.NamedTemporaryFile(suffix=".sqfs", delete=False) as tmp:
        tmp.write(rdata)
        sqfs_path = tmp.name
    target_files = [
        "etc/board.d/01_leds",
        "etc/board.d/02_network",
        "lib/apk/db/installed",
        "etc/openwrt_release",
        "etc/uci-defaults/99-ax6000-512m-defaults",
    ]
    try:
        res = subprocess.run(
            ["unsquashfs", "-no-progress", "-no-xattrs", "-d", extract_dir, sqfs_path, *target_files],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise SystemExit(
                f"ERROR: unsquashfs failed ({res.returncode}): stdout={res.stdout} stderr={res.stderr}"
            )
    finally:
        if os.path.exists(sqfs_path):
            os.unlink(sqfs_path)

    leds_path = os.path.join(extract_dir, "etc/board.d/01_leds")
    net_path = os.path.join(extract_dir, "etc/board.d/02_network")
    leds_txt = open(leds_path, "r", encoding="utf-8", errors="replace").read()
    net_txt = open(net_path, "r", encoding="utf-8", errors="replace").read()
    if "xiaomi,redmi-router-ax6000|\\" not in leds_txt:
        raise SystemExit("ERROR: etc/board.d/01_leds missing xiaomi,redmi-router-ax6000|\\")
    net_cnt = net_txt.count("xiaomi,redmi-router-ax6000|\\")
    if net_cnt != 2:
        raise SystemExit(f"ERROR: etc/board.d/02_network expected 2 occurrences, got {net_cnt}")

    uci_def_path = os.path.join(extract_dir, "etc/uci-defaults/99-ax6000-512m-defaults")
    if not os.path.isfile(uci_def_path):
        raise SystemExit("ERROR: etc/uci-defaults/99-ax6000-512m-defaults missing in SquashFS")
    uci_def_txt = open(uci_def_path, "r", encoding="utf-8", errors="replace").read()
    if "Redmi_AX6000" not in uci_def_txt or "flow_offloading='0'" not in uci_def_txt:
        raise SystemExit("ERROR: 99-ax6000-512m-defaults missing expected defaults")

    apk_db_path = os.path.join(extract_dir, "lib/apk/db/installed")
    if not os.path.isfile(apk_db_path):
        raise SystemExit("ERROR: lib/apk/db/installed missing in SquashFS")
    installed = parse_apk_installed(apk_db_path)
    missing = [p for p in REQUIRED_PACKAGES if p not in installed]
    if missing:
        raise SystemExit(f"ERROR: missing required packages in SquashFS: {missing}")
    forbidden = [p for p in FORBIDDEN_PACKAGES if p in installed]
    if forbidden:
        raise SystemExit(f"ERROR: forbidden server packages found in SquashFS: {forbidden}")

    kernel_ver = installed.get("kernel", "unknown")
    release_info = ""
    rel_path = os.path.join(extract_dir, "etc/openwrt_release")
    if os.path.isfile(rel_path):
        release_info = open(rel_path, "r", encoding="utf-8", errors="replace").read().strip()

    shutil.rmtree(extract_dir, ignore_errors=True)

    lines = [
        "# AX6000 512M Firmware Verification Report",
        "",
        f"- **File**: `{os.path.basename(bin_path)}`",
        f"- **Total Size**: `{bin_size:,} B` ({bin_size / 1024 / 1024:.2f} MiB)",
        f"- **Kernel FIT Size**: `{len(kdata):,} B` ({len(kdata) / 1024 / 1024:.2f} MiB)",
        f"- **Root SquashFS Size**: `{len(rdata):,} B` ({len(rdata) / 1024 / 1024:.2f} MiB)",
        f"- **SHA256**: `{bin_sha}`",
        f"- **Kernel Package**: `{kernel_ver}`",
        f"- **Total Installed APK Packages**: `{len(installed)}`",
        f"- **DTB Compatible**: `xiaomi,redmi-router-ax6000` (PASS)",
        f"- **DTB NMBM**: `mediatek,nmbm` present (PASS)",
        f"- **DTB UBI Partition**: `{ubi_reg_desc}` (PASS)",
        f"- **Board Scripts**: `01_leds` OK, `02_network` x{net_cnt} OK (PASS)",
        f"- **Required Packages**: {len(REQUIRED_PACKAGES)}/{len(REQUIRED_PACKAGES)} verified present (PASS)",
        "",
        "## openwrt_release",
        "```sh",
        release_info,
        "```",
        "",
        "## Key Package Versions",
        "```text",
    ]
    for p in REQUIRED_PACKAGES:
        lines.append(f"{p:28s} {installed[p]}")
    lines.append("```")

    report = "\n".join(lines) + "\n"
    report_path = os.path.join(os.getcwd(), "verify-report.txt")
    with open(report_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(report)
    print(report)

    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write(report)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
