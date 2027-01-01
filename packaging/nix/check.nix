# sets up a scratch home twice, then again with a second build, the way an upgrade does
{
  runCommand,
  writeShellScriptBin,
  dactyl,
}:
let
  next = dactyl.overrideAttrs (old: {
    version = "${old.version}+next";
  });
  systemctl = writeShellScriptBin "systemctl" "exit 0";
in
runCommand "dactyl-setup-check" { nativeBuildInputs = [ systemctl ]; } ''
  export HOME=$PWD/home XDG_RUNTIME_DIR=$PWD/run XDG_STATE_HOME=$PWD/state
  export XDG_CONFIG_HOME=$PWD/home/.config XDG_DATA_HOME=$PWD/home/.local/share DC_SESSION=check
  mkdir -p "$HOME/.claude" "$XDG_RUNTIME_DIR"
  app=$HOME/.herdr-app-dactyl

  writable() {
    stuck=$(find "$HOME" ! -type l ! -perm -u+w)
    [ -z "$stuck" ] || { echo "read-only after setup: $stuck"; exit 1; }
  }

  ${dactyl}/bin/dactyl-app --setup
  writable
  ${dactyl}/bin/dactyl-app --setup
  ${next}/bin/dactyl-app --setup
  writable
  grep -F ${next} "$app/dactyl/package"
  test -f "$app/mods/dactyl-topbar/main.js"
  test -x "$app/mods/dactyl-core-switch/hc"
  test -x "$app/dactyl/rex/dactyl-rex"
  # nothing left behind may need a store path that garbage collection removes.
  # every start compares installed-files with the package and writes updater again
  if grep -rIl /nix/store "$HOME" | grep -v -E '/dactyl/(package|installed-files|updater)$'; then echo "a store path was written to the home folder"; exit 1; fi

  grep -x "Exec=${dactyl}/bin/dactyl-app %f" ${dactyl}/share/applications/dactyl.desktop
  ${dactyl}/bin/dactyl --help >/dev/null
  touch $out
''
