#!/usr/bin/env python3
"""
Builds a comprehensive, moveset-categorized opponent catalog across all Shadow Fight 2 fights.

Default mode reads the live in-memory Unity/IL2CPP fight graph (BLNDKLMBIPN -> OOMHDDBCBJP -> AFFHKININGD),
the ShopDb weapon subtypes (HOOAAGABMBL + 0x38), and decrypted moves.xml (CGALNIOABHK.CMDOHLDFLLF) via Frida,
then clusters weapons into broader weapon groups based on their actual attack movesets and animation files.

Usage:
    python modding/pipeline/build_opponent_catalog.py               # Fast in-memory dump + moveset clustering
    python modding/pipeline/build_opponent_catalog.py --rebuild     # Re-build categorization from existing files
    python modding/pipeline/build_opponent_catalog.py --live --limit 15  # Probe fights by entering FightScene
"""

import argparse
import json
import sys
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import frida

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.game_actions import SF2GameActions
from scripts.stream_telemetry import SF2TelemetryStreamer

GAMEDATA_DIR = REPO_ROOT / "modding" / "assets" / "downloaded_gamedata"
RAW_DUMP_PATH = GAMEDATA_DIR / "opponents_raw_dump.json"
CATALOG_PATH = GAMEDATA_DIR / "opponents_catalog.json"
WEAPON_TYPES_PATH = GAMEDATA_DIR / "weapon_types_dump.json"
MOVES_XML_PATH = REPO_ROOT / "modding" / "build_cache" / "moves_decrypted.xml"
COMMON_JS_PATH = REPO_ROOT / "scripts" / "frida" / "common.js"

SLOT_CATALOGS = {
    "weapon": ("weapons_catalog.json", "weapons"),
    "armor": ("armors_catalog.json", "items"),
    "helm": ("helms_catalog.json", "items"),
    "ranged": ("ranged_catalog.json", "items"),
    "magic": ("magic_catalog.json", "items"),
}

# Human-readable labels for moveset clusters (keyed by sorted tuple or representative SubType)
GROUP_LABEL_OVERRIDES = {
    "Axes": "Axes & Butcher Knives",
    "Batons": "Batons & Hammers",
    "BigSwords": "Dual Swords & Sabers",
    "Claws": "Claws",
    "CompositeScythe": "Composite Scythe",
    "CompositeSpear": "Composite Spear",
    "CompositeStaff": "Staffs",
    "CompositeSword": "Composite Sword",
    "CrescentKnives": "Knuckles & Katars",
    "Daggers": "Daggers",
    "DoubleScythe": "Double Scythe",
    "Fans": "Fans",
    "Fists": "Fists (Unarmed)",
    "Glaive": "Glaives",
    "HermitSwords": "Sai & Hermit Swords",
    "Katana": "Katanas",
    "Keris": "Knives & Keris",
    "Knobsticks": "Nunchaku & Knobsticks",
    "Kusarigama": "Kusarigama",
    "MagariYari": "Spears & Polearms",
    "OneHandedSawblade": "One-Handed Sawblade",
    "PowerFists": "Power Fists",
    "Rifle": "Rifle & Musket",
    "Sickles": "Sickles",
    "TitanGiantSword": "Titan Giant Sword",
    "Tonfa": "Tonfas",
    "TwoHanded": "Two-Handed Weapons",
}


def load_display_name_maps() -> dict[str, dict[str, str]]:
    """Load id -> display_name lookup tables from exported gear catalogs."""
    maps: dict[str, dict[str, str]] = {}
    for slot, (filename, key) in SLOT_CATALOGS.items():
        path = GAMEDATA_DIR / filename
        slot_map: dict[str, str] = {}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            for item in data.get(key, []):
                item_id = item.get("id")
                if item_id:
                    slot_map[item_id] = item.get("display_name") or ""
        maps[slot] = slot_map
    return maps


def load_weapon_type_map() -> dict[str, str]:
    """Return weapon_id -> SubType (HOOAAGABMBL+0x38) mapping."""
    if not WEAPON_TYPES_PATH.exists():
        return {}
    raw = json.loads(WEAPON_TYPES_PATH.read_text(encoding="utf-8"))
    return {wid: info.get("weapon_type") or wid for wid, info in raw.items()}


