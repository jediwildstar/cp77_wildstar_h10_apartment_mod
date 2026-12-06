#!/usr/bin/env python3
"""Re-applies Jedi's local patches to three third-party CET mods (7 files) after a (re)install or update.

  python3 apply_mod_patches.py "<game>/bin/x64/plugins/cyber_engine_tweaks/mods"

Red Hot Tools (World Inspector, RedHotTools/modules/world/main.lua):
  - main window resizable + scrollable, size remembered between sessions (userState.mainWindowWidth/Height;
    the on-screen overlay shares the window, so the size is restored again after it)
  - Scan and Watch lists fill the window height
World Builder / entSpawner (entSpawner/modules/utils/interop/rhtPlugin.lua):
  - one World Inspector button per replacer mode ([WB] Clone / Replace / Replace & Hide / Clone & Replace)
    instead of one button for the mode picked in the settings (the settings mode still drives the hotkey)
  - Replace & Hide also switches off the visual components of an entity node (ToggleNodeVisibility only hides
    the node itself)
  - new mode Clone & Replace: full copy (entities/devices keep the original's appearance and device class,
    the plain clone only takes the template) + original added to Removal Editor + hidden immediately
  - collision nodes (worldCollisionNode / worldCookedCollisionNode) get [WB] Clone (box) and [WB] Replace (box):
    the copy is a World Builder box collider (preset World Static) fitted to the targeted actor's (or shape's)
    bounding box; no hide (collision isn't drawn); on a cooked collision node the Replace label says that
    Removal Editor removes the whole node (all its actors)
  - Replacer hotkeys in CET Bindings (group entSpawner): run the selected mode / cycle the mode / one per mode,
    acting on the Red Hot Tools World Inspector target; registered at the root of entSpawner/init.lua
  - "Default group" in the addon settings: an existing group that receives every copy (all four modes, buttons
    and hotkeys), sorted into one subgroup per kind (_meshes, _collisions, _devices, _entities, _particles,
    _decals, _lights, _probes, _audio, _ai_spots, _markers, _occluders, _areas, _other), created when missing;
    saved as settings.rhtAddonReplaceGroup (group path, "" = Spawn New target group, no sorting)
  - "Copies arrive hidden" (settings.rhtAddonCopiesHidden, default on): each copy is hidden right after its
    first spawn has placed it; collision copies are always hidden and arrive with their visualizer off
  - copies are named after the original's asset file (mesh / template / material / effect / workspot, no folder
    or extension, e.g. "military_case_c") instead of "Static Mesh (Clone)"; lights, occluders without a mesh and
    collisions get "<kind>_<sector>_<node index>" (collisions add "_a<actor>" on multi-actor nodes), or the
    node's debug name when it has one
World Builder project autoload (entSpawner/modules/ui/savedUI.lua + entSpawner/init.lua):
  - pin button on each project row in the Saved tab: autoload that project (settings.jediAutoloadProject) when
    World Builder starts in game (game start / save loaded / Reload all mods), once per mod load and only if
    the Spawned tab is empty; turning it on also turns on "Despawn everything on Reload all mods"
World Builder Asset Browser (entSpawner/modules/ui/spawnUI.lua):
  - "Copy path" in the right-click menu of Spawn New > Asset Browser rows (the Favorites tab already has it)
(Native Interactions is no longer patched: the ice tub runs from the apartment mod's own CET mod H10CyberDen,
shipped in source/resources. The old nif/iceTub.lua next to this script is unused.)
Removal Editor (removalEditor/init.lua):
  - "Uninstall & Reload" next to "Install & Reload": CET's io sandbox can't delete the installed copy in
    archive/pc/mod, so an empty preset with the same name is written to removalEditor/uninstall/ and
    hot-installed over it, then the last checkpoint is reloaded (same as Install & Reload)
  - "Select on start" checkbox per preset (removalEditor/data/settings.json): that preset is selected for
    editing at game start / Reload all mods, so World Builder's Replace buttons can add removals right away
  - rolling backups: before every save of a preset (also the saves World Builder's Replace buttons make), the
    preset as it was is copied to removalEditor/backups/<preset>__<step>_<date>.json, last 20 kept per preset
    (saves within 2 s count as one step); "Backups (N)" list per preset with Restore (the current state is
    backed up first, so a restore can be undone); Delete backs the preset up first
  - creates the removalEditor/uninstall/ and removalEditor/backups/ folders (CET can't create folders)
Each edit asserts its anchor text exists exactly once, so a mod update that changed the code fails loudly
instead of patching the wrong place. Writes the files in place, keeping their line endings. A file that
already carries "[jedi patch]" is skipped (restore the mod's original file first to re-patch it).
"""
import os
import sys


def edit(path, edits):
    raw = open(path, 'rb').read().decode('utf-8')
    crlf = '\r\n' in raw
    s = raw.replace('\r\n', '\n')
    if '[jedi patch]' in s:
        print(f'{path}: already patched, skipped'); return
    for old, new in edits:
        n = s.count(old)
        if n != 1:
            raise SystemExit(f'{path}: anchor found {n}x (mod changed?):\n{old[:200]}')
        s = s.replace(old, new)
    open(path, 'wb').write((s.replace('\n', '\r\n') if crlf else s).encode('utf-8'))
    print(f'{path}: patched ({len(edits)} edits)')


