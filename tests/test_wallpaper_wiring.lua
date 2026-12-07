-- Load complete generated Lua without invoking the host compositor or helper.
local plugins, animations, commands, timers = {}, {}, {}, {}
local function noop() end
local dispatchers = setmetatable({}, { __index = function() return noop end })
os.time = function() return 9000 end
hl = setmetatable({
    dsp = setmetatable({
        exec_cmd = function(command) return command end,
        window = dispatchers,
        cursor = dispatchers,
    }, { __index = function() return noop end }),
    plugin = { load = function(path) plugins[#plugins + 1] = path end },
    animation = function(animation) animations[animation.leaf] = animation end,
    get_monitors = function() return {} end,
    get_windows = function() return {} end,
    timer = function(callback, options)
        timers[#timers + 1] = { callback = callback, timeout = options.timeout }
    end,
    dispatch = function(command) commands[#commands + 1] = command end,
}, { __index = function() return noop end })
dofile(arg[1])

local wallpaperPlugin
for _, path in ipairs(plugins) do
    if path:match("/lib/libhyprmosaic%.so$") then
        assert(not wallpaperPlugin, "load the wallpaper renderer only once")
        wallpaperPlugin = path
    end
end
assert(wallpaperPlugin, "load the declared wallpaper plugin")
local rotation = false
for _, timer in ipairs(timers) do
    if timer.timeout == 1 then timer.callback() end
    if timer.timeout == 900100 then rotation = true end
end
assert(rotation, "wire the declared quarter-hour interval")
assert(#commands == 1, "startup dispatches one preparation helper")
local helper = commands[1]
assert(helper:match("^/nix/store/[^/]+%-workspace%-wallpapers$"), "wire the packaged helper")
local executable = assert(io.open(helper, "r"))
executable:close()
assert(animations.workspaces.enabled and animations.workspaces.bezier == "workspaceSmooth",
    "retain native workspace animation")
print("PASS: generated wallpaper module, helper, interval, plugin and animation wiring")
