#!/usr/bin/bash
# runs as root of a new user, mount, pid and network namespace
set -eu
source=$1
control=$2
new=/tmp

mount --make-rprivate /
# a private copy, so no folder of this computer is mounted inside or named in mountinfo
mount -t tmpfs -o mode=755,size=600m,nosuid,nodev sandbox "$new"
cp -a "$source/." "$new/"

mount -t tmpfs -o mode=755,nosuid,noexec dev "$new/dev"
for d in null zero full random urandom tty; do
    : > "$new/dev/$d"
    mount --bind "/dev/$d" "$new/dev/$d"
done
mkdir "$new/dev/pts" "$new/dev/shm"
mount -t devpts -o newinstance,ptmxmode=0666,mode=0620,nosuid,noexec devpts "$new/dev/pts"
ln -s pts/ptmx "$new/dev/ptmx"
ln -s /proc/self/fd "$new/dev/fd"
mount -t tmpfs -o mode=1777,size=64m,nosuid,nodev shm "$new/dev/shm"

mount -t proc -o nosuid,nodev,noexec proc "$new/proc"
echo 0 > "$new/proc/sys/user/max_user_namespaces"
mount --bind "$new/proc/sys" "$new/proc/sys"
mount -o remount,bind,ro,nosuid,nodev,noexec "$new/proc/sys"
for hide in cmdline keys kcore timer_list sysrq-trigger config.gz; do
    [ ! -e "$new/proc/$hide" ] || mount --bind "$new/dev/null" "$new/proc/$hide"
done

mount -t tmpfs -o mode=700,uid=1000,gid=1000,size=256m,nosuid,nodev home "$new/home/guest"
mount -t tmpfs -o mode=1777,size=64m,nosuid,nodev tmp "$new/tmp"
mount -t tmpfs -o mode=755,uid=1000,gid=1000,size=32m,nosuid,nodev run "$new/run"

cd "$new"
mkdir .old
pivot_root . .old
cd /
umount -l /.old
rmdir /.old
mount -o remount,ro,nosuid,nodev /
exec /usr/bin/gate "$control"
