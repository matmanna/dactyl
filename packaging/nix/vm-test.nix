# a user logs in to a nixos machine with the module on, runs a command in a terminal, opens the window and closes it
{
  lib,
  path,
  testers,
  module,
  # another package for programs.dactyl.package
  testedPackage ? null,
}:
testers.runNixOSTest {
  name = "dactyl";

  nodes.machine =
    { pkgs, ... }:
    {
      imports = [
        module
        "${path}/nixos/tests/common/user-account.nix"
        "${path}/nixos/tests/common/x11.nix"
      ];
      test-support.displayManager.auto.user = "alice";

      programs.dactyl = {
        enable = true;
      }
      // lib.optionalAttrs (testedPackage != null) { package = testedPackage; };

      environment.systemPackages = [
        pkgs.imagemagick
        pkgs.xwd
      ];
      virtualisation = {
        cores = 4;
        memorySize = 4096;
        resolution = {
          x = 1400;
          y = 900;
        };
      };
    };

  testScript =
    { nodes, ... }:
    ''
      app = "${nodes.machine.programs.dactyl.package}/lib/dactyl/herdr-app"
    ''
    + builtins.readFile ./vm-test.py;
}
