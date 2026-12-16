# Full-edge cursor crossing

I use this local plugin to map each entire shared screen edge proportionally
onto its neighbour. It covers dead corners caused by different logical
resolutions without changing resolution or scale. Outer edges and diagonal-only
neighbours do not wrap. I keep Hyprland’s acceleration and multiply relative
motion by 0.75 on my Acer KG251Q at 1920×1080 logical pixels. It has the
same physical width as my 2560×1440 screen, so 1920/2560 gives matching
pointer travel. `pointerDelta` in `geometry.hpp` matches the full display
description so the adjustment follows the Acer across dock ports. Changing
the logical resolution disables the adjustment.

Hyprland 0.55.4 has no native setting or Lua mouse-motion event for this behavior.
The plugin hooks `CPointerManager::move`, preserving the original function for
ordinary motion. Pointer constraints and session locking bypass the mapping;
touch and tablet absolute coordinates are untouched. Monitors are read on each
relative motion, excluding disabled, sleeping and mirrored outputs. Multiple
neighbours on one edge use the first crossing in monitor order.

The plugin uses Nixpkgs' `mkHyprlandPlugin` and refuses a compositor ABI mismatch.
`home/jeffreyc/desktop.nix` builds it and the managed Hyprland Lua file loads it.
No process, polling loop, input-device permission or service is added. The package
build runs `test.cpp` against `route` in `geometry.hpp`, including source
selection, inactive outputs, pointer travel and edge crossings. The hook
keeps the compositor safety checks and applies the resulting move or warp.

When I upgrade Hyprland, I review the pointer hook API and test crossing,
dragging, constrained games and lock-screen input. To disable it live, I use
`hyprctl plugin unload` with the plugin path from `hyprctl plugin list`; I
remove its Lua load call and package substitution for a persistent removal.
