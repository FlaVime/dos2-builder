"""Hero model: what the player has chosen. Pure data, saved as JSON (one file per hero profile)."""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field

from .gamedata import ATTRIBUTES, CIVIL, COMBAT_ABILITIES

RACES = {
    "human": "Человек", "elf": "Эльф", "dwarf": "Гном", "lizard": "Ящер", "undead": "Нежить",
}

# id: (name, scaling attribute, handling, default damage type)
# handling: "1h" one-handed melee, "2h" two-handed melee (incl. staves, spears), "ranged", "wand"
WEAPONS = {
    "sword_1h":  ("Меч", "strength", "1h", "Physical"),
    "axe_1h":    ("Топор", "strength", "1h", "Physical"),
    "mace_1h":   ("Булава", "strength", "1h", "Physical"),
    "dagger":    ("Кинжал", "finesse", "1h", "Physical"),
    "wand":      ("Жезл", "intelligence", "wand", "Fire"),
    "sword_2h":  ("Двуручный меч", "strength", "2h", "Physical"),
    "axe_2h":    ("Двуручный топор", "strength", "2h", "Physical"),
    "mace_2h":   ("Молот", "strength", "2h", "Physical"),
    "spear":     ("Копьё", "finesse", "2h", "Physical"),
    "staff":     ("Посох", "intelligence", "2h", "Fire"),
    "bow":       ("Лук", "finesse", "ranged", "Physical"),
    "crossbow":  ("Арбалет", "finesse", "ranged", "Physical"),
}
UNARMED = ("Без оружия", "strength", "1h", "Physical")

# slot id: (name, allowed kinds)
SLOTS = {
    "helmet":    ("Шлем", ["helmet"]),
    "amulet":    ("Амулет", ["amulet"]),
    "chest":     ("Нагрудник", ["chest"]),
    "gloves":    ("Перчатки", ["gloves"]),
    "belt":      ("Пояс", ["belt"]),
    "legs":      ("Поножи", ["legs"]),
    "boots":     ("Сапоги", ["boots"]),
    "ring1":     ("Кольцо", ["ring"]),
    "ring2":     ("Кольцо", ["ring"]),
    "main_hand": ("Основная рука", list(WEAPONS)),
    "off_hand":  ("Вторая рука", ["shield", "sword_1h", "axe_1h", "mace_1h", "dagger", "wand"]),
}
KIND_NAMES = {"helmet": "Шлем", "amulet": "Амулет", "chest": "Нагрудник", "gloves": "Перчатки", "belt": "Пояс",
              "legs": "Поножи", "boots": "Сапоги", "ring": "Кольцо", "shield": "Щит",
              **{k: v[0] for k, v in WEAPONS.items()}}

# name, color (as in the game)
RARITIES = {
    "common": ("Обычный", "#d8d3c8"), "uncommon": ("Необычный", "#5fc94a"), "rare": ("Редкий", "#4c9bf0"),
    "epic": ("Эпический", "#b066f2"), "legendary": ("Легендарный", "#f05fae"), "divine": ("Божественный", "#e8b84a"),
    "unique": ("Уникальный", "#c79b5a"),
}

# extra bonus stats an item can carry (besides attributes / abilities / civil)
SPECIAL_STATS = {
    "crit_chance": "Шанс крита, %",
    "crit_multiplier": "Множитель крита, %",
    "damage_pct": "Урон, %",
    "vitality_pct": "Здоровье, %",
    "initiative": "Инициатива",
    "movement": "Скорость, см",   # stored in centimeters, as in the stats; shown in meters
    "dodge": "Уклонение, %",
    "accuracy": "Точность, %",
    "resist_fire": "Сопротивление огню, %",
    "resist_water": "Сопротивление воде, %",
    "resist_air": "Сопротивление воздуху, %",
    "resist_earth": "Сопротивление земле, %",
    "resist_poison": "Сопротивление яду, %",
    "resist_physical": "Физическое сопротивление, %",
    "resist_piercing": "Сопротивление пронзанию, %",
}


def special_label(key: str) -> str:
    return SPECIAL_STATS[key].split(",")[0]


def special_value(key: str, v: int) -> str:
    """Signed value with its unit; movement is stored in centimeters, as in the game's stats."""
    if key == "movement":
        return f"{v / 100:+g} м"
    unit = SPECIAL_STATS[key].rsplit(", ", 1)[1] if ", " in SPECIAL_STATS[key] else ""
    return f"{v:+d}{unit}"


@dataclass
class Item:
    kind: str
    name: str = ""
    level: int = 1
    rarity: str = "common"
    min: int = 0              # weapons: damage of the weapon's own type
    max: int = 0
    damage_type: str = "Physical"
    extra_damage: dict[str, list[int]] = field(default_factory=dict)   # other types, e.g. {"Water": [11, 12]}
    crit_chance: int = 0      # weapon's own crit chance
    phys_armor: int = 0
    magic_armor: int = 0
    bonuses: dict[str, int] = field(default_factory=dict)
    skills: list[str] = field(default_factory=list)   # skills the item grants while worn
    effects: list[str] = field(default_factory=list)  # ready-to-show lines: statuses, surfaces, reflection

    @property
    def is_weapon(self) -> bool:
        return self.kind in WEAPONS

    @property
    def is_two_handed(self) -> bool:
        return self.kind in WEAPONS and WEAPONS[self.kind][2] in ("2h", "ranged")

    def title(self) -> str:
        return self.name or KIND_NAMES.get(self.kind, self.kind)


