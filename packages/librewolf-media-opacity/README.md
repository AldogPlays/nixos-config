# LibreWolf media opacity

I keep all LibreWolf windows fully opaque while any LibreWolf instance reports
media playing. Pausing, stopping or closing the last playing instance restores
the normal focus-dependent opacity. Audio-only playback counts too; this does
not identify individual video tabs. Firefox-family picture-in-picture windows
retain their separate always-opaque rule.

`main.c` builds one native process using the already-installed playerctl and
GLib libraries. It listens for MPRIS player and playback-status changes and
Hyprland configuration reloads. There is no periodic polling, shell subprocess,
Python runtime or browser extension. The Python dependency is for isolated build
tests only. LibreWolf advertises a `firefox` MPRIS name, so I also check its
`DesktopEntry` property before watching it; other Firefox instances do not count.

Home Manager starts `librewolf-media-opacity.service` with the existing
`graphical-session.target` in `home/jeffreyc/desktop.nix`. The helper toggles
`librewolfMediaRule` in `dotfiles/hypr/hyprland.lua` through the compositor's Unix
control socket. That rule covers newly opened LibreWolf windows too. A compositor
reload reapplies the current playback state. The service restores the normal
rule when stopped, including after a helper failure, and restarts on failure.
It neither changes browser preferences nor controls playback.

`test.py` runs against a private D-Bus session and fake compositor sockets during
the package build. It checks play/pause/stop, browser disappearance, multiple
instances, unrelated Firefox players, startup during playback, reloads and cleanup.
The flake also exposes the package as `checks.x86_64-linux.librewolf-media-opacity`.
