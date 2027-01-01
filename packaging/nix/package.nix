{
  lib,
  stdenv,
  fetchurl,
  autoPatchelfHook,
  copyDesktopItems,
  makeDesktopItem,
  bash,
  coreutils,
  gitMinimal,
  gnugrep,
  gnused,
  libglvnd,
  libxcb,
  libxkbcommon,
  procps,
  python3,
  util-linux,
  vulkan-loader,
  wayland,
  # a dactyl-core to use in place of the release's
  sourceCore ? null,
}:
let
  release = lib.importJSON ./release.json;
  system = stdenv.hostPlatform.system;
  files = release.systems.${system} or (throw "dactyl has no build for ${system}");

  client = fetchurl release.client;
  core = fetchurl files.core;
  app = fetchurl files.herdr-app;

  # appended to PATH, so a person's own tools come first in the window's terminals
  tools = lib.makeBinPath [
    bash
    coreutils
    gitMinimal
    gnugrep
    gnused
    procps
    python3
    util-linux
  ];
in
stdenv.mkDerivation (finalAttrs: {
  pname = "dactyl";
  inherit (release) version;

  dontUnpack = true;
  # the binaries ship as their publishers built them, and patchelf must not touch the static dactyl-core
  dontStrip = true;
  dontPatchELF = true;
  dontAutoPatchelf = true;
  # setup copies scripts into the home folder, where a store shebang would break after garbage collection
  dontPatchShebangs = true;

  nativeBuildInputs = [
    autoPatchelfHook
    copyDesktopItems
  ];
  buildInputs = [
    stdenv.cc.cc.lib
    libxcb
    libxkbcommon
  ];
  # herdr-app loads these with dlopen
  runtimeDependencies = [
    libglvnd
    libxkbcommon
    vulkan-loader
    wayland
  ];

  desktopItems = [
    (makeDesktopItem {
      name = "dactyl";
      desktopName = "Dactyl";
      genericName = "Terminal for coding agents";
      exec = "dactyl-app %f";
      icon = "dactyl";
      categories = [
        "Development"
        "System"
        "TerminalEmulator"
      ];
      startupWMClass = "Dactyl";
      actions = {
        new-session = {
          name = "New session";
          exec = "dactyl-app --new-session";
        };
        settings = {
          name = "Settings";
          exec = "dactyl-app --settings";
        };
      };
    })
  ];

  installPhase = ''
    runHook preInstall

    share=$out/share/dactyl
    licenses=$out/share/licenses/dactyl
    mkdir -p app "$share/client" "$licenses" "$out/lib/dactyl" "$out/bin"
    tar -xzf ${app} -C app
    tar -xzf ${client} -C "$share/client" --no-same-owner
    chmod -R go-w "$share/client"
    # python cannot cache bytecode in the store later
    ${python3}/bin/python3 -m compileall -q --invalidation-mode unchecked-hash "$share"/client/compat/{rex-lua,rex-cli}/*.py
    # compileall skips rex, which has no .py in its name
    ${python3}/bin/python3 -c 'import py_compile, sys; py_compile.compile(sys.argv[1], doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)' "$share/client/compat/rex-cli/rex"
    printf 'dactyl-nix %s %s\n' "$version" "$out" >"$share/package"

    ${
      if sourceCore == null then
        ''
          mkdir core
          tar -xzf ${core} -C core
          install -m755 core/dactyl-core "$out/bin/dactyl-core"
          install -Dm644 -t "$licenses/dactyl-core" core/LICENSE core/THIRD-PARTY-NOTICES
        ''
      else
        ''
          ln -s ${sourceCore}/bin/dactyl-core "$out/bin/dactyl-core"
          ln -s ${sourceCore}/share/licenses/dactyl-core "$licenses/dactyl-core"
        ''
    }
    install -m755 app/herdr-app/herdr-app "$out/lib/dactyl/herdr-app"
    # clients up to 0.1.0-beta.13 do not have it
    names=$share/client/clients/linux/setup/names.py
    [ ! -f "$names" ] || ${python3}/bin/python3 -I "$names" apply ${
      lib.concatStringsSep "-" (lib.reverseList (lib.splitString "-" system))
    } "$out/lib/dactyl/herdr-app" "$licenses/herdr-app/CHANGED"
    ln -s ../../bin/dactyl-core "$out/lib/dactyl/dcore"
    for name in dactyl dactyl-app; do
      substitute ${./.}/$name.sh "$out/bin/$name" \
        --subst-var out \
        --subst-var-by tools ${tools} \
        --subst-var-by python ${python3}
      chmod 755 "$out/bin/$name"
    done

    # files in the store are read-only, and a plain cp hands that on to the copies in the home folder
    for script in "$share"/client/clients/linux/setup/{install.sh,run-dactyl.sh}; do
      sed -i '/^set -euo pipefail$/a cp() { command cp --no-preserve=mode "$@"; }' "$script"
      grep -q '^cp() ' "$script"
    done
    # the reporter's service gets the python that dactyl-app keeps from garbage collection
    substituteInPlace "$share/client/clients/linux/setup/agents.py" \
      --replace-fail 'run = ["/usr/bin/env", "python3", f"{share}/dactyl-agent-resume.py"]' \
      'run = [*([os.environ["DACTYL_PYTHON"]] if os.environ.get("DACTYL_PYTHON") else ["/usr/bin/env", "python3"]), f"{share}/dactyl-agent-resume.py"]'

    assets=$share/client/clients/linux/assets
    install -Dm644 "$assets/dactyl.png" "$out/share/icons/hicolor/256x256/apps/dactyl.png"
    install -Dm644 "$assets/dactyl.svg" "$out/share/icons/hicolor/scalable/apps/dactyl.svg"

    install -Dm644 "$share/client/LICENSE" "$licenses/LICENSE"
    install -Dm644 app/herdr-app/LICENSE "$licenses/herdr-app/LICENSE"
    install -Dm644 app/herdr-app/THIRD-PARTY-NOTICES "$licenses/herdr-app/THIRD-PARTY-NOTICES"

    runHook postInstall
  '';

  postFixup = ''
    autoPatchelf "$out/lib/dactyl"
    # a desktop session need not have the profile on its PATH
    substituteInPlace "$out/share/applications/dactyl.desktop" --replace-fail "Exec=dactyl-app" "Exec=$out/bin/dactyl-app"
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck
    HOME=$TMPDIR "$out/bin/dactyl-core" --version
    HOME=$TMPDIR "$out/lib/dactyl/herdr-app" --version
    runHook postInstallCheck
  '';

  meta = {
    description = "Desktop terminal for coding agents, with its own server and the herdr-app window";
    homepage = "https://dactyl.fly";
    license = with lib.licenses; [
      mit
      asl20
    ];
    # herdr-app is always its publisher's binary with a few texts changed, dactyl-core unless sourceCore is set. the rest is scripts
    sourceProvenance = with lib.sourceTypes; [
      fromSource
      binaryNativeCode
    ];
    platforms = builtins.attrNames release.systems;
    mainProgram = "dactyl-app";
  };
})
