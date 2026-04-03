"""Transform raw D&D Beyond character JSON into a clean, LLM-friendly structure."""

ABILITY_NAMES = {
    1: "strength",
    2: "dexterity",
    3: "constitution",
    4: "intelligence",
    5: "wisdom",
    6: "charisma",
}

SKILL_MAP = {
    "acrobatics": 2,
    "animal-handling": 5,
    "arcana": 4,
    "athletics": 1,
    "deception": 6,
    "history": 4,
    "insight": 5,
    "intimidation": 6,
    "investigation": 4,
    "medicine": 5,
    "nature": 4,
    "perception": 5,
    "performance": 6,
    "persuasion": 6,
    "religion": 4,
    "sleight-of-hand": 2,
    "stealth": 2,
    "survival": 5,
}


def distill_character(raw: dict) -> dict:
    """Transform raw DDB character data into a clean, flat-ish structure."""
    ability_scores = _compute_ability_scores(raw)
    proficiency_bonus = _proficiency_bonus(raw)

    return {
        "id": raw.get("id"),
        "name": raw.get("name"),
        "race": _get_race(raw),
        "classes": _get_classes(raw),
        "level": sum(c.get("level", 0) for c in raw.get("classes", [])),
        "hit_points": _get_hit_points(raw),
        "armor_class": _get_armor_class(raw),
        "speed": _get_speed(raw),
        "proficiency_bonus": proficiency_bonus,
        "ability_scores": ability_scores,
        "saving_throws": _get_saving_throws(raw, ability_scores, proficiency_bonus),
        "skills": _get_skills(raw, ability_scores, proficiency_bonus),
        "proficiencies": _get_proficiencies(raw),
        "features": _get_features(raw),
        "inventory": _get_inventory(raw),
        "spells": _get_spells(raw),
    }


def _modifier(score: int) -> int:
    return (score - 10) // 2


def _proficiency_bonus(raw: dict) -> int:
    level = sum(c.get("level", 0) for c in raw.get("classes", []))
    return (level - 1) // 4 + 2


def _compute_ability_scores(raw: dict) -> dict:
    """Sum base stats + all modifiers to get final ability scores."""
    stats = raw.get("stats", [])
    base = {}
    for stat in stats:
        stat_id = stat.get("id")
        if stat_id in ABILITY_NAMES:
            base[stat_id] = stat.get("value", 10)

    bonuses = {i: 0 for i in ABILITY_NAMES}

    # Collect bonuses from bonus stats
    for stat in raw.get("bonusStats", []):
        stat_id = stat.get("id")
        if stat_id in ABILITY_NAMES and stat.get("value"):
            bonuses[stat_id] += stat["value"]

    # Collect bonuses from override stats
    overrides = {}
    for stat in raw.get("overrideStats", []):
        stat_id = stat.get("id")
        if stat_id in ABILITY_NAMES and stat.get("value") is not None:
            overrides[stat_id] = stat["value"]

    # Collect racial and other modifiers
    for modifier_group in raw.get("modifiers", {}).values():
        for mod in modifier_group:
            if mod.get("type") == "bonus" and mod.get("entityTypeId") == 1472902489:
                sub_type = mod.get("subType", "")
                for stat_id, name in ABILITY_NAMES.items():
                    if sub_type == f"{name}-score":
                        bonuses[stat_id] += mod.get("value", 0)

    result = {}
    for stat_id, name in ABILITY_NAMES.items():
        if stat_id in overrides:
            score = overrides[stat_id]
        else:
            score = base.get(stat_id, 10) + bonuses[stat_id]
        result[name] = {"score": score, "modifier": _modifier(score)}

    return result


def _get_race(raw: dict) -> str:
    race = raw.get("race", {})
    base = race.get("baseName", race.get("fullName", "Unknown"))
    sub = race.get("subRaceShortName")
    if sub:
        return f"{sub} {base}"
    return base


def _get_classes(raw: dict) -> list[dict]:
    return [
        {
            "name": c.get("definition", {}).get("name", "Unknown"),
            "level": c.get("level", 0),
            "subclass": (c.get("subclassDefinition") or {}).get("name"),
        }
        for c in raw.get("classes", [])
    ]


def _get_hit_points(raw: dict) -> dict:
    hp = raw.get("baseHitPoints", 0)
    bonus = raw.get("bonusHitPoints") or 0
    override = raw.get("overrideHitPoints")
    removed = raw.get("removedHitPoints", 0)
    temp = raw.get("temporaryHitPoints", 0)

    max_hp = override if override is not None else hp + bonus
    return {
        "current": max_hp - removed,
        "max": max_hp,
        "temp": temp,
    }


def _get_armor_class(raw: dict) -> int | None:
    """Extract AC — this is complex in DDB; return what we can."""
    # DDB doesn't store a simple AC value; it's computed from equipment + modifiers.
    # We'll look for an override first, then try to find it in the decorations.
    ac_override = raw.get("overrideArmorClass")
    if ac_override is not None:
        return ac_override
    # The actual AC calculation requires item parsing + class features.
    # For now, return None and let the caller know it needs computation.
    return None