RHT = [
("    syncObserverPositionWithPlayer = { type = 'boolean', default = true },\n}",
 "    syncObserverPositionWithPlayer = { type = 'boolean', default = true },\n"
 "    mainWindowWidth = { type = 'number', default = 0 },  -- [jedi patch] remembered main window size\n"
 "    mainWindowHeight = { type = 'number', default = 0 },\n}"),
("""        viewStyle.mainWindowFlags = ImGuiWindowFlags.NoResize
            + ImGuiWindowFlags.NoScrollbar + ImGuiWindowFlags.NoScrollWithMouse
""", """        viewStyle.mainWindowFlags = ImGuiWindowFlags.None  -- [jedi patch] was NoResize + NoScrollbar + NoScrollWithMouse
"""),
("""                local visibleRows = MathEx.Clamp(#scanner.filtered, 14, 18)
                ImGui.BeginChildFrame(1, 0, visibleRows * ImGui.GetFrameHeightWithSpacing())
""", """                local visibleRows = MathEx.Clamp(#scanner.filtered, 14, 18)
                local _, availHeight = ImGui.GetContentRegionAvail()  -- [jedi patch] list fills the window
                ImGui.BeginChildFrame(1, 0, math.max(availHeight, 6 * ImGui.GetFrameHeightWithSpacing()))
"""),
("""        local visibleRows = MathEx.Clamp(watcher.numTargets, 14, 18)
        ImGui.BeginChildFrame(1, 0, visibleRows * ImGui.GetFrameHeightWithSpacing())
""", """        local visibleRows = MathEx.Clamp(watcher.numTargets, 14, 18)
        local _, availHeight = ImGui.GetContentRegionAvail()  -- [jedi patch] list fills the window
        ImGui.BeginChildFrame(1, 0, math.max(availHeight, 6 * ImGui.GetFrameHeightWithSpacing()))
"""),
("""local function pushWindowStyle()
    local windowX, windowY, condition
""", """local function pushWindowStyle(isMainWindow)
    local windowX, windowY, condition
"""),
("""    ImGui.SetNextWindowPos(windowX, windowY, condition)
    ImGui.SetNextWindowSize(viewStyle.windowFullWidth, viewStyle.windowHeight)
    ImGui.PushStyleVar(ImGuiStyleVar.WindowPadding, viewStyle.windowPaddingX, viewStyle.windowPaddingY)
end
""", """    ImGui.SetNextWindowPos(windowX, windowY, condition)
    if isMainWindow then
        -- [jedi patch] resizable main window: at least the normal width, at most the screen; restore the size
        -- the user left it at (the on-screen overlay shares this window and resets it, so restore after that too)
        local screenW, screenH = GetDisplayResolution()
        ImGui.SetNextWindowSizeConstraints(viewStyle.windowFullWidth, 200, screenW, screenH)
        if viewState.mainSizeRestored ~= true then
            if (userState.mainWindowWidth or 0) > 0 and (userState.mainWindowHeight or 0) > 0 then
                ImGui.SetNextWindowSize(userState.mainWindowWidth, userState.mainWindowHeight, ImGuiCond.Always)
            else
                ImGui.SetNextWindowSize(viewStyle.windowFullWidth, 600, ImGuiCond.Always)
            end
            viewState.mainSizeRestored = true
        end
    else
        ImGui.SetNextWindowSize(viewStyle.windowFullWidth, viewStyle.windowHeight)
    end
    ImGui.PushStyleVar(ImGuiStyleVar.WindowPadding, viewStyle.windowPaddingX, viewStyle.windowPaddingY)
end
"""),
("""local function drawOnScreenWindow()
    pushWindowStyle()
""", """local function drawOnScreenWindow()
    viewState.mainSizeRestored = false  -- [jedi patch] the overlay resizes the shared window
    pushWindowStyle()
"""),
("""local function drawMainWindow()
    pushWindowStyle()

    viewState.isWindowOpen = ImGuiEx.Begin('World Inspector##RHT:WorldTools', app.canCloseTools(), viewStyle.mainWindowFlags)
    viewState.isWindowExpanded = not ImGui.IsWindowCollapsed()
""", """local function drawMainWindow()
    pushWindowStyle(true)

    viewState.isWindowOpen = ImGuiEx.Begin('World Inspector##RHT:WorldTools', app.canCloseTools(), viewStyle.mainWindowFlags)
    viewState.isWindowExpanded = not ImGui.IsWindowCollapsed()

    -- [jedi patch] remember the size once the user lets go of the mouse
    if viewState.isWindowOpen and viewState.isWindowExpanded and not ImGui.IsMouseDown(0) then
        local width, height = ImGui.GetWindowSize()
        if math.abs(width - (userState.mainWindowWidth or 0)) > 0.5 or math.abs(height - (userState.mainWindowHeight or 0)) > 0.5 then
            userState.mainWindowWidth = width
            userState.mainWindowHeight = height
            saveUserState()
        end
    end
"""),
]


