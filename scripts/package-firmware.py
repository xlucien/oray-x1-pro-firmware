import datetime
import os
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

def run(*args):
    return subprocess.check_output(args, text=True).strip()

variant = sys.argv[1]
proxy_sets = {
    "MINI": set(),
    "NOPROXY": set(),
    "HONK": {"honk", "luci-app-honk"},
    "PW": {"luci-app-passwall", "luci-i18n-passwall-zh-cn", "sing-box"},
    "OPENCLASH": {"luci-app-openclash", "openclash-meta-core"},
    "DAED": {"daed", "luci-app-daede", "kmod-xdp-sockets-diag"},
}
assert variant in proxy_sets

target = Path("bin/targets/mediatek/filogic")
image, = target.glob("*oray_x1-pro-squashfs-sysupgrade.bin")
vmlinux, = Path("build_dir").glob("target-*/linux-mediatek_filogic/linux-*/vmlinux")
assert re.search(r"\s\.BTF\s", run("readelf", "-SW", str(vmlinux)))
with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    metadata = folder / "metadata"
    run("staging_dir/host/bin/fwtool", "-i", str(metadata), str(image))
    assert json.loads(metadata.read_text())["supported_devices"] == ["oray,x1-pro"]
    with tarfile.open(image) as archive:
        prefix = "sysupgrade-oray_x1-pro/"
        assert b"BOARD=oray_x1-pro" in archive.extractfile(prefix + "CONTROL").read().splitlines()
        kernel = archive.getmember(prefix + "kernel")
        root = archive.getmember(prefix + "root")
        assert kernel.size <= 48*126976, f"Kernel is larger than existing volume: {kernel.size}"
        assert (kernel.size + root.size) < 896*126976
        fit = folder / "kernel.itb"
        fs = folder / "root.squashfs"
        for member, output in [(kernel, fit), (root, fs)]:
            with archive.extractfile(member) as src, output.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    fit_info = run("staging_dir/host/bin/mkimage", "-l", str(fit))
    assert "lzma compressed" in fit_info and fit_info.count("0x48000000") >= 2, fit_info
    dts, = Path("build_dir").glob("target-*/linux-mediatek_filogic/image-mt7981b-oray-x1-pro.dtb")
    dtc = str(vmlinux.parent / "scripts/dtc/dtc")
    new_tree = run(dtc, "-q", "-I", "dtb", "-O", "dts", str(dts))
    live_tree = Path("reference/x1pro-live.dts").read_text()
    def partitions(tree):
        return {name: tuple(int(word, 0) for word in cells.split())
                for name, cells in re.findall(r'partition@[\da-f]+\s*\{\s*label = "([^"]+)";\s*reg = <([^>]+)>;', tree)}
    assert partitions(new_tree) == partitions(live_tree), (partitions(new_tree), partitions(live_tree))
    assert "rootdisk" not in new_tree and "ubi-volume-fit" not in new_tree
    db = run("unsquashfs", "-cat", str(fs), "lib/apk/db/installed")
    kernel_version = re.search(r"^P:kernel\nV:(6\.12\.\d+)", db, re.M).group(1)
    assert vmlinux.parent.name == f"linux-{kernel_version}"
    packages = set(re.findall(r"^P:(.+)$", db, re.M))
    required = {"kmod-mt_wifi","kmod-conninfra","kmod-warp","toggle-switch","luci-app-store",
                "luci-lib-taskd","luci-lib-xterm","taskd","luci-app-mtwifi-cfg"}
    forbidden = {"honk","daed","dae","sing-box","xray-core","mihomo","kmod-mt_wifi7","kmod-mt7915e",
                 "luci-app-honk","luci-app-openclash","luci-app-passwall","luci-app-daed","luci-app-daede"}
    if variant != "MINI":
        applications = "aria2 ddns diskman ksmbd minidlna modemband nfs sms-tool-js sqm ttyd usb-printer vsftpd wol zerotier".split()
        required.update(f"luci-app-{app}" for app in applications)
        required.update(f"luci-i18n-{app}-zh-cn" for app in [*applications, "argon-config"])
        required.update({"luci-theme-argon", "aria2", "ddns-scripts", "ksmbd-server", "minidlna",
                         "modemband", "nfs-kernel-server", "sqm-scripts", "ttyd", "p910nd",
                         "vsftpd", "etherwake", "zerotier"})
    required.update(proxy_sets[variant])
    if variant in {"MINI", "NOPROXY"}:
        required.update({"kmod-nft-queue", "kmod-sched-bpf", "kmod-veth"})
    forbidden.update({"luci-app-passwall2", "luci-i18n-passwall-zh-cn", "xray", "clash", "luci-app-homeproxy", "luci-app-nikki"})
    forbidden.add("openclash-meta-core")
    forbidden.difference_update(proxy_sets[variant])
    assert not (required-packages or forbidden&packages), (required-packages, forbidden&packages)
    if variant != "MINI":
        run("unsquashfs", "-cat", str(fs), "usr/share/luci/menu.d/luci-app-argon-config.json")
    proxy_services = {
        "HONK": ["honk"],
        "PW": ["passwall"],
        "OPENCLASH": ["openclash"],
        "DAED": ["daed"],
    }
    for service in proxy_services.get(variant, []):
        run("unsquashfs", "-cat", str(fs), "etc/init.d/" + service)
    run("unsquashfs", "-cat", str(fs), "etc/rc.button/BTN_0")
    assert 'model = "Oray X1 Pro";' in new_tree
    wireless_defaults = run("unsquashfs", "-cat", str(fs), "lib/wifi/mtwifi.uc")
    assert 'cursor.set("wireless", devname, "disabled", "0")' in wireless_defaults
    manifest = "\n".join(sorted(f"{name} - {version}" for name, version in
                         re.findall(r"^P:(.+)\nV:(.+)$", db, re.M))) + "\n"
    assert len(manifest.splitlines()) == len(packages)
    assert "toggle-switch - 1.4.0-r8" in manifest.splitlines()
    proxy_detector = run("unsquashfs", "-cat", str(fs), "usr/sbin/x1pro-toggle-proxy")
    assert proxy_detector == Path("package/custom/toggle-switch/usr/sbin/x1pro-toggle-proxy").read_text().strip()

    print(f"Verified live partition geometry, FIT header, BTF and packages. Kernel {kernel.size}, rootfs {root.size} bytes.")

directory = Path(os.environ["TR3000_OUTPUT"])
date = os.environ["TR3000_STAMP"]
prefix = f"ImmortalWrt-25.12-Oray X1 Pro-{variant}-{date}"
entry_prefix = f"immortalwrt-25.12-oray_x1-pro-squashfs-sysupgrade-{date}-{variant}"
dest = directory / f"{prefix}.zip"
payload = image.read_bytes()
with tempfile.TemporaryDirectory(dir=directory) as tmp:
    zip_path = Path(tmp) / dest.name
    entry = f"{entry_prefix}.bin"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
        archive.write(image, entry)
        archive.writestr(f"{entry_prefix}.manifest", manifest)
    with zipfile.ZipFile(zip_path) as archive:
        assert archive.namelist() == [entry, f"{entry_prefix}.manifest"]
        assert archive.read(entry) == payload and archive.testzip() is None
    if dest.exists() and dest.read_bytes() != zip_path.read_bytes():
        raise SystemExit(f"Existing different archive: {dest}")
    shutil.copyfile(zip_path, dest)
(directory / f'kernel-{os.environ["PROFILE"]}.txt').write_text(kernel_version + "\n")
print(f"{dest}\nImage SHA-256: {hashlib.sha256(payload).hexdigest()}")
