#!/bin/sh
# as root in a throwaway container: add the repository as a user would, install, check, remove
#   test-container.sh <releases url> <folder with packages of a lower version>
set -eux
url=$1 old=$2
[ -f /.dockerenv ] || [ -f /run/.containerenv ] || { echo "this installs packages: containers only" >&2; exit 1; }

if command -v apt-get >/dev/null; then
  format=apt
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -q
  apt-get install -yq curl ca-certificates
  apt-get install -yq "$old"/apt/pool/main/*_amd64.deb

  curl -fsSLo /etc/apt/sources.list.d/dactyl.sources "$url/apt/dactyl.sources"
  # without this a bad signature is only a warning
  apt-get update -q -o APT::Update::Error-Mode=any
  apt-get install -yq dactyl
  ls /usr/share/vulkan/icd.d/*.json
else
  format=dnf
  dnf install -yq curl shadow-utils util-linux
  dnf install -yq --setopt=localpkg_gpgcheck=0 "$old"/rpm/x86_64/*.rpm

  curl -fsSLo /etc/yum.repos.d/dactyl.repo "$url/rpm/dactyl.repo"
  dnf upgrade -y --refresh dactyl
fi

stamp=$(cat /usr/share/dactyl/package)
case $stamp in
  "$format 0.0.1-"*) echo "the upgrade did not happen" >&2; exit 1 ;;
  "$format "*) ;;
  *) echo "unexpected package stamp: $stamp" >&2; exit 1 ;;
esac

dactyl-core --version
/usr/lib/dactyl/herdr-app --version

printf '#!/bin/sh\nexit 0\n' >/usr/local/bin/systemctl
chmod +x /usr/local/bin/systemctl
useradd -m tester
su tester -c 'PATH=/usr/local/bin:$PATH dactyl-app --setup'
test -f /home/tester/.herdr-app-dactyl/mods/dactyl-topbar/main.js
desktop=$(find /usr/share/applications /usr/local/share/applications /home/tester -name '*dactyl*.desktop' 2>/dev/null | wc -l)
[ "$desktop" -eq 1 ]

if [ "$format" = apt ]; then
  apt-get remove -yq dactyl dactyl-window
else
  dnf remove -y dactyl dactyl-window
fi
left=$(find /usr -name '*dactyl*' -o -name '*herdr-app*')
[ -z "$left" ] || { echo "left behind: $left" >&2; exit 1; }