def _get_speed(raw: dict) -> dict:
    """Extract movement speeds."""
    speeds = {}
    walk = raw.get("race", {}).get("weightSpeeds", {}).get("normal", {})
    if walk:
        for mode, val in walk.items():
            if val and val > 0:
                speeds[mode] = val
    return speeds if speeds else {"walk": 30}


def _get_saving_throws(raw: dict, ability_scores: dict, prof_bonus: int) -> dict:
    """Compute saving throw bonuses."""
    proficient = set()
    for modifier_group in raw.get("modifiers", {}).values():
        for mod in modifier_group:
            if mod.get("type") == "proficiency" and "saving-throws" in mod.get(
                "subType", ""
            ):
                for name in ABILITY_NAMES.values():
                    if name in mod.get("subType", ""):
                        proficient.add(name)

    saves = {}
    for name, data in ability_scores.items():
        bonus = data["modifier"]
        if name in proficient:
            bonus += prof_bonus
        saves[name] = bonus
    return saves


def _get_skills(raw: dict, ability_scores: dict, prof_bonus: int) -> dict:
    """Compute skill bonuses."""
    proficient = set()
    expertise = set()

    for modifier_group in raw.get("modifiers", {}).values():
        for mod in modifier_group:
            sub = mod.get("subType", "")
            if mod.get("type") == "proficiency":
                proficient.add(sub)
            elif mod.get("type") == "expertise":
                expertise.add(sub)

    skills = {}
    for skill, ability_id in SKILL_MAP.items():
        ability_name = ABILITY_NAMES[ability_id]
        base = ability_scores[ability_name]["modifier"]
        if skill in expertise:
            base += prof_bonus * 2
        elif skill in proficient:
            base += prof_bonus
        skills[skill] = base
    return skills


def _get_proficiencies(raw: dict) -> list[str]:
    """Extract non-skill proficiencies (armor, weapons, tools, languages)."""
    profs = set()
    for modifier_group in raw.get("modifiers", {}).values():
        for mod in modifier_group:
            if mod.get("type") == "proficiency":
                sub = mod.get("friendlySubtypeName") or mod.get("subType", "")
                if sub and "saving-throws" not in mod.get("subType", ""):
                    # Skip skills (handled separately) and saving throws
                    if mod.get("subType", "") not in SKILL_MAP:
                        profs.add(sub)
    return sorted(profs)


def _get_features(raw: dict) -> list[str]:
    """Extract class and race feature names."""
    features = []

    # Class features
    for cls in raw.get("classes", []):
        for feature in cls.get("classFeatures", []):
            defn = feature.get("definition", {})
            name = defn.get("name")
            if name:
                features.append(name)

    # Race traits
    for trait in raw.get("race", {}).get("racialTraits", []):
        defn = trait.get("definition", {})
        name = defn.get("name")
        if name:
            features.append(name)

    return features


def _get_inventory(raw: dict) -> list[dict]:
    """Extract inventory items."""
    items = []
    for item in raw.get("inventory", []):
        defn = item.get("definition", {})
        entry = {
            "name": defn.get("name", "Unknown"),
            "type": defn.get("filterType", defn.get("type", "Unknown")),
            "equipped": item.get("equipped", False),
        }
        quantity = item.get("quantity", 1)
        if quantity != 1:
            entry["quantity"] = quantity
        items.append(entry)
    return items


def _get_spells(raw: dict) -> dict:
    """Extract spell information."""
    cantrips = []
    prepared = []

    for source in raw.get("classSpells", []):
        for spell in source.get("spells", []):
            defn = spell.get("definition", {})
            name = defn.get("name")
            if not name:
                continue
            level = defn.get("level", 0)
            entry = {"name": name, "level": level}
            if level == 0:
                cantrips.append(entry)
            else:
                if spell.get("prepared") or spell.get("alwaysPrepared"):
                    entry["prepared"] = True
                prepared.append(entry)

    # Spell slots from classes
    # levelSpellSlots is a list of lists: index by (level - 1) to get slots per spell level
    slots = {}
    for cls in raw.get("classes", []):
        defn = cls.get("definition", {})
        spell_rules = defn.get("spellRules")
        if spell_rules and spell_rules.get("levelSpellSlots"):
            level = cls.get("level", 1)
            all_slots = spell_rules["levelSpellSlots"]
            if level <= len(all_slots):
                level_slots = all_slots[level - 1]
                for i, count in enumerate(level_slots):
                    if count > 0:
                        slot_key = str(i + 1)  # spell level (1-indexed)
                        slots[slot_key] = slots.get(slot_key, 0) + count

    return {
        "cantrips": cantrips,
        "spells": prepared,
        "slots": slots,
    }
