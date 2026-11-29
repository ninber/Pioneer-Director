-- Disposable single-player diagnostic. Loaded manually through UE4SS.
local path = "/Script/FactoryGame.FGPhotoModeComponent:SetPMOption"
local poseKey = "PMO_Pose"
local poseIds = {1, 19, 26}
local delayMs = 3000
local preId, postId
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
            local value = poseIds[index]
            local started = os.clock()
            -- UE4SS marshals the Lua string into the reflected FString argument.
            local accepted = target:SetPMOption(poseKey, value, false)
            local cpuMs = (os.clock() - started) * 1000
            local readback = target:GetOptionValueFromID(poseKey)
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

local function runTest()
    assert(not preId and not activeRun, "stop tracing and wait for any running test")
    local target, camera
    for _, candidate in ipairs(FindAllOf("BP_PhotoModeComponent_C") or {}) do
        if candidate:IsValid() and candidate:GetIsPhotoModeOn()
            and candidate:GetIsDecoupledCameraOn() then
            assert(not target, "multiple active decoupled Photo Mode components")
            target, camera = candidate, cameraFor(candidate)
        end
    end
    assert(target, "no active decoupled Photo Mode component")
    activeRun = {target = target, camera = camera:GetAddress()}
    log("three-pose test queued for " .. target:GetFullName())
    invoke(activeRun, 1)
end

local function startTrace()
    assert(not preId and not activeRun, "trace or direct test already active")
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

RegisterKeyBind(Key.F9, {ModifierKey.CONTROL, ModifierKey.SHIFT}, function()
    gameThread(function()
        if activeRun then
            activeRun = nil
            log("three-pose test cancelled")
        else
            runTest()
        end
    end)
end)

log("loaded; Ctrl+Shift+F8 toggles trace, Ctrl+Shift+F9 runs or cancels the three-pose test")
