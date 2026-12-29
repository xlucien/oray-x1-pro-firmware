#!/usr/bin/env bash
set -euo pipefail
project=$(pwd)
export FORCE_UNSAFE_CONFIGURE=1
export TR3000_OUTPUT="$project/output"
export TR3000_STAMP="$STAMP"
mkdir -p "$TR3000_OUTPUT"
git init openwrt
cd openwrt
git remote add upstream https://github.com/chasey-dev/immortalwrt-mt798x-rebase.git
git fetch --depth 1 upstream "$SOURCE"
git checkout --detach FETCH_HEAD
[[ $(git rev-parse HEAD) == "$SOURCE" ]]
git apply --check "$project/compat.patch"
git apply "$project/compat.patch"
cp -a "$project/overlay/." .
mkdir -p reference
tar -xzf "$RUNNER_TEMP/oray-x1-pro-prebuilt.tar.gz" -C reference
cp "$project/configs/feeds.conf" feeds.conf
./scripts/feeds update -a
./scripts/feeds install -a
names=(dnsdist luci-app-weechat snort3 knot-resolver openappid luci-app-store luci-lib-taskd luci-lib-xterm taskd luci-app-passwall luci-app-openclash luci-app-daed daed ruby yaml unzip sing-box chinadns-ng dns2socks ipt2socks tcping microsocks lyaml libyaml)
for name in "${names[@]}"; do
  for path in package/feeds/*/"$name"; do
    if [[ -L "$path" ]]; then rm -- "$path"; fi
  done
done
cp "$project/configs/$FIRMWARE_PROFILE.config" .config
echo 'Requested target:'
grep -E '^CONFIG_TARGET_(mediatek|MULTI_PROFILE|DEVICE_mediatek|PROFILE)' .config || true
make defconfig
echo 'Resolved target:'
grep -E '^CONFIG_TARGET_(BOARD|SUBTARGET|mediatek|MULTI_PROFILE|DEVICE_mediatek|PROFILE)' .config || true
echo 'Device symbol in generated target metadata:'
grep -m5 -F '_DEVICE_oray_x1-pro' tmp/.config-target.in || true
grep -Fx CONFIG_KERNEL_DEBUG_INFO_BTF=y .config
grep -Fx CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_oray_x1-pro=y .config
grep -Fx CONFIG_PACKAGE_kmod-mt_wifi=y .config
make -j"$(nproc)"
cp "$project/scripts/x1pro-partition-reference.dts" reference/x1pro-live.dts
PROFILE="$FIRMWARE_PROFILE" python3 "$project/scripts/package-firmware.py" "$VARIANT"
