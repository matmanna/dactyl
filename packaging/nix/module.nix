# programs.dactyl for nixos and home-manager. install turns the package into that system's settings
install:
{
  config,
  lib,
  pkgs,
  ...
}:
let
  cfg = config.programs.dactyl;
in
{
  options.programs.dactyl = {
    enable = lib.mkEnableOption "Dactyl, a desktop terminal for coding agents";
    package = lib.mkOption {
      type = lib.types.package;
      # built with the system's nixpkgs, since the window loads the system's graphics driver
      default = pkgs.callPackage ./package.nix { };
      defaultText = lib.literalMD "the newest release, from Dactyl's flake";
      description = "The Dactyl package to install.";
    };
  };

  config = lib.mkIf cfg.enable (install cfg.package);
}
