-- DOS2 Builder bridge (server side). Read-only: never changes the game state.
-- Writes the party to <Documents>/Larian Studios/Divinity Original Sin 2 Definitive Edition/Osiris Data/DOS2Builder/

if DOS2B_LOADED then return end
DOS2B_LOADED = true
local print_ = (Ext.Utils and Ext.Utils.Print) or Ext.Print or print
print_("[DOS2Builder] bootstrap start")

local DIR = "DOS2Builder/"
local TIMER = "DOS2B_Export"
-- Export follows game events (level up, gear, end of combat, a loaded save); the timer only catches what
-- has no event, such as points spent in the character sheet. Not during combat: nothing to plan there.
local PERIOD = 10000
local SOON = "DOS2B_ExportSoon"   -- events come in bursts (a whole outfit equipped): one export after them
local SOON_MS = 400

local save = (Ext.IO and Ext.IO.SaveFile) or Ext.SaveFile
local json = (Ext.Json and Ext.Json.Stringify) or Ext.JsonStringify
local getChar = (Ext.Entity and Ext.Entity.GetCharacter) or Ext.GetCharacter
local getItem = (Ext.Entity and Ext.Entity.GetItem) or Ext.GetItem

-- Settings written by the DOS2 Builder app ("Мод для игры" window): Osiris Data/DOS2Builder/settings.json
local DEFAULTS = {hints_attributes = true, hints_abilities = true, hints_skills = true, hints_best = true,
    bridge_export = true, hints_report = false, apply_from_app = true}
local SETTINGS = {}
local settingsAt = -1e9
local function now()
    local ok, t = pcall(function() return Ext.Utils.MonotonicTime() end)
    if ok and type(t) == "number" then return t end
    return 0  -- no clock: read once
end
local function setting(name)
    if now() - settingsAt > 3000 then
        settingsAt = now()
        local load = (Ext.IO and Ext.IO.LoadFile) or Ext.LoadFile
        local parse = (Ext.Json and Ext.Json.Parse) or Ext.JsonParse
        local ok, text = pcall(load, DIR .. "settings.json")
        if ok and type(text) == "string" and #text > 0 then
            local ok2, t = pcall(parse, text)
            if ok2 and type(t) == "table" then SETTINGS = t end
        end
    end
    local v = SETTINGS[name]
    if v == nil then return DEFAULTS[name] end
    return v == true
end

