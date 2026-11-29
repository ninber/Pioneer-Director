-- Local single-player diagnostic and explicit pose operations.
local path = "/Script/FactoryGame.FGPhotoModeComponent:SetPMOption"
local poseKey = "PMO_Pose"
local preId, postId, traceDeadline
local records, dropped = {}, 0
local component
local busy = false

local function log(message)
    print("[PioneerDirectorM0] " .. message .. "\n")
end

local function stopTrace()
    if preId then
        UnregisterHook(path, preId, postId)
        preId, postId, traceDeadline = nil, nil, nil
    end
end

local function clean(value)
    return (tostring(value):gsub("[%c]", " "))
end

local function record(context, keyParam, valueParam, resetParam)
    local key = keyParam:get()
    if type(key) ~= "string" then
        key = key:ToString()
    end
    if key ~= poseKey then
        return
    end
    if #records >= 256 then
        dropped = dropped + 1
        return
    end
    local target = context:get()
    records[#records + 1] = table.concat({
        key, tostring(valueParam:get()), tostring(resetParam:get()),
        tostring(target:GetAddress()), clean(target:GetFullName()),
    }, "\t")
end

local function active(target)
    return target and target:IsValid() and target:GetIsPhotoModeOn()
        and target:GetIsDecoupledCameraOn()
end

local function targetComponent()
    if not active(component) then
        component = nil
        local found
        for _, candidate in ipairs(FindAllOf("BP_PhotoModeComponent_C") or {}) do
            if active(candidate) then
                assert(not found, "multiple active decoupled Photo Mode components")
                found = candidate
            end
        end
        component = assert(found, "no active decoupled Photo Mode component")
    end
    local camera = component:GetPhotoModeCameraCharacter()
    assert(camera and camera:IsValid(), "no valid Photo Mode camera")
    return component
end

local function state(target, pose)
    return table.concat({tostring(pose), tostring(target:GetAddress()),
        clean(target:GetFullName())}, "\t")
end

local function playbackState(target)
    local camera = target:GetPhotoModeCameraCharacter()
    assert(camera and camera:IsValid(), "no valid Photo Mode camera")
    return state(target, target:GetOptionValueFromID(poseKey)) .. "\t" .. tostring(camera:GetAddress())
end

local function execute(command, argument)
    if command == "trace_start" and argument == "" then
        assert(not preId, "trace already armed")
        records, dropped = {}, 0
        preId, postId = RegisterHook(path, record)
        traceDeadline = os.time() + 120
        return "armed"
    elseif command == "trace_stop" and argument == "" then
        stopTrace()
        return tostring(dropped) .. "\n" .. table.concat(records, "\n")
    elseif command == "get_state" and argument == "" then
        local target = targetComponent()
        return state(target, target:GetOptionValueFromID(poseKey))
    elseif command == "play_state" and argument == "" then
        assert(not preId, "stop tracing before playback")
        return playbackState(targetComponent())
    elseif command == "play_pose" then
        local poseString, expectedComponent, expectedCamera = argument:match("^(%d%d?) (%d+) (%d+)$")
        assert(poseString, "invalid guarded pose request")
        local pose = tonumber(poseString)
        assert(pose >= 0 and pose <= 30, "pose outside 0–30")
        assert(not preId, "stop tracing before playback")
        -- No rebind or global search during a take.
        local target = component
        assert(active(target) and tostring(target:GetAddress()) == expectedComponent,
            "Photo Mode component changed; abort take")
        local camera = target:GetPhotoModeCameraCharacter()
        assert(camera and camera:IsValid() and tostring(camera:GetAddress()) == expectedCamera,
            "Photo Mode camera changed; abort take")
        local started = os.clock()
        local accepted = target:SetPMOption(poseKey, pose, false)
        local elapsed = (os.clock() - started) * 1000
        assert(accepted == true and target:GetOptionValueFromID(poseKey) == pose,
            "setter return or readback mismatch")
        return playbackState(target) .. "\t" .. string.format("%.3f", elapsed)
    elseif command == "set_pose" and argument:match("^%d%d?$") then
        local pose = tonumber(argument)
        assert(pose >= 0 and pose <= 30, "pose outside 0–30")
        assert(not preId, "stop tracing before setting a pose")
        local target = targetComponent()
        local started = os.clock()
        local accepted = target:SetPMOption(poseKey, pose, false)
        local elapsed = (os.clock() - started) * 1000
        local readback = target:GetOptionValueFromID(poseKey)
        assert(accepted == true and readback == pose, "setter return or readback mismatch")
        return state(target, readback) .. "\t" .. string.format("%.3f", elapsed)
    elseif command == "ping" and argument == "" then
        return "pong"
    end
    error("unsupported command or argument", 0)
end

local localData = os.getenv("LOCALAPPDATA")
assert(localData and localData ~= "", "LOCALAPPDATA is unset")
local mailbox = localData .. "/PioneerDirectorM0/"
local requestPath = mailbox .. "request"

local function reply(id, deadline, ok, body)
    if os.time() >= deadline then
        return
    end
    local path = mailbox .. "reply-" .. id
    local temp = path .. ".tmp"
    local file, err = io.open(temp, "wb")
    if not file then
        log("reply open failed: " .. tostring(err))
        return
    end
    local written = file:write("PDM1\n", id, "\n", ok and "ok\n" or "error\n", body)
    local closed = file:close()
    if not written or not closed or not os.rename(temp, path) then
        os.remove(temp)
        log("reply publish failed for " .. id)
    end
end

LoopAsync(40, function()
    if busy then
        return false
    end
    local file = io.open(requestPath, "rb")
    local request
    if file then
        request = file:read(257)
        file:close()
        if not os.remove(requestPath) then
            return false
        end
    end
    if not request and not (traceDeadline and os.time() >= traceDeadline) then
        return false
    end
    busy = true
    ExecuteInGameThread(function()
        local ok, err = pcall(function()
            if traceDeadline and os.time() >= traceDeadline then
                stopTrace()
                log("trace automatically detached after 120 seconds")
            end
            if not request then
                return
            end
            local id, expiry, command, argument =
                request:match("^PDM1\n([a-f0-9]+)\n(%d+)\n([a-z_]+)\n([^\n]*)\n$")
            if #request > 256 or not id or #id ~= 32 or #expiry > 12 then
                log("invalid request envelope")
                return
            end
            local deadline = tonumber(expiry)
            local now = os.time()
            if deadline <= now or deadline > now + 30 then
                return
            end
            local success, result = pcall(execute, command, argument)
            reply(id, deadline, success, success and result or clean(result))
        end)
        busy = false
        if not ok then
            log("request processing failed: " .. tostring(err))
        end
    end)
    return false
end)

log("PDM1 guarded playback interface ready: " .. mailbox)
