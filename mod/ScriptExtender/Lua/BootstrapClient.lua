-- DOS2 Builder: hints in the character sheet tooltips (client side, read-only).
-- Attributes, combat abilities and skills get a "DOS2 Builder" block: damage now and with +1 point,
-- the real damage gain, and the best point to spend for the hero's main damage source.
-- Numbers come from the game's own Game.Math, so they follow any hero, item and level.

if DOS2B_CLIENT_LOADED then return end
DOS2B_CLIENT_LOADED = true

local DIR = "DOS2Builder/"
local save = (Ext.IO and Ext.IO.SaveFile) or Ext.SaveFile

-- Settings written by the DOS2 Builder app ("Мод для игры" window): Osiris Data/DOS2Builder/settings.json
local DEFAULTS = {hints_attributes = true, hints_abilities = true, hints_skills = true, hints_best = true,
    hints_items = true, bridge_export = true, hints_report = false, apply_from_app = true}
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
    if #logLines > 300 then table.remove(logLines, 1) end
    pcall(save, DIR .. "client_log.txt", table.concat(logLines, "\n"))
end

local function get(obj, key)
    if obj == nil then return nil end
    local ok, v = pcall(function() return obj[key] end)
    if ok then return v end
    return nil
end

local lastCharacter = nil   -- the hero of the last sheet tooltip (item tooltips do not name one)

local function extra(name, default)
    local v = get(Ext.ExtraData, name)
    if type(v) == "number" then return v end
    return default
end

local ATTR_RU = {Strength = "Сила", Finesse = "Ловкость", Intelligence = "Интеллект",
    Constitution = "Телосложение", Memory = "Память", Wits = "Восприятие"}
local GOOD = "#97FBFF"
local BEST = "#F5D67A"

local function color(text, c) return "<font color='" .. c .. "'>" .. text .. "</font>" end
local function fmtPct(x) return string.format("%+.1f%%", x * 100) end
local function round(x) return math.floor(x + 0.5) end

-- The attribute a weapon scales with: its first attribute requirement (as Game.Math does).
local function weaponAttribute(weapon)
    local reqs = get(weapon, "Requirements")
    local found = nil
    if reqs ~= nil then
        pcall(function()
            for _, r in pairs(reqs) do
                local name = get(r, "Requirement")
                if name == "Strength" or name == "Finesse" or name == "Intelligence" then
                    found = name
                    break
                end
            end
        end)
    end
    return found or "Strength"
end

-- damage type -> combat ability that boosts it (fallback when GetDamageBoostByType is missing)
local TYPE_SCHOOL = {Physical = "WarriorLore", Fire = "FireSpecialist", Water = "WaterSpecialist",
    Air = "AirSpecialist", Earth = "EarthSpecialist", Poison = "EarthSpecialist"}
local loggedHero = {}
local loggedBoost = {}

-- School bonus for a damage type as a multiplier: the game's own GetDamageBoostByType, else our table.
local function typeBoost(stats, dtype)
    local ok, v = pcall(Game.Math.GetDamageBoostByType, stats, dtype)
    if ok and type(v) == "number" then
        if not loggedBoost[dtype] then
            loggedBoost[dtype] = true
            log("GetDamageBoostByType " .. tostring(dtype) .. " = " .. tostring(v))
        end
        -- a fraction (0.6) here; guard against a percent from another extender version
        if v > 5 then v = v / 100 end
        return 1 + v
    end
    local ability = TYPE_SCHOOL[tostring(dtype)]
    local perPoint = extra("CombatAbilityDamageBonus", 5) / 100
    return 1 + (ability and (get(stats, ability) or 0) * perPoint or 0)
end

