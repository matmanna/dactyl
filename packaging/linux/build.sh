#!/bin/sh
# deb and rpm packages from a release folder, and signed apt and dnf repositories inside it
#   packaging/linux/build.sh <release folder> [x86_64|aarch64...]
# RELEASE_GPG_KEY_FILE: an armored gpg private key with no passphrase. without it, packages only
# RELEASES_URL: the address the release folder is served at
# PACKAGE_XZ_LEVEL: 0 to 9, for test builds. below 9 the packages are larger and the size cap is not checked
set -eu
export LC_ALL=C
umask 022

fail() { echo "build.sh: $*" >&2; exit 1; }
[ "$#" -ge 1 ] || { echo "usage: build.sh <release folder> [x86_64|aarch64...]" >&2; exit 2; }

here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
wrappers=$here/../aur
rel=$(CDPATH= cd -- "$1" && pwd)
shift
base=${RELEASES_URL:-https://get.dactyl.fly/releases}
base=${base%/}
key=${RELEASE_GPG_KEY_FILE:-}
maintainer='Dactyl release <release@dactyl.fly>'
pkgrel=1
# worker assets refuse a larger file
cap=26214400
xz=${PACKAGE_XZ_LEVEL:-9}

case $xz in [0-9]) ;; *) fail "PACKAGE_XZ_LEVEL is 0 to 9, not $xz" ;; esac

need() { for tool in "$@"; do command -v "$tool" >/dev/null 2>&1 || fail "$tool is not installed"; done; }
need dpkg-deb rpmbuild readelf
if [ -n "$key" ]; then
  [ -f "$key" ] || fail "no key file at $key"
  need gpg rpmsign apt-ftparchive createrepo_c
fi

