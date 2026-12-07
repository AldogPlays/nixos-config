-- Exercise the scheduling module directly at the native compositor interface.
local commands, timers, events = {}, {}, {}
local now = 9000
os.time = function() return now end
hl = {
    on = function(name, callback) events[name] = callback end,
    timer = function(callback, options)
        timers[#timers + 1] = { callback = callback, timeout = options.timeout }
    end,
    dsp = { exec_cmd = function(command) return command end },
    dispatch = function(command) commands[#commands + 1] = command end,
}
local function flush()
    local pending = timers
    timers = {}
    for _, timer in ipairs(pending) do
        if timer.timeout == 1 then timer.callback()
        else timers[#timers + 1] = timer end
    end
end
dofile(arg[1])("prepare-wallpapers", 15 * 60)
flush()
assert(#commands == 1, "startup must prepare assignments")
assert(commands[1] == "prepare-wallpapers", "dispatch the configured helper")
assert(#timers == 1 and timers[1].timeout == 900100, "quarter-hour boundary required")
for _ = 1, 3 do
    for number = 1, 10 do events["workspace.active"]({ id = number }) end
end
flush()
assert(#commands == 1, "ordinary switches must not launch a wallpaper process")
events["workspace.active"]({ id = -99 })
events["workspace.active"]({ id = 42 })
events["workspace.active"]({ id = 42 })
flush()
assert(#commands == 2, "new extra workspace must reconcile once; special IDs must not")
for _, event in ipairs({
    "workspace.move_to_monitor", "monitor.added", "monitor.removed",
    "monitor.layout_changed", "config.reloaded",
}) do events[event]() end
flush()
assert(#commands == 3, "reload/output changes must coalesce")
local rotation = assert(timers[1])
timers = {}
now = 9917 -- A delayed timer must still align its next rotation to 03:00 UTC.
rotation.callback()
flush()
assert(#commands == 4, "rotation must prepare new assignments")
assert(#timers == 1 and timers[1].timeout == 883100, "rearm at the next quarter-hour")
events["workspace.active"]({ id = 42 })
events["workspace.active"](nil)
flush()
assert(#commands == 4, "rotation must retain known workspace IDs")
print("PASS: startup, process-free switching, extra IDs, coalescing and aligned rotation")
