-- DOS2 Builder: hints in the character sheet tooltips (client side, read-only).
-- Hover an attribute: "+1 Finesse: weapon damage 412-455, becomes 431-476 (+4.6%)" and the best attribute for damage.

if DOS2B_CLIENT_LOADED then return end
DOS2B_CLIENT_LOADED = true

local DIR = "DOS2Builder/"
local save = (Ext.IO and Ext.IO.SaveFile) or Ext.SaveFile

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

local function extra(name, default)
    local v = get(Ext.ExtraData, name)
    if type(v) == "number" then return v end
    return default
end

local ATTR_RU = {Strength = "Сила", Finesse = "Ловкость", Intelligence = "Интеллект",
    Constitution = "Телосложение", Memory = "Память", Wits = "Восприятие"}
local DAMAGE_ATTRS = {"Strength", "Finesse", "Intelligence"}
local GOOD = "#97FBFF"
local BEST = "#F5D67A"

local function color(text, c) return "<font color='" .. c .. "'>" .. text .. "</font>" end
local function fmtPct(x) return string.format("%+.1f%%", x * 100) end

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

local function sumRanges(t)
    local mn, mx = 0, 0
    for _, d in pairs(t) do
        mn = mn + (get(d, "Min") or d[1] or 0)
        mx = mx + (get(d, "Max") or d[2] or 0)
    end
    return mn, mx
end

local loggedDamage = false
-- damage type -> combat ability that boosts it (DE: 5% per point, multiplied after the attribute part)
local TYPE_SCHOOL = {Physical = "WarriorLore", Fire = "FireSpecialist", Water = "WaterSpecialist",
    Air = "AirSpecialist", Earth = "EarthSpecialist", Poison = "EarthSpecialist"}

local loggedHero = {}
local loggedMath = false

-- Main weapon damage as the character sheet shows it, and with +1 in the weapon's attribute.
-- Game.Math.CalculateWeaponScaledDamageRanges: per damage type, base * (1 + DamageBoost + ability + attribute),
-- rounded up. The sheet then applies each type's school bonus (5% per point).
local loggedBoost = {}

-- School bonus for a damage type as a multiplier: the game's own GetDamageBoostByType, else our table.
local function typeBoost(stats, dtype)
    local M = Game.Math
    local ok, v = pcall(M.GetDamageBoostByType, stats, dtype)
    if ok and type(v) == "number" then
        if not loggedBoost[dtype] then
            loggedBoost[dtype] = true
            log("GetDamageBoostByType " .. tostring(dtype) .. " = " .. tostring(v))
        end
        -- the engine returns a fraction (0.6) or percent (60) depending on the version
        if v > 5 then v = v / 100 end
        return 1 + v
    end
    local ability = TYPE_SCHOOL[tostring(dtype)]
    local perPoint = extra("CombatAbilityDamageBonus", 5) / 100
    return 1 + (ability and (get(stats, ability) or 0) * perPoint or 0)
end

