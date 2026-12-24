#!/usr/bin/env bash
# boots an aarch64 kernel with 64K pages in qemu, on an emulated cortex-a72 (the raspberry pi 4's cpu),
# and runs dactyl-core and the window app's --version in it
#   test-pages.sh <vmlinuz> <dactyl-core> <herdr-app>
# on aarch64 linux only. needs qemu-system-aarch64, busybox-static and cpio
set -euo pipefail

[ $# -eq 3 ] || { echo "usage: test-pages.sh <vmlinuz> <dactyl-core> <herdr-app>" >&2; exit 2; }
D="$(mktemp -d)"
trap 'rm -rf "$D"' EXIT
R="$D/root"
mkdir -p "$R"/{bin,proc,sys,dev,tmp}
cp /bin/busybox "$R/bin/busybox"
ln -s busybox "$R/bin/sh"
cp "$2" "$R/bin/dactyl-core"
cp "$3" "$R/bin/herdr-app"
for lib in $(ldd "$3" | grep -o '/[^ ]*'); do cp -L --parents "$lib" "$R"; done

cat >"$R/init" <<'INIT'
#!/bin/sh
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t devtmpfs dev /dev
mkdir -p /dev/pts
mount -t devpts devpts /dev/pts
mount -t tmpfs tmp /tmp
exec </dev/ttyAMA0 >/dev/ttyAMA0 2>&1
ip link set lo up
export HOME=/tmp XDG_RUNTIME_DIR=/tmp/run PATH=/bin DC_SESSION=pages SHELL=/bin/sh
mkdir -m 700 /tmp/run
check() {
  set -e
  grep -m1 KernelPageSize /proc/self/smaps
  [ "$(awk '/KernelPageSize/ { print $2; exit }' /proc/self/smaps)" = 64 ]
  dactyl-core --version
  dactyl-core server start
  dactyl-core run --bg 'echo marker-$((6*7)); exec sleep 600'
  sleep 3
  dactyl-core read t1 | grep marker-42
  dactyl-core server restart
  dactyl-core ls | grep '"state":"live"'
  dactyl-core read t1 | grep marker-42
  dactyl-core server stop
  herdr-app --version
}
(check)
[ $? -ne 0 ] || echo PAGES-OK
poweroff -f
INIT
chmod +x "$R/init"
(cd "$R" && find . | cpio -o -H newc --quiet | gzip -1) >"$D/initrd"

timeout 600 qemu-system-aarch64 -M virt -cpu cortex-a72 -smp 2 -m 2048 -display none -serial stdio -monitor none -nic none \
  -no-reboot -kernel "$1" -initrd "$D/initrd" -append "console=ttyAMA0 quiet panic=-1" </dev/null | tee "$D/log"
grep -q PAGES-OK "$D/log" || { echo "FAIL: the checks did not finish on 64K pages" >&2; exit 1; }