def build_weapon_groups(subtypes: list[str]) -> tuple[dict[str, str], dict[str, dict]]:
    """
    Cluster weapon SubTypes by moveset & animation similarity from moves_decrypted.xml.
    Two SubTypes are grouped if their Move Name Jaccard >= 0.45 OR .bytes FileName Jaccard >= 0.50.
    Returns (subtype -> group_name, group_name -> metadata).
    """
    unique_subtypes = sorted({s for s in subtypes if s})
    subtype_moves: dict[str, set[str]] = defaultdict(set)
    subtype_files: dict[str, set[str]] = defaultdict(set)

    if MOVES_XML_PATH.exists():
        tree = ET.parse(MOVES_XML_PATH)
        moves_node = tree.getroot().find("Moves")
        if moves_node is not None:
            for m in moves_node:
                mname = m.attrib.get("Name", "")
                fn = m.attrib.get("FileName", "")
                locks = m.find("Locks")
                if locks is None:
                    continue
                for item in locks.iter("Item"):
                    if item.attrib.get("Type") == "Weapon":
                        st = item.attrib.get("SubType", "")
                        if st and st != "NoneItem":
                            subtype_moves[st].add(mname)
                            if fn:
                                subtype_files[st].add(fn)

    adj: dict[str, set[str]] = defaultdict(set)
    for i, a in enumerate(unique_subtypes):
        ma, fa = subtype_moves.get(a, set()), subtype_files.get(a, set())
        for b in unique_subtypes[i + 1 :]:
            mb, fb = subtype_moves.get(b, set()), subtype_files.get(b, set())
            m_j = (len(ma & mb) / len(ma | mb)) if (ma and mb) else 0.0
            f_j = (len(fa & fb) / len(fa | fb)) if (fa and fb) else 0.0
            if m_j >= 0.45 or f_j >= 0.50:
                adj[a].add(b)
                adj[b].add(a)

    visited: set[str] = set()
    subtype_to_group: dict[str, str] = {}
    groups_meta: dict[str, dict] = {}

    for st in unique_subtypes:
        if st in visited:
            continue
        comp: list[str] = []
        stack = [st]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            comp.append(cur)
            stack.extend(adj[cur] - visited)
        comp.sort()

        group_name = None
        for member in comp:
            if member in GROUP_LABEL_OVERRIDES:
                group_name = GROUP_LABEL_OVERRIDES[member]
                break
        if not group_name:
            group_name = " / ".join(comp)

        for member in comp:
            subtype_to_group[member] = group_name

        shared_moves = set.intersection(*(subtype_moves[m] for m in comp)) if all(subtype_moves[m] for m in comp) else set()
        all_moves = set.union(*(subtype_moves[m] for m in comp)) if comp else set()
        groups_meta[group_name] = {
            "subtypes": comp,
            "shared_moves_count": len(shared_moves),
            "total_moves_count": len(all_moves),
        }

    return subtype_to_group, dict(sorted(groups_meta.items()))


def enrich_loadout(
    raw_opp: dict,
    name_maps: dict[str, dict[str, str]],
    wtype_map: dict[str, str],
    subtype_to_group: dict[str, str],
) -> dict:
    """Attach clean name, localized gear display names, weapon_type, and weapon_group."""
    raw_name = raw_opp.get("raw_name") or raw_opp.get("name") or "Unknown"
    clean_name = raw_name[5:] if raw_name.startswith("NAME_") else raw_name

    weapon = raw_opp.get("weapon") or "Fists"
    wtype = wtype_map.get(weapon, weapon)
    wgroup = subtype_to_group.get(wtype, wtype)
    armor = raw_opp.get("armor") or "None"
    helm = raw_opp.get("helm") or "None"
    ranged = raw_opp.get("ranged") or "NoRanged"
    magic = raw_opp.get("magic") or "NoMagic"

    return {
        "name": clean_name,
        "raw_name": raw_name,
        "weapon": weapon,
        "weapon_name": name_maps["weapon"].get(weapon, ""),
        "weapon_type": wtype,
        "weapon_group": wgroup,
        "armor": armor,
        "armor_name": name_maps["armor"].get(armor, ""),
        "helm": helm,
        "helm_name": name_maps["helm"].get(helm, ""),
        "ranged": ranged,
        "ranged_name": name_maps["ranged"].get(ranged, ""),
        "magic": magic,
        "magic_name": name_maps["magic"].get(magic, ""),
    }


