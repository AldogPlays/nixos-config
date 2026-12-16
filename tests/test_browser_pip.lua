-- Observe only the rule, callbacks and dispatches at the Hyprland boundary.
local events, timers, actions = {}, {}, {}
local rule, click
local window = { mapped = true, address = "a", class = "LibreWolf", title = "Tab",
    at = { x = -20, y = 10 }, size = { x = 640, y = 360 } }
local cursor = { x = 0, y = 20 }
hl = {
    on = function(event, fn) events[event] = fn end,
    window_rule = function(r) rule = r end,
    bind = function(key, fn, opts)
        assert(key == "mouse:272" and opts.non_consuming)
        click = fn
    end,
    timer = function(fn, opts)
        assert(opts.type == "oneshot")
        table.insert(timers, fn)
    end,
    get_windows = function() return { window } end,
    get_active_window = function() return window end,
    get_cursor_pos = function() return cursor end,
    dispatch = function(action) table.insert(actions, action) end,
    dsp = { window = {
        float = function(opts)
            assert(opts.window == window and opts.action == "enable")
            window.floating = true
            return "float"
        end,
        resize = function(opts)
            assert(opts.window == window and opts.x == 480 and opts.y == 270)
            return "resize"
        end,
    } },
}
local function flush()
    for _, fn in ipairs(timers) do fn() end
    timers = {}
end

dofile(arg[1])()
assert(rule.float and rule.size == "480 270" and rule.match.title == "^Picture-in-Picture$")
events["window.open"](window)
flush()
assert(#actions == 0)
window.title = "Picture-in-Picture"
events["window.title"](window)
flush()
assert(table.concat(actions, ",") == "float,resize")
events["window.class"](window)
events["config.reloaded"]()
flush()
assert(#actions == 2, "preserve manual resize")

events["window.close"](window)
window.class = "unrelated"
events["window.open"](window)
flush()
assert(#actions == 2)
window.class = "org.mozilla.firefox"
events["window.class"](window)
flush()
assert(actions[3] == "resize", "reused address must get a fresh size")

hl.dsp.window.drag = function() return "drag" end
hl.dsp.send_key_state = function(opts)
    assert(opts.key == "mouse:272" and opts.state == "up" and opts.mods == "")
    return "release"
end
cursor.x = 620
click()
cursor.x = -20
window.hidden = true
click()
window.hidden = false
click()
cursor.x = -21
click()
click()
assert(table.concat(actions, ",") == "float,resize,resize,drag,release")

-- A full config reload installs fresh callbacks and sizes existing PiP once.
dofile(arg[1])()
events["config.reloaded"]()
flush()
assert(#actions == 6 and actions[6] == "resize")
events["window.title"](window)
flush()
assert(#actions == 6)