@dataclass
class Gear:
    """Summed bonuses from all equipped items."""
    attributes: dict[str, int] = field(default_factory=lambda: {a: 0 for a in ATTRIBUTES})
    abilities: dict[str, int] = field(default_factory=lambda: {a: 0 for a in COMBAT_ABILITIES})
    civil: dict[str, int] = field(default_factory=lambda: {a: 0 for a in CIVIL})
    crit_chance: int = 0
    crit_multiplier: int = 0
    damage_pct: int = 0
    vitality_pct: int = 0
    initiative: int = 0
    movement: int = 0
    dodge: int = 0
    accuracy: int = 0
    resist_fire: int = 0
    resist_water: int = 0
    resist_air: int = 0
    resist_earth: int = 0
    resist_poison: int = 0
    resist_physical: int = 0
    resist_piercing: int = 0
    phys_armor: int = 0
    magic_armor: int = 0
    skills: list[str] = field(default_factory=list)


@dataclass
class Build:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = "Новый герой"
    race: str = "human"
    level: int = 1
    attributes: dict[str, int] = field(default_factory=lambda: {a: 0 for a in ATTRIBUTES})
    abilities: dict[str, int] = field(default_factory=lambda: {a: 0 for a in COMBAT_ABILITIES})
    civil: dict[str, int] = field(default_factory=lambda: {a: 0 for a in CIVIL})
    # attribute changes that are not spent points: books, quest rewards, curses (from saves)
    extra_attributes: dict[str, int] = field(default_factory=dict)
    talents: list[str] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    equipment: dict[str, Item] = field(default_factory=dict)
    attack: str = ""          # skill id to evaluate; "" = basic attack
    high_ground: bool = False
    backstab: bool = False
    role: str = ""            # archetype id it was started from
    portrait: str = ""        # game portrait atlas key (imported from saves)
    notes: str = ""
    game_link: str = ""       # game character GUID: kept in sync with the running game (bridge mod)
    owner: str = ""           # the player who controls it in the game (co-op), from the mod
    # what the game had at the last sync (attributes, abilities, civil, talents): anything above it is the plan
    game_base: dict = field(default_factory=dict)
    hint_goal: str = "damage" # what the "next point" hint optimizes (calc.GOALS)

    # ---- equipment helpers -------------------------------------------------------------
    def gear(self) -> Gear:
        g = Gear()
        for item in self.equipment.values():
            g.phys_armor += item.phys_armor
            g.magic_armor += item.magic_armor
            g.skills += [sk for sk in item.skills if sk not in g.skills]
            for k, v in item.bonuses.items():
                if k in g.attributes:
                    g.attributes[k] += v
                elif k in g.abilities:
                    g.abilities[k] += v
                elif k in g.civil:
                    g.civil[k] += v
                elif k in SPECIAL_STATS:
                    setattr(g, k, getattr(g, k) + v)
        return g

    def main_weapon(self) -> Item | None:
        it = self.equipment.get("main_hand")
        return it if it and it.is_weapon else None

    def offhand_kind(self) -> str:
        """"none", "shield" or "weapon"."""
        it = self.equipment.get("off_hand")
        if not it:
            return "none"
        return "shield" if it.kind == "shield" else "weapon"

    # ---- serialization -----------------------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Build:
        b = cls()
        for k, v in d.items():
            if k == "equipment":
                known = set(Item.__dataclass_fields__)
                b.equipment = {slot: Item(**{f: x for f, x in it.items() if f in known})
                               for slot, it in v.items() if it}
            elif k == "weapon":  # older format / archetypes: a single weapon description
                b.equipment["main_hand"] = Item(kind=v.get("type", "sword_1h"), min=v.get("min", 0),
                                                max=v.get("max", 0), damage_type=v.get("damage_type", "Physical"),
                                                crit_chance=v.get("crit_chance", 0))
                if v.get("offhand") == "shield":
                    b.equipment["off_hand"] = Item(kind="shield")
                elif v.get("offhand") == "weapon":
                    b.equipment["off_hand"] = Item(kind=v.get("type", "dagger"), min=v.get("min", 0),
                                                   max=v.get("max", 0))
            elif k in ("attributes", "abilities", "civil"):
                getattr(b, k).update(v)
            elif k == "gear":
                continue
            elif hasattr(b, k):
                setattr(b, k, v)
        return b

    def copy(self) -> Build:
        return Build.from_dict(json.loads(json.dumps(self.to_dict())))

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=1)

    @classmethod
    def load(cls, path: str) -> Build:
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))
