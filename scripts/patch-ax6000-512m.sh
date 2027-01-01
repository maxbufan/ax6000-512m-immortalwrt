#!/usr/bin/env bash
set -euo pipefail

OPENWRT_DIR="${1:-/builder/openwrt}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "=== Patching ImmortalWrt at: $OPENWRT_DIR ==="

DTS_SRC="$REPO_ROOT/dts/mt7986a-xiaomi-redmi-router-ax6000.dts"
DTS_DST="$OPENWRT_DIR/target/linux/mediatek/dts/mt7986a-xiaomi-redmi-router-ax6000.dts"
DTSI_CHK="$OPENWRT_DIR/target/linux/mediatek/dts/mt7986a-xiaomi-redmi-router-ax6000.dtsi"
FILOGIC_MK="$OPENWRT_DIR/target/linux/mediatek/image/filogic.mk"
LEDS_SH="$OPENWRT_DIR/target/linux/mediatek/filogic/base-files/etc/board.d/01_leds"
NET_SH="$OPENWRT_DIR/target/linux/mediatek/filogic/base-files/etc/board.d/02_network"
PLAT_SH="$OPENWRT_DIR/target/linux/mediatek/filogic/base-files/lib/upgrade/platform.sh"
CFG_GEN="$OPENWRT_DIR/package/base-files/files/bin/config_generate"
MT76_MK="$OPENWRT_DIR/package/kernel/mt76/Makefile"

for f in "$DTS_SRC" "$DTSI_CHK" "$FILOGIC_MK" "$LEDS_SH" "$NET_SH" "$PLAT_SH" "$CFG_GEN"; do
	if [ ! -f "$f" ]; then
		echo "ERROR: required file missing: $f" >&2
		exit 1
	fi
done

# 1. Copy 512M hanwckf U-Boot DTS
cp "$DTS_SRC" "$DTS_DST"
echo "[OK] Installed DTS: $DTS_DST"

# 2. Add Device/xiaomi_redmi-router-ax6000 to filogic.mk (idempotent)
if ! grep -q '^define Device/xiaomi_redmi-router-ax6000$' "$FILOGIC_MK"; then
	cat >> "$FILOGIC_MK" <<'EOF'

define Device/xiaomi_redmi-router-ax6000
  DEVICE_VENDOR := Xiaomi
  DEVICE_MODEL := Redmi Router AX6000
  DEVICE_VARIANT := (512M hanwckf U-Boot)
  DEVICE_DTS := mt7986a-xiaomi-redmi-router-ax6000
  DEVICE_DTS_DIR := ../dts
  DEVICE_PACKAGES := kmod-leds-ws2812b kmod-mt7915e kmod-mt7986-firmware mt7986-wo-firmware
  UBINIZE_OPTS := -E 5
  BLOCKSIZE := 256k
  PAGESIZE := 4096
  IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata
endef
TARGET_DEVICES += xiaomi_redmi-router-ax6000
EOF
	echo "[OK] Added Device/xiaomi_redmi-router-ax6000 to filogic.mk"
else
	echo "[SKIP] Device/xiaomi_redmi-router-ax6000 already present in filogic.mk"
fi
grep -q '^TARGET_DEVICES += xiaomi_redmi-router-ax6000$' "$FILOGIC_MK"

# 3. Patch 01_leds (before xiaomi,redmi-router-ax6000-stock|\)
python3 - "$LEDS_SH" <<'PY'
import sys
path = sys.argv[1]
txt = open(path, 'r', encoding='utf-8').read()
needle = 'xiaomi,redmi-router-ax6000-stock|\\'
insert = 'xiaomi,redmi-router-ax6000|\\'
if insert not in txt:
    lines = txt.splitlines(True)
    out = []
    hits = 0
    for ln in lines:
        if needle in ln:
            indent = ln[:len(ln) - len(ln.lstrip())]
            out.append(indent + insert + '\n')
            hits += 1
        out.append(ln)
    if hits != 1:
        raise SystemExit(f"ERROR: expected 1 hit in 01_leds, got {hits}")
    open(path, 'w', encoding='utf-8', newline='\n').write(''.join(out))
cnt = open(path, 'r', encoding='utf-8').read().count(insert)
assert cnt == 1, f"ERROR: 01_leds count={cnt}"
print(f"[OK] Patched 01_leds (count={cnt})")
PY

