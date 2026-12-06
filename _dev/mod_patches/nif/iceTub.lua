-- [jedi patch] Ice Tub interaction for Jedi's H10 apartment (cp77_wildstar_h10_apartment_mod).
-- Native Interactions only shows the prompt icon and tells us when the player walks up / walks away; the scene
-- itself comes from the apartment mod: quest phase jedi\h10\quest\h10_cyberden.questphase waits for the fact
-- jedi_h10_icetub_start, sets jedi_h10_icetub_state = 1 and starts jedi\h10\scenes\h10_ice_tub.scene, which
-- shows the "Immerse" choice, sets the state to 2 while it runs, exits on jedi_h10_icetub_skip and puts the
-- state back to 0 when it ends.
-- The tub's position is baked into that scene (_dev\h10_build\patch_scene.py in the mod repo), so moving the
-- workspot here does not move the animation: the scene has to be rebuilt from the new position.
local utils = require("modules/utils/utils")
local style = require("modules/ui/style")
local world = require("modules/utils/worldInteraction")
local workspot = require("modules/classes/interactions/workspot")

local FACT_START = "jedi_h10_icetub_start"
local FACT_STATE = "jedi_h10_icetub_state"
local FACT_SKIP = "jedi_h10_icetub_skip"
local START_TIMEOUT = 5 -- seconds without the quest phase answering = apartment mod not installed

---Class for the H10 ice tub interaction
---@class iceTub : workspot
---@field waitingSince number?
---@field sceneSeen boolean
---@field lockHeld boolean
local iceTub = setmetatable({}, { __index = workspot })

function iceTub:new(mod, project)
    ---@class iceTub
    local o = workspot.new(self, mod, project)

    o.interactionType = "Ice Tub (H10)"
    o.modulePath = "interactions/iceTub"
    o.scene = "jedi\\h10\\scenes\\h10_ice_tub.scene"
    o.skipFact = FACT_SKIP
    o.endEvent = "jedi_h10_icetub_end" -- unused, the scene ends through FACT_STATE
    o.startFactID = 0

    o.name = "Ice Tub"
    o.worldIcon = "ChoiceIcons.SitIcon"
    o.worldIconRange = 5
    o.interactionAngle = 60
    o.interactionRange = 1.4
    o.editorIcon = IconGlyphs.BathtubOutline or IconGlyphs.Sofa

    o.needsUpdate = true
    o.waitingSince = nil
    o.sceneSeen = false
    o.lockHeld = false

    setmetatable(o, { __index = self })
    return o
end

local function getFact(name)
    return Game.GetQuestsSystem():GetFactStr(name)
end

local function setFact(name, value)
    Game.GetQuestsSystem():SetFactStr(name, value)
end

function iceTub:releaseLock()
    if self.lockHeld then
        self.lockHeld = false
        utils.removeSaveLock()
    end
end

function iceTub:finish()
    self.sceneRunning = false
    self.waitingSince = nil
    self.sceneSeen = false
    self:releaseLock()
end

---Player walked up: start the apartment mod's scene (it shows the Immerse choice)
function iceTub:start()
    if self.sceneRunning then return end
    if getFact(FACT_STATE) ~= 0 then return end -- previous run still shutting down

    self.sceneRunning = true
    self.sceneSeen = false
    self.waitingSince = os.time()

    setFact(FACT_SKIP, 0)
    setFact(FACT_START, 1)
end

---Player walked away: let the scene leave on its own
function iceTub:stop()
    self.workspotPositionPending = false
    self.workspotRotationPending = false

    if not self.sceneRunning then return end
    setFact(FACT_SKIP, 1)
end

function iceTub:onUpdate()
    if not self.sceneRunning then return end

    local state = getFact(FACT_STATE)
    if state > 0 then
        if not self.sceneSeen then
            self.sceneSeen = true
            self.waitingSince = nil
            if not self.lockHeld then
                self.lockHeld = true
                utils.addSaveLock()
            end
        end
        return
    end

    if self.sceneSeen then
        -- scene ended and reset the state
        self:finish()
        world.forceIcons()
    elseif self.waitingSince and os.time() - self.waitingSince > START_TIMEOUT then
        print("[NIF] Ice Tub: the apartment mod's quest phase did not answer (is cp77_wildstar_h10_apartment_mod installed?)")
        setFact(FACT_START, 0)
        self:finish()
    end
end

function iceTub:sessionStart()
    workspot.sessionStart(self)
    self:finish()
    setFact(FACT_START, 0)
    setFact(FACT_STATE, 0)
    setFact(FACT_SKIP, 0)
end

function iceTub:sessionEnd()
    self:finish()
end

function iceTub:remove()
    self:releaseLock()
    workspot.remove(self)
end

function iceTub:draw()
    workspot.draw(self, "after the scene is rebuilt from it")

    style.sectionHeaderStart("ICE TUB")
    style.mutedText("Scene: jedi\\h10\\scenes\\h10_ice_tub.scene (apartment mod)")
    style.mutedText("The animation position is baked into that scene.")
    style.tooltip("Moving the workspot here only moves the editor arrow. Rebuild the scene with\n_dev\\h10_build\\patch_scene.py (mod repo) using this position and yaw to move the animation.")
    style.sectionHeaderEnd()
end

return iceTub