def load_fight_ids() -> list[str]:
    if not RAW_DUMP_PATH.exists():
        raise FileNotFoundError(f"Missing raw dump: {RAW_DUMP_PATH}")
    data = json.loads(RAW_DUMP_PATH.read_text(encoding="utf-8"))
    fight_ids: list[str] = []
    for zone in data:
        for battle in zone.get("battles", []):
            for fight in battle.get("fights", []):
                fids = fight.get("fight_ids") or {}
                full = fids.get("full")
                if full and full not in fight_ids:
                    fight_ids.append(full)
    return fight_ids


def dump_all_fights_from_memory(frida_host: str = "127.0.0.1:27042") -> dict[str, dict]:
    """Read all zones, battles, fights, arenas, weapon types, and moves.xml directly from IL2CPP memory."""
    common_js = COMMON_JS_PATH.read_text(encoding="utf-8")
    script_src = common_js + """
    function readStr(ptr) {
        if (!ptr || ptr.isNull()) return null;
        try {
            var len = ptr.add(0x10).readS32();
            if (len <= 0 || len > 5000000) return '';
            return ptr.add(0x14).readUtf16String(len);
        } catch (e) { return null; }
    }
    function readList(ptr) {
        if (!ptr || ptr.isNull()) return [];
        var items = ptr.add(0x10).readPointer();
        var size = ptr.add(0x18).readS32();
        if (!items || items.isNull() || size <= 0 || size > 5000) return [];
        var out = [];
        for (var i = 0; i < size; i++) out.push(items.add(0x20 + i * 8).readPointer());
        return out;
    }
    function itemName(ptr) {
        if (!ptr || ptr.isNull()) return null;
        return readStr(ptr.add(0x18).readPointer());
    }
    function readParam(p) {
        return {
            raw_name: readStr(p.add(0x188).readPointer()) || 'Unknown',
            weapon: itemName(p.add(0xC0).readPointer()) || 'Fists',
            armor: itemName(p.add(0xC8).readPointer()) || 'None',
            helm: itemName(p.add(0xD0).readPointer()) || 'None',
            ranged: itemName(p.add(0xD8).readPointer()) || 'NoRanged',
            magic: itemName(p.add(0xE0).readPointer()) || 'NoMagic'
        };
    }
    var getStoryZones = new NativeFunction(il2cppBase.add(0x31F3A98), 'pointer', []);
    var getFightsLazy = new NativeFunction(il2cppBase.add(0x3286568), 'pointer', ['pointer']);
    var getShopDb = new NativeFunction(il2cppBase.add(0x31EEFBC), 'pointer', []);
    var il2cppStringNew = new NativeFunction(Module.findGlobalExportByName('il2cpp_string_new'), 'pointer', ['pointer']);
    var decryptXml = new NativeFunction(il2cppBase.add(0x3443740), 'pointer', ['pointer']);
    rpc.exports = {
        dumpall: function() {
            var zones = readList(getStoryZones());
            var results = {};
            for (var zi = 0; zi < zones.length; zi++) {
                var z = zones[zi];
                var zId = readStr(z.add(0x18).readPointer()) || '';
                var zMap = readStr(z.add(0x20).readPointer()) || '';
                var battles = readList(z.add(0x30).readPointer());
                for (var bi = 0; bi < battles.length; bi++) {
                    var b = battles[bi];
                    var bId = readStr(b.add(0x18).readPointer()) || '';
                    var fights = readList(getFightsLazy(b));
                    for (var fi = 0; fi < fights.length; fi++) {
                        var f = fights[fi];
                        var fids = f.add(0x10).readPointer();
                        var fz = fids.isNull() ? zId : (readStr(fids.add(0x10).readPointer()) || zId);
                        var fb = fids.isNull() ? bId : (readStr(fids.add(0x18).readPointer()) || bId);
                        var ff = fids.isNull() ? '' : (readStr(fids.add(0x20).readPointer()) || '');
                        var full = fz + '|' + fb + '|' + ff;
                        var arena = readStr(f.add(0x38).readPointer()) || '';
                        var stage = readStr(f.add(0x48).readPointer()) || ff;
                        var music = readStr(f.add(0x118).readPointer()) || '';
                        var mechs = readList(f.add(0x128).readPointer());
                        var players = readList(f.add(0x120).readPointer());
                        var waves = [];
                        for (var mi = 0; mi < mechs.length; mi++) {
                            waves.push(readParam(mechs[mi]));
                        }
                        results[full] = {
                            zone: fz,
                            zone_map: zMap,
                            battle: fb,
                            stage: stage,
                            arena: arena,
                            music: music,
                            waves: waves,
                            player: players.length > 0 ? readParam(players[0]) : null
                        };
                    }
                }
            }
            return results;
        },
        getweaponmap: function() {
            var shop = getShopDb();
            var weapons = readList(shop.add(0x10).readPointer());
            var wmap = {};
            for (var i = 0; i < weapons.length; i++) {
                var w = weapons[i];
                var id = readStr(w.add(0x18).readPointer());
                var wtype = readStr(w.add(0x38).readPointer()) || '';
                var model = readStr(w.add(0x28).readPointer()) || '';
                if (id) wmap[id] = { weapon_type: wtype, model: model };
            }
            return wmap;
        },
        getmovesxml: function() {
            var s = il2cppStringNew(Memory.allocUtf8String('moves'));
            return readStr(decryptXml(s));
        }
    };
    """

    dev = frida.get_device_manager().add_remote_device(frida_host)
    sess = dev.attach("Gadget")
    try:
        sc = sess.create_script(script_src)
        sc.load()
        raw_fights = sc.exports_sync.dumpall()
        if not WEAPON_TYPES_PATH.exists():
            wmap = sc.exports_sync.getweaponmap()
            WEAPON_TYPES_PATH.write_text(json.dumps(wmap, indent=2), encoding="utf-8")
        if not MOVES_XML_PATH.exists():
            moves_xml = sc.exports_sync.getmovesxml()
            if moves_xml:
                MOVES_XML_PATH.parent.mkdir(parents=True, exist_ok=True)
                MOVES_XML_PATH.write_text(moves_xml, encoding="utf-8")
    finally:
        sess.detach()

    entries: dict[str, dict] = {}
    for fight_id, info in raw_fights.items():
        waves = info.get("waves", [])
        if not waves:
            entries[fight_id] = {"error": "no opponent waves found"}
            continue
        entries[fight_id] = {
            "zone": info["zone"],
            "zone_map": info["zone_map"],
            "battle": info["battle"],
            "stage": info["stage"],
            "arena": info["arena"],
            "music": info["music"],
            "opponent": waves[0],
            "waves": waves,
            "player": info.get("player"),
        }
    return entries


