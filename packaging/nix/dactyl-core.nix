# dactyl-core built from core/ in this checkout
{
  lib,
  rustPlatform,
  fetchFromGitHub,
  fetchzip,
  zig_0_16,
}:
let
  root = ../../core;

  ghosttyRev = "1e5cdb865807abc990181efb8ebfa9122955cce2";
  ghostty = fetchFromGitHub {
    owner = "ghostty-org";
    repo = "ghostty";
    rev = ghosttyRev;
    hash = "sha256-WaOzgEyVokKpzYpd+TA12i8qO/4TyQPhH+RWDfvjKe0=";
  };

  # the part of ghostty's build.zig.zon.nix that libghostty-vt needs, under the names zig looks for
  zigPackages = {
    "aro-0.0.0-JSD1Qk6lNgDdcDV4Vh7Sfy-34m2TluIVOdPzMmj_0BjX" = fetchzip {
      name = "aro";
      url = "https://github.com/vancluever/arocc/archive/f97cdfc3779aec4b242299e2fc9a1c828c3547c6.tar.gz";
      hash = "sha256-G/NNgk7KhJSLdy17ip1igIzpYhAUlzO7ef8r3/iCv/s=";
    };
    "N-V-__8AAGmZhABbsPJLfbqrh6JTHsXhY6qCaLAQyx25e0XE" = fetchzip {
      name = "highway";
      url = "https://deps.files.ghostty.org/highway-66486a10623fa0d72fe91260f96c892e41aceb06.tar.gz";
      hash = "sha256-1xn+WAxeQyrz9KA3y4EOCr5Z94mom7J5TNdippPe2Sw=";
    };
    "N-V-__8AADNBBQDD4MFOa3Y7R_A8PHIeWQ1IZdOiBFZS3nZ7" = fetchzip {
      name = "iterm2_themes";
      url = "https://deps.files.ghostty.org/ghostty-themes-release-20261005-151109-31756e7.tgz";
      hash = "sha256-Wg7XrJsQ7wJYPMAN/5EVjA5G2FXTpzhc6O+c9LRUIUU=";
    };
    "N-V-__8AADYiAAB_80AWnH1AxXC0tql9thT-R-DYO1gBqTLc" = fetchzip {
      name = "pixels";
      url = "https://deps.files.ghostty.org/pixels-12207ff340169c7d40c570b4b6a97db614fe47e0d83b5801a932dcd44917424c8806.tar.gz";
      hash = "sha256-kXYGO0qn2PfyOYCrRA49BHIgTzdmKhI8SNO1ZKfUYEE=";
    };
    "translate_c-0.0.0-Q_BUWhVNBwDOEcIqub4VFPJPB6D9dgwzUMHTX5KWr8Xr" = fetchzip {
      name = "translate_c";
      url = "https://codeberg.org/vancluever/translate-c/archive/4e879eb8aba615de112eabd1231ea6e01920cead.tar.gz";
      hash = "sha256-/sT7W8Kp+O11xaFBgpb/kDiWzfQ0MuXk/d/TuGq1Am8=";
    };
    "uucode-0.2.0-ZZjBPuuFVgC8YZ8eld4fOKsZANLIhTFMzULQxhkLi1C7" = fetchzip {
      name = "uucode";
      url = "https://github.com/jacobsandlund/uucode/archive/9d55524551411b493cca41ca06363625d90aff1e.tar.gz";
      hash = "sha256-KZbp/0dlJc5BdxM19ZOXH74WEjEilTvzie/BjT1aYvw=";
    };
    "N-V-__8AAP5JWgCGP_AD0teWpa4krRvE9VPZzvviGdbmN4jI" = fetchzip {
      name = "wuffs";
      url = "https://deps.files.ghostty.org/wuffs-7411f488fe2e2c205c3d3b3d28638b7356522930.tar.gz";
      hash = "sha256-sOuwt3R6xG7oqXaA66QGUjFHrEjGnTXjwYs6rSRb+7I=";
    };
    "N-V-__8AAB0eQwD-0MdOEBmz7intriBReIsIDNlukNVoNu6o" = fetchzip {
      name = "zlib";
      url = "https://deps.files.ghostty.org/zlib-1220fed0c74e1019b3ee29edae2051788b080cd96e90d56836eea857b0b966742efb.tar.gz";
      hash = "sha256-TkPLWSN5QcPlL9D0kc/yhH0/puE9bFND24aj5NVDKYs=";
    };
  };
in
assert lib.assertMsg (lib.hasInfix "commit=${ghosttyRev}\n" (
  builtins.readFile (root + "/scripts/fetch-ghostty.sh")
)) "core/scripts/fetch-ghostty.sh has another ghostty commit than packaging/nix/dactyl-core.nix";
rustPlatform.buildRustPackage {
  pname = "dactyl-core";
  version = (lib.importTOML (root + "/crates/dactyl-core/Cargo.toml")).package.version;

  src = lib.fileset.toSource {
    inherit root;
    fileset = lib.fileset.unions [
      (root + "/Cargo.toml")
      (root + "/Cargo.lock")
      (root + "/LICENSE")
      (root + "/crates")
      (root + "/distribution")
    ];
  };
  cargoLock.lockFile = root + "/Cargo.lock";

  # zig uses what is in zig-pkg and downloads the rest, which the build sandbox stops
  postPatch = ''
    mkdir vendor
    cp -r ${ghostty} vendor/ghostty
    chmod -R u+w vendor/ghostty
    mkdir vendor/ghostty/zig-pkg
    ${lib.concatStrings (
      lib.mapAttrsToList (name: src: ''
        cp -r ${src} vendor/ghostty/zig-pkg/${name}
      '') zigPackages
    )}
    chmod -R u+w vendor/ghostty/zig-pkg
  '';

  nativeBuildInputs = [ zig_0_16 ];
  # cargo runs zig from a build script
  dontUseZigConfigure = true;
  dontUseZigBuild = true;
  dontUseZigCheck = true;
  dontUseZigInstall = true;
  preBuild = ''
    export ZIG_GLOBAL_CACHE_DIR=$TMPDIR/zig-cache
    # nixpkgs asks for its own aws-lc. the release builds the crate's copy
    unset AWS_LC_SYS_USE_SYSTEM
  '';

  cargoBuildFlags = [
    "-p"
    "dactyl-core"
  ];
  # core.yml runs them. they start servers and terminals, and some use the network
  doCheck = false;

  postInstall = ''
    install -Dm644 -t "$out/share/licenses/dactyl-core" LICENSE crates/dactyl-core/THIRD-PARTY-NOTICES
  '';

  doInstallCheck = true;
  installCheckPhase = ''
    runHook preInstallCheck
    HOME=$TMPDIR "$out/bin/dactyl-core" --version | grep -F "$version"
    runHook postInstallCheck
  '';

  meta = {
    description = "Server that runs Dactyl's terminals and keeps them alive";
    homepage = "https://dactyl.fly";
    license = lib.licenses.asl20;
    sourceProvenance = [ lib.sourceTypes.fromSource ];
    platforms = [
      "x86_64-linux"
      "aarch64-linux"
    ];
    mainProgram = "dactyl-core";
  };
}