# only <what> <glob matches>: the one file there is
only() {
  what=$1
  shift
  [ "$#" -eq 1 ] && [ -f "$1" ] || fail "expected exactly one $what in $rel"
  printf '%s' "$1"
}
client=$(only "client archive" "$rel"/client/dactyl-client-*.tar.gz)
version=${client##*/dactyl-client-}
version=${version%.tar.gz}
if [ "$#" -eq 0 ]; then
  for arch in x86_64 aarch64; do
    for f in "$rel"/core/*/"dactyl-core-linux-$arch.tar.gz"; do [ ! -f "$f" ] || set -- "$@" "$arch"; done
  done
  [ "$#" -gt 0 ] || fail "no linux dactyl-core in $rel"
fi

check_sum() {
  [ -f "$rel/SHA256SUMS" ] || return 0
  listed=$(awk -v n="${1#"$rel"/}" '$2 == n { print $1 }' "$rel/SHA256SUMS")
  [ "$listed" = "$(sha256sum "$1" | cut -d' ' -f1)" ] || fail "${1#"$rel"/} does not match SHA256SUMS"
}
check_sum "$client"

work=$(mktemp -d "${TMPDIR:-/var/tmp}/dactyl-linux.XXXXXX")
cleanup() {
  [ ! -d "$work/gnupg" ] || gpgconf --homedir "$work/gnupg" --kill all >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
# rpm and gpg must not read the caller's own settings
mkdir -p "$work/home" "$work/gnupg"
chmod 700 "$work/gnupg"
export HOME="$work/home" GNUPGHOME="$work/gnupg"

fpr=
if [ -n "$key" ]; then
  gpg --batch --quiet --import "$key" || fail "cannot import $key"
  fpr=$(gpg --batch --list-secret-keys --with-colons | awk -F: '$1 == "fpr" { print $10; exit }')
  [ -n "$fpr" ] || fail "$key holds no private key"
fi

# ~ sorts 0.1.0-beta.5 before 0.1.0 in both formats
pkgver=$(printf '%s' "$version" | sed 's/-/~/; s/-/./g')
# file names drop the ~, which apt would percent-encode in a url
fname() { printf '%s' "$1" | tr '~' '-'; }

rm -rf "$rel/apt" "$rel/rpm" "$rel/dactyl.asc" "$rel/dactyl.gpg"
mkdir -p "$rel/apt/pool/main" "$work/client"
tar -xzf "$client" -C "$work/client" --no-same-owner
chmod -R u=rwX,go=rX "$work/client"

# deb <name> <version> <arch> <stage> <control lines> <summary>
deb() {
  tree=$work/deb/$1-$3
  mkdir -p "$work/deb"
  cp -a "$4" "$tree"
  mkdir "$tree/DEBIAN"
  (cd "$tree" && find usr -type f -exec md5sum {} + >DEBIAN/md5sums)
  size=$(du -ks "$tree/usr" | cut -f1)
  cat >"$tree/DEBIAN/control" <<CONTROL
Package: $1
Version: $2
Architecture: $3
Maintainer: $maintainer
Installed-Size: $size
Section: devel
Priority: optional
Homepage: https://dactyl.fly
$5
Description: $6
CONTROL
  dpkg-deb --root-owner-group -Zxz -z"$xz" --build "$tree" "$rel/apt/pool/main/$1_$(fname "$2")_$3.deb" >/dev/null
}

# rpm <name> <version> <arch> <stage> <tag lines> <summary> <license>
rpm_package() {
  list=$work/$1-$3.files
  {
    echo '%defattr(-,root,root,-)'
    (cd "$4" && find usr -type d \( -path 'usr/share/dactyl*' -o -path 'usr/lib/dactyl*' -o -path 'usr/share/licenses/dactyl*' \) -printf '%%dir "/%p"\n')
    (cd "$4" && find usr ! -type d -printf '"/%p"\n')
  } >"$list"
  cat >"$work/$1-$3.spec" <<SPEC
%global debug_package %{nil}
%global __os_install_post %{nil}
%global __arch_install_post %{nil}
%global _build_id_links none
Name: $1
Version: $2
Release: $pkgrel
Summary: $6
License: $7
URL: https://dactyl.fly
Packager: $maintainer
AutoReqProv: no
$5
%description
$6
%install
mkdir -p %{buildroot}
cp -a "$4/." %{buildroot}/
%files -f $list
SPEC
  rpmbuild -bb --target "$3-linux" --define "_topdir $work/rpmbuild" --define "_rpmdir $work/rpms" \
    --define "_tmppath $work" --define "_buildhost dactyl.fly" --define "_binary_payload w$xz.xzdio" \
    "$work/$1-$3.spec" >"$work/rpmbuild.log" 2>&1 || { cat "$work/rpmbuild.log" >&2; fail "rpmbuild failed for $1 $3"; }
  mkdir -p "$rel/rpm/$3"
  cp "$work/rpms/$3/$1-$2-$pkgrel.$3.rpm" "$rel/rpm/$3/$1-$(fname "$2")-$pkgrel.$3.rpm"
}

for arch in "$@"; do
  case $arch in
    x86_64) debarch=amd64 ;;
    aarch64) debarch=arm64 ;;
    *) fail "unknown arch: $arch" ;;
  esac
  core=$(only "dactyl-core for $arch" "$rel"/core/*/"dactyl-core-linux-$arch.tar.gz")
  app=$(only "herdr-app for $arch" "$rel"/app/*/"herdr-app-linux-$arch.tar.xz")
  appver=${app%/*}
  appver=${appver##*/}
  check_sum "$core"
  check_sum "$app"

  in=$work/in-$arch
  mkdir -p "$in/core" "$in/app"
  tar -xzf "$core" -C "$in/core" --no-same-owner
  tar -xJf "$app" -C "$in/app" --no-same-owner

  # the dependency lists below follow what the binaries link to
  readelf -d "$in/core/dactyl-core" >"$in/core.dynamic"
  ! grep -q '(NEEDED)' "$in/core.dynamic" || fail "dactyl-core for $arch is not static"
  readelf -d "$in/app/herdr-app" >"$in/app.dynamic"
  for lib in $(sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p' "$in/app.dynamic"); do
    case $lib in
      libc.so.6 | libm.so.6 | libdl.so.2 | libpthread.so.0 | ld-linux*) ;;
      libgcc_s.so.1 | libxcb.so.1 | libxkbcommon.so.0) ;;
      *) fail "herdr-app for $arch needs $lib, which no dependency here covers" ;;
    esac
  done
  readelf -V "$in/app/herdr-app" >"$in/app.versions"
  glibc=$(grep -o 'GLIBC_[0-9][0-9.]*' "$in/app.versions" | sed 's/GLIBC_//' | sort -uV | tail -n 1)
  [ -n "$glibc" ] || fail "cannot tell which glibc herdr-app for $arch needs"

  for format in deb rpm; do
    window=$work/$format-$arch/window
    main=$work/$format-$arch/main
    if [ "$format" = deb ]; then
      owner=apt
      window_docs=$window/usr/share/doc/dactyl-window window_licence=copyright
      main_docs=$main/usr/share/doc/dactyl main_licence=copyright
    else
      owner=dnf
      window_docs=$window/usr/share/licenses/dactyl-window window_licence=LICENSE
      main_docs=$main/usr/share/licenses/dactyl main_licence=LICENSE
    fi

    install -Dm755 "$in/app/herdr-app" "$window/usr/lib/dactyl/herdr-app"
    install -Dm644 "$in/app/LICENSE" "$window_docs/$window_licence"
    install -Dm644 "$in/app/THIRD-PARTY-NOTICES" "$window_docs/THIRD-PARTY-NOTICES"

    share=$main/usr/share/dactyl
    mkdir -p "$share" "$main/usr/lib/dactyl"
    cp -a "$work/client" "$share/client"
    # dactyl-app sets a user up again when this changes, and dactyl update reads its first word
    printf '%s %s-%s\n' "$owner" "$pkgver" "$pkgrel" >"$share/package"
    install -Dm755 "$in/core/dactyl-core" "$main/usr/bin/dactyl-core"
    ln -s ../../bin/dactyl-core "$main/usr/lib/dactyl/dcore"
    install -Dm755 "$wrappers/dactyl-app" "$main/usr/bin/dactyl-app"
    install -Dm755 "$wrappers/dactyl" "$main/usr/bin/dactyl"
    install -Dm644 "$wrappers/dactyl.desktop" "$main/usr/share/applications/dactyl.desktop"
    assets=$share/client/clients/linux/assets
    install -Dm644 "$assets/dactyl.png" "$main/usr/share/icons/hicolor/256x256/apps/dactyl.png"
    install -Dm644 "$assets/dactyl.svg" "$main/usr/share/icons/hicolor/scalable/apps/dactyl.svg"
    install -Dm644 "$share/client/LICENSE" "$main_docs/$main_licence"
    install -Dm644 "$in/core/LICENSE" "$main_docs/dactyl-core/LICENSE"
    install -Dm644 "$in/core/THIRD-PARTY-NOTICES" "$main_docs/dactyl-core/THIRD-PARTY-NOTICES"
  done

  summary='Desktop terminal for coding agents, with its own server'
  window_summary='The herdr-app window that Dactyl opens'
  deb dactyl-window "$appver-$pkgrel" "$debarch" "$work/deb-$arch/window" \
