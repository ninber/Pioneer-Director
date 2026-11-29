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

local function pingHandler(route)
    return function(_, args, output)
        if #args ~= 1 or args[1] ~= "ping" then
            return false
        end
        local reply = "pdm0 pong (" .. route .. ")"
        log(reply)
        output:Log(reply)
        return true
    end
end

RegisterConsoleCommandHandler("pdm0", pingHandler("viewport"))
RegisterConsoleCommandGlobalHandler("pdm0", pingHandler("global"))
-- This game routes the command through ULocalPlayer::Exec without ProcessConsoleExec.
RegisterULocalPlayerExecPreHook(function(_, _, command, output)
    if command ~= "pdm0 ping" then
        return nil, nil
    end
    local reply = "pdm0 pong (local player)"
    log(reply)
    output:Log(reply)
    return true, false
end)

local function startFilePing()
    local localData = os.getenv("LOCALAPPDATA")
    if not localData or localData == "" then
        log("file ping unavailable: LOCALAPPDATA is unset")
        return
    end
    local mailbox = localData .. "/PioneerDirectorM0/"
    local requestPath = mailbox .. "ping.request"
    local replyPath = mailbox .. "ping.reply"
    local tempPath = mailbox .. "ping.reply.tmp"
    log("file ping mailbox: " .. mailbox)

    LoopAsync(500, function()
        local request = io.open(requestPath, "rb")
        if not request then
            return false
        end
        local token = request:read(65)
        request:close()
        if not os.remove(requestPath) then
            return false
        end
        if not token or #token > 64 or not token:match("^[a-zA-Z0-9_-]+$") then
            log("invalid file ping token")
            return false
        end

        local reply, openError = io.open(tempPath, "wb")
        if not reply then
            log("file ping reply open failed: " .. tostring(openError))
            return false
        end
        local written = reply:write("pong ", token, "\n")
        local closed = reply:close()
        if not written or not closed then
            os.remove(tempPath)
            log("file ping reply write failed")
            return false
        end
        local published, publishError = os.rename(tempPath, replyPath)
        if published then
            log("file ping pong " .. token)
        else
            os.remove(tempPath)
            log("file ping reply publish failed: " .. tostring(publishError))
        end
        return false
    end)
end

log("loaded; pdm0 ping registered on local-player, viewport and global console routes")
log("Ctrl+Shift+F8 toggles trace, Ctrl+Shift+F9 runs or cancels the three-pose test")
startFilePing()