def categorize_catalog(entries: dict[str, dict]) -> dict:
    name_maps = load_display_name_maps()
    wtype_map = load_weapon_type_map()

    # Collect all SubTypes present across all fights so clustering runs on the observed weapon pool
    observed_subtypes = set()
    for info in entries.values():
        if info.get("error"):
            continue
        waves = info.get("waves") or ([info["opponent"]] if info.get("opponent") else [])
        for opp in waves:
            w = opp.get("weapon") or "Fists"
            observed_subtypes.add(wtype_map.get(w, w))

    subtype_to_group, groups_meta = build_weapon_groups(sorted(observed_subtypes))

    # Re-enrich entries with current weapon_type, weapon_group, and localized display names
    enriched_entries: dict[str, dict] = {}
    for fight_id, info in entries.items():
        if info.get("error"):
            enriched_entries[fight_id] = info
            continue
        waves = info.get("waves") or ([info["opponent"]] if info.get("opponent") else [])
        enriched_waves = [enrich_loadout(w, name_maps, wtype_map, subtype_to_group) for w in waves]
        enriched_player = (
            enrich_loadout(info["player"], name_maps, wtype_map, subtype_to_group) if info.get("player") else None
        )
        enriched_entries[fight_id] = {
            **info,
            "opponent": enriched_waves[0],
            "waves": enriched_waves,
            "player": enriched_player,
        }

    by_weapon_group: dict[str, list[dict]] = defaultdict(list)
    by_weapon_type: dict[str, list[dict]] = defaultdict(list)
    by_weapon: dict[str, list[dict]] = defaultdict(list)
    by_magic: dict[str, list[dict]] = defaultdict(list)
    by_ranged: dict[str, list[dict]] = defaultdict(list)
    by_zone: dict[str, list[dict]] = defaultdict(list)
    by_arena: dict[str, list[dict]] = defaultdict(list)

    opp_index: dict[str, dict] = {}
    group_weapons: dict[str, set[str]] = defaultdict(set)
    seen_group_fight: set[tuple[str, str, str]] = set()
    seen_type_fight: set[tuple[str, str, str]] = set()
    seen_weapon_fight: set[tuple[str, str, str]] = set()
    seen_magic_fight: set[tuple[str, str, str]] = set()
    seen_ranged_fight: set[tuple[str, str, str]] = set()

    for fight_id, info in enriched_entries.items():
        if info.get("error"):
            continue
        zone = info.get("zone") or (fight_id.split("|")[0] if "|" in fight_id else "UNKNOWN")
        zone_map = info.get("zone_map", "")
        battle = info.get("battle") or (fight_id.split("|")[1] if fight_id.count("|") >= 1 else "")
        stage = info.get("stage") or (fight_id.split("|")[2] if fight_id.count("|") >= 2 else "")
        arena = info.get("arena", "")
        waves = info["waves"]

        primary = waves[0]
        zone_record = {
            "fight_id": fight_id,
            "name": primary["name"],
            "zone": zone,
            "zone_map": zone_map,
            "battle": battle,
            "stage": stage,
            "arena": arena,
            "weapon": primary["weapon"],
            "weapon_name": primary["weapon_name"],
            "weapon_type": primary["weapon_type"],
            "weapon_group": primary["weapon_group"],
            "armor": primary["armor"],
            "helm": primary["helm"],
            "ranged": primary["ranged"],
            "magic": primary["magic"],
            "wave_count": len(waves),
        }
        by_zone[zone].append(zone_record)
        by_arena[arena or "unknown"].append(zone_record)

        for wave_idx, opp in enumerate(waves, 1):
            name = opp["name"]
            weapon = opp["weapon"]
            wtype = opp["weapon_type"]
            wgroup = opp["weapon_group"]
            magic = opp["magic"]
            ranged = opp["ranged"]
            group_weapons[wgroup].add(weapon)

            record = {
                "fight_id": fight_id,
                **({"wave": wave_idx} if len(waves) > 1 else {}),
                "name": name,
                "zone": zone,
                "zone_map": zone_map,
                "battle": battle,
                "stage": stage,
                "arena": arena,
                "weapon": weapon,
                "weapon_name": opp["weapon_name"],
                "weapon_type": wtype,
                "weapon_group": wgroup,
                "armor": opp["armor"],
                "armor_name": opp["armor_name"],
                "helm": opp["helm"],
                "helm_name": opp["helm_name"],
                "ranged": ranged,
                "ranged_name": opp["ranged_name"],
                "magic": magic,
                "magic_name": opp["magic_name"],
            }

            if (wgroup, fight_id, name) not in seen_group_fight:
                seen_group_fight.add((wgroup, fight_id, name))
                by_weapon_group[wgroup].append(record)

            if (wtype, fight_id, name) not in seen_type_fight:
                seen_type_fight.add((wtype, fight_id, name))
                by_weapon_type[wtype].append(record)

            if (weapon, fight_id, name) not in seen_weapon_fight:
                seen_weapon_fight.add((weapon, fight_id, name))
                by_weapon[weapon].append(record)

            if (magic, fight_id, name) not in seen_magic_fight:
                seen_magic_fight.add((magic, fight_id, name))
                by_magic[magic].append(record)

            if (ranged, fight_id, name) not in seen_ranged_fight:
                seen_ranged_fight.add((ranged, fight_id, name))
                by_ranged[ranged].append(record)

            if name not in opp_index:
                opp_index[name] = {
                    "name": name,
                    "raw_name": opp["raw_name"],
                    "weapon_groups": set(),
                    "weapon_types": set(),
                    "weapons": set(),
                    "weapon_names": set(),
                    "armors": set(),
                    "helms": set(),
                    "ranged": set(),
                    "magic": set(),
                    "zones": set(),
                    "zone_maps": set(),
                    "arenas": set(),
                    "battles": set(),
                    "appearances": [],
                }
            entry = opp_index[name]
            entry["weapon_groups"].add(wgroup)
            entry["weapon_types"].add(wtype)
            entry["weapons"].add(weapon)
            if opp["weapon_name"]:
                entry["weapon_names"].add(opp["weapon_name"])
            entry["armors"].add(opp["armor"])
            entry["helms"].add(opp["helm"])
            entry["ranged"].add(ranged)
            entry["magic"].add(magic)
            entry["zones"].add(zone)
            if zone_map:
                entry["zone_maps"].add(zone_map)
            if arena:
                entry["arenas"].add(arena)
            if battle:
                entry["battles"].add(battle)
            entry["appearances"].append(
                {
                    "fight_id": fight_id,
                    "zone": zone,
                    "zone_map": zone_map,
                    "battle": battle,
                    "stage": stage,
                    "arena": arena,
                    **({"wave": wave_idx} if len(waves) > 1 else {}),
                    "weapon": weapon,
                    "weapon_type": wtype,
                    "weapon_group": wgroup,
                    "ranged": ranged,
                    "magic": magic,
                }
            )

    for gname, meta in groups_meta.items():
        meta["weapon_ids"] = sorted(group_weapons.get(gname, set()))
        meta["fight_entries"] = len(by_weapon_group.get(gname, []))

    by_opponent = {}
    for name in sorted(opp_index):
        item = opp_index[name]
        by_opponent[name] = {
            "name": item["name"],
            "raw_name": item["raw_name"],
            "appearance_count": len(item["appearances"]),
            "weapon_groups": sorted(item["weapon_groups"]),
            "weapon_types": sorted(item["weapon_types"]),
            "weapons": sorted(item["weapons"]),
            "weapon_names": sorted(item["weapon_names"]),
            "armors": sorted(item["armors"]),
            "helms": sorted(item["helms"]),
            "ranged": sorted(item["ranged"]),
            "magic": sorted(item["magic"]),
            "zones": sorted(item["zones"]),
            "zone_maps": sorted(item["zone_maps"]),
            "arenas": sorted(item["arenas"]),
            "battles": sorted(item["battles"]),
            "appearances": item["appearances"],
        }

    return {
        "total_probed": len(enriched_entries),
        "total_valid": sum(1 for v in enriched_entries.values() if not v.get("error")),
        "total_unique_opponents": len(by_opponent),
        "total_unique_weapon_groups": len(by_weapon_group),
        "total_unique_weapon_types": len(by_weapon_type),
        "total_unique_weapons": len(by_weapon),
        "total_unique_arenas": len(by_arena),
        "weapon_groups_meta": groups_meta,
        "by_weapon_group": dict(sorted(by_weapon_group.items())),
        "by_weapon_type": dict(sorted(by_weapon_type.items())),
        "by_weapon": dict(sorted(by_weapon.items())),
        "by_opponent": by_opponent,
        "by_zone": dict(sorted(by_zone.items())),
        "by_arena": dict(sorted(by_arena.items())),
        "by_magic": dict(sorted(by_magic.items())),
        "by_ranged": dict(sorted(by_ranged.items())),
        "fights": enriched_entries,
    }