WB = [
("""local TYPE_MAP = {
""", """-- [jedi patch] collision nodes clone as a box collider around the targeted actor (or shape, with Red Hot
-- Tools' "Shape" collision granularity): RHT reports its local bounding box plus position/orientation
local COLLISION_WORLD_STATIC_PRESET = 33 -- "World Static" in colliderBase's preset list

local function readCollisionBoxData(node)
    local box = node and node.boundingBox
    if not box then
        return nil
    end

    local ok, half = pcall(function()
        return {
            x = math.max(math.abs(box.Max.x - box.Min.x) / 2, 0.005),
            y = math.max(math.abs(box.Max.y - box.Min.y) / 2, 0.005),
            z = math.max(math.abs(box.Max.z - box.Min.z) / 2, 0.005)
        }
    end)
    if not ok or not half then
        return nil
    end

    return { shape = 0, extents = half, preset = COLLISION_WORLD_STATIC_PRESET, previewed = false }
end

local function getCollisionBoxTransform(node)
    local position = node.position or node.nodePosition
    local orientation = node.orientation or node.nodeOrientation
    local box = node.boundingBox
    if not position or not orientation or not box then
        return position, orientation
    end

    local ok, center = pcall(function()
        local offset = orientation:Transform(Vector4.new(
            (box.Min.x + box.Max.x) / 2,
            (box.Min.y + box.Max.y) / 2,
            (box.Min.z + box.Max.z) / 2,
            0
        ))
        return Vector4.new(position.x + offset.x, position.y + offset.y, position.z + offset.z, 1)
    end)

    return ok and center or position, orientation
end

local TYPE_MAP = {
"""),
("""        replacer = true
    }
}

local TYPE_PRIORITY = {""", """        replacer = true
    },
    -- [jedi patch] collision (no hide: collision isn't drawn, and RHT doesn't toggle it either)
    ["worldCollisionNode"] = {
        dataRetrieval = readCollisionBoxData,
        category = "Collision",
        sub = "Collision Shape",
        replacer = true,
        collision = true
    },
    ["worldCookedCollisionNode"] = {
        dataRetrieval = readCollisionBoxData,
        category = "Collision",
        sub = "Collision Shape",
        replacer = true,
        collision = true
    }
}

local TYPE_PRIORITY = {"""),
("""local REPLACER_MODE_LABELS = {
    clone = "Clone",
    replace = "Replace",
    replace_hide = "Replace & Hide"
}

local VALID_REPLACER_MODES = {
    clone = true,
    replace = true,
    replace_hide = true
}
""", """local REPLACER_MODE_LABELS = {
    clone = "Clone",
    replace = "Replace",
    replace_hide = "Replace & Hide",
    clone_replace = "Clone & Replace"  -- [jedi patch] full clone + removal + hide
}

local VALID_REPLACER_MODES = {
    clone = true,
    replace = true,
    replace_hide = true,
    clone_replace = true
}

-- [jedi patch] every mode gets its own World Inspector button (the settings mode only drives the hotkey)
local REPLACER_BUTTON_ORDER = { "clone", "replace", "replace_hide", "clone_replace" }
"""),
("""local function isReplacementMode(mode)
    return mode == "replace" or mode == "replace_hide"
end
""", """local function isReplacementMode(mode)
    return mode == "replace" or mode == "replace_hide" or mode == "clone_replace"  -- [jedi patch]
end
"""),
("""local function spawnClone(node, definition)
""", """-- [jedi patch] index of a group path in Spawn New's target group list (nil when the group isn't there)
local function findContainerIndex(path)
    if type(path) ~= "string" or path == "" or not rht.spawnUI or not rht.spawnUI.spawnedUI then
        return nil
    end

    local spawnedUI = rht.spawnUI.spawnedUI
    if spawnedUI.ensureCache then
        spawnedUI.ensureCache()
    end

    for index, group in ipairs(spawnedUI.containerPaths or {}) do
        if group.path == path then
            return index
        end
    end

    return nil
end

-- [jedi patch] copies are sorted into one subgroup per kind inside the default group
local TYPE_GROUP_BY_SUB = {
    ["Device"] = "_devices",
    ["Decals"] = "_decals",
    ["Particles"] = "_particles",
    ["Effects"] = "_particles",
    ["Static Audio Emitter"] = "_audio",
    ["Static Light"] = "_lights",
    ["Reflection Probe"] = "_probes",
    ["AI Spot"] = "_ai_spots",
    ["Static Marker"] = "_markers",
    ["Occluder"] = "_occluders"
}
local TYPE_GROUP_BY_CATEGORY = {
    ["Mesh"] = "_meshes",
    ["Collision"] = "_collisions",
    ["Entity"] = "_entities",
    ["Area"] = "_areas"
}

local function getTypeGroupName(definition)
    if not definition then
        return "_other"
    end
    return TYPE_GROUP_BY_SUB[definition.sub] or TYPE_GROUP_BY_CATEGORY[definition.category] or "_other"
end

---Index of an element in Spawn New's target group list (rebuilds the cache first)
local function findContainerIndexByRef(ref)
    local spawnedUI = rht.spawnUI and rht.spawnUI.spawnedUI or nil
    if not ref or not spawnedUI then
        return nil
    end

    spawnedUI.cacheDirty = true
    if spawnedUI.ensureCache then
        spawnedUI.ensureCache()
    end

    for index, group in ipairs(spawnedUI.containerPaths or {}) do
        if group.ref == ref then
            return index
        end
    end

    return nil
end

---The `name` subgroup of `parent`, created (and recorded for undo) when it isn't there yet
local function getOrCreateTypeGroup(parent, name)
    for _, child in ipairs(parent.childs or {}) do
        if child.expandable and child.name == name then
            return child
        end
    end

    local ok, group = pcall(function()
        local new = require("modules/classes/editor/positionableGroup"):new(rht.spawnUI.spawnedUI)
        new.name = name
        new:setParent(parent)
        history.addAction(history.getInsert({ new }))
        return new
    end)
    if not ok then
        log("Could not create group " .. tostring(name) .. ": " .. tostring(group))
        return nil
    end

    log("Created group " .. tostring(name) .. " for copies.")
    return group
end

-- [jedi patch] copies are named after the original's asset (mesh / template / material / effect / workspot file
-- name, no folder or extension, e.g. "military_case_c") instead of "Static Mesh (Clone)". Assets without a file
-- (lights, occluders, collisions) get "<kind>_<sector>_<node index>" (collisions add "_a<actor>" when the node
-- holds several actors), after the node's own debug name if it has one.
local CLONE_NAME_SKIP = { ["base\\\\spawner\\\\empty_entity.ent"] = true }

local function assetFileName(path)
    if type(path) ~= "string" or path == "" or path == "None" or path == "0" then
        return nil
    end
    if CLONE_NAME_SKIP[path:lower():gsub("/", "\\\\")] then
        return nil
    end
    if not path:find("[/\\\\]") then
        return path -- record IDs, sound events: already a name
    end
    local file = path:match("([^/\\\\]+)$") or path
    file = file:gsub("%.[^%.]+$", "")
    return file ~= "" and file or nil
end

local function getCloneName(node, cloneDefinition, data)
    node = node or {}
    if not cloneDefinition.collision then
        local name = assetFileName(type(data) == "table" and data.spawnData or data)
        if name then
            return name
        end
        for _, key in ipairs({ "meshPath", "templatePath", "effectPath", "materialPath", "particlePath" }) do
            name = assetFileName(type(node[key]) == "string" and node[key] or nil)
            if name then
                return name
            end
        end
    end

    local debugName = type(node.debugName) == "string" and node.debugName or ""
    if debugName ~= "" and debugName ~= "None" then
        return assetFileName(debugName) or debugName
    end

    local kind = cloneDefinition.collision and "collision"
        or tostring(cloneDefinition.sub or "node"):lower():gsub("[^%w]+", "_")
    local name = kind
    local sector = type(node.sectorPath) == "string" and node.sectorPath:match("([^/\\\\]+)$") or nil
    if sector then
        name = name .. "_" .. sector:gsub("%.streamingsector$", "")
    end
    if node.instanceIndex ~= nil then
        name = name .. "_" .. tostring(node.instanceIndex)
    end
    local actorIndex, actorCount = tonumber(node.actorIndex), tonumber(node.actorCount)
    if cloneDefinition.collision and actorIndex and actorIndex >= 0 and actorCount and actorCount > 1 then
        name = name .. "_a" .. tostring(actorIndex)
    end
    return name
end

local function spawnClone(node, definition, options)
"""),
("""    local scale = node and (getInstanceScale(node, hasResolvedActor and actorIndex or nil)
        or node.nodeScale or Vector4.new(1, 1, 1, 1)) or nil
""", """    local scale = node and (getInstanceScale(node, hasResolvedActor and actorIndex or nil)
        or node.nodeScale or Vector4.new(1, 1, 1, 1)) or nil

    -- [jedi patch] a collision copy sits at the centre of the actor's box; its size lives in the extents,
    -- so the node scale must not be applied to it
    if cloneDefinition.collision then
        position, rotation = getCollisionBoxTransform(node)
        scale = nil
    end
"""),
("""    if clone.setBaseTransform then
        clone:setBaseTransform(gameUtils.toEulerAnglesSafe(rotation), toScaleVector(scale), "original node")""",
 """    if clone.setBaseTransform and not cloneDefinition.collision then  -- [jedi patch] colliders: no node scale
        clone:setBaseTransform(gameUtils.toEulerAnglesSafe(rotation), toScaleVector(scale), "original node")"""),
("""    local clone = rht.spawnUI.spawnNew(entry, rht.spawnUI.resolveEntryClass(activeList, entry), false)
    if not clone then
        return nil
    end
""", """    -- [jedi patch] Clone & Replace: a full copy of an entity/device keeps the original's appearance and device
    -- class (the plain clone only takes the template, so it spawns with the default appearance)
    options = options or {}
    if options.full and type(entry.data) == "table" and cloneDefinition.category == "Entity" then
        local app = type(node.appearanceName) == "string" and node.appearanceName or ""
        if app ~= "" and app ~= "None" then
            entry.data.app = app
        end

        local deviceClass = type(node.deviceClass) == "string" and node.deviceClass or ""
        if deviceClass ~= "" and deviceClass ~= "None" then
            entry.data.deviceClassName = deviceClass
        end
    end

    -- [jedi patch] name the copy after the original asset (see getCloneName)
    local cloneName = getCloneName(node, cloneDefinition, entry.data)
    if cloneName and cloneName ~= "" then
        entry.name = cloneName
        entry.fileName = cloneName
    end

    -- [jedi patch] copies go into the default group from the addon settings (when it exists in the project),
    -- inside a subgroup for their kind (_meshes, _collisions, _devices ...), created when missing. Spawn New's
    -- target group is switched to it for this one spawn and switched back after.
    local spawnedUI = rht.spawnUI.spawnedUI
    local replaceGroupIndex = findContainerIndex(options.groupPath)
    local previousTargetRef = nil
    if replaceGroupIndex then
        local previous = rht.spawnUI.selectedGroup or 0
        previousTargetRef = previous ~= 0 and spawnedUI.containerPaths[previous] and spawnedUI.containerPaths[previous].ref or nil

        local baseGroup = spawnedUI.containerPaths[replaceGroupIndex].ref
        local typeGroup = baseGroup and getOrCreateTypeGroup(baseGroup, getTypeGroupName(cloneDefinition)) or nil
        replaceGroupIndex = (typeGroup and findContainerIndexByRef(typeGroup)) or findContainerIndexByRef(baseGroup) or replaceGroupIndex
        rht.spawnUI.selectedGroup = replaceGroupIndex
    end

    local spawned, clone = pcall(rht.spawnUI.spawnNew, entry, rht.spawnUI.resolveEntryClass(activeList, entry), false)

    if replaceGroupIndex then
        local restored = 0
        if previousTargetRef then
            if spawnedUI.ensureCache then
                spawnedUI.ensureCache()
            end
            for index, group in ipairs(spawnedUI.containerPaths or {}) do
                if group.ref == previousTargetRef then
                    restored = index
                    break
                end
            end
        end
        rht.spawnUI.selectedGroup = restored
    end

    if not spawned then
        log("Clone spawn failed: " .. tostring(clone))
        return nil
    end

    if not clone then
        return nil
    end

    -- [jedi patch] collision copies arrive with their visualizer off (Spawn New's per-type default could have
    -- turned it back on), before the entity is assembled where possible
    if cloneDefinition.collision and clone.spawnable then
        clone.spawnable.previewed = false
        pcall(function()
            if clone.spawnable.setPreview and clone.spawnable:getEntity() then
                clone.spawnable:setPreview(false)
            end
        end)
    end

    -- [jedi patch] copies arrive hidden (setting; collision copies always): hidden only after their first spawn has
    -- placed and refreshed them, so unhiding later doesn't replay the original transform over the user's edits
    local hideRequested = options.hidden == true or cloneDefinition.collision == true
    local function hideCopy(delay)
        if not hideRequested then
            return
        end
        hideRequested = false
        Cron.After(delay, function()
            if clone and clone.parent and clone.visible ~= false and clone.setVisible then
                clone:setVisible(false, true)
            end
        end)
    end
"""),
("""                    clone.spawnable:respawn()
                end)
            end
        end
""", """                    clone.spawnable:respawn()
                end)
            end

            hideCopy(0.25)  -- [jedi patch]
        end
"""),
("""    else
        Cron.After(0.1, applyCloneTransform)
    end
""", """    else
        Cron.After(0.1, applyCloneTransform)
        hideCopy(0.2)  -- [jedi patch]
    end
"""),
("""function rht.executeReplacer(node)
    if not node then
        return
    end

    local definition = getDefinition(node)
    if not definition or not definition.replacer then
        return
    end

    local mode = select(1, rht.getEffectiveReplacerMode())
""", """function rht.executeReplacer(node, modeOverride)
    if not node then
        return
    end

    local definition = getDefinition(node)
    if not definition or not definition.replacer then
        return
    end

    -- [jedi patch] buttons pass their own mode; the hotkey uses the mode chosen in the settings
    local mode = modeOverride and sanitizeReplacerMode(modeOverride) or select(1, rht.getEffectiveReplacerMode())
"""),
("""    local clone = spawnClone(node, definition)
    if not clone then
        return
    end
""", """    -- [jedi patch] Clone & Replace makes a full copy; every copy goes to the default group (sorted by kind) and
    -- arrives hidden unless that's switched off in the addon settings
    local clone = spawnClone(node, definition, {
        full = mode == "clone_replace",
        groupPath = settings.rhtAddonReplaceGroup,
        hidden = settings.rhtAddonCopiesHidden ~= false
    })
    if not clone then
        return
    end
"""),
("""    if mode == "replace_hide" then
        local inspector = Game.GetWorldInspector()
        if inspector and node.nodeInstance then
            inspector:ToggleNodeVisibility(node.nodeInstance)
        else
            log("Replace-hide warning: nodeInstance not available on inspector target.")
        end
    end
end
""", """    if (mode == "replace_hide" or mode == "clone_replace") and not definition.collision then  -- [jedi patch] Clone & Replace hides too; collision isn't drawn
        local inspector = Game.GetWorldInspector()
        if inspector and node.nodeInstance then
            inspector:ToggleNodeVisibility(node.nodeInstance)
        else
            log("Replace-hide warning: nodeInstance not available on inspector target.")
        end

        -- [jedi patch] ToggleNodeVisibility only hides the node itself: an entity node keeps drawing its
        -- entity, so switch the entity's visual components off too
        local ent = node.entity
        if ent and IsDefined(ent) then
            local hidden = 0
            pcall(function()
                for _, component in pairs(ent:GetComponents()) do
                    if component:IsA("entIVisualComponent") then
                        component:Toggle(false)
                        hidden = hidden + 1
                    end
                end
            end)
            log(string.format("Replace-hide: switched off %d visual component(s) on the original entity.", hidden))
        end
    end

    return true  -- [jedi patch] lets the Replacer hotkeys report success
end
"""),
("""    local definition = getDefinition(node)
    if definition and definition.replacer then
        local mode = select(1, rht.getEffectiveReplacerMode())
        table.insert(actions, {
            type = "button",
            label = "[WB] Replacer: " .. rht.getModeLabel(mode),
            callback = function()
                rht.executeReplacer(node)
            end
        })
    end
""", """    local definition = getDefinition(node)
    if definition and definition.replacer then
        -- [jedi patch] one button per replacer mode; collision gets Clone + Replace only (the hide variants would
        -- do the same thing, and Clone & Replace has nothing more to copy), labelled as box copies
        local modes = definition.collision and { "clone", "replace" } or REPLACER_BUTTON_ORDER
        for _, buttonMode in ipairs(modes) do
            local label = "[WB] " .. rht.getModeLabel(buttonMode)
            if definition.collision then
                local actors = tonumber(node.actorCount) or 0
                if isReplacementMode(buttonMode) and node.nodeType == "worldCookedCollisionNode" and actors > 1 then
                    -- Removal Editor can only drop single actors of a worldCollisionNode; a cooked one goes whole
                    label = label .. string.format(" (box; removes all %d actors)", actors)
                else
                    label = label .. " (box)"
                end
            end
            table.insert(actions, {
                type = "button",
                label = label,
                callback = function()
                    rht.executeReplacer(node, buttonMode)
                end
            })
        end
    end
"""),
("""function rht.drawSettings()
    normalizeSettings()
""", """-- [jedi patch] Replacer hotkeys (registered in entSpawner's init.lua so they show in CET Bindings); they act on
-- Red Hot Tools' World Inspector target. Feedback: a toast with the CET overlay open, a HUD message otherwise.
local function replacerNotice(text)
    log(text)
    local overlayOpen = rht.spawner and rht.spawner.runtimeData and rht.spawner.runtimeData.cetOpen
    if overlayOpen then
        pcall(function()
            ImGui.ShowToast(ImGui.Toast.new(ImGui.ToastType.Info, 2500, text))
        end)
    else
        pcall(function()
            local player = GetPlayer()
            if player then
                player:SetWarningMessage(text)
            end
        end)
    end
end

---@param mode string? replacer mode; nil = the mode picked in the settings
function rht.runReplacerHotkey(mode)
    local label = rht.getModeLabel(mode or select(1, rht.getEffectiveReplacerMode()))

    if not rht.spawnUI then
        replacerNotice("Replacer: World Builder isn't ready yet")
        return
    end

    local redHotTools = GetMod("RedHotTools")
    local node = nil
    if redHotTools and type(redHotTools.GetWorldInspectorTarget) == "function" then
        node = redHotTools.GetWorldInspectorTarget()
    end
    if not node then
        replacerNotice("Replacer: nothing targeted (turn on the Red Hot Tools World Inspector)")
        return
    end

    local definition = getDefinition(node)
    if not isWorldNode(node) or not definition or not definition.replacer then
        replacerNotice("Replacer: " .. tostring(node.nodeType or "this target") .. " can't be cloned")
        return
    end

    local ok, result = pcall(rht.executeReplacer, node, mode)
    if ok and result then
        replacerNotice("Replacer: " .. label .. " done")
    else
        if not ok then
            log("Replacer hotkey failed: " .. tostring(result))
        end
        replacerNotice("Replacer: " .. label .. " failed (see the World Builder log)")
    end
end

function rht.cycleReplacerMode()
    local current = select(1, rht.getEffectiveReplacerMode())
    local nextMode = REPLACER_BUTTON_ORDER[1]
    for index, mode in ipairs(REPLACER_BUTTON_ORDER) do
        if mode == current then
            nextMode = REPLACER_BUTTON_ORDER[index % #REPLACER_BUTTON_ORDER + 1]
            break
        end
    end

    settings.rhtAddonReplacerMode = nextMode
    settings.save()
    replacerNotice("Replacer mode: " .. rht.getModeLabel(nextMode))
end

-- [jedi patch] combo for the group that receives every replacement (settings.rhtAddonReplaceGroup)
local function drawReplaceGroupSelector()
    local spawnedUI = rht.spawnUI and rht.spawnUI.spawnedUI or nil
    if spawnedUI and spawnedUI.ensureCache then
        spawnedUI.ensureCache()
    end

    local labels = { "Spawn New target group" }
    local paths = { "" }
    for _, group in ipairs(spawnedUI and spawnedUI.containerPaths or {}) do
        table.insert(labels, group.path)
        table.insert(paths, group.path)
    end

    local current = type(settings.rhtAddonReplaceGroup) == "string" and settings.rhtAddonReplaceGroup or ""
    local index = 0
    for i, path in ipairs(paths) do
        if path == current then
            index = i - 1
            break
        end
    end

    local missing = current ~= "" and index == 0
    if missing then
        table.insert(labels, current .. " (not in this project)")
        table.insert(paths, current)
        index = #labels - 1
    end

    ImGui.PushItemWidth(250 * style.viewSize)
    local newIndex = ImGui.Combo("##rhtAddonReplaceGroup", index, labels, #labels)
    ImGui.PopItemWidth()
    style.tooltip("Existing group that receives every copy (all replacer buttons and hotkeys), sorted into\\n_meshes, _collisions, _devices, _entities, _particles, _decals, _lights ... subgroups created as needed.")

    local picked = paths[(newIndex or index) + 1]
    if picked ~= nil and picked ~= current then
        settings.rhtAddonReplaceGroup = picked
        settings.save()
    end

    if missing then
        style.styledTextWrapped("That group isn't loaded right now: copies go to the Spawn New target group until it is.", style.warnColor)
    end

    local hidden = settings.rhtAddonCopiesHidden ~= false
    local newHidden, toggled = ImGui.Checkbox("Copies arrive hidden##rhtAddonCopiesHidden", hidden)
    style.tooltip("Every copy is hidden right after it's placed (the original is usually still there until the removal list is installed).")
    if toggled and newHidden ~= hidden then
        settings.rhtAddonCopiesHidden = newHidden
        settings.save()
    end
end

function rht.drawSettings()
    normalizeSettings()
"""),
("""    style.sectionHeaderStart("Replacer mode", "Defines the behavior of the Replacer action in Red Hot Tools World Inspector.\\n - Clone: Spawns a copy only.\\n - Replace: Spawns a copy and adds the original to Removal Editor.\\n - Replace & Hide: Spawns a copy, adds the original to Removal Editor, and hides the original immediately.")""",
 """    style.sectionHeaderStart("Replacer mode", "Defines the behavior of the Replacer hotkey (World Inspector shows one button per mode).\\n - Clone: Spawns a copy only.\\n - Replace: Spawns a copy and adds the original to Removal Editor.\\n - Replace & Hide: Spawns a copy, adds the original to Removal Editor, and hides the original immediately.\\n - Clone & Replace: Spawns a full copy (entities and devices keep their appearance and device class), adds the original to Removal Editor, and hides the original immediately.")  -- [jedi patch]"""),
("""    ImGui.Dummy(0, 8 * style.viewSize)
    style.sectionHeaderStart("Mesh target type", "Defines how meshes are cloned.")
""", """    -- [jedi patch] Clone & Replace: full clone + removal + hide
    if ImGui.RadioButton("Clone & Replace", mode == "clone_replace") then
        settings.rhtAddonReplacerMode = "clone_replace"
        settings.save()
        mode = "clone_replace"
    end
    style.tooltip("Spawn a full copy (entities and devices keep their appearance and device class), add the original to Removal Editor, and hide the original immediately.")
    if not hasRemovalPreset then
        ImGui.SameLine()
        style.styledText(IconGlyphs.AlertOutline, style.warnColor)
        style.tooltip("No active Removal Editor preset: nodes won't be added to removal list.")
    end

    style.mutedText("Hotkeys: CET Bindings > entSpawner > Replacer")  -- [jedi patch]
    style.tooltip("Run the selected mode, cycle the mode, or run one mode directly on the Red Hot Tools World Inspector target.")

    -- [jedi patch] group that receives every replacement
    ImGui.Dummy(0, 8 * style.viewSize)
    style.sectionHeaderStart("Default group", "Existing group that receives every copy (all replacer buttons and hotkeys), sorted into\\n_meshes, _collisions, _devices, _entities, _particles, _decals, _lights ... subgroups created as needed.")
    drawReplaceGroupSelector()

    ImGui.Dummy(0, 8 * style.viewSize)
    style.sectionHeaderStart("Mesh target type", "Defines how meshes are cloned.")
"""),
]

