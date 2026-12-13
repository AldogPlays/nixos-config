{
  writeShellApplication,
  python3,
  git,
  nix,
  nixos-rebuild,
  coreutils,
  systemd,
  lib,
  configurationDirectory ? null,
}:

writeShellApplication {
  name = "nixos-config-update";
  runtimeInputs = [
    git
    nix
    nixos-rebuild
    coreutils
    systemd
  ];
  text = ''
    exec ${python3}/bin/python3 ${../scripts}/config-update.py \
      ${
        lib.optionalString (
          configurationDirectory != null
        ) "--directory ${lib.escapeShellArg configurationDirectory}"
      } "$@"
  '';
}
