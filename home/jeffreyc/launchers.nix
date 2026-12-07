# Use the same selected application builds for installation and menu entries.
{ onlyoffice, moonlight }:
{
  config,
  inputs,
  lib,
  pkgs,
  pkgsUnstable,
  packetTracerEnable,
  ...
}:

let
  # Copy upstream entries so actions, MIME handlers and launch arguments survive.
  launcherEntries =
    pkgs.runCommand "launcher-entries"
      {
        nativeBuildInputs = [ pkgs.desktop-file-utils ];
      }
      ''
        mkdir -p "$out/share/applications"
        describe() {
          cp "$1/share/applications/$2.desktop" "$out/share/applications/$2.desktop"
          chmod u+w "$out/share/applications/$2.desktop"
          desktop-file-edit --set-generic-name="$3" "$out/share/applications/$2.desktop"
        }
        hide() {
          describe "$1" "$2" ""
          desktop-file-edit --set-key=NoDisplay --set-value=true "$out/share/applications/$2.desktop"
        }
        describe ${pkgs.alacritty} Alacritty 'Terminal'
        describe ${onlyoffice} onlyoffice-desktopeditors 'Document editor'
        desktop-file-edit --add-mime-type=text/rtf "$out/share/applications/onlyoffice-desktopeditors.desktop"
        describe ${pkgs.modrinth-app} 'Modrinth App' 'Minecraft mods'
        describe ${pkgsUnstable.joplin-desktop} appimagekit-joplin 'Notes'
        describe ${
          config.programs.vesktop.package.override { withSystemVencord = true; }
        } vesktop 'Discord chat'
        describe ${pkgsUnstable.chatgpt} chatgpt 'AI assistant'
        ${lib.optionalString packetTracerEnable "describe ${pkgs.cisco-packet-tracer_9} cisco-packet-tracer-9 'Network simulator'"}
        describe ${config.programs.librewolf.finalPackage} librewolf 'Web browser'
        describe ${pkgs.lutris} net.lutris.Lutris 'Game launcher'
        describe ${moonlight} com.moonlight_stream.Moonlight 'Game streaming'
        describe ${pkgs.kdePackages.dolphin} org.kde.dolphin 'Files'
        describe ${pkgs.steam} steam 'Steam games'
        describe ${pkgs.system-config-printer} system-config-printer 'Printer settings'
        describe ${pkgsUnstable.wootility} wootility 'Keyboard settings'
        describe ${pkgs.rofi} rofi-theme-selector 'Change system theme'
        desktop-file-edit --set-name='Theme Selector' "$out/share/applications/rofi-theme-selector.desktop"
        desktop-file-edit --set-key=Exec --set-value=theme-menu "$out/share/applications/rofi-theme-selector.desktop"
        desktop-file-edit --set-comment='Choose and apply a system theme.' "$out/share/applications/rofi-theme-selector.desktop"
        hide ${pkgs.kdePackages.ark} org.kde.ark
        hide ${pkgs.kdePackages.gwenview} org.kde.gwenview
        hide ${pkgs.qpdfview.override { libsForQt5 = pkgs.qt6Packages; }} qpdfview
        ${lib.optionalString packetTracerEnable "hide ${pkgs.cisco-packet-tracer_9} cisco-packet-tracer-ptsa-9"}
        hide ${pkgs.cups} cups
        hide ${pkgs.rofi} rofi
        hide ${pkgs.uwsm} uuctl
        hide ${pkgs.xterm} xterm
        hide ${inputs.wiremix.packages.${pkgs.stdenv.hostPlatform.system}.wiremix} wiremix
        desktop-file-validate "$out"/share/applications/*.desktop
      '';
  # Keep writable exports writable, including their original first-edit backups.
  writablePolicy = pkgs.writeText "launcher-policy.json" (
    builtins.toJSON {
      "waydroid.com.instagram.android.desktop" = {
        settings.NoDisplay = "true";
        backupSuffix = ".before-instagram-policy";
      };
      "waydroid.com.aurora.store.desktop" = {
        settings.NoDisplay = "true";
        backupSuffix = ".before-launcher-policy";
      };
      "waydroid.com.instagram.android.piko.desktop" = {
        settings.GenericName = "Messages and photos";
        backupSuffix = ".before-launcher-policy";
      };
      "net.lutris.ea-app-1.desktop" = {
        settings.GenericName = "EA games";
        backupSuffix = ".before-launcher-policy";
      };
    }
  );
  launcherPolicy = pkgs.writeShellScriptBin "launcher-policy" ''
    exec ${pkgs.python3}/bin/python3 ${../../scripts/launcher-policy.py} \
      --policy ${writablePolicy} "$@"
  '';
in
{
  home.packages = [
    (lib.hiPrio launcherEntries)
    launcherPolicy
  ];

  # Rofi's wrapper prepends its own share directory to XDG_DATA_DIRS. User data
  # takes precedence over that directory, so its own entries must live here.
  xdg.dataFile =
    lib.genAttrs
      [
        "applications/rofi.desktop"
        "applications/rofi-theme-selector.desktop"
      ]
      (path: {
        source = "${launcherEntries}/share/${path}";
      });

  # NoDisplay hides menus without disabling the applications' other entry points.
  xdg.desktopEntries = {
    nixos-manual = {
      name = "NixOS Manual";
      exec = "nixos-help";
      noDisplay = true;
    };
    Waydroid.noDisplay = true;
    waydroid-setup.noDisplay = true;
  };

  # Waydroid preserves these custom fields when refreshing its app exports.
  home.activation.launcherPolicy = lib.hm.dag.entryAfter [ "createDesktopDirectories" ] ''
    run ${launcherPolicy}/bin/launcher-policy \
      ${lib.escapeShellArg "${config.xdg.dataHome}/applications"}
  '';
}
