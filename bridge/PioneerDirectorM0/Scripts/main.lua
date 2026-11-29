-- Disposable single-player diagnostic. Loaded manually through UE4SS.
local path = "/Script/FactoryGame.FGPhotoModeComponent:SetPMOption"
local poseIds = {1, 19, 26}
local delayMs = 3000
local preId, postId
local observations = {}
local activeRun

local function log(message)
    print("[PioneerDirectorM0] " .. message .. "\n")
end

local function checked(action)
    local ok, err = pcall(action)
    if not ok then
        activeRun = nil
        log("error: " .. tostring(err))
    end
end

local function unhook()
    if preId then
        UnregisterHook(path, preId, postId)
        preId, postId = nil, nil
        log("SetPMOption trace removed")
    end
end

local function cameraFor(target)
    assert(target:IsValid() and target:GetIsPhotoModeOn()
        and target:GetIsDecoupledCameraOn(), "active decoupled Photo Mode required")
    local camera = target:GetPhotoModeCameraCharacter()
    assert(camera:IsValid(), "no live Photo Mode camera character")
    return camera
end

local function trace(context, keyParam, valueParam, resetParam)
    local ok, err = pcall(function()
        local started = os.clock()
        local target = context:get()
        local key = keyParam:get()
        if type(key) ~= "string" then
            key = key:ToString()
        end
        local value, reset = valueParam:get(), resetParam:get()
        local targetName = target:GetFullName()
        log(string.format("target=%q key=%q value=%.9g isResetCall=%s",
            targetName, key, value, tostring(reset)))
        if reset == false and target:GetIsPhotoModeOn() and target:GetIsDecoupledCameraOn() then
            local camera = target:GetPhotoModeCameraCharacter()
            if camera:IsValid() then
                observations[key] = observations[key] or {}
                observations[key][value] = {
                    targetName = targetName,
                    address = target:GetAddress(),
                    camera = camera:GetAddress(),
                }
            end
        end
        log(string.format("trace callback CPU clock %.3f ms", (os.clock() - started) * 1000))
    end)
    if not ok then
        log("trace error: " .. tostring(err))
    end
    -- Returning nil preserves the native return value.
end

local function gameThread(action)
    ExecuteInGameThread(function()
        checked(action)
    end)
end

local function invoke(run, index)
    ExecuteWithDelay(delayMs, function()
        gameThread(function()
            if activeRun ~= run then
                return
            end
            local target = run.target
            assert(cameraFor(target):GetAddress() == run.camera, "Photo Mode camera changed")
            local value = run.values[index]
            local started = os.clock()
            -- UE4SS marshals the Lua string into the reflected FString argument.
            local accepted = target:SetPMOption(run.key, value, false)
            local cpuMs = (os.clock() - started) * 1000
            local readback = target:GetOptionValueFromID(run.key)
            log(string.format("pose=%d value=%.9g return=%s readback=%s call CPU clock=%.3f ms",
                poseIds[index], value, tostring(accepted), tostring(readback), cpuMs))
            assert(accepted == true and readback == value, "setter/readback did not match")
            if index < #poseIds then
                invoke(run, index + 1)
            else
                activeRun = nil
                log("three calls complete; compare visible poses against manual references")
            end
        end)
    end)
end

local function runTest(args)
    assert(not preId and not activeRun, "stop tracing and wait for any running test")
    assert(#args == 5, "usage: pdm0 run <key> <value for 1> <value for 19> <value for 26>")
    local key = args[2]
    local mapped = assert(observations[key], "key needs manual trace evidence")
    local values, used = {}, {}
    local reference
    for index = 1, #poseIds do
        local number = assert(tonumber(args[index + 2]), "expected a numeric traced value")
        local value = string.unpack("f", string.pack("f", number))
        local seen = assert(mapped[value], "value needs a non-reset manual trace")
        assert(not used[value], "three distinct values required")
        used[value], values[index] = true, value
        reference = reference or seen
        assert(seen.address == reference.address and seen.camera == reference.camera,
            "trace all three values on the same component and camera")
    end

    local target
    for _, candidate in ipairs(FindAllOf("FGPhotoModeComponent") or {}) do
        if candidate:IsValid() and candidate:GetAddress() == reference.address
            and candidate:GetFullName() == reference.targetName then
            target = candidate
            break
        end
    end
    assert(target and cameraFor(target):GetAddress() == reference.camera,
        "manual trace target or camera is no longer available")
    activeRun = {key = key, values = values, target = target, camera = reference.camera}
    log("test queued; close the console now. Calls start in 3 seconds and are spaced 3 seconds apart")
    invoke(activeRun, 1)
end

local function startTrace()
    assert(not preId and not activeRun, "trace or direct test already active")
    observations = {}
    preId, postId = RegisterHook(path, trace)
    log("SetPMOption trace armed")
end

RegisterKeyBind(Key.F8, {ModifierKey.CONTROL, ModifierKey.SHIFT}, function()
    gameThread(function()
        if preId then
            unhook()
        else
            startTrace()
        end
    end)
end)

RegisterConsoleCommandGlobalHandler("pdm0", function(_, args)
    gameThread(function()
        if args[1] == "trace" then
            startTrace()
        elseif args[1] == "stop" then
            activeRun = nil
            unhook()
        elseif args[1] == "run" then
            runTest(args)
        else
            log("commands: pdm0 trace | pdm0 stop | pdm0 run <key> <value1> <value19> <value26>")
        end
    end)
    return true
end)

log("loaded; Ctrl+Shift+F8 toggles trace, or use pdm0 trace")
