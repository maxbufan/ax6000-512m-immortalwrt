#!/bin/sh
set -eu

echo "=== ImmortalWrt 25.12.3 Post-Flash Official Package Installer ==="
echo "Updating apk repositories..."
apk update

echo "Installing official 25.12.3 packages..."
apk add \
	openlist luci-app-openlist luci-i18n-openlist-zh-cn \
	filebrowser luci-app-filebrowser-go luci-i18n-filebrowser-go-zh-cn \
	syncthing luci-app-syncthing luci-i18n-syncthing-zh-cn \
	zerotier luci-app-zerotier luci-i18n-zerotier-zh-cn \
	rustdesk-server luci-app-rustdesk-server luci-i18n-rustdesk-server-zh-cn \
	cloudflared luci-app-cloudflared luci-i18n-cloudflared-zh-cn

cat <<'EOF'

=== Done! Built-in NAS clients & offline APK install reference ===
Already built into firmware (no extra install needed):
  - iSCSI client: open-iscsi, kmod-iscsi-initiator, kmod-fs-ext4, block-mount, e2fsprogs, lsblk
  - NFS client:   kmod-fs-nfs, kmod-fs-nfs-v3, kmod-fs-nfs-v4, nfs-utils

Upload your offline .apk files to /tmp and run:

  # EasyTier
  apk add --allow-untrusted /tmp/easytier-*.apk /tmp/luci-app-easytier-*.apk /tmp/luci-i18n-easytier-zh-cn-*.apk

  # Lucky
  apk add --allow-untrusted /tmp/lucky-*.apk /tmp/luci-app-lucky-*.apk /tmp/luci-i18n-lucky-zh-cn-*.apk

  # Optional Phase-2 extra APKs (extract ax6000-512m-extra-apks.tar.gz first, install only what you need):
  #   OAF v7.0.3+ (requires kmod-oaf from the same build)
  #   apk add --allow-untrusted /tmp/kmod-oaf*.apk /tmp/appfilter*.apk /tmp/luci-app-oaf*.apk
  #   rtp2httpd (IPTV multicast -> HTTP unicast / RTSP / FCC)
  #   apk add --allow-untrusted /tmp/*rtp2httpd*.apk
  #   LinkEase / PushBot / BearDropper / TimeControl
  #   apk add --allow-untrusted /tmp/*linkease*.apk

Reminders after flashing:
  1. WAN6 -> Advanced Settings -> Preferred Client ID: Hardware Address (fixes 25.12 random DUID IPv6-PD).
  2. Replace /etc/init.d/cloudflared with your patched token-mode init script before enabling cloudflared.
  3. Keep firewall flow_offloading=0 and flow_offloading_hw=0 when running OpenClash or OAF.
  4. Verify 'fw4 check' passes after restoring any custom /etc/nftables.d/*.nft chain fragments.
  5. When mounting Synology NFS/iSCSI under /mnt/nas, always use _netdev (and soft,nolock for NFS).
EOF