ES_INIT = [
("""        self.runtimeData.inGame = not self.GameUI.IsDetached()

        if self.runtimeData.inGame then
            preview.addHUD()
        end
""", """        self.runtimeData.inGame = not self.GameUI.IsDetached()

        if self.runtimeData.inGame then
            preview.addHUD()
            -- [jedi patch] Reload all mods while in game: load the autoload project
            Cron.After(2, function() self.baseUI.savedUI.jediAutoload(self) end)
        end
"""),
("""            setRootVisible(true)
            preview.addHUD()
        end)""", """            setRootVisible(true)
            preview.addHUD()
            -- [jedi patch] game start / save loaded: load the autoload project (once per mod load)
            Cron.After(2, function() self.baseUI.savedUI.jediAutoload(self) end)
        end)"""),
("""
return spawner:new()""", """
-- [jedi patch] Replacer hotkeys (CET wants hotkeys registered at the root of init.lua); they act on the Red Hot
-- Tools World Inspector target, see rht.runReplacerHotkey / rht.cycleReplacerMode in rhtPlugin.lua
registerHotkey("rhtReplacerRun", "Replacer: run selected mode", function() rht.runReplacerHotkey() end)
registerHotkey("rhtReplacerCycle", "Replacer: cycle mode", function() rht.cycleReplacerMode() end)
registerHotkey("rhtReplacerClone", "Replacer: Clone", function() rht.runReplacerHotkey("clone") end)
registerHotkey("rhtReplacerReplace", "Replacer: Replace", function() rht.runReplacerHotkey("replace") end)
registerHotkey("rhtReplacerReplaceHide", "Replacer: Replace & Hide", function() rht.runReplacerHotkey("replace_hide") end)
registerHotkey("rhtReplacerCloneReplace", "Replacer: Clone & Replace", function() rht.runReplacerHotkey("clone_replace") end)

return spawner:new()"""),
]