"Depends: libc6 (>= $glibc), libgcc-s1, libxcb1, libxkbcommon0, libxkbcommon-x11-0, libwayland-client0, libwayland-egl1, libegl1, libvulkan1
Recommends: mesa-vulkan-drivers | vulkan-icd" "$window_summary"
  deb dactyl "$pkgver-$pkgrel" "$debarch" "$work/deb-$arch/main" \
"Depends: dactyl-window (= $appver-$pkgrel), bash, python3, hicolor-icon-theme
Suggests: git, openssh-client, xdg-utils, libnotify-bin, luajit" "$summary"

  # library names rather than package names, so one rpm serves fedora and opensuse
  requires="Requires: libc.so.6(GLIBC_$glibc)(64bit)"
  for lib in libgcc_s.so.1 libxcb.so.1 libxkbcommon.so.0 libxkbcommon-x11.so.0 libwayland-client.so.0 \
    libwayland-egl.so.1 libEGL.so.1 libvulkan.so.1; do
    requires="$requires
Requires: $lib()(64bit)"
  done
  rpm_package dactyl-window "$appver" "$arch" "$work/rpm-$arch/window" \
"$requires
Recommends: mesa-vulkan-drivers" "$window_summary" Apache-2.0
  rpm_package dactyl "$pkgver" "$arch" "$work/rpm-$arch/main" \
