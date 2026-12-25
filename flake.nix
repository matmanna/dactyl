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
        dactyl = pkgs.callPackage ./packaging/nix/package.nix { };
        default = dactyl;
        # the same, with dactyl-core built from this checkout
        dactyl-source-core = dactyl.override { sourceCore = dactyl-core; };
        dactyl-core = pkgs.callPackage ./packaging/nix/dactyl-core.nix { };
      });

      nixosModules.default = {
        key = "dactyl#nixosModules.default";
        imports = [
          (import ./packaging/nix/module.nix (package: {
            environment.systemPackages = [ package ];
            hardware.graphics.enable = nixpkgs.lib.mkDefault true;
          }))
        ];
      };

      homeModules.default = {
        key = "dactyl#homeModules.default";
        imports = [
          (import ./packaging/nix/module.nix (package: {
            home.packages = [ package ];
          }))
        ];
      };

      checks = each (pkgs: {
        setup = pkgs.callPackage ./packaging/nix/check.nix {
          dactyl = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
        };
      });

      # not in checks: a release runs those, and these take a virtual machine and a rust build
      legacyPackages = each (pkgs: {
        vm-test = pkgs.callPackage ./packaging/nix/vm-test.nix { module = self.nixosModules.default; };
        vm-test-source-core = pkgs.callPackage ./packaging/nix/vm-test.nix {
          module = self.nixosModules.default;
          testedPackage = self.packages.${pkgs.stdenv.hostPlatform.system}.dactyl-source-core;
        };
      });
    };
}