WB_SAVED = [
("""    local rowIcons = { spawnIcon, spawnHiddenIcon, exportIcon, editIcon }""",
 """    -- [jedi patch] autoload toggle (pin) for this project
    local isAutoload = savedUI.jediIsAutoload(section.project.name)
    local autoloadIcon = isAutoload and (IconGlyphs.Pin or "A") or (IconGlyphs.PinOutline or "a")
    local rowIcons = { spawnIcon, spawnHiddenIcon, autoloadIcon, exportIcon, editIcon }"""),
("""    ImGui.EndDisabled()

    ImGui.SameLine()
    ImGui.SetNextItemAllowOverlap()
    if ImGui.Button(exportIcon .. "##savedProjectExportButton" .. section.key) then""",
 """    ImGui.EndDisabled()

    -- [jedi patch] autoload this project whenever World Builder starts (game start / Reload all mods)
    ImGui.SameLine()
    ImGui.SetNextItemAllowOverlap()
    if ImGui.Button(autoloadIcon .. "##savedProjectAutoloadButton" .. section.key) then
        actionButtonClicked = true
        if isAutoload then
            settings.jediAutoloadProject = ""
        else
            settings.jediAutoloadProject = section.project.name
            -- otherwise a reload leaves the old copies in the world next to the autoloaded ones
            settings.despawnOnReload = true
        end
        settings.save()
    end
    style.tooltip(isAutoload
        and "Autoloads when World Builder starts (game start / Reload all mods). Click to turn it off."
        or "Autoload this project when World Builder starts (game start / Reload all mods).\\nAlso turns on \\"Despawn everything on Reload all mods\\" so a reload doesn't leave duplicates.")

    ImGui.SameLine()
    ImGui.SetNextItemAllowOverlap()
    if ImGui.Button(exportIcon .. "##savedProjectExportButton" .. section.key) then"""),
("""function savedUI.reload()""", """-- [jedi patch] project autoload ------------------------------------------------------------------------------
---@param name string?
---@return boolean
function savedUI.jediIsAutoload(name)
    local wanted = settings.jediAutoloadProject
    if type(wanted) ~= "string" or wanted == "" or type(name) ~= "string" then
        return false
    end
    return projectTagUtil.normalizeNameKey(wanted) == projectTagUtil.normalizeNameKey(name)
end

---Loads the autoload project once per mod load (game start / Reload all mods), unless something is already
---in the Spawned tab
function savedUI.jediAutoload(spawner)
    local wanted = settings.jediAutoloadProject
    if savedUI.jediAutoloaded or type(wanted) ~= "string" or wanted == "" then
        return
    end
    if not spawner or not spawner.baseUI or not spawner.baseUI.spawnedUI or not spawner.runtimeData.inGame then
        return
    end

    local root = spawner.baseUI.spawnedUI.root
    if root and root.childs and #root.childs > 0 then
        savedUI.jediAutoloaded = true
        logger:info("[Autoload] Spawned tab not empty, skipped autoloading \\"" .. wanted .. "\\"")
        return
    end

    if groupLoadManager.isActive() or groupAMMImportManager.isActive() or savedUI.isProjectSpawnActive() then
        require("modules/utils/vendor/Cron").After(1, function() savedUI.jediAutoload(spawner) end) -- busy, try again shortly
        return
    end

    local projectMap = savedUI.getProjectCatalog()
    local bucket = projectMap[projectTagUtil.normalizeNameKey(wanted)]
    savedUI.jediAutoloaded = true
    if not bucket or #bucket.groups == 0 then
        logger:info("[Autoload] No saved groups for project \\"" .. wanted .. "\\"")
        return
    end

    savedUI.startProjectSpawn(bucket.groups, spawner, bucket.project.name, false)
    logger:info("[Autoload] Loading project \\"" .. bucket.project.name .. "\\" (" .. #bucket.groups .. " groups)")
end

function savedUI.reload()"""),
]

