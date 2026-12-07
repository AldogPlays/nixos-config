-- Native events schedule preparation outside the compositor; one renderer.
return function(command, interval)
    local wallpaperUpdateQueued = false
    local wallpaperKnown = {}
    local function scheduleWorkspaceWallpaper()
        if wallpaperUpdateQueued then return end
        wallpaperUpdateQueued = true
        hl.timer(function()
            wallpaperUpdateQueued = false
            hl.dispatch(hl.dsp.exec_cmd(command))
        end, { timeout = 1, type = "oneshot" })
    end
    -- Numbered workspaces are prepared up front. Only a newly seen extra ID needs
    -- reconciliation; normal switches and swipes do not launch a process.
    for number = 1, 10 do wallpaperKnown[number] = true end
    hl.on("workspace.active", function(workspace)
        if workspace and workspace.id > 0 and not wallpaperKnown[workspace.id] then
            wallpaperKnown[workspace.id] = true
            scheduleWorkspaceWallpaper()
        end
    end)
    for _, event in ipairs({
        "workspace.move_to_monitor", "monitor.added", "monitor.removed",
        "monitor.layout_changed", "config.reloaded",
    }) do
        hl.on(event, scheduleWorkspaceWallpaper)
    end
    -- Align to quarter-hour boundaries so reloading config preserves the cycle.
    local function scheduleWallpaperRotation()
        local seconds = interval - (os.time() % interval)
        hl.timer(function()
            scheduleWorkspaceWallpaper()
            scheduleWallpaperRotation()
        end, { timeout = seconds * 1000 + 100, type = "oneshot" })
    end
    scheduleWallpaperRotation()
    scheduleWorkspaceWallpaper()
end
