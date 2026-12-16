return function()
    -- Firefox-family PiP has a dedicated title; ordinary browser tabs are unaffected.
    local title = "Picture-in-Picture"
    local classes = { "librewolf", "firefox", "org.mozilla.firefox" }
    local classPattern = table.concat(classes, "|"):gsub("%.", "[.]")
    local pipSize = { x = 480, y = 270 }
    hl.window_rule({
        name = "opaque-browser-pip",
        match = {
            class = "(?i)^(" .. classPattern .. ")$",
            title = "^" .. title .. "$",
        },
        float = true,
        size = string.format("%d %d", pipSize.x, pipSize.y),
        opacity = "1.0 override 1.0 override 1.0 override",
    })

    -- Floating rules run at map time. Cover a delayed PiP title and existing PiP
    -- windows on reload with native events, without polling or an extra service.
    local sizedPipWindows = {}
    local function isBrowserPip(window)
        if not window or not window.mapped or window.title ~= title then return false end
        local class = string.lower(window.class or "")
        for _, accepted in ipairs(classes) do
            if class == accepted then return true end
        end
        return false
    end
    local function floatBrowserPip(window)
        if isBrowserPip(window) then
            if not window.floating then
                hl.dispatch(hl.dsp.window.float({ action = "enable", window = window }))
            end
            -- Set a compact initial size once, not on every metadata change, so
            -- resizing manually remains possible afterward.
            if not sizedPipWindows[window.address] then
                hl.dispatch(hl.dsp.window.resize({ x = pipSize.x, y = pipSize.y, window = window }))
                sizedPipWindows[window.address] = true
            end
        end
    end
    local function scheduleBrowserPip(window)
        if not window or window.title ~= title then return end
        -- A metadata event can precede the remaining class/layout updates.
        hl.timer(function() floatBrowserPip(window) end, { timeout = 1, type = "oneshot" })
    end
    hl.on("window.open", scheduleBrowserPip)
    hl.on("window.title", scheduleBrowserPip)
    hl.on("window.class", scheduleBrowserPip)
    hl.on("window.close", function(window)
        if window then sizedPipWindows[window.address] = nil end
    end)
    hl.on("config.reloaded", function()
        for _, window in ipairs(hl.get_windows()) do scheduleBrowserPip(window) end
    end)

    -- Pass ordinary clicks to the player while allowing a plain left-button drag.
    -- Check cursor bounds as the focused PiP can remain active over a gap or bar.
    local pipDragActive = false
    hl.bind("mouse:272", function()
        if pipDragActive then
            pipDragActive = false
            -- Hyprland has already ended the drag, but suppresses this release.
            -- Forward it to complete the player's non-consuming button press.
            return hl.dispatch(hl.dsp.send_key_state({ mods = "", key = "mouse:272", state = "up" }))
        end
        local window, cursor = hl.get_active_window(), hl.get_cursor_pos()
        if not isBrowserPip(window) or not window.floating or window.hidden then return end
        local at, size = window.at, window.size
        if cursor.x < at.x or cursor.y < at.y or cursor.x >= at.x + size.x or cursor.y >= at.y + size.y then return end
        pipDragActive = true
        return hl.dispatch(hl.dsp.window.drag())
    end, { non_consuming = true, description = "Drag floating browser PiP without Meta" })
end