WB_SPAWN = [
("""        spawnUI.favoritesUI.drawContextMenuItem(
            activeSpawnList.modulePath,
            entry.name,
            entry.fileName or utils.getFileName(entry.name),
            entry.data,
            "SpawnNew"
        )

        ImGui.EndPopup()""", """        spawnUI.favoritesUI.drawContextMenuItem(
            activeSpawnList.modulePath,
            entry.name,
            entry.fileName or utils.getFileName(entry.name),
            entry.data,
            "SpawnNew"
        )

        -- [jedi patch] same "Copy path" the Favorites tab has
        ImGui.Separator()

        if ImGui.MenuItem(style.resolveActionLabelNoIconOnly(IconGlyphs.ContentCopy, "Copy path", "spawnNewCopyPath")) then
            ImGui.SetClipboardText(getEntryAssetPath(entry, activeSpawnList))
        end

        ImGui.EndPopup()"""),
]

RE = [
("""local target = nil
""", """local target = nil

-- [jedi patch] rolling backups: every save of a preset (data/<name>.xl, including the saves World Builder's
-- Replace / Clone & Replace buttons make) first copies the file as it was into
-- backups/<name>__<step>_<date>.json, keeping the last 20 per preset, so the last 20 changes can be undone from
-- the preset's "Backups" list. The several saves of one action (within 2 s) make a single step. CET can't
-- create folders: removalEditor/backups/ is created by the patcher.
local BACKUP_KEEP = 20
local BACKUP_DEBOUNCE = 2
local backups = { last = {}, lists = {}, counts = {}, warned = false }

local function backupBase(name)
    return (name:gsub("%.xl$", ""))
end

local function readRaw(path)
    local file = io.open(path, "r")
    if not file then
        return nil
    end
    local text = file:read("*a")
    file:close()
    return text
end

---Backups of a preset, newest first: { file, step, stamp }
function backups.list(name, refresh)
    if backups.lists[name] and not refresh then
        return backups.lists[name]
    end

    local prefix = backupBase(name) .. "__"
    local list = {}
    local ok, files = pcall(dir, "backups")
    if ok and type(files) == "table" then
        for _, file in pairs(files) do
            local fileName = type(file) == "table" and file.name or ""
            if fileName:sub(1, #prefix) == prefix then
                local step, stamp = fileName:sub(#prefix + 1):match("^(%d+)_(.+)%.json$")
                if step then
                    table.insert(list, { file = fileName, step = tonumber(step), stamp = stamp })
                end
            end
        end
    end
    table.sort(list, function(a, b) return a.step > b.step end)

    backups.lists[name] = list
    return list
end

---Copies data/<name> as it is now into a new backup (unless it's unchanged / already backed up)
---@param name string preset file name (x.xl)
---@param force boolean? ignore the 2 s grouping of saves
---@param newText string? what is about to be written (no backup when the file wouldn't change)
---@return boolean written
function backups.make(name, force, newText)
    local current = readRaw("data/" .. name)
    if not current or current == "" or current == newText then
        return false
    end

    local now = os.time()
    if not force and backups.last[name] and now - backups.last[name] < BACKUP_DEBOUNCE then
        return false
    end

    local list = backups.list(name, true)
    if list[1] and readRaw("backups/" .. list[1].file) == current then
        backups.last[name] = now
        return false
    end

    local step = (list[1] and list[1].step or 0) + 1
    local fileName = string.format("%s__%06d_%s.json", backupBase(name), step, os.date("%Y-%m-%d_%H-%M-%S"))
    local file = io.open("backups/" .. fileName, "w")
    if not file then
        if not backups.warned then
            backups.warned = true
            print("[RemovalEditor] Could not write backups/" .. fileName .. " (removalEditor/backups folder missing? re-run apply_mod_patches.py)")
        end
        return false
    end
    file:write(current)
    file:close()
    backups.last[name] = now

    table.insert(list, 1, { file = fileName, step = step, stamp = fileName:match("_(%d+%-%d+%-%d+_[%d%-]+)%.json$") })
    for i = #list, BACKUP_KEEP + 1, -1 do
        os.remove("backups/" .. list[i].file)
        backups.counts[list[i].file] = nil
        table.remove(list, i)
    end

    return true
end

---Number of removals in a backup (read once, cached)
function backups.countRemovals(fileName)
    if backups.counts[fileName] == nil then
        local count = -1
        local ok, preset = pcall(function() return json.decode(readRaw("backups/" .. fileName) or "") end)
        if ok and type(preset) == "table" and type(preset.streaming) == "table" then
            count = 0
            for _, sector in pairs(preset.streaming.sectors or {}) do
                count = count + #(sector.nodeDeletions or {})
            end
        end
        backups.counts[fileName] = count
    end
    return backups.counts[fileName]
end

---Puts a backup back as data/<name> (the current state becomes a new backup first, so this can be undone)
function backups.restore(editor, name, entry)
    local text = readRaw("backups/" .. entry.file)
    local ok, preset = pcall(json.decode, text or "")
    if not ok or type(preset) ~= "table" then
        print("[RemovalEditor] Could not read backups/" .. entry.file)
        return false
    end

    backups.make(name, true, text)

    local file = io.open("data/" .. name, "w")
    if not file then
        print("[RemovalEditor] Could not write data/" .. name)
        return false
    end
    file:write(text)
    file:close()
    backups.last[name] = os.time()

    preset.streaming = type(preset.streaming) == "table" and preset.streaming or { sectors = {} }
    preset.streaming.sectors = preset.streaming.sectors or {}
    for _, sector in pairs(preset.streaming.sectors) do
        sector.nodeDeletions = sector.nodeDeletions or {}
        sector.nodeMutations = sector.nodeMutations or {}
    end
    editor.presets[name] = preset

    print("[RemovalEditor] Restored " .. name .. " from backup #" .. tostring(entry.step) .. " (Install & Reload to apply it in game)")
    return true
end

local function prettyStamp(stamp)
    local month, day, h, m, sec = tostring(stamp or ""):match("^%d+%-(%d+)%-(%d+)_(%d+)%-(%d+)%-(%d+)$")
    if not month then
        return tostring(stamp or "")
    end
    return string.format("%s/%s %s:%s:%s", day, month, h, m, sec)
end

local rawSaveFile = config.saveFile
config.saveFile = function(path, data)
    local name = type(path) == "string" and path:match("^data/([^/]+%.xl)$") or nil
    if not name then
        return rawSaveFile(path, data)
    end

    local text = json.encode(data)
    pcall(backups.make, name, false, text)

    local file = io.open(path, "w")
    file:write(text)
    file:close()
end
"""),
("""    presets = {},
    notes = {},
    currentFile = "",""", """    presets = {},
    notes = {},
    settings = { autoloadPreset = "" }, -- [jedi patch] data/settings.json
    currentFile = "","""),
("""            if ImGui.Button("Delete") then
                os.remove("data/" .. name)
""", """            if ImGui.Button("Delete") then
                pcall(backups.make, name, true) -- [jedi patch] its backups stay: re-create the preset to restore one
                os.remove("data/" .. name)
                if self.settings.autoloadPreset == name then -- [jedi patch]
                    self.settings.autoloadPreset = ""
                    config.saveFile("data/settings.json", self.settings)
                end
"""),
("""function removal:new()""", """-- [jedi patch] selects the "Select on start" preset for editing (game start / Reload all mods), so World
-- Builder's Replace buttons can add removals without opening Removal Editor first
function removal:autoSelectPreset()
    local name = self.settings.autoloadPreset
    if type(name) ~= "string" or name == "" or not config.fileExists("data/" .. name) then
        return
    end

    local ok, preset = pcall(config.loadFile, "data/" .. name)
    if not ok or type(preset) ~= "table" then
        print("[RemovalEditor] Could not auto-select " .. name)
        return
    end

    preset.streaming = preset.streaming or { sectors = {} }
    preset.streaming.sectors = preset.streaming.sectors or {}
    for _, sector in pairs(preset.streaming.sectors) do
        sector.nodeDeletions = sector.nodeDeletions or {}
        sector.nodeMutations = sector.nodeMutations or {}
    end

    self.presets[name] = preset
    self.currentFile = name
end

function removal:new()"""),
("""        config.tryCreateConfig("data/notes.json", self.notes)
        self.notes = config.loadFile("data/notes.json")
""", """        config.tryCreateConfig("data/notes.json", self.notes)
        self.notes = config.loadFile("data/notes.json")

        -- [jedi patch] auto-select the "Select on start" preset
        config.tryCreateConfig("data/settings.json", self.settings)
        local okSettings, loaded = pcall(config.loadFile, "data/settings.json")
        if okSettings and type(loaded) == "table" then
            self.settings.autoloadPreset = loaded.autoloadPreset or ""
        end
        self:autoSelectPreset()
"""),
("""            utils.tooltip("Make a Quick-Save to speed up the reload process.")
            ImGui.PopStyleVar(1)
""", """            utils.tooltip("Make a Quick-Save to speed up the reload process.")

            -- [jedi patch] Uninstall & Reload: CET's io sandbox can't delete the installed copy in archive\\pc\\mod,
            -- so an empty preset with the same name (removalEditor\\uninstall\\) is hot-installed over it
            ImGui.SameLine()
            local uninstallWidth = ImGui.CalcTextSize("Uninstall & Reload") + 12 * style.scale
            if ImGui.GetContentRegionAvail() < uninstallWidth then
                ImGui.NewLine()
            end
            if ImGui.Button("Uninstall & Reload") then
                local written = pcall(config.saveFile, "uninstall/" .. name, { streaming = { sectors = {} } })
                if written then
                    RedHotTools.HotInstall(string.format("bin\\\\x64\\\\plugins\\\\cyber_engine_tweaks\\\\mods\\\\removalEditor\\\\uninstall\\\\%s", name))
                    self.reloadTransform.position = GetPlayer():GetWorldPosition()
                    self.reloadTransform.rotation = GetPlayer():GetWorldOrientation():ToEulerAngles()
                    self.reload = true

                    Game.GetSystemRequestsHandler():LoadLastCheckpoint(true)
                else
                    print("[RemovalEditor] Error: could not write uninstall/" .. name .. " (removalEditor\\\\uninstall folder missing?)")
                end
            end
            utils.tooltip("Replaces the installed copy with an empty one and reloads, so none of this preset's removals apply.\\nThe preset itself stays here. Make a Quick-Save to speed up the reload process.")

            -- [jedi patch] auto-select this preset on start
            local isAuto = self.settings.autoloadPreset == name
            local newAuto, toggledAuto = ImGui.Checkbox("Select on start##autoSelect" .. name, isAuto)
            if toggledAuto and newAuto ~= isAuto then
                self.settings.autoloadPreset = newAuto and name or ""
                config.saveFile("data/settings.json", self.settings)
            end
            utils.tooltip("Selects this preset for editing whenever the game starts or mods are reloaded,\\nso World Builder's Replace buttons can add removals right away.")

            -- [jedi patch] the last 20 versions of this preset, one per change, newest first
            local backupList = backups.list(name)
            if ImGui.TreeNodeEx(string.format("Backups (%d)##backups%s", #backupList, name), ImGuiTreeNodeFlags.SpanFullWidth) then
                if #backupList == 0 then
                    ImGui.TextDisabled("None yet. One is made before every change (last 20 kept).")
                end
                for index, entry in ipairs(backupList) do
                    if ImGui.Button("Restore##" .. entry.file) then
                        backups.restore(self, name, entry)
                        break
                    end
                    utils.tooltip("Puts the preset back the way it was before this change.\\nThe current state is kept as a new backup, so this can be undone.\\nInstall & Reload afterwards to apply it in game.")
                    ImGui.SameLine()
                    local count = backups.countRemovals(entry.file)
                    ImGui.Text(string.format("#%d  %s  %s removals%s", entry.step, prettyStamp(entry.stamp),
                        count >= 0 and tostring(count) or "?", index == 1 and "  (before the last change)" or ""))
                end
                ImGui.TreePop()
            end
            ImGui.PopStyleVar(1)
"""),
]