"Requires: dactyl-window = $appver-$pkgrel
Requires: bash
Requires: python3
Requires: hicolor-icon-theme
Requires: /usr/bin/setsid
Suggests: git
Suggests: /usr/bin/ssh
Suggests: xdg-utils
Suggests: /usr/bin/notify-send
Suggests: luajit" "$summary" 'MIT AND Apache-2.0'
done

check_cap() {
  [ "$xz" = 9 ] || return 0
  find "$rel/apt" "$rel/rpm" -type f >"$work/out.files"
  while IFS= read -r f; do
    [ "$(wc -c <"$f")" -le "$cap" ] || fail "$f is over the 25 MiB asset cap"
  done <"$work/out.files"
}
check_cap

if [ -z "$key" ]; then
  echo "build.sh: RELEASE_GPG_KEY_FILE is not set: packages built in $rel/apt and $rel/rpm, no repository"
  exit 0
fi

sign() { gpg --batch --yes --local-user "$fpr" --digest-algo SHA256 "$@"; }
gpg --batch --armor --export "$fpr" >"$rel/dactyl.asc"
gpg --batch --export "$fpr" >"$rel/dactyl.gpg"

debarches=
for arch in "$@"; do
  case $arch in x86_64) debarch=amd64 ;; aarch64) debarch=arm64 ;; esac
  debarches="${debarches:+$debarches }$debarch"
  dir=$rel/apt/dists/stable/main/binary-$debarch
  mkdir -p "$dir"
  (cd "$rel/apt" && apt-ftparchive --arch "$debarch" packages pool/main) >"$dir/Packages"
  gzip -9nc "$dir/Packages" >"$dir/Packages.gz"

  rpmsign --define "_gpg_name $fpr" --define "_openpgp_sign_id $fpr" --define "_gpg_path $GNUPGHOME" \
    --define "_gpg_digest_algo sha256" --addsign "$rel/rpm/$arch"/*.rpm >"$work/rpmsign.log" 2>&1 \
    || { cat "$work/rpmsign.log" >&2; fail "rpmsign failed for $arch"; }
  createrepo_c --quiet --no-database "$rel/rpm/$arch"
  sign --armor --detach-sign -o "$rel/rpm/$arch/repodata/repomd.xml.asc" "$rel/rpm/$arch/repodata/repomd.xml"
done

apt-ftparchive \
  -o APT::FTPArchive::Release::Origin=Dactyl -o APT::FTPArchive::Release::Label=Dactyl \
  -o APT::FTPArchive::Release::Suite=stable -o APT::FTPArchive::Release::Codename=stable \
  -o APT::FTPArchive::Release::Components=main -o "APT::FTPArchive::Release::Architectures=$debarches" \
  release "$rel/apt/dists/stable" >"$work/Release"
cp "$work/Release" "$rel/apt/dists/stable/Release"
sign --clearsign -o "$rel/apt/dists/stable/InRelease" "$work/Release"
sign --armor --detach-sign -o "$rel/apt/dists/stable/Release.gpg" "$work/Release"

# the key is inside the file, so adding the repository is one download
{
  printf 'Types: deb\nURIs: %s/apt\nSuites: stable\nComponents: main\n' "$base"
  printf 'Architectures: %s\nSigned-By:\n' "$debarches"
  sed 's/^$/./; s/^/ /' "$rel/dactyl.asc"
} >"$rel/apt/dactyl.sources"

cat >"$rel/rpm/dactyl.repo" <<REPO
[dactyl]
name=Dactyl
baseurl=$base/rpm/\$basearch
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=$base/dactyl.asc
REPO
check_cap

echo "dactyl $pkgver-$pkgrel for $*, signed by $fpr -> $rel/apt and $rel/rpm"
