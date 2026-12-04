-- H10 Cyber Den (Wildstar) - runtime helpers
--  * Ice tub: shows the "Ice Tub / [Immerse]" choice when V is at the tub, by starting
--    jedi\h10\scenes\h10_ice_tub.scene through our own questphase (no Native Interactions needed).
--  * Compat: the den's netrunner chair and ice tub count for Jacked In and NC Courier Jobs.

local SPOTS = {
    chair = { x = -1385.415, y = 1264.601, z = 123.18, r = 1.3 },  -- netrunner chair seat
    tub   = { x = -1388.455, y = 1263.946, z = 123.21, r = 1.6 },  -- ice tub centre
}

local TUB_TRIGGER = { x = -1387.958, y = 1263.890, z = 123.9, range = 1.4, angle = 60 }

local F_START, F_SKIP, F_STATE = "jedi_h10_icetub_start", "jedi_h10_icetub_skip", "jedi_h10_icetub_state"
-- state: 0 idle, 1 choice showing, 2 V in the tub (set by the scene)

local function near(p, s)
    local dx, dy, dz = p.x - s.x, p.y - s.y, p.z - s.z
    return dx * dx + dy * dy + dz * dz <= s.r * s.r
end

local function toPos(v)
    if v == nil then return nil end
    local ok, pos = pcall(function() return v:GetWorldPosition() end)
    if ok and pos then return pos end
    if v.x ~= nil then return v end
    return nil
end

-- ---------------------------------------------------------------- compat hooks
local function hook(class, method, spots)
    local ok, err = pcall(function()
        Override(class, method, function(...)
            local a = table.pack(...)
            local wrapped, arg = a[a.n], a[a.n - 1]
            local pos = toPos(arg)
            if pos then
                for _, s in ipairs(spots) do
                    if near(pos, s) then return true end
                end
            end
            return wrapped(arg)
        end)
    end)
    print(("[H10CyberDen] %s.%s: %s"):format(class, method, ok and "hooked" or ("skipped (" .. tostring(err) .. ")")))
end

-- ---------------------------------------------------------------- ice tub trigger
local qs = function() return Game.GetQuestsSystem() end
local tub = { timer = 0, pendingUntil = 0, cooldownUntil = 0, clock = 0, lastState = 0 }

local function resetTub()
    local q = qs(); if not q then return end
    q:SetFactStr(F_START, 0); q:SetFactStr(F_SKIP, 0); q:SetFactStr(F_STATE, 0)
    tub.pendingUntil, tub.cooldownUntil, tub.lastState = 0, 0, 0
end

local function playerCanUseTub(player)
    local okV, veh = pcall(function() return Game.GetMountedVehicle(player) end)
    if okV and veh ~= nil then return false end
    local ws = Game.GetWorkspotSystem()
    if ws and ws:IsActorInWorkspot(player) then return false end
    return true
end

local function inTubRange(player)
    local p = player:GetWorldPosition()
    local dx, dy, dz = TUB_TRIGGER.x - p.x, TUB_TRIGGER.y - p.y, TUB_TRIGGER.z - p.z
    if dx * dx + dy * dy + dz * dz > TUB_TRIGGER.range * TUB_TRIGGER.range then return false end
    local f = player:GetWorldForward()
    local len = math.sqrt(dx * dx + dy * dy)
    if len < 0.05 then return true end
    local flen = math.sqrt(f.x * f.x + f.y * f.y)
    if flen < 0.001 then return true end
    local cos = (dx * f.x + dy * f.y) / (len * flen)
    return math.deg(math.acos(math.max(-1, math.min(1, cos)))) <= TUB_TRIGGER.angle
end

local function updateTub(dt)
    tub.clock = tub.clock + dt
    tub.timer = tub.timer + dt
    if tub.timer < 0.2 then return end
    tub.timer = 0

    local player = Game.GetPlayer(); local q = qs()
    if not player or not q then return end

    local state = q:GetFactStr(F_STATE)
    if state == 0 and tub.lastState ~= 0 then tub.cooldownUntil = tub.clock + 1.5 end
    tub.lastState = state

    if state == 0 then
        if tub.clock < tub.pendingUntil or tub.clock < tub.cooldownUntil then return end
        if inTubRange(player) and playerCanUseTub(player) then
            q:SetFactStr(F_SKIP, 0)
            q:SetFactStr(F_START, 1)
            tub.pendingUntil = tub.clock + 3
        end
    elseif state == 1 then
        tub.pendingUntil = 0
        if not inTubRange(player) then q:SetFactStr(F_SKIP, 1) end
    end
end

registerForEvent("onInit", function()
    -- Jacked In
    hook("JackedInSystem", "IsPlayerAtValidChair", { SPOTS.chair, SPOTS.tub })
    hook("JackedIn.IceTubs.IceTubChecker", "IsPlayerInIceTub", { SPOTS.tub })
    -- NC Courier Jobs
    hook("CourierJobs.CJ_RuntimeSystem", "IsNetrunnerChair", { SPOTS.chair, SPOTS.tub })

    Observe("PlayerPuppet", "OnGameAttached", function() resetTub() end)
end)

local reported = false
registerForEvent("onUpdate", function(dt)
    local ok, err = pcall(updateTub, dt)
    if not ok and not reported then reported = true; print("[H10CyberDen] ice tub error: " .. tostring(err)) end
end)
