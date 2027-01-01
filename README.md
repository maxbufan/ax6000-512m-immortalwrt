# ax6000-512m-immortalwrt

纯净版 **ImmortalWrt v25.12.3** GitHub Actions 云编译仓库，专用于**硬改 512M 闪存 + H 大 (`hanwckf`) U-Boot (`512rom-490m`)** 的红米 AX6000 路由器。

> **警告：仅限已硬改 512MB SPI-NAND 闪存且使用 H 大 U-Boot（NMBM + `512rom-490m` 分区）的红米 AX6000 刷入！原厂 128MB 闪存或官方 `ubootmod` 布局严禁刷入！**

## 核心特性
- **源码基线**：官方 `immortalwrt/immortalwrt` 标签 `v25.12.3`（Linux `6.12` + 开源 `mt76` / `mt7915e`，默认 `wed_enable=N` 保障 2GB 内存与 OpenClash 稳定性，保留 `mt7986-wo-firmware` 可随时在 `/etc/modules.d/mt7915e` 一行改回 `Y`；架构上彻底免疫 `mt_wifi` `SAEnguine` 漏洞）。
- **保持官方 ABI**：不修改任何 `CONFIG_KERNEL_*` 选项，刷后可直接通过官方 `v25.12.3` `apk` 源安装软件。
- **分区对齐**：
  - `compatible = "xiaomi,redmi-router-ax6000"`
  - `mediatek,nmbm`（`bmt-max-ratio = <1>`、`bmt-max-reserved-blocks = <64>`）
  - `ubi` 分区 `<0x600000 0x1ea00000>`（`490 MiB`）
  - `BLOCKSIZE := 256k`、`PAGESIZE := 4096`
- **默认初始化**：LAN IP `192.168.1.1`、主机名 `Redmi_AX6000`、Argon 主题、简体中文、默认关闭 `flow_offloading` / `flow_offloading_hw`（避免与 OpenClash / OAF 冲突）、`collectd` 数据目录设在 `/tmp/rrd`（减少闪存擦写）。
- **零私密信息**：本仓库不包含任何密码、Token、MAC、域名或个人备份。

## 内置插件与工具
- **核心与闪存**：`ubi-utils`（含 `ubihealthd`）、`uboot-envtools`、`dnsmasq-full`、`firewall4`、`kmod-nft-fullcone`、`kmod-nft-tproxy`、`kmod-tcp-bbr`、`kmod-sched`（含 `sch_fq`）、`kmod-tun`、`kmod-crypto-hw-safexcel`、`autocore`、`default-settings-chn`
- **群晖 NAS 扩展盘客户端（仅客户端，不含服务端）**：
  - iSCSI 5 件套：`open-iscsi`（自动带入 `kmod-iscsi-initiator`）、`kmod-fs-ext4`、`block-mount`、`e2fsprogs`、`lsblk`
  - NFS 4 件套：`kmod-fs-nfs`、`kmod-fs-nfs-v3`、`kmod-fs-nfs-v4`、`nfs-utils`
- **OpenClash 底层依赖**：`luci-app-openclash`、`bash`、`curl`、`ca-bundle`、`ip-full`、`unzip`、`jq`、`ruby`、`ruby-yaml`
- **基础与常用 LuCI**：`luci-theme-argon`、`luci-app-argon-config`、`luci-app-package-manager`、`luci-app-attendedsysupgrade`、`luci-app-ttyd`、`luci-app-firewall`、`luci-app-upnp`、`luci-app-vlmcsd`、`luci-app-wechatpush`
- **推荐与可选插件**：`luci-app-nlbwmon`、`luci-app-wol`、`luci-app-irqbalance`、`luci-app-arpbind`、`luci-app-watchcat`、`luci-app-autoreboot`、`luci-app-filemanager`、`luci-app-commands`、`luci-app-statistics`（含 CPU/内存/接口/负载/温度/iwinfo/conntrack）、`luci-app-ramfree`、`luci-app-eqos`、`luci-app-cpufreq`
- **命令行排障**：`tcpdump`、`iperf3`、`mtr-nojson`、`htop`

## 阶段 2 独立附加 APK（非阻塞编译，打包至 `ax6000-512m-extra-apks.tar.gz`）
在主固件编译并通过 DTB/NMBM/SquashFS 严格校验后，单独尝试编译以下 `.apk` 包（任一失败均不影响主固件发布）：
- `OAF v7.0.3+`（`destan19/OpenAppFilter`：`kmod-oaf`、`appfilter`、`luci-app-oaf`）
- `rtp2httpd`（`stackia/rtp2httpd`：`rtp2httpd`、`luci-app-rtp2httpd`）
- `LinkEase`（`linkease/nas-packages` + `nas-packages-luci`）
- 社区轻量工具（`luci-app-pushbot`、`luci-app-bearDropper`、`luci-app-timecontrol`）

## 刷机与装包提示
1. 必须现场网线直连，进入 H 大 U-Boot（选择 `512rom-490m` 布局）刷入 `*-squashfs-sysupgrade.bin`，切勿保留旧配置。
2. 刷后连网运行 Release 附带的 `post-flash-install.sh`，可一键从官方 `v25.12.3` 源安装 `OpenList`、`FileBrowser`、`Syncthing`、`ZeroTier`、`RustDesk Server`、`Cloudflared`。
3. 第三方包（`EasyTier`、`Lucky`，以及按需从 `ax6000-512m-extra-apks.tar.gz` 解压出的 `OAF`/`rtp2httpd`/`LinkEase`）使用 `apk add --allow-untrusted` 安装。
4. `wan6` 高级设置中将「首选客户端 ID」改为「硬件地址」，避免随机 DUID 导致拿不到 IPv6-PD。
5. 挂载群晖 NFS/iSCSI 盘至 `/mnt/nas` 时务必使用 `_netdev`（NFS 建议加 `soft,nolock`），切勿将 `/overlay` 迁移至网络盘。