# 4. Patch 02_network (both interface mapping AND Bdata ethaddr_wan MAC mapping)
python3 - "$NET_SH" <<'PY'
import sys
path = sys.argv[1]
txt = open(path, 'r', encoding='utf-8').read()
needle = 'xiaomi,redmi-router-ax6000-stock|\\'
insert = 'xiaomi,redmi-router-ax6000|\\'
if insert not in txt:
    lines = txt.splitlines(True)
    out = []
    hits = 0
    for ln in lines:
        if needle in ln:
            indent = ln[:len(ln) - len(ln.lstrip())]
            out.append(indent + insert + '\n')
            hits += 1
        out.append(ln)
    if hits != 2:
        raise SystemExit(f"ERROR: expected 2 hits in 02_network, got {hits}")
    open(path, 'w', encoding='utf-8', newline='\n').write(''.join(out))
cnt = open(path, 'r', encoding='utf-8').read().count(insert)
assert cnt == 2, f"ERROR: 02_network count={cnt}"
print(f"[OK] Patched 02_network (count={cnt})")
PY

# 5. Verify platform.sh does NOT match bare xiaomi,redmi-router-ax6000
if grep -Eq 'xiaomi,redmi-router-ax6000([|)]|[[:space:]])' "$PLAT_SH"; then
	echo "ERROR: platform.sh unexpectedly matches bare xiaomi,redmi-router-ax6000!" >&2
	grep -n 'xiaomi,redmi-router-ax6000' "$PLAT_SH" >&2
	exit 1
fi
echo "[OK] platform.sh verified (bare board falls through to default nand_do_upgrade with CI_UBIPART=ubi)"

# 6. Verify config_generate keeps default LAN IP 192.168.1.1
if ! grep -q '192\.168\.1\.1' "$CFG_GEN"; then
	echo "ERROR: config_generate does not contain default LAN IP 192.168.1.1" >&2
	exit 1
fi
echo "[OK] config_generate default LAN IP 192.168.1.1 verified"

# 7. Add first-boot uci-defaults script (no secrets)
mkdir -p "$OPENWRT_DIR/files/etc/uci-defaults"
cat > "$OPENWRT_DIR/files/etc/uci-defaults/99-ax6000-512m-defaults" <<'EOF'
#!/bin/sh

uci -q set system.@system[0].hostname='Redmi_AX6000'
uci -q commit system

uci -q set firewall.@defaults[0].flow_offloading='0'
uci -q set firewall.@defaults[0].flow_offloading_hw='0'
uci -q commit firewall

uci -q set luci.main.mediaurlbase='/luci-static/argon'
uci -q commit luci

if uci -q get luci_statistics.collectd_rrdtool >/dev/null 2>&1; then
	uci -q set luci_statistics.collectd_rrdtool.DataDir='/tmp/rrd'
	uci -q commit luci_statistics
fi

exit 0
EOF
chmod 755 "$OPENWRT_DIR/files/etc/uci-defaults/99-ax6000-512m-defaults"
echo "[OK] Installed files/etc/uci-defaults/99-ax6000-512m-defaults"

# 8. Default mt7915e wed_enable=N for 2GB RAM + OpenClash stability (mt7986-wo-firmware stays installed so users can toggle to Y anytime)
if [ -f "$MT76_MK" ]; then
	if grep -q 'MODPARAMS\.mt7915e:=wed_enable=Y' "$MT76_MK"; then
		sed -i 's/MODPARAMS\.mt7915e:=wed_enable=Y/MODPARAMS.mt7915e:=wed_enable=N/' "$MT76_MK"
	fi
	if ! grep -q 'MODPARAMS\.mt7915e:=wed_enable=N' "$MT76_MK"; then
		mkdir -p "$OPENWRT_DIR/files/etc/modules.d"
		echo "mt7915e wed_enable=N" > "$OPENWRT_DIR/files/etc/modules.d/mt7915e"
		echo "[OK] Added files/etc/modules.d/mt7915e with wed_enable=N"
	else
		echo "[OK] Patched mt76 Makefile to default MODPARAMS.mt7915e:=wed_enable=N"
	fi
else
	mkdir -p "$OPENWRT_DIR/files/etc/modules.d"
	echo "mt7915e wed_enable=N" > "$OPENWRT_DIR/files/etc/modules.d/mt7915e"
	echo "[OK] Added files/etc/modules.d/mt7915e with wed_enable=N"
fi

echo "=== All patches applied and verified ==="
