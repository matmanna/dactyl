{
  description = "Dactyl, a desktop terminal for coding agents";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      each = f: nixpkgs.lib.genAttrs [ "x86_64-linux" "aarch64-linux" ] (system: f nixpkgs.legacyPackages.${system});
    in
    {
      packages = each (pkgs: rec {
        dactyl = pkgs.callPackage ./package.nix { };
        default = dactyl;
      });

      checks = each (pkgs: {
        setup = pkgs.callPackage ./check.nix { dactyl = self.packages.${pkgs.stdenv.hostPlatform.system}.default; };
      });
    };
}