def wait_for_scene(actions: SF2GameActions, target_scene: str, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            st = actions.get_status()
            if st.get("scene") == target_scene:
                return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def run_live_probe(args) -> dict[str, dict]:
    existing_entries: dict[str, dict] = {}
    if CATALOG_PATH.exists():
        saved = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        existing_entries = saved.get("fights", {})

    all_fight_ids = load_fight_ids()
    if args.fights:
        todo = [fid.strip() for fid in args.fights.split(",") if fid.strip()]
    else:
        todo = [fid for fid in all_fight_ids if fid not in existing_entries]
        if args.limit > 0:
            todo = todo[: args.limit]

    print(f"Total FightIDS: {len(all_fight_ids)} | Already probed: {len(existing_entries)} | To probe: {len(todo)}")
    if not todo:
        return existing_entries

    actions = SF2GameActions()
    if not actions.connect():
        print("[ERROR] Could not connect game_actions.", file=sys.stderr)
        sys.exit(1)

    try:
        if not wait_for_scene(actions, "MapScene", timeout=5.0):
            actions.exit_fight()
            if not wait_for_scene(actions, "MapScene", timeout=10.0):
                print("[ERROR] Game is not in MapScene.", file=sys.stderr)
                sys.exit(1)

        for idx, fight_id in enumerate(todo, 1):
            print(f"[{idx}/{len(todo)}] Probing {fight_id} ...", end=" ", flush=True)
            wait_for_scene(actions, "MapScene", timeout=10.0)
            time.sleep(0.5)
            ok = actions.start_fight(fight_id=fight_id, timeout=6.0)
            if not ok:
                print("START FAILED")
                existing_entries[fight_id] = {"error": "start_fight failed"}
            else:
                entered = False
                deadline_enter = time.time() + 10.0
                while time.time() < deadline_enter:
                    st = actions.get_status()
                    if st.get("scene") == "FightScene" and st.get("in_fight"):
                        entered = True
                        break
                    time.sleep(0.25)

                if not entered:
                    print("SKIPPED (did not enter FightScene / locked)")
                    existing_entries[fight_id] = {"error": "did not enter FightScene (locked or gated)"}
                else:
                    telemetry = SF2TelemetryStreamer()
                    equip = {}
                    if telemetry.connect():
                        try:
                            deadline = time.time() + 10.0
                            while time.time() < deadline:
                                meta = telemetry.get_metadata()
                                equip = meta.get("equipment") or {}
                                if equip.get("opponent"):
                                    break
                                time.sleep(0.15)
                        finally:
                            telemetry.disconnect()

                    if equip.get("opponent"):
                        opp = equip["opponent"]
                        print(f"{opp.get('name')} | W:{opp.get('weapon')} | M:{opp.get('magic')} | R:{opp.get('ranged')}")
                        parts = fight_id.split("|")
                        existing_entries[fight_id] = {
                            "zone": parts[0] if len(parts) > 0 else "",
                            "battle": parts[1] if len(parts) > 1 else "",
                            "stage": parts[2] if len(parts) > 2 else "",
                            "opponent": opp,
                            "waves": [opp],
                            "player": equip.get("player"),
                        }
                    else:
                        print("NO EQUIPMENT_INFO")
                        existing_entries[fight_id] = {"error": "timeout waiting for EQUIPMENT_INFO"}

                    for _ in range(5):
                        if actions.get_status().get("scene") == "MapScene":
                            break
                        actions.exit_fight(timeout=3.0)
                        if wait_for_scene(actions, "MapScene", timeout=5.0):
                            break
                        time.sleep(0.5)
                    time.sleep(0.4)

            catalog = categorize_catalog(existing_entries)
            CATALOG_PATH.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    finally:
        actions.disconnect()

    return existing_entries


def main():
    parser = argparse.ArgumentParser(description="Build moveset-categorized SF2 opponent catalog")
    parser.add_argument("--live", action="store_true", help="Probe fights by launching FightScene instead of memory dump")
    parser.add_argument("--limit", type=int, default=0, help="Max new fights to probe in --live mode (0 = all)")
    parser.add_argument("--fights", type=str, default=None, help="Comma-separated FightIDS for --live mode")
    parser.add_argument("--host", type=str, default="127.0.0.1:27042", help="Frida host:port for memory dump")
    parser.add_argument("--rebuild", action="store_true", help="Only rebuild categorization from existing entries")
    args = parser.parse_args()

    if args.rebuild:
        if not CATALOG_PATH.exists():
            raise FileNotFoundError(f"Missing catalog: {CATALOG_PATH}")
        saved = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        entries = saved.get("fights", {})
    elif args.live:
        entries = run_live_probe(args)
    else:
        print(f"Dumping all fights from IL2CPP memory via Frida ({args.host}) ...")
        entries = dump_all_fights_from_memory(args.host)

    catalog = categorize_catalog(entries)
    CATALOG_PATH.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"Done! Valid fights: {catalog['total_valid']}/{catalog['total_probed']} | "
        f"Opponents: {catalog['total_unique_opponents']} | "
        f"Weapon groups: {catalog['total_unique_weapon_groups']} | "
        f"Weapon types: {catalog['total_unique_weapon_types']} | "
        f"Weapons: {catalog['total_unique_weapons']} | "
        f"Arenas: {catalog['total_unique_arenas']}"
    )


if __name__ == "__main__":
    main()