local logLines = {}
local function log(msg)
    logLines[#logLines + 1] = tostring(msg)
    if #logLines > 200 then table.remove(logLines, 1) end
    pcall(save, DIR .. "log.txt", table.concat(logLines, "\n"))
end

-- Safe field access: userdata throws on unknown properties.
local function get(obj, key)
    if obj == nil then return nil end
    local ok, v = pcall(function() return obj[key] end)
    if ok then return v end
    return nil
end

local function plain(v)
    local t = type(v)
    if t == "number" or t == "string" or t == "boolean" then return v end
    return nil
end

local ATTRIBUTES = {"Strength", "Finesse", "Intelligence", "Constitution", "Memory", "Wits"}
local ABILITIES = {
    "WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "PainReflection", "Ranged", "Shield",
    "Reflexes", "PhysicalArmorMastery", "MagicArmorMastery", "VitalityMastery", "Sourcery", "FireSpecialist",
    "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy", "Summoning", "Polymorph", "Telekinesis",
    "Repair", "Sneaking", "Pickpocket", "Thievery", "Loremaster", "Crafting", "Barter", "Charm", "Intimidate",
    "Reason", "Persuasion", "Leadership", "Luck", "DualWielding", "Wand", "Perseverance"}
local DERIVED = {
    "Level", "Experience", "Vitality", "MaxVitality", "CurrentArmor", "MaxArmor", "CurrentMagicArmor",
    "MaxMagicArmor", "Accuracy", "Dodge", "CriticalChance", "Initiative", "Movement", "MovementSpeedBoost",
    "Sight", "Hearing", "APMaximum", "APStart", "APRecovery", "DamageBoost", "Weight",
    "FireResistance", "WaterResistance", "AirResistance", "EarthResistance", "PoisonResistance",
    "PhysicalResistance", "PiercingResistance", "ShadowResistance", "CustomResistance", "LifeSteal"}
local SLOTS = {"Helmet", "Breast", "Leggings", "Weapon", "Shield", "Ring", "Belt", "Boots", "Gloves", "Amulet",
    "Ring2"}

local TALENTS = {
    "ItemMovement", "ItemCreation", "Flanking", "AttackOfOpportunity", "Backstab", "Trade", "Lockpick",
    "ChanceToHitRanged", "ChanceToHitMelee", "Damage", "ActionPoints", "ActionPoints2", "Criticals",
    "IncreasedArmor", "Sight", "ResistFear", "ResistKnockdown", "ResistStun", "ResistPoison", "ResistSilence",
    "ResistDead", "Carry", "Throwing", "Repair", "ExpGain", "ExtraStatPoints", "ExtraSkillPoints", "Durability",
    "Awareness", "Vitality", "FireSpells", "WaterSpells", "AirSpells", "EarthSpells", "Charm", "Intimidate",
    "Reason", "Luck", "Initiative", "InventoryAccess", "AvoidDetection", "AnimalEmpathy", "Escapist",
    "StandYourGround", "SurpriseAttack", "LightStep", "ResurrectToFullHealth", "Scientist", "Raistlin",
    "MrKnowItAll", "WhatARush", "FaroutDude", "Leech", "ElementalAffinity", "FiveStarRestaurant", "Bully",
    "ElementalRanger", "LightningRod", "Politician", "WeatherProof", "LoneWolf", "Zombie", "Demon", "IceKing",
    "Courageous", "GoldenMage", "WalkItOff", "FolkDancer", "SpillNoBlood", "Stench", "Kickstarter",
    "WarriorLoreNaturalArmor", "WarriorLoreNaturalHealth", "WarriorLoreNaturalResistance",
    "RangerLoreArrowRecover", "RangerLoreEvasionBonus", "RangerLoreRangedAPBonus", "RogueLoreDaggerAPBonus",
    "RogueLoreDaggerBackStab", "RogueLoreMovementBonus", "RogueLoreHoldResistance", "NoAttackOfOpportunity",
    "WarriorLoreGrenadeRange", "RogueLoreGrenadePrecision", "WandCharge", "DualWieldingDodging",
    "Human_Inventive", "Human_Civil", "Elf_Lore", "Elf_CorpseEating", "Dwarf_Sturdy", "Dwarf_Sneaking",
    "Lizard_Resistance", "Lizard_Persuasion", "Perfectionist", "Executioner", "ViolentMagic", "QuickStep",
    "Quest_SpidersKiss_Str", "Quest_SpidersKiss_Int", "Quest_SpidersKiss_Per", "Quest_SpidersKiss_Null",
    "Memory", "Quest_TradeSecrets", "Quest_GhostTree", "BeastMaster", "LivingArmor", "Torturer", "Ambidextrous",
    "Unstable", "ResurrectExtraHealth", "NaturalConductor", "Quest_Rooted", "PainDrinker", "DeathfogResistant",
    "Sourcerer", "Rager", "Elementalist", "Sadist", "Haymaker", "Gladiator", "Indomitable", "WildMag",
    "Jitterbug", "Soulcatcher", "MasterThief", "GreedyVessel", "MagicCycles"}

-- Talents the character has right now (own + granted by items): OR over Stats.DynamicStats.
local function readTalents(stats)
    local out = {}
    local dyn = get(stats, "DynamicStats")
    for _, name in ipairs(TALENTS) do
        local key = "TALENT_" .. name
        local has = get(stats, key) == true
        if not has and dyn ~= nil then
            pcall(function()
                for _, ds in pairs(dyn) do
                    if get(ds, key) == true then has = true break end
                end
            end)
        end
        if has then out[#out + 1] = name end
    end
    return out
end

local function readStats(stats)
    local out = {attributes = {}, abilities = {}, derived = {}}
    for _, k in ipairs(ATTRIBUTES) do out.attributes[k] = plain(get(stats, k)) end
    for _, k in ipairs(ABILITIES) do out.abilities[k] = plain(get(stats, k)) end
    for _, k in ipairs(DERIVED) do out.derived[k] = plain(get(stats, k)) end
    return out
end

local function readList(v)
    if v == nil then return nil end
    local out = {}
    local ok = pcall(function()
        for i, x in pairs(v) do out[#out + 1] = plain(x) end
    end)
    if ok then return out end
    return nil
end

local function readUpgrade(ch)
    local pu = get(ch, "PlayerUpgrade")
    if pu == nil then return nil end
    return {
        Attributes = readList(get(pu, "Attributes")),
        Abilities = readList(get(pu, "Abilities")),
        Talents = readList(get(pu, "Talents")),
        AttributePoints = plain(get(pu, "AttributePoints")),
        CombatAbilityPoints = plain(get(pu, "CombatAbilityPoints")),
        CivilAbilityPoints = plain(get(pu, "CivilAbilityPoints")),
        TalentPoints = plain(get(pu, "TalentPoints")),
    }
end

local function readSkills(ch)
    local out = {}
    local mgr = get(ch, "SkillManager")
    local skills = get(mgr, "Skills")
    if skills == nil then return out end
    pcall(function()
        for id, s in pairs(skills) do
            out[#out + 1] = {
                id = tostring(id),
                learned = plain(get(s, "IsLearned")),
                activated = plain(get(s, "IsActivated")),
                zeroMemory = plain(get(s, "ZeroMemory")),
            }
        end
    end)
    return out
end

local function readItem(guid)
    local it = getItem(guid)
    if it == nil then return nil end
    local st = get(it, "Stats")
    local gen = get(it, "Generation")
    local boosts = readList(get(gen, "Boosts")) or {}
    -- runes and other named boosts live in the item's dynamic stats
    local named = {}
    pcall(function()
        for i, ds in pairs(get(st, "DynamicStats") or {}) do
            local bn = plain(get(ds, "BoostName"))
            if bn and bn ~= "" then named[#named + 1] = bn end
        end
    end)
    return {
        guid = guid,
        statsId = plain(get(it, "StatsId")),
        name = plain(get(it, "DisplayName")) or plain(get(it, "CustomDisplayName")),
        level = plain(get(st, "Level")),
        rarity = plain(get(st, "ItemTypeReal")),
        slot = plain(get(st, "ItemSlot")),
        twoHanded = plain(get(st, "IsTwoHanded")),
        generated = gen ~= nil,
        genBase = plain(get(gen, "Base")),
        genRarity = plain(get(gen, "ItemType")),
        boosts = boosts,
        namedBoosts = named,
        nameRef = {
            LevelGroupIndex = plain(get(st, "LevelGroupIndex")),
            NameGroupIndex = plain(get(st, "NameGroupIndex")),
            NameIndex = plain(get(st, "NameIndex")),
            NameCool = plain(get(st, "NameCool")),
        },
    }
end

local function readEquipment(guid)
    local out = {}
    for _, slot in ipairs(SLOTS) do
        local ok, item = pcall(Osi.CharacterGetEquippedItem, guid, slot)
        if ok and item ~= nil then
            local ok2, data = pcall(readItem, item)
            out[slot] = ok2 and data or {guid = item, error = tostring(data)}
        end
    end
    return out
end

local function displayName(guid, ch)
    local n = plain(get(ch, "DisplayName"))
    if n then return n end
    local ok, _, name = pcall(Osi.CharacterGetDisplayName, guid)
    if ok and name then return name end
    return guid
end

local function players()
    local out = {}
    local ok, rows = pcall(function() return Osi.DB_IsPlayer:Get(nil) end)
    if ok and rows then
        for _, r in pairs(rows) do out[#out + 1] = r[1] end
    else
        log("DB_IsPlayer failed: " .. tostring(rows))
    end
    return out
end

-- Whose hero it is in co-op: the user who controls it and that player's name (profile name).
local function readOwner(guid, ch)
    local out = {}
    local ok, uid = pcall(Osi.CharacterGetReservedUserID, guid)
    if ok and type(uid) == "number" then
        out.userId = uid
        local okN, name = pcall(Osi.GetUserName, uid)
        if okN and type(name) == "string" and name ~= "" then out.name = name end
        local okP, prof = pcall(Osi.GetUserProfileID, uid)
        if okP and type(prof) == "string" and prof ~= "" then out.profileId = prof end
    end
    out.reserved = plain(get(ch, "ReservedUserID"))
    return out
end

local function readHero(guid)
    local ch = getChar(guid)
    if ch == nil then return nil end
    local hero = {guid = guid, name = displayName(guid, ch)}
    local stats = get(ch, "Stats")
    local s = readStats(stats)
    hero.attributes, hero.abilities, hero.derived = s.attributes, s.abilities, s.derived
    hero.talents = readTalents(stats)
    hero.baseAttributes = {}
    for _, k in ipairs(ATTRIBUTES) do hero.baseAttributes[k] = plain(get(stats, "Base" .. k)) end
    local cd = get(ch, "PlayerCustomData")
    hero.race = plain(get(cd, "Race"))
    hero.origin = plain(get(cd, "OriginName"))
    hero.icon = plain(get(cd, "Icon"))
    hero.upgrade = readUpgrade(ch)
    hero.skills = readSkills(ch)
    hero.equipment = readEquipment(guid)
    local okO, owner = pcall(readOwner, guid, ch)
    if okO then hero.owner = owner end
    return hero
end

local lastText = nil
local dumped = false

local function dump(guid)
    local ch = getChar(guid)
    local opts = {Beautify = true, StringifyInternalTypes = true, IterateUserdata = true,
        AvoidRecursion = true, LimitDepth = 4, LimitArrayElements = 60}
    local ok, text = pcall(json, ch, opts)
    if not ok then text = "character dump failed: " .. tostring(text) end
    save(DIR .. "dump_character.json", text)
    local okS, textS = pcall(json, get(ch, "Stats"), opts)
    save(DIR .. "dump_stats.json", okS and textS or ("stats dump failed: " .. tostring(textS)))
    local okW, w = pcall(Osi.CharacterGetEquippedItem, guid, "Weapon")
    if okW and w then
        local okI, textI = pcall(json, getItem(w), opts)
        save(DIR .. "dump_weapon.json", okI and textI or ("weapon dump failed: " .. tostring(textI)))
    end
    log("dump written for " .. guid)
end

local function export(reason)
    local heroes = {}
    for _, guid in ipairs(players()) do
        local ok, hero = pcall(readHero, guid)
        if ok and hero then
            heroes[#heroes + 1] = hero
        else
            log("hero " .. tostring(guid) .. " failed: " .. tostring(hero))
        end
    end
    local text = json({format = 3, heroes = heroes}, {Beautify = true})
    if text ~= lastText then
        lastText = text
        save(DIR .. "party.json", text)
        log("party.json written (" .. reason .. ", " .. #heroes .. " heroes)")
        -- send it to the other players too, so their builder sees the party (the client part saves it)
        local compact = json({format = 3, heroes = heroes})
        local sent = pcall(function() Ext.Net.BroadcastMessage("DOS2B_Party", compact) end)
        if not sent then sent = pcall(Ext.BroadcastMessage, "DOS2B_Party", compact) end
        if not sent then log("broadcast failed") end
    end
    if not dumped and heroes[1] then
        dumped = true
        local ok, err = pcall(dump, heroes[1].guid)
        if not ok then log("dump failed: " .. tostring(err)) end
    end
end

local function safeExport(reason)
    if not setting("bridge_export") then return end
    local ok, err = pcall(export, reason)
    if not ok then log("export failed: " .. tostring(err)) end
end

local function startTimer()
    pcall(Osi.TimerCancel, TIMER)
    pcall(Osi.TimerLaunch, TIMER, PERIOD)
end

local function soon()
    pcall(Osi.TimerCancel, SOON)
    pcall(Osi.TimerLaunch, SOON, SOON_MS)
end

local function partyInCombat()
    for _, guid in ipairs(players()) do
        local ok, v = pcall(Osi.CharacterIsInCombat, guid)
        if ok and v == 1 then return true end
    end
    return false
end

Ext.Osiris.RegisterListener("TimerFinished", 1, "after", function(name)
    if name == TIMER then
        if not partyInCombat() then safeExport("timer") end
        startTimer()
    elseif name == SOON then
        safeExport("event")
    end
end)
Ext.Osiris.RegisterListener("GameStarted", 2, "after", function()
    lastText = nil
    safeExport("game started")
    startTimer()
end)
Ext.Osiris.RegisterListener("SavegameLoaded", 4, "after", function()
    lastText = nil
    soon()
    startTimer()
end)
-- name, arity: an event this game version lacks is skipped, not fatal
for _, ev in ipairs({{"CharacterLeveledUp", 1}, {"ItemEquipped", 2}, {"ItemUnEquipped", 2},
                     {"CombatEnded", 1}, {"SkillAdded", 3}, {"SkillDeactivated", 2}}) do
    local ok, err = pcall(Ext.Osiris.RegisterListener, ev[1], ev[2], "after", function() soon() end)
    if not ok then log("no event " .. ev[1] .. ": " .. tostring(err)) end
end

-- ---------- points from the app: a player's client asks, the host (this server) spends them ----------
-- A command comes from a player's client (DOS2B_Apply): for each hero, attributes / combat abilities / civil
-- abilities / talents to add. Checked here: the hero belongs to that player, the party is not in combat, the
-- hero has enough free points of each kind. Only free points are spent, so nothing is gained for free.
-- The answer goes back to that player (DOS2B_Result), whose client saves it for the app.
local POINTS = {
    attributes = {get = "CharacterGetAttributePoints", add = "CharacterAddAttributePoint"},
    abilities = {get = "CharacterGetAbilityPoints", add = "CharacterAddAbilityPoint"},
    civil = {get = "CharacterGetCivilAbilityPoints", add = "CharacterAddCivilAbilityPoint"},
    talents = {get = "CharacterGetTalentPoints", add = "CharacterAddTalentPoint"},
}

local function osiGet(fn, guid)
    local ok, v = pcall(Osi[fn], guid)
    if ok and type(v) == "number" then return v end
    return nil
end

-- user ids may come as the full id (peer << 16 | user) or as the peer: compare both ways
local function sameUser(a, b)
    if type(a) ~= "number" or type(b) ~= "number" then return false end
    return a == b or math.floor(a / 65536) == math.floor(b / 65536)
end

-- Off until a proper way is known: the game's add-attribute call gives a bonus outside the upgrade record
-- (self-test v2), which a Magic Mirror refund would not take back. Talents and points are fine but wait too.
local APPLY_READY = false

local function applyHero(cmd, userId)
    local guid = cmd.guid
    local res = {guid = guid, name = cmd.name, ok = false, applied = {}}
    if not APPLY_READY and cmd.name ~= "selftest" then
        res.error = "вложение из программы пока выключено: проверяем, как игра его сохраняет"
        return res
    end
    if type(guid) ~= "string" or getChar(guid) == nil then
        res.error = "герой не найден в игре"
        return res
    end
    local okU, owner = pcall(Osi.CharacterGetReservedUserID, guid)
    log("apply: hero " .. tostring(cmd.name) .. " owner " .. tostring(owner) .. " from user " .. tostring(userId))
    if not (okU and sameUser(owner, userId)) then
        res.error = "это герой другого игрока"
        return res
    end
    local okC, fight = pcall(Osi.CharacterIsInCombat, guid)
    if okC and fight == 1 then
        res.error = "герой в бою"
        return res
    end
    -- enough free points of every kind first, then spend: all or nothing
    local need = {}
    for kind, _ in pairs(POINTS) do
        local n = 0
        if kind == "talents" then
            n = type(cmd.talents) == "table" and #cmd.talents or 0
        elseif type(cmd[kind]) == "table" then
            for _, v in pairs(cmd[kind]) do
                if type(v) ~= "number" or v < 1 or v ~= math.floor(v) then
                    res.error = "неверная команда"
                    return res
                end
                n = n + v
            end
        end
        need[kind] = n
        if n > 0 then
            local free = osiGet(POINTS[kind].get, guid)
            if free == nil then
                res.error = "игра не отдала свободные очки (" .. kind .. ")"
                return res
            end
            if free < n then
                res.error = string.format("не хватает очков: нужно %d, свободно %d (%s)", n, free, kind)
                return res
            end
        end
    end
    for name, v in pairs(cmd.attributes or {}) do
        local ok, err = pcall(Osi.CharacterAddAttribute, guid, name, v)
        if not ok then log("CharacterAddAttribute " .. name .. " failed: " .. tostring(err)) end
        res.applied[#res.applied + 1] = name .. " +" .. v
    end
    for _, kind in ipairs({"abilities", "civil"}) do
        for name, v in pairs(cmd[kind] or {}) do
            local ok, err = pcall(Osi.CharacterAddAbility, guid, name, v)
            if not ok then log("CharacterAddAbility " .. name .. " failed: " .. tostring(err)) end
            res.applied[#res.applied + 1] = name .. " +" .. v
        end
    end
    for _, t in ipairs(cmd.talents or {}) do
        local ok, err = pcall(Osi.CharacterAddTalent, guid, t)
        if not ok then log("CharacterAddTalent " .. t .. " failed: " .. tostring(err)) end
        res.applied[#res.applied + 1] = t
    end
    for kind, n in pairs(need) do
        if n > 0 then pcall(Osi[POINTS[kind].add], guid, -n) end
    end
    res.ok = true
    return res
end

local function onApply(_, payload, userId)
    if not setting("apply_from_app") then
        log("apply: switched off on the host")
        return
    end
    local parse = (Ext.Json and Ext.Json.Parse) or Ext.JsonParse
    local ok, data = pcall(parse, payload)
    if not ok or type(data) ~= "table" or type(data.heroes) ~= "table" then
        log("apply: bad payload")
        return
    end
    local results = {}
    for _, cmd in ipairs(data.heroes) do
        local okH, res = pcall(applyHero, cmd, userId)
        results[#results + 1] = okH and res or {guid = cmd.guid, name = cmd.name, ok = false, error = tostring(res)}
    end
    lastText = nil
    soon()   -- the new values go to every player's app with the next export
    local answer = json({id = data.id, results = results})
    local sent = pcall(function() Ext.Net.PostMessageToUser(userId, "DOS2B_Result", answer) end)
    if not sent then sent = pcall(Ext.PostMessageToUser, userId, "DOS2B_Result", answer) end
    log("apply " .. tostring(data.id) .. ": " .. #results .. " heroes, answer " .. (sent and "sent" or "NOT sent"))
end

local okApply = pcall(Ext.RegisterNetListener, "DOS2B_Apply", onApply)
if not okApply then
    okApply = pcall(function()
        Ext.Events.NetMessageReceived:Subscribe(function(e)
            if e.Channel == "DOS2B_Apply" then onApply(e.Channel, e.Payload, e.UserID) end
        end)
    end)
end
log(okApply and "apply listener registered" or "apply listener failed")

-- ---------- self-test: checks the "points from the app" path on a loaded game, then undoes every change ------
-- Switched on by the app (settings.json "selftest": a run id). On a loaded game the server runs once per id,
-- writes DOS2Builder/selftest.txt and shows a message: quit WITHOUT saving, so the save stays as it was even
-- if an undo failed.
local ST = {}
local PINGS = {}   -- kept apart: a ping may come before the test starts
local function st(line) ST[#ST + 1] = tostring(line) end
local function writeSelftest()
    local all = {}
    for _, l in ipairs(ST) do all[#all + 1] = l end
    for _, l in ipairs(PINGS) do all[#all + 1] = l end
    pcall(save, DIR .. "selftest.txt", table.concat(all, "\n"))
end

local function arr(v)
    local out = {}
    pcall(function() for i, x in pairs(v) do out[#out + 1] = tostring(i) .. "=" .. tostring(x) end end)
    return table.concat(out, ",")
end

local function upgradeOfGuid(guid)
    local ch = getChar(guid)
    local pu = get(ch, "PlayerUpgrade")
    return {attrs = arr(get(pu, "Attributes")), abilities = arr(get(pu, "Abilities")), talents = arr(get(pu, "Talents")),
        stats = ch and get(get(ch, "Stats"), "Strength")}
end

local function points(guid)
    return string.format("attr %s, ability %s, civil %s, talent %s",
        tostring(osiGet("CharacterGetAttributePoints", guid)), tostring(osiGet("CharacterGetAbilityPoints", guid)),
        tostring(osiGet("CharacterGetCivilAbilityPoints", guid)), tostring(osiGet("CharacterGetTalentPoints", guid)))
end

local function roundTrip(guid, label, add, undo, probe)
    local before = probe()
    local okA, errA = pcall(add)
    local mid = probe()
    local okU, errU = pcall(undo)
    local after = probe()
    st(string.format("%s: add %s%s | undo %s%s", label, okA and "ok" or "FAILED", okA and "" or (" " .. tostring(errA)),
        okU and "ok" or "FAILED", okU and "" or (" " .. tostring(errU))))
    st("   changed by add: " .. tostring(before ~= mid) .. ", back after undo: " .. tostring(before == after))
    if before ~= mid then st("   before " .. before .. "\n   added  " .. mid) end
end

-- what an attribute / ability point may change: the upgrade record, the base value, the total
local function snapshot(guid)
    local ch = getChar(guid)
    local stats = get(ch, "Stats")
    return {
        upgradeAttrs = upgradeOfGuid(guid).attrs,
        upgradeAbilities = upgradeOfGuid(guid).abilities,
        baseStrength = tostring(get(stats, "BaseStrength")),
        strength = tostring(get(stats, "Strength")),
        warfare = tostring(get(stats, "WarriorLore")),
        loremaster = tostring(get(stats, "Loremaster")),
        attrPoints = tostring(osiGet("CharacterGetAttributePoints", guid)),
    }
end

local function diff(a, b)
    local out = {}
    for k, v in pairs(a) do
        if b[k] ~= v then out[#out + 1] = k .. ": " .. tostring(v) .. " -> " .. tostring(b[k]) end
    end
    return #out > 0 and table.concat(out, "; ") or "nothing changed"
end

DELAYED = nil

local selftestDone = nil
local function selftest(runId)
    ST = {}
    st("DOS2 Builder self-test " .. tostring(runId))
    local guid = players()[1]
    if not guid then
        st("no player hero")
        return
    end
    local ch = getChar(guid)
    st("hero " .. tostring(displayName(guid, ch)) .. " " .. tostring(guid))
    st("free points: " .. points(guid))
    local okU, uid = pcall(Osi.CharacterGetReservedUserID, guid)
    local okN, uname = pcall(Osi.GetUserName, uid)
    st("owner user id " .. tostring(uid) .. " name " .. tostring(okN and uname or "?"))
    st("in combat: " .. tostring(select(2, pcall(Osi.CharacterIsInCombat, guid))))

    -- attributes and abilities: v1 saw no change right after the call; the game may apply them a moment
    -- later, so this part runs over two timers (see selftestDelayed) and reports at the end
    DELAYED = {guid = guid, before = snapshot(guid)}
    roundTrip(guid, "attribute points +1",
        function() Osi.CharacterAddAttributePoint(guid, 1) end,
        function() Osi.CharacterAddAttributePoint(guid, -1) end,
        function() return tostring(osiGet("CharacterGetAttributePoints", guid)) end)
    -- a talent the hero surely lacks; removing it again needs CharacterRemoveTalent
    local probeT = function()
        local st_ = get(getChar(guid), "Stats")
        return tostring(get(st_, "TALENT_Escapist")) .. " | " .. upgradeOfGuid(guid).talents
    end
    if tostring(get(get(ch, "Stats"), "TALENT_Escapist")) ~= "true" then
        roundTrip(guid, "talent Escapist",
            function() Osi.CharacterAddTalent(guid, "Escapist") end,
            function() Osi.CharacterRemoveTalent(guid, "Escapist") end, probeT)
    else
        st("talent test skipped: the hero has Escapist")
    end
    -- the real path, if there is a free attribute point: spend it on Strength, then give it back
    local free = osiGet("CharacterGetAttributePoints", guid) or 0
    if free > 0 then
        local before = upgradeOfGuid(guid).attrs
        local res = applyHero({guid = guid, name = "selftest", attributes = {Strength = 1}}, uid)
        st("full apply with a free point: ok=" .. tostring(res.ok) .. " " .. tostring(res.error or "")
            .. " | points after " .. points(guid))
        if res.ok then
            pcall(Osi.CharacterAddAttribute, guid, "Strength", -1)
            pcall(Osi.CharacterAddAttributePoint, guid, 1)
        end
        st("   restored: " .. tostring(upgradeOfGuid(guid).attrs == before) .. ", points " .. points(guid))
    else
        st("full apply skipped: no free attribute point (the add/undo tests above cover the calls)")
    end
end

local function selftestFinish()
    writeSelftest()
    local guid = players()[1]
    if guid then
        pcall(Osi.OpenMessageBox, guid, "DOS2 Builder: проверка мода готова. Выйдите из игры БЕЗ сохранения.")
    end
end

-- ping from a client: answers to that user, so the client sees the whole round trip and both ids
local function onPing(_, payload, userId)
    local guid = players()[1]
    local okU, owner = pcall(Osi.CharacterGetReservedUserID, guid)
    PINGS[#PINGS + 1] = "ping from user " .. tostring(userId) .. ", first hero's owner " .. tostring(owner)
        .. ", same: " .. tostring(sameUser(owner, userId))
    writeSelftest()
    local msg = "pong user " .. tostring(userId)
    if not pcall(function() Ext.Net.PostMessageToUser(userId, "DOS2B_Pong", msg) end) then
        pcall(Ext.PostMessageToUser, userId, "DOS2B_Pong", msg)
    end
end
if not pcall(Ext.RegisterNetListener, "DOS2B_Ping", onPing) then
    pcall(function()
        Ext.Events.NetMessageReceived:Subscribe(function(e)
            if e.Channel == "DOS2B_Ping" then onPing(e.Channel, e.Payload, e.UserID) end
        end)
    end)
end

-- v3: the game's "add attribute" call makes a bonus outside the upgrade record (v2), so a refund in the
-- Magic Mirror would not see it. The right place is PlayerUpgrade itself (v2: writable). What is unknown is
-- what makes the game recalculate the stats from it and send them to the players. Each step below tries one
-- trigger, then the server and the player's client both report what they see.
local V3 = nil
local V3_TIMER, V3_MS = "DOS2B_SelfTestV3", 800

local function upgradeAttr(g, i, delta)
    local a = get(getChar(g), "PlayerUpgrade").Attributes
    a[i] = a[i] + delta
end

local function askClient(g, tag)
    local msg = json({guid = g, tag = tag})
    local okU, uid = pcall(Osi.CharacterGetReservedUserID, g)
    if okU and uid then
        if not pcall(function() Ext.Net.PostMessageToUser(uid, "DOS2B_Look", msg) end) then
            pcall(Ext.PostMessageToUser, uid, "DOS2B_Look", msg)
        end
    end
end

local V3_STEPS = {
    {"wait only", function(g) end},
    {"CharacterAddAttributePoint(0)", function(g) Osi.CharacterAddAttributePoint(g, 0) end},
    {"CharacterLevelUpTo(same level)", function(g)
        local okL, lvl = pcall(Osi.CharacterGetLevel, g)
        if okL and type(lvl) == "number" then Osi.CharacterLevelUpTo(g, lvl) end
    end},
    {"status WET on/off", function(g)
        Osi.ApplyStatus(g, "WET", 6.0, 1)
        Osi.RemoveStatus(g, "WET")
    end},
}

function startV3(g)
    V3 = {guid = g, step = 0, before = snapshot(g)}
    st("v3: Strength +1 written straight into PlayerUpgrade (a point added, then spent)")
    local ok, err = pcall(function()
        Osi.CharacterAddAttributePoint(g, 1)
        upgradeAttr(g, 1, 1)
        Osi.CharacterAddAttributePoint(g, -1)
    end)
    st("   write: " .. (ok and "ok" or ("FAILED " .. tostring(err))) .. "; right after: " .. diff(V3.before, snapshot(g)))
    askClient(g, "after write")
    pcall(Osi.TimerLaunch, V3_TIMER, V3_MS)
end

Ext.Osiris.RegisterListener("TimerFinished", 1, "after", function(name)
    if name ~= V3_TIMER or not V3 then return end
    local g = V3.guid
    V3.step = V3.step + 1
    local step = V3_STEPS[V3.step]
    if step then
        local ok, err = pcall(step[2], g)
        st("   trigger " .. V3.step .. " " .. step[1] .. ": " .. (ok and "ok" or ("FAILED " .. tostring(err)))
            .. " -> " .. diff(V3.before, snapshot(g)))
        askClient(g, "after trigger " .. V3.step .. " " .. step[1])
        pcall(Osi.TimerLaunch, V3_TIMER, V3_MS)
        return
    end
    if not V3.undone then   -- undo with the same triggers, look once more
        V3.undone = true
        pcall(upgradeAttr, g, 1, -1)
        for _, st_ in ipairs(V3_STEPS) do pcall(st_[2], g) end
        pcall(Osi.TimerLaunch, V3_TIMER, V3_MS)
        return
    end
    local back = diff(V3.before, snapshot(g))
    st("   undone: " .. back .. "; back to the start: " .. tostring(back == "nothing changed"))
    askClient(g, "after undo")
    V3 = nil
    DELAYED = nil
    st("done: quit WITHOUT saving")
    selftestFinish()
end)

local SELFTEST_TIMER = "DOS2B_SelfTest"
Ext.Osiris.RegisterListener("TimerFinished", 1, "after", function(name)
    if name ~= SELFTEST_TIMER then return end
    local runId = SETTINGS.selftest
    if type(runId) ~= "string" or runId == selftestDone then return end
    selftestDone = runId
    local load = (Ext.IO and Ext.IO.LoadFile) or Ext.LoadFile
    local okL, prev = pcall(load, DIR .. "selftest.txt")
    if okL and type(prev) == "string" and string.find(prev, runId, 1, true) then return end   -- this run is done
    local ok, err = pcall(selftest, runId)
    if not ok then st("self-test crashed: " .. tostring(err)) end
    if DELAYED then
        startV3(DELAYED.guid)
    else
        selftestFinish()
    end
end)
for _, ev in ipairs({{"SavegameLoaded", 4}, {"GameStarted", 2}}) do
    pcall(Ext.Osiris.RegisterListener, ev[1], ev[2], "after", function()
        settingsAt = -1e9
        setting("selftest")   -- reload settings now
        if type(SETTINGS.selftest) == "string" then
            pcall(Osi.TimerCancel, SELFTEST_TIMER)
            pcall(Osi.TimerLaunch, SELFTEST_TIMER, 4000)   -- after the level is up and the ping had its time
        end
    end)
end

log("DOS2 Builder bridge loaded")