-- One weapon: damage now and with +1 in its attribute, summed over damage types (unrounded).
local function oneWeapon(stats, weapon, tag)
    local M = Game.Math
    local okB, base = pcall(M.ComputeBaseWeaponDamage, weapon)
    local okC, cur = pcall(M.CalculateWeaponScaledDamageRanges, stats, weapon)
    if not okB or type(base) ~= "table" or not okC or type(cur) ~= "table" then
        log("weapon damage failed: " .. tostring(okB and "" or base) .. " / " .. tostring(okC and "" or cur))
        return nil
    end
    local step = extra("DamageBoostFromAttribute", 0.05)
    local mn, mx, nmn, nmx = 0, 0, 0, 0
    local dbg = {}
    for dtype, c in pairs(cur) do
        local cmin, cmax = get(c, "Min") or c[1] or 0, get(c, "Max") or c[2] or 0
        local b = base[dtype]
        local bmin = b and (get(b, "Min") or b[1]) or 0
        local ab = (bmin > 0) and cmin / bmin or 1
        local up = (ab > 0) and (ab + step) / ab or 1
        local school = typeBoost(stats, dtype)
        mn, mx = mn + cmin * school, mx + cmax * school
        nmn, nmx = nmn + cmin * up * school, nmx + cmax * up * school
        dbg[#dbg + 1] = string.format("%s cur %.0f-%.0f x%.3f", tostring(dtype), cmin, cmax, school)
    end
    local name = tostring(get(stats, "Name")) .. " " .. tag
    if not loggedHero[name] then
        loggedHero[name] = true
        log("damage " .. name .. ": " .. table.concat(dbg, "; ") .. string.format(" => %.1f-%.1f", mn, mx))
    end
    return mn, mx, nmn, nmx
end

-- Main weapon damage as the character sheet shows it (plus the off-hand weapon when dual wielding,
-- with the game's DualWieldingDamagePenalty), and with +1 in the main weapon's attribute.
local function weaponDamage(stats)
    local weapon = get(stats, "MainWeapon")
    if weapon == nil or Game == nil or Game.Math == nil then return nil end
    if not loggedMath then
        loggedMath = true
        log("ExtraData DualWieldingDamagePenalty = " .. tostring(extra("DualWieldingDamagePenalty", -1)))
    end
    local mn, mx, nmn, nmx = oneWeapon(stats, weapon, "main")
    if mn == nil then return nil end
    local off = get(stats, "OffHandWeapon")
    if off ~= nil and get(off, "ItemType") == "Weapon" and get(off, "WeaponType") ~= "Shield" then
        local omn, omx, onmn, onmx = oneWeapon(stats, off, "off")
        if omn then
            local pen = extra("DualWieldingDamagePenalty", 0.5)
            -- the off-hand weapon scales with its own attribute; +1 only helps it if it is the same one
            if weaponAttribute(off) ~= weaponAttribute(weapon) then onmn, onmx = omn, omx end
            mn, mx = mn + omn * pen, mx + omx * pen
            nmn, nmx = nmn + onmn * pen, nmx + onmx * pen
        end
    end
    local function r(x) return math.floor(x + 0.5) end
    return r(mn), r(mx), r(nmn), r(nmx), weaponAttribute(weapon)
end

-- Spells: +1 Intelligence adds 5% to the attribute part of the multiplier.
local function spellGain(stats)
    local int = get(stats, "Intelligence") or 10
    local step = extra("DamageBoostFromAttribute", 0.05)
    return step / (1 + (int - extra("AttributeBaseValue", 10)) * step)
end

local WEAPON_SCHOOLS = {"WarriorLore", "RangerLore", "RogueLore"}
local MAGIC_SCHOOLS = {"FireSpecialist", "WaterSpecialist", "AirSpecialist", "EarthSpecialist", "Necromancy",
    "Summoning"}

-- Where does this hero's damage come from: the weapon or spells? Judged by the highest school.
local function mainSource(stats, wAttr)
    if wAttr == "Intelligence" then return "spells" end
    local w, m = 0, 0
    for _, a in ipairs(WEAPON_SCHOOLS) do w = math.max(w, get(stats, a) or 0) end
    for _, a in ipairs(MAGIC_SCHOOLS) do m = math.max(m, get(stats, a) or 0) end
    if m > w then return "spells" end
    return "weapon"
end

local function hintLines(character, attr)
    local stats = get(character, "Stats")
    if stats == nil then return {} end
    local lines = {}
    local mn, mx, nmn, nmx, wAttr = weaponDamage(stats)
    local weaponGain = (mn and mn > 0) and ((nmn + nmx) / (mn + mx) - 1) or 0
    local intGain = spellGain(stats)
    local source = mainSource(stats, wAttr)

    if attr == wAttr and mn then
        lines[#lines + 1] = string.format("+1: урон оружия %d-%d, станет %d-%d", mn, mx, nmn, nmx)
        lines[#lines + 1] = "реальный прирост урона: " .. color(fmtPct(weaponGain), BEST)
    end
    if attr == "Intelligence" then
        lines[#lines + 1] = "+1: урон заклинаний, реальный прирост: " .. color(fmtPct(intGain), BEST)
    elseif attr == "Constitution" then
        local maxVit = get(stats, "MaxVitality") or 0
        local con = get(stats, "Constitution") or 10
        local per = extra("VitalityBoostFromAttribute", 0.07)
        local gain = maxVit * per / (1 + (con - extra("AttributeBaseValue", 10)) * per)
        lines[#lines + 1] = string.format("+1: около +%d здоровья", math.floor(gain + 0.5))
    end

    local best, bestGain
    if source == "spells" then
        best, bestGain = "Intelligence", intGain
    elseif mn then
        best, bestGain = wAttr, weaponGain
    end
    if best then
        local what = source == "spells" and "заклинания" or "оружие"
        if best == attr then
            lines[#lines + 1] = color("Это лучший атрибут для урона (" .. what .. ")", BEST)
        else
            lines[#lines + 1] = "Лучше для урона: " .. color(ATTR_RU[best], BEST) .. " (" .. what .. ", " ..
                fmtPct(bestGain) .. ")"
        end
    end
    return lines
end

local seen = {}
local function onStatTooltip(character, stat, tooltip)
    local key = tostring(stat)
    if not seen[key] then
        seen[key] = true
        log("stat tooltip: " .. key)
        -- layout of the game's tooltip, to place our block well
        pcall(function()
            for i, el in pairs(tooltip.Data) do
                local parts = {}
                for k, v in pairs(el) do
                    if type(v) ~= "table" then parts[#parts + 1] = tostring(k) .. "=" .. tostring(v):sub(1, 80) end
                end
                log("   [" .. tostring(i) .. "] " .. table.concat(parts, " | "))
            end
        end)
    end
    if ATTR_RU[key] == nil then return end
    local ok, lines = pcall(hintLines, character, key)
    if not ok then
        log("hint failed for " .. key .. ": " .. tostring(lines))
        return
    end
    if #lines == 0 then return end
    local text = color("DOS2 Builder", BEST) .. "<br>" .. color(table.concat(lines, "<br>"), GOOD)
    local added = pcall(function()
        tooltip:AppendElement({Type = "StatsPercentageBoost", Label = text})
    end)
    if not added then
        local okD, err = pcall(function()
            local desc = tooltip:GetElement("StatsDescription")
            desc.Label = desc.Label .. "<br><br>" .. text
        end)
        if not okD then log("could not add to tooltip: " .. tostring(err)) end
    end
end

local registered = false
local function register()
    if registered then return end
    local ok, err = pcall(function()
        Game.Tooltip.RegisterListener("Stat", nil, onStatTooltip)
    end)
    registered = ok
    log(ok and "tooltip listener registered" or ("tooltip register failed: " .. tostring(err)))
end

register()
if not registered and Ext.Events and Ext.Events.SessionLoaded then
    Ext.Events.SessionLoaded:Subscribe(register)
end
log("DOS2 Builder client loaded")