-- One weapon: damage summed over damage types (unrounded), optionally "trying on" a point:
--   mod.ab     extra to the weapon multiplier (attribute or weapon ability: +5% each)
--   mod.dtype  a damage type whose school bonus goes up by mod.school (Warfare, elemental schools)
local function oneWeapon(stats, weapon, tag, mod)
    local M = Game.Math
    local okB, base = pcall(M.ComputeBaseWeaponDamage, weapon)
    local okC, cur = pcall(M.CalculateWeaponScaledDamageRanges, stats, weapon)
    if not okB or type(base) ~= "table" or not okC or type(cur) ~= "table" then
        log("weapon damage failed: " .. tostring(okB and "" or base) .. " / " .. tostring(okC and "" or cur))
        return nil
    end
    local mn, mx = 0, 0
    local dbg = {}
    for dtype, c in pairs(cur) do
        local cmin, cmax = get(c, "Min") or c[1] or 0, get(c, "Max") or c[2] or 0
        local b = base[dtype]
        local bmin = b and (get(b, "Min") or b[1]) or 0
        local ab = (bmin > 0) and cmin / bmin or 1
        local up = 1
        if mod and mod.ab and ab > 0 then up = (ab + mod.ab) / ab end
        local school = typeBoost(stats, dtype)
        local t = tostring(dtype)
        if mod and mod.dtype and (t == mod.dtype or (mod.dtype == "Earth" and t == "Poison")) then
            school = school + mod.school
        end
        mn, mx = mn + cmin * up * school, mx + cmax * up * school
        dbg[#dbg + 1] = string.format("%s cur %.0f-%.0f x%.3f", t, cmin, cmax, school)
    end
    local name = tostring(get(stats, "Name")) .. " " .. tag
    if not mod and not loggedHero[name] then
        loggedHero[name] = true
        log("damage " .. name .. ": " .. table.concat(dbg, "; ") .. string.format(" => %.1f-%.1f", mn, mx))
    end
    return mn, mx
end

local function isOffhandWeapon(off)
    return off ~= nil and get(off, "ItemType") == "Weapon" and get(off, "WeaponType") ~= "Shield"
end

-- Weapon damage as the character sheet shows it: main hand plus the off-hand weapon when dual wielding
-- (the game's DualWieldingDamagePenalty). mod as in oneWeapon; mod.attr limits an attribute point
-- to the weapons that scale with that attribute.
local function weaponDamage(stats, mod)
    local weapon = get(stats, "MainWeapon")
    if weapon == nil or Game == nil or Game.Math == nil then return nil end
    local function modFor(w)
        if mod and mod.attr and weaponAttribute(w) ~= mod.attr then return nil end
        return mod
    end
    local mn, mx = oneWeapon(stats, weapon, "main", modFor(weapon))
    if mn == nil then return nil end
    local off = get(stats, "OffHandWeapon")
    if isOffhandWeapon(off) then
        local omn, omx = oneWeapon(stats, off, "off", modFor(off))
        if omn then
            local pen = extra("DualWieldingDamagePenalty", 0.5)
            mn, mx = mn + omn * pen, mx + omx * pen
        end
    end
    return mn, mx
end

-- Real gain of a "tried on" point for the weapon: (damage with it) / (damage now) - 1.
local function weaponGain(stats, mod)
    local mn, mx = weaponDamage(stats, nil)
    if not mn or mn + mx <= 0 then return nil end
    local nmn, nmx = weaponDamage(stats, mod)
    return (nmn + nmx) / (mn + mx) - 1, mn, mx, nmn, nmx
end

-- Spells: damage = base * (1 + (Int - 10) * 5%) * (1 + school bonus); +1 point raises one of the two parts.
local function spellAttrGain(stats)
    local int = get(stats, "Intelligence") or 10
    local step = extra("DamageBoostFromAttribute", 0.05)
    return step / (1 + (int - extra("AttributeBaseValue", 10)) * step)
end

local function schoolGain(stats, ability)
    local perPoint = extra("CombatAbilityDamageBonus", 5) / 100
    return perPoint / (1 + (get(stats, ability) or 0) * perPoint)
end

local WEAPON_SCHOOLS = {"WarriorLore", "RangerLore", "RogueLore"}
local MAGIC_SCHOOLS = {"FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy"}
local SCHOOL_TYPE = {WarriorLore = "Physical", FireSpecialist = "Fire", WaterSpecialist = "Water",
    AirSpecialist = "Air", EarthSpecialist = "Earth"}
local WEAPON_ABILITIES = {SingleHanded = true, TwoHanded = true, Ranged = true, DualWielding = true}
local ABILITY_RU = {WarriorLore = "Военное дело", RangerLore = "Мастерство охоты", RogueLore = "Искусство убийства",
    SingleHanded = "Одноручное", TwoHanded = "Двуручное", Ranged = "Дальний бой", DualWielding = "Два оружия",
    FireSpecialist = "Пирокинетика", WaterSpecialist = "Гидрософистика", AirSpecialist = "Аэротеургия",
    EarthSpecialist = "Геомантия", Necromancy = "Некромантия", Summoning = "Призывание",
    Polymorph = "Превращение", Leadership = "Лидерство", Perseverance = "Стойкость", PainReflection = "Возмездие"}

-- Where does this hero's damage come from? Judged by the highest school; returns source, main magic school.
local function mainSource(stats)
    local weapon = get(stats, "MainWeapon")
    local w, m, best = 0, 0, nil
    for _, a in ipairs(WEAPON_SCHOOLS) do w = math.max(w, get(stats, a) or 0) end
    for _, a in ipairs(MAGIC_SCHOOLS) do
        local v = get(stats, a) or 0
        if v > m then m, best = v, a end
    end
    local summ = get(stats, "Summoning") or 0
    if summ > w and summ > m then return "summons" end
    if weapon ~= nil and weaponAttribute(weapon) == "Intelligence" then return "spells", best end
    if m > w then return "spells", best end
    return "weapon"
end

-- The weapon ability the game uses for the equipped weapons (Two-Handed, Ranged, Dual Wielding...).
local function weaponAbility(stats)
    local weapon = get(stats, "MainWeapon")
    if weapon == nil then return nil end
    local ok, a = pcall(Game.Math.GetWeaponAbility, stats, weapon)
    if ok and a ~= nil then return tostring(a) end
    return nil
end

local loggedCrit = false

-- Crit chance (0..1) and crit damage multiplier (1.5 = +50%) of the weapon hit, as the game has them.
local function critOf(stats)
    local chance = math.max(0, math.min(1, (get(stats, "CriticalChance") or 0) / 100))
    local weapon = get(stats, "MainWeapon")
    local mult = nil
    if weapon ~= nil then
        local ok, m = pcall(Game.Math.GetCriticalHitMultiplier, weapon, stats)
        if ok and type(m) == "number" and m > 0 then mult = m end
    end
    if mult == nil then  -- the builder's formula: weapon 150% + Scoundrel 5%/point
        mult = 1.5 + (get(stats, "RogueLore") or 0) * extra("SkillAbilityCritMultiplierPerPoint", 5) / 100
    end
    if mult > 10 then mult = mult / 100 end
    if not loggedCrit then
        loggedCrit = true
        log(string.format("crit %s: chance %.2f mult %.3f", tostring(get(stats, "Name")), chance, mult))
    end
    return chance, mult
end

-- Expected damage factor of a crit change: dc = extra chance (0.01 = +1%), dm = extra multiplier.
local function critGain(stats, dc, dm)
    local c, m = critOf(stats)
    local nc = math.min(1, c + dc)
    return (1 + nc * (m + dm - 1)) / (1 + c * (m - 1)) - 1
end

-- What one more point does to the weapon hit's expected damage (crits included), or nil.
local function weaponPointGain(stats, name)
    local weapon = get(stats, "MainWeapon")
    if weapon == nil then return nil end
    local step = extra("DamageBoostFromAttribute", 0.05)
    local perPoint = extra("CombatAbilityDamageBonus", 5) / 100
    local critPer = extra("SkillAbilityCritMultiplierPerPoint", 5) / 100
    local wa = weaponAbility(stats)
    if name == "Wits" then
        return critGain(stats, extra("CriticalBonusFromWits", 1) / 100, 0)
    elseif name == "RogueLore" then
        return critGain(stats, 0, critPer)
    elseif ATTR_RU[name] then
        if name ~= weaponAttribute(weapon) then return nil end
        return (weaponGain(stats, {ab = step, attr = name}))
    elseif WEAPON_ABILITIES[name] then
        if name ~= wa then return nil end
        local g = weaponGain(stats, {ab = step}) or 0
        if name == "Ranged" then g = (1 + g) * (1 + critGain(stats, extra("CombatAbilityCritBonus", 1) / 100, 0)) - 1 end
        if name == "TwoHanded" then g = (1 + g) * (1 + critGain(stats, 0, critPer)) - 1 end
        return g
    elseif SCHOOL_TYPE[name] then
        return (weaponGain(stats, {dtype = SCHOOL_TYPE[name], school = perPoint}))
    end
    return nil
end

local CANDIDATES = {"Strength", "Finesse", "Intelligence", "Wits", "WarriorLore", "RogueLore", "SingleHanded",
    "TwoHanded", "Ranged", "DualWielding", "FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist"}

-- Unspent points and invested values per hero, from the host's party message (PlayerUpgrade lives on the server).
-- Key: the GUID without the template name prefix.
local UPGRADES = {}
local ABILITY_INDEX = {}
for i, a in ipairs({"WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "PainReflection",
    "Ranged", "Shield", "Reflexes", "PhysicalArmorMastery", "MagicArmorMastery", "VitalityMastery", "Sourcery",
    "FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy", "Summoning", "Polymorph",
    "Telekinesis", "Repair", "Sneaking", "Pickpocket", "Thievery", "Loremaster", "Crafting", "Barter", "Charm",
    "Intimidate", "Reason", "Persuasion", "Leadership", "Luck", "DualWielding", "Wand", "Perseverance"}) do
    ABILITY_INDEX[a] = i
end
local ATTR_INDEX = {Strength = 1, Finesse = 2, Intelligence = 3, Constitution = 4, Memory = 5, Wits = 6}

local function shortGuid(g)
    g = tostring(g or "")
    if #g > 36 then return g:sub(-36) end
    return g
end

local function upgradeOf(character)
    return UPGRADES[shortGuid(get(character, "MyGuid"))]
end

-- Can one more point go here? Attributes stop at AttributeSoftCap, combat abilities at CombatAbilityCap.
local function hasRoom(up, name)
    if up == nil then return true end
    if ATTR_INDEX[name] then
        local v = (up.Attributes or {})[ATTR_INDEX[name]]
        return v == nil or v < extra("AttributeSoftCap", 40)
    end
    local v = (up.Abilities or {})[ABILITY_INDEX[name] or 0]
    return v == nil or v < extra("CombatAbilityCap", 10)
end

-- Best single point for damage in one pool ("attr" or "ability"): name, gain, source.
-- Attributes and combat abilities are separate points, so they are never compared with each other.
-- Weapon users: expected damage of a weapon hit with crits (as the builder ranks it).
local function bestPoint(stats, pool, up)
    local source, mainSchool = mainSource(stats)
    if source == "summons" then return nil, 0, source end
    local best, gain = nil, 0
    local function try(name, g)
        local k = ATTR_RU[name] and "attr" or "ability"
        if k == pool and g and g > gain and hasRoom(up, name) then best, gain = name, g end
    end
    if source == "spells" then
        try("Intelligence", spellAttrGain(stats))
        if mainSchool then try(mainSchool, schoolGain(stats, mainSchool)) end
        return best, gain, source
    end
    for _, name in ipairs(CANDIDATES) do try(name, weaponPointGain(stats, name)) end
    return best, gain, source
end

local function pointName(name)
    return ATTR_RU[name] or ABILITY_RU[name] or name
end

local POOL_RU = {attr = "очко атрибута", ability = "очко боевого умения"}

-- Hint lines for the pools the hero can spend now; with nothing to spend, what to take on the next level.
local function bestLines(character, stats, current)
    if not setting("hints_best") then return {} end
    if mainSource(stats) == "summons" then
        return {"Урон призванных существ растёт от " .. color("Призывания", BEST) .. ", а не от атрибутов"}
    end
    local up = upgradeOf(character)
    local free = {attr = up and up.AttributePoints, ability = up and up.CombatAbilityPoints}
    local out, later = {}, {}
    for _, pool in ipairs({"attr", "ability"}) do
        local best, gain, source = bestPoint(stats, pool, up)
        if best then
            local what = source == "spells" and "заклинания" or "оружие"
            if free[pool] ~= nil and free[pool] <= 0 then
                later[#later + 1] = color(pointName(best), BEST)
            elseif best == current then
                out[#out + 1] = color("Лучшее " .. POOL_RU[pool] .. " для урона сейчас (" .. what .. ")", BEST)
            else
                out[#out + 1] = "Лучшее " .. POOL_RU[pool] .. ": " .. color(pointName(best), BEST)
                    .. " (" .. what .. ", " .. fmtPct(gain) .. ")"
            end
        end
    end
    if #later > 0 then
        out[#out + 1] = (#out == 0 and "Свободных очков нет. " or "") .. "На следующем уровне: " .. table.concat(later, ", ")
    end
    return out
end

local function weaponLines(lines, g, mn, mx, nmn, nmx)
    if not g then return end
    lines[#lines + 1] = string.format("+1: урон оружия %d-%d, станет %d-%d", round(mn), round(mx), round(nmn), round(nmx))
    lines[#lines + 1] = "реальный прирост урона: " .. color(fmtPct(g), BEST)
end

local function attributeLines(character, attr)
    local stats = get(character, "Stats")
    if stats == nil then return {} end
    local lines = {}
    local weapon = get(stats, "MainWeapon")
    local off = get(stats, "OffHandWeapon")
    local step = extra("DamageBoostFromAttribute", 0.05)
    if weapon ~= nil and (attr == weaponAttribute(weapon) or (isOffhandWeapon(off) and attr == weaponAttribute(off))) then
        weaponLines(lines, weaponGain(stats, {ab = step, attr = attr}))
    end
    local wAttr = weapon ~= nil and weaponAttribute(weapon) or nil
    if (attr == "Strength" or attr == "Finesse") and wAttr and #lines == 0 then
        -- e.g. an assassin with daggers looking at Strength: say plainly that it does nothing for damage
        lines[#lines + 1] = "Урон оружия в руках не растёт: оно бьёт от " .. color(ATTR_RU[wAttr] or wAttr, BEST)
            .. ". Качать стоит только под требования брони или оружия"
    end
    if attr == "Intelligence" then
        lines[#lines + 1] = "+1: урон заклинаний, реальный прирост: " .. color(fmtPct(spellAttrGain(stats)), BEST)
    elseif attr == "Wits" and get(stats, "MainWeapon") ~= nil then
        lines[#lines + 1] = "+1: ожидаемый урон оружия с учётом критов: " .. color(fmtPct(weaponPointGain(stats, "Wits") or 0), BEST)
    elseif attr == "Constitution" then
        local maxVit = get(stats, "MaxVitality") or 0
        local con = get(stats, "Constitution") or 10
        local per = extra("VitalityBoostFromAttribute", 0.07)
        local gain = maxVit * per / (1 + (con - extra("AttributeBaseValue", 10)) * per)
        lines[#lines + 1] = string.format("+1: около +%d здоровья", round(gain))
    end
    for _, b in ipairs(bestLines(character, stats, attr)) do lines[#lines + 1] = b end
    return lines
end

local function abilityLines(character, ability)
    local stats = get(character, "Stats")
    if stats == nil or ABILITY_RU[ability] == nil then return {} end
    local lines = {}
    local step = extra("DamageBoostFromAttribute", 0.05)
    local perPoint = extra("CombatAbilityDamageBonus", 5) / 100
    if WEAPON_ABILITIES[ability] then
        if weaponAbility(stats) == ability then
            weaponLines(lines, weaponGain(stats, {ab = step}))
            if ability == "Ranged" or ability == "TwoHanded" then
                lines[#lines + 1] = "с учётом критов: " .. color(fmtPct(weaponPointGain(stats, ability) or 0), BEST)
            end
        else
            lines[#lines + 1] = "Не влияет на урон оружия, которое сейчас в руках"
        end
    elseif SCHOOL_TYPE[ability] then
        local g = weaponGain(stats, {dtype = SCHOOL_TYPE[ability], school = perPoint})
        if g and g > 0.0005 then
            lines[#lines + 1] = "+1: урон оружия, реальный прирост: " .. color(fmtPct(g), BEST)
        end
        local what = ability == "WarriorLore" and "физические навыки" or "заклинания этой школы"
        lines[#lines + 1] = "+1: " .. what .. ", реальный прирост: " .. color(fmtPct(schoolGain(stats, ability)), BEST)
    elseif ability == "RogueLore" then
        if get(stats, "MainWeapon") ~= nil then
            lines[#lines + 1] = "+1: ожидаемый урон оружия с учётом критов: " .. color(fmtPct(weaponPointGain(stats, "RogueLore") or 0), BEST)
        end
    elseif ability == "Necromancy" then
        lines[#lines + 1] = "+1: заклинания этой школы, реальный прирост: " .. color(fmtPct(schoolGain(stats, ability)), BEST)
    end
    for _, b in ipairs(bestLines(character, stats, ability)) do lines[#lines + 1] = b end
    return lines
end

-- skill stats "Ability" -> the combat ability that boosts it
local SKILL_SCHOOL = {Fire = "FireSpecialist", Water = "WaterSpecialist", Air = "AirSpecialist",
    Earth = "EarthSpecialist", Death = "Necromancy", Warrior = "WarriorLore"}

-- Skills: how much +1 Intelligence or +1 in the skill's school adds to its damage.
local function skillLines(character, skillId)
    local stats = get(character, "Stats")
    if stats == nil then return {} end
    local M = Game.Math
    local getStat = (Ext.Stats and Ext.Stats.Get) or Ext.GetStat
    local okS, skill = pcall(getStat, skillId)
    if not okS or skill == nil then return {} end
    if get(skill, "UseWeaponDamage") == "Yes" then return {} end
    local okR, ranges = pcall(M.GetSkillDamageRange, stats, skill)
    local okA, scale = pcall(M.GetSkillAttributeDamageScale, skill, stats)
    if not okR or type(ranges) ~= "table" then
        log("skill " .. tostring(skillId) .. ": GetSkillDamageRange failed " .. tostring(ranges))
        return {}
    end
    -- GetSkillDamageRange already includes the school bonus (checked against Fane's tooltips: within 1%),
    -- and the game shows the damage itself, so we only add what it does not show: the gain per point.
    local total = 0
    for _, r in pairs(ranges) do
        total = total + (get(r, "Min") or r[1] or 0) + (get(r, "Max") or r[2] or 0)
    end
    if total <= 0 then return {} end
    local lines = {}
    if okA and type(scale) == "number" and scale > 0 then
        local attr = "Intelligence"
        lines[#lines + 1] = "+1 " .. ATTR_RU[attr] .. ": урон " .. color(fmtPct(extra("DamageBoostFromAttribute", 0.05) / scale), BEST)
    end
    local school = SKILL_SCHOOL[tostring(get(skill, "Ability"))]
    if school then
        lines[#lines + 1] = "+1 " .. ABILITY_RU[school] .. ": урон " .. color(fmtPct(schoolGain(stats, school)), BEST)
    end
    return lines
end

-- Our block: one tooltip element with a gold header, or appended to a description element if that fails.
local function addBlock(tooltip, lines, descType)
    if #lines == 0 then return end
    local text = color("DOS2 Builder", BEST) .. "<br>" .. color(table.concat(lines, "<br>"), GOOD)
    if descType == "SkillDescription" or descType == "ItemDescription" then
        -- appended to the game's own description: an empty line and a title rule keep the two apart
        text = "<br>" .. color("— DOS2 Builder —", BEST) .. "<br>" .. color(table.concat(lines, "<br>"), GOOD)
    end
    if descType == nil then
        local ok = pcall(function() tooltip:AppendElement({Type = "StatsPercentageBoost", Label = text}) end)
        if ok then return end
        descType = "StatsDescription"
    elseif descType == "SkillDescription" or descType == "ItemDescription" then
        -- a second description element at the end of the tooltip, below properties and range
        local ok = pcall(function() tooltip:AppendElement({Type = descType, Label = text}) end)
        if ok then return end
    end
    local okD, err = pcall(function()
        local desc = tooltip:GetElement(descType)
        desc.Label = desc.Label .. "<br><br>" .. text
    end)
    if not okD then log("could not add to tooltip (" .. tostring(descType) .. "): " .. tostring(err)) end
end

local seen = {}
local function logLayout(kind, key, tooltip)
    local id = kind .. ":" .. key
    if seen[id] then return end
    seen[id] = true
    log(kind .. " tooltip: " .. key)
    pcall(function()
        for i, el in pairs(tooltip.Data) do
            local parts = {}
            for k, v in pairs(el) do
                if type(v) ~= "table" then parts[#parts + 1] = tostring(k) .. "=" .. tostring(v):sub(1, 60) end
            end
            log("   [" .. tostring(i) .. "] " .. table.concat(parts, " | "))
        end
    end)
end

local function guarded(kind, fn, character, key, tooltip, descType)
    logLayout(kind, key, tooltip)
    local ok, lines = pcall(fn, character, key)
    if not ok then
        log(kind .. " hint failed for " .. key .. ": " .. tostring(lines))
        return
    end
    addBlock(tooltip, lines, descType)
end

local function onStatTooltip(character, stat, tooltip)
    lastCharacter = character
    if not setting("hints_attributes") then return end
    local key = tostring(stat)
    if ATTR_RU[key] == nil then return end
    guarded("stat", attributeLines, character, key, tooltip)
end

local function onAbilityTooltip(character, ability, tooltip)
    lastCharacter = character
    if not setting("hints_abilities") then return end
    guarded("ability", abilityLines, character, tostring(ability), tooltip)
end

local function onSkillTooltip(character, skill, tooltip)
    lastCharacter = character
    if not setting("hints_skills") then return end
    guarded("skill", skillLines, character, tostring(skill), tooltip, "SkillDescription")
end


-- ---------- items: what a piece of gear changes against the one worn in the same slot ----------
-- The item tooltip does not say for whom it is shown: the hero picked in the hotbar, else the last hero
-- whose sheet tooltip was open.
local getCharC = (Ext.Entity and Ext.Entity.GetCharacter) or Ext.GetCharacter
local loggedActive = false

local function activeCharacter()
    local ok, ch = pcall(function()
        local getUI = (Ext.UI and Ext.UI.GetByType) or Ext.GetUIByType
        local id = (Ext.UI and Ext.UI.TypeID and Ext.UI.TypeID.hotBar) or 40
        local h = getUI(id):GetRoot().hotbar_mc.characterHandle
        local toHandle = (Ext.UI and Ext.UI.DoubleToHandle) or Ext.DoubleToHandle
        return getCharC(toHandle(h))
    end)
    if ok and ch ~= nil then return ch end
    if not loggedActive then
        loggedActive = true
        log("active character from the hotbar failed: " .. tostring(ch) .. "; using the last sheet tooltip's hero")
    end
    return lastCharacter
end

local ITEM_ATTRS = {{"StrengthBoost", "Strength"}, {"FinesseBoost", "Finesse"}, {"IntelligenceBoost", "Intelligence"},
    {"ConstitutionBoost", "Constitution"}, {"MemoryBoost", "Memory"}, {"WitsBoost", "Wits"}}
local ITEM_ABILITIES = {"WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "Ranged",
    "DualWielding", "FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy",
    "Summoning", "Polymorph", "Leadership", "Perseverance", "PainReflection"}
local SLOT_RU = {Helmet = "шлем", Breast = "доспех", Leggings = "поножи", Weapon = "оружие", Shield = "щит",
    Ring = "кольцо", Belt = "пояс", Boots = "сапоги", Gloves = "перчатки", Amulet = "амулет"}
local BAD = "#FF8A7A"

-- Armor and bonuses of an item: the sum over its stats blocks (base + generated boosts + runes).
local function itemTotals(st)
    local t = {}
    local function add(k, v) if type(v) == "number" and v ~= 0 then t[k] = (t[k] or 0) + v end end
    pcall(function()
        for _, ds in pairs(get(st, "DynamicStats") or {}) do
            add("ArmorValue", get(ds, "ArmorValue"))
            add("MagicArmorValue", get(ds, "MagicArmorValue"))
            add("VitalityBoost", get(ds, "VitalityBoost"))
            add("CriticalChance", get(ds, "CriticalChance"))
            for _, a in ipairs(ITEM_ATTRS) do add(a[2], get(ds, a[1])) end
            for _, a in ipairs(ITEM_ABILITIES) do add(a, get(ds, a)) end
        end
    end)
    return t
end

local function signed(n, unit)
    local text = string.format("%+d%s", round(n), unit or "")
    return color(text, n > 0 and GOOD or BAD)
end

local loggedSlot = false
local function wornIn(stats, slot)
    local ok, it = pcall(function() return stats:GetItemBySlot(slot) end)
    if ok then return it end
    if not loggedSlot then
        loggedSlot = true
        log("GetItemBySlot failed: " .. tostring(it) .. "; weapons only")
    end
    if slot == "Weapon" then return get(stats, "MainWeapon") end
    if slot == "Shield" then return get(stats, "OffHandWeapon") end
    return false   -- unknown: no comparison at all
end

local NAMES = {ArmorValue = "физ. броня", MagicArmorValue = "маг. броня", VitalityBoost = "здоровье",
    CriticalChance = "шанс крита"}

local function itemLines(character, item)
    local stats = get(character, "Stats")
    local cand = get(item, "Stats")
    if stats == nil or cand == nil then return {} end
    local slot = tostring(get(cand, "ItemSlot"))
    if SLOT_RU[slot] == nil then return {} end
    local worn = wornIn(stats, slot)
    if worn == false then return {} end
    local lines = {}
    local name = tostring(get(character, "DisplayName") or get(stats, "Name") or "")
    lines[#lines + 1] = (worn and "Против надетого (" .. SLOT_RU[slot] .. ")" or "Слот пуст (" .. SLOT_RU[slot] .. ")")
        .. (name ~= "" and ", " .. name or "") .. ":"

    if slot == "Weapon" or (slot == "Shield" and get(cand, "WeaponType") ~= "Shield") then
        local cmn, cmx = oneWeapon(stats, cand, "cand")
        if cmn then
            local wmn, wmx = 0, 0
            if worn then wmn, wmx = oneWeapon(stats, worn, "worn") end
            wmn, wmx = wmn or 0, wmx or 0
            local now, new = (wmn + wmx) / 2, (cmn + cmx) / 2
            local pct = now > 0 and (new / now - 1) or 0
            lines[#lines + 1] = string.format("урон %d-%d против %d-%d", round(cmn), round(cmx), round(wmn), round(wmx))
                .. (now > 0 and (": " .. color(fmtPct(pct), pct >= 0 and GOOD or BAD)) or "")
        end
    end

    local a, b = itemTotals(cand), worn and itemTotals(worn) or {}
    local diffs = {}
    for _, k in ipairs({"ArmorValue", "MagicArmorValue", "VitalityBoost", "CriticalChance"}) do
        local d = (a[k] or 0) - (b[k] or 0)
        if d ~= 0 then diffs[#diffs + 1] = NAMES[k] .. " " .. signed(d, (k == "VitalityBoost" or k == "CriticalChance") and "%" or "") end
    end
    for _, at in ipairs(ITEM_ATTRS) do
        local d = (a[at[2]] or 0) - (b[at[2]] or 0)
        if d ~= 0 then diffs[#diffs + 1] = ATTR_RU[at[2]] .. " " .. signed(d) end
    end
    for _, ab in ipairs(ITEM_ABILITIES) do
        local d = (a[ab] or 0) - (b[ab] or 0)
        if d ~= 0 then diffs[#diffs + 1] = (ABILITY_RU[ab] or ab) .. " " .. signed(d) end
    end
    if #diffs > 0 then
        for i = 1, #diffs, 3 do   -- three per line keeps the tooltip narrow
            lines[#lines + 1] = table.concat({diffs[i], diffs[i + 1], diffs[i + 2]}, ", ")
        end
    elseif #lines == 1 then
        return {}   -- the very item worn now, or nothing to compare
    end
    return lines
end

local function onItemTooltip(item, tooltip)
    if not setting("hints_items") then return end
    local ch = activeCharacter()
    if ch == nil then return end
    local key = tostring(get(get(item, "Stats"), "Name") or "item")
    logLayout("item", key, tooltip)
    local ok, lines = pcall(itemLines, ch, item)
    if not ok then
        log("item hint failed for " .. key .. ": " .. tostring(lines))
        return
    end
    addBlock(tooltip, lines, "ItemDescription")
end

local registered = false
local function register()
    if registered then return end
    local ok, err = pcall(function() Game.Tooltip.RegisterListener("Stat", nil, onStatTooltip) end)
    registered = ok
    log(ok and "tooltip listener registered" or ("tooltip register failed: " .. tostring(err)))
    if ok then
        local okA, errA = pcall(function() Game.Tooltip.RegisterListener("Ability", nil, onAbilityTooltip) end)
        if not okA then log("ability listener failed: " .. tostring(errA)) end
        local okS, errS = pcall(function() Game.Tooltip.RegisterListener("Skill", nil, onSkillTooltip) end)
        if not okS then log("skill listener failed: " .. tostring(errS)) end
        local okI, errI = pcall(function() Game.Tooltip.RegisterListener("Item", nil, onItemTooltip) end)
        log(okI and "item listener registered" or ("item listener failed: " .. tostring(errI)))
    end
end

-- The host sends the party; save it here too, so the builder works on every player's PC.
local REPORT_ABILITIES = {"WarriorLore", "RangerLore", "RogueLore", "SingleHanded", "TwoHanded", "Ranged",
    "DualWielding", "FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy",
    "Summoning"}
local ATTR_ORDER = {"Strength", "Finesse", "Intelligence", "Constitution", "Memory", "Wits"}

local function strip(s) return (s:gsub("<[^>]+>", "")) end

-- Every hint for every hero, written once per party update: a check without hovering anything.
local function writeReport(payload)
    local okJ, data = pcall(Ext.Json.Parse, payload)
    if not okJ or type(data) ~= "table" then return end
    local getChar = (Ext.Entity and Ext.Entity.GetCharacter) or Ext.GetCharacter
    local out = {}
    for _, h in ipairs(data.heroes or {}) do
        local okC, ch = pcall(getChar, h.guid)
        out[#out + 1] = "== " .. tostring(h.name)
        if okC and ch then
            for _, a in ipairs(ATTR_ORDER) do
                local ok, lines = pcall(attributeLines, ch, a)
                out[#out + 1] = "  " .. ATTR_RU[a] .. ": " .. (ok and strip(table.concat(lines, " | ")) or ("ERROR " .. tostring(lines)))
            end
            for _, a in ipairs(REPORT_ABILITIES) do
                local ok, lines = pcall(abilityLines, ch, a)
                out[#out + 1] = "  " .. ABILITY_RU[a] .. ": " .. (ok and strip(table.concat(lines, " | ")) or ("ERROR " .. tostring(lines)))
            end
        else
            out[#out + 1] = "  character not found on this client: " .. tostring(ch)
        end
    end
    pcall(save, DIR .. "hints_report.txt", table.concat(out, "\n"))
end

local lastPayload = nil
local function onParty(_, payload)
    if type(payload) == "string" and #payload > 2 and payload ~= lastPayload then
        lastPayload = payload
        pcall(save, DIR .. "party.json", payload)
        local parse = (Ext.Json and Ext.Json.Parse) or Ext.JsonParse
        local okJ, data = pcall(parse, payload)
        if okJ and type(data) == "table" then
            for _, h in ipairs(data.heroes or {}) do
                if h.guid and h.upgrade then UPGRADES[shortGuid(h.guid)] = h.upgrade end
            end
        end
        if setting("hints_report") then
            local ok, err = pcall(writeReport, payload)
            if not ok then log("report failed: " .. tostring(err)) end
        end
    end
end
local okNet = pcall(Ext.RegisterNetListener, "DOS2B_Party", onParty)
if not okNet then
    okNet = pcall(function()
        Ext.Events.NetMessageReceived:Subscribe(function(e)
            if e.Channel == "DOS2B_Party" then onParty(e.Channel, e.Payload) end
        end)
    end)
end
log(okNet and "party listener registered" or "party listener failed")

-- ---------- points from the app: this player's app leaves a command, the host's server spends the points ----
-- The app writes DOS2Builder/commands.json {id, heroes = [...]}. Once a second this client looks at it; a new
-- id goes to the server (on the host: this same machine), and the server's answer is saved as
-- commands_ack.json for the app. An id already answered is never sent again (also after a restart).
local loadFile = (Ext.IO and Ext.IO.LoadFile) or Ext.LoadFile
local parseJson = (Ext.Json and Ext.Json.Parse) or Ext.JsonParse
local sentId = nil
local checkedAt = -1e9

local function answeredId()
    local ok, text = pcall(loadFile, DIR .. "commands_ack.json")
    if not ok or type(text) ~= "string" or #text == 0 then return nil end
    local okJ, t = pcall(parseJson, text)
    return okJ and type(t) == "table" and t.id or nil
end

local function checkCommands()
    if now() - checkedAt < 1000 then return end
    checkedAt = now()
    if not setting("apply_from_app") then return end
    local ok, text = pcall(loadFile, DIR .. "commands.json")
    if not ok or type(text) ~= "string" or #text < 3 then return end
    local okJ, cmd = pcall(parseJson, text)
    if not okJ or type(cmd) ~= "table" or type(cmd.id) ~= "string" then return end
    if cmd.id == sentId or cmd.id == answeredId() then return end
    sentId = cmd.id
    local sent = pcall(function() Ext.Net.PostMessageToServer("DOS2B_Apply", text) end)
    if not sent then sent = pcall(Ext.PostMessageToServer, "DOS2B_Apply", text) end
    log("command " .. cmd.id .. (sent and " sent to the host" or " NOT sent"))
end

local function onResult(_, payload)
    pcall(save, DIR .. "commands_ack.json", payload)
    log("answer from the host saved")
end

local okResult = pcall(Ext.RegisterNetListener, "DOS2B_Result", onResult)
if not okResult then
    okResult = pcall(function()
        Ext.Events.NetMessageReceived:Subscribe(function(e)
            if e.Channel == "DOS2B_Result" then onResult(e.Channel, e.Payload) end
        end)
    end)
end
local okTick = pcall(function()
    Ext.Events.Tick:Subscribe(function() pcall(checkCommands) end)
end)
if not okTick then okTick = pcall(Ext.RegisterListener, "Tick", function() pcall(checkCommands) end) end
log("commands: " .. (okResult and "answer listener ok" or "answer listener FAILED") .. ", "
    .. (okTick and "tick ok" or "tick FAILED"))

-- ---------- self-test, client part: one ping to the server when a game is loaded with the test switched on ----
local pinged = false
local function onPong(_, payload)
    log("self-test: " .. tostring(payload) .. " (server -> this client works)")
end
if not pcall(Ext.RegisterNetListener, "DOS2B_Pong", onPong) then
    pcall(function()
        Ext.Events.NetMessageReceived:Subscribe(function(e)
            if e.Channel == "DOS2B_Pong" then onPong(e.Channel, e.Payload) end
        end)
    end)
end
local pingAt = -1e9
local function maybePing()
    if pinged or now() - pingAt < 2000 then return end
    pingAt = now()
    settingsAt = -1e9
    setting("selftest")
    if type(SETTINGS.selftest) ~= "string" then return end
    local okS, state = pcall(function()
        return (Ext.Client and Ext.Client.GetGameState and Ext.Client.GetGameState()) or Ext.GetGameState()
    end)
    if not okS or tostring(state) ~= "Running" then return end   -- only in a loaded game, not in the menu
    pinged = true
    local sent = pcall(function() Ext.Net.PostMessageToServer("DOS2B_Ping", "ping") end)
    if not sent then sent = pcall(Ext.PostMessageToServer, "DOS2B_Ping", "ping") end
    log("self-test: ping " .. (sent and "sent" or "NOT sent"))
end
local okPingTick = pcall(function() Ext.Events.Tick:Subscribe(function() pcall(maybePing) end) end)
if not okPingTick then pcall(Ext.RegisterListener, "Tick", function() pcall(maybePing) end) end

-- self-test v3: the server changed a hero; what does this client see?
local function onLook(_, payload)
    local parse = (Ext.Json and Ext.Json.Parse) or Ext.JsonParse
    local ok, data = pcall(parse, payload)
    if not ok or type(data) ~= "table" then return end
    local ch = getCharC(data.guid)
    local stats = get(ch, "Stats")
    local attrs = {}
    pcall(function()
        for i, x in pairs(get(get(ch, "PlayerUpgrade"), "Attributes") or {}) do attrs[#attrs + 1] = tostring(x) end
    end)
    log(string.format("self-test look (%s): client sees BaseStrength %s Strength %s upgrade [%s]", tostring(data.tag),
        tostring(get(stats, "BaseStrength")), tostring(get(stats, "Strength")), table.concat(attrs, ",")))
end
if not pcall(Ext.RegisterNetListener, "DOS2B_Look", onLook) then
    pcall(function()
        Ext.Events.NetMessageReceived:Subscribe(function(e)
            if e.Channel == "DOS2B_Look" then onLook(e.Channel, e.Payload) end
        end)
    end)
end

register()
if not registered and Ext.Events and Ext.Events.SessionLoaded then
    Ext.Events.SessionLoaded:Subscribe(register)
end
log("DOS2 Builder client loaded")