if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    mods = sys.argv[1]
    edit(os.path.join(mods, 'RedHotTools', 'modules', 'world', 'main.lua'), RHT)
    edit(os.path.join(mods, 'entSpawner', 'modules', 'utils', 'interop', 'rhtPlugin.lua'), WB)
    edit(os.path.join(mods, 'entSpawner', 'init.lua'), ES_INIT)
    edit(os.path.join(mods, 'entSpawner', 'modules', 'ui', 'savedUI.lua'), WB_SAVED)
    edit(os.path.join(mods, 'entSpawner', 'modules', 'ui', 'spawnUI.lua'), WB_SPAWN)
    edit(os.path.join(mods, 'removalEditor', 'init.lua'), RE)
    uninstall = os.path.join(mods, 'removalEditor', 'uninstall')
    os.makedirs(uninstall, exist_ok=True)
    keep = os.path.join(uninstall, '.keep')
    if not os.path.exists(keep):
        open(keep, 'w').close()
    print(f'{uninstall}: ready')
    backups = os.path.join(mods, 'removalEditor', 'backups')
    os.makedirs(backups, exist_ok=True)
    readme = os.path.join(backups, 'README.txt')
    if not os.path.exists(readme):
        with open(readme, 'w', newline='\r\n') as f:
            f.write('Removal Editor backups (Jedi patch, _dev/mod_patches/apply_mod_patches.py).\n'
                    'Before every change to a preset in ../data, the preset as it was is copied here as\n'
                    '<preset>__<step>_<date>.json; the last 20 per preset are kept.\n'
                    'Restore one from Removal Editor > Presets > <preset> > Backups, or copy it to ../data as <preset>.xl.\n'
                    'A deleted preset keeps its backups: create a preset with the same name to see them again.\n')
    print(f'{backups}: ready')
