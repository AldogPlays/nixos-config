{
  lib,
  stdenv,
  pkg-config,
  glib,
  playerctl,
  dbus,
  python3,
}:

stdenv.mkDerivation {
  pname = "librewolf-media-opacity";
  version = "1.0";
  src = ./.;
  nativeBuildInputs = [ pkg-config ];
  buildInputs = [
    glib
    playerctl
  ];
  nativeCheckInputs = [
    dbus
    (python3.withPackages (p: [ p.dbus-next ]))
  ];
  buildPhase = ''
    runHook preBuild
    $CC -std=c11 -O2 -Wall -Wextra -Werror main.c \
      $(pkg-config --cflags --libs playerctl gio-unix-2.0) -o librewolf-media-opacity
    runHook postBuild
  '';
  doCheck = true;
  checkPhase = ''
    runHook preCheck
    dbus-run-session --config-file=${dbus}/share/dbus-1/session.conf -- python3 test.py ./librewolf-media-opacity
    runHook postCheck
  '';
  installPhase = ''
    runHook preInstall
    install -Dm755 librewolf-media-opacity $out/bin/librewolf-media-opacity
    runHook postInstall
  '';
  meta = {
    description = "Event-driven LibreWolf media opacity for Hyprland";
    license = lib.licenses.mit;
    platforms = lib.platforms.linux;
  };
}
