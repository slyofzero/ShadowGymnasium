#!/usr/bin/env python3
"""
Interactive & CLI Opponent Picker for Shadow Fight 2.

Selects an opponent by weapon group (27 moveset-based families from opponents_catalog.json),
lets you scroll through matching opponents with arrow keys + live type-to-filter,
and configures fight difficulty and player loadout (weapon, armor, helm, ranged, magic).

Usage:
    python scripts/pick_fight.py
    python scripts/pick_fight.py -g "Katanas" -d hard --weapon WEAPON_KATANA
    python scripts/pick_fight.py -g "Spears" --random -d easy --fill-magic
"""

import argparse
import ctypes
import json
import os
import random
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

GAMEDATA_DIR = REPO_ROOT / "modding" / "assets" / "downloaded_gamedata"
CATALOG_PATH = GAMEDATA_DIR / "opponents_catalog.json"

GEAR_CATALOGS = {
    "weapon": ("weapons_catalog.json", "weapons", "Fists (Unequip)"),
    "armor": ("armors_catalog.json", "items", "Body (Unequip)"),
    "helm": ("helms_catalog.json", "items", "Head (Unequip)"),
    "ranged": ("ranged_catalog.json", "items", "NoRanged (Unequip)"),
    "magic": ("magic_catalog.json", "items", "NoMagic (Unequip)"),
}

DIFFICULTY_OPTIONS = [
    ("easy", "Easy (0.5x) — Player ~5-9%/hit, Opponent ~10-17%/hit, 0% Shock"),
    ("medium", "Medium / Normal (1.0x) — Even ~7-12%/hit"),
    ("hard", "Hard (1.8x) — Player ~9-16%/hit, Opponent ~5-9%/hit"),
    ("insane", "Insane (3.5x) — Player ~13-22%/hit, Opponent ~4-6%/hit"),
    ("impossible", "Impossible (6.0x) — Player ~17-29%/hit, Opponent ~3-5%/hit"),
    ("CUSTOM", "Custom — Enter any positive scaling factor (e.g. 0.25, 2.5, 8.0)"),
    ("__RANDOM__", "[Random] Pick a random difficulty preset"),
]


def _enable_windows_ansi() -> None:
    if os.name != "nt":
        return
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        pass


def _read_key() -> str:
    """Read a single keypress on Windows (arrow keys, PgUp/PgDn, Enter, Esc, Backspace, chars)."""
    import msvcrt

    ch = msvcrt.getwch()
    if ch in ("\x00", "\xe0"):
        code = msvcrt.getwch()
        return {
            "H": "UP",
            "P": "DOWN",
            "I": "PGUP",
            "Q": "PGDN",
            "G": "HOME",
            "O": "END",
        }.get(code, "")
    if ch == "\r":
        return "ENTER"
    if ch == "\x1b":
        return "ESC"
    if ch == "\x08":
        return "BACKSPACE"
    if ch == "\x03":
        raise KeyboardInterrupt
    return ch


def scroll_select(title: str, options: list[tuple[str, str]], default_index: int = 0) -> str | None:
    """
    Zero-dependency scrollable terminal picker using msvcrt + ANSI escapes.
    `options` is a list of (value, display_label). Returns selected value or None if cancelled.
    """
    if not options:
        return None
    if os.name != "nt" or not sys.stdin.isatty():
        # Fallback numbered prompt for non-TTY / non-Windows
        print(f"\n=== {title} ===")
        for idx, (_, label) in enumerate(options[:30], 1):
            print(f"  {idx:2d}. {label}")
        raw = input("Enter number (blank = 1): ").strip()
        i = int(raw) - 1 if raw.isdigit() else 0
        return options[max(0, min(i, len(options) - 1))][0]

    _enable_windows_ansi()
    query = ""
    cursor = max(0, min(default_index, len(options) - 1))
    scroll_top = 0

    def filter_items() -> list[tuple[str, str]]:
        if not query:
            return options
        q = query.lower()
        return [(v, lbl) for v, lbl in options if q in lbl.lower() or q in str(v).lower()]

    sys.stdout.write("\x1b[?25l")  # hide cursor
    try:
        while True:
            filtered = filter_items()
            term_size = shutil.get_terminal_size((100, 30))
            max_rows = max(3, min(18, term_size.lines - 6))
            width = max(40, term_size.columns - 2)

            if not filtered:
                cursor = 0
                scroll_top = 0
            else:
                cursor = max(0, min(cursor, len(filtered) - 1))
                if cursor < scroll_top:
                    scroll_top = cursor
                elif cursor >= scroll_top + max_rows:
                    scroll_top = cursor - max_rows + 1

            # Clear screen & draw
            lines = [
                f"\x1b[1;36m{title}\x1b[0m",
                f"\x1b[90m[↑/↓] Move  [PgUp/PgDn] Scroll  [Type] Filter  [Enter] Select  [Esc] Clear/Back\x1b[0m",
                f"Filter: \x1b[1;33m{query or '(none)'}\x1b[0m  \x1b[90m({len(filtered)}/{len(options)} shown)\x1b[0m",
                "-" * min(width, 96),
            ]

            if not filtered:
                lines.append("  \x1b[31mNo matches. Press Backspace or Esc to clear filter.\x1b[0m")
            else:
                visible = filtered[scroll_top : scroll_top + max_rows]
                for idx, (_, label) in enumerate(visible):
                    real_idx = scroll_top + idx
                    trimmed = label[: width - 4]
                    if real_idx == cursor:
                        lines.append(f"\x1b[1;30;46m > {trimmed:<{min(len(trimmed), width - 4)}} \x1b[0m")
                    else:
                        lines.append(f"   {trimmed}")
                if scroll_top + max_rows < len(filtered):
                    lines.append(f"\x1b[90m   ... {len(filtered) - (scroll_top + max_rows)} more below ...\x1b[0m")

            sys.stdout.write("\x1b[H\x1b[J" + "\n".join(lines))
            sys.stdout.flush()

            key = _read_key()
            if key == "UP":
                if filtered:
                    cursor = (cursor - 1) % len(filtered)
            elif key == "DOWN":
                if filtered:
                    cursor = (cursor + 1) % len(filtered)
            elif key == "PGUP":
                cursor = max(0, cursor - max_rows)
            elif key == "PGDN":
                if filtered:
                    cursor = min(len(filtered) - 1, cursor + max_rows)
            elif key == "HOME":
                cursor = 0
            elif key == "END":
                if filtered:
                    cursor = len(filtered) - 1
            elif key == "ENTER":
                if filtered:
                    return filtered[cursor][0]
            elif key == "BACKSPACE":
                if query:
                    query = query[:-1]
                    cursor = 0
            elif key == "ESC":
                if query:
                    query = ""
                    cursor = 0
                else:
                    return None
            elif len(key) == 1 and key.isprintable():
                query += key
                cursor = 0
    finally:
        sys.stdout.write("\x1b[?25h")  # restore cursor
        sys.stdout.flush()


EXCLUDED_BATTLES = {"boss_samurai_intermission", "miniboss_shroud"}


def is_allowed_fight(entry: dict) -> bool:
    """Only allow Tournament and Boss/Miniboss fights (never Challenge, Duel, Survival, Training, or scripted fights)."""
    zone = (entry.get("zone") or "").upper()
    if zone in ("PUNCHBAG", "ZONE_T"):
        return False
    name = (entry.get("name") or (entry.get("opponent") or {}).get("name") or "").lower()
    fight_id = (entry.get("fight_id") or "").lower()
    if "punchbag" in name or "punchbag" in fight_id:
        return False
    battle = (entry.get("battle") or "").lower()
    if battle in EXCLUDED_BATTLES:
        return False
    return (
        "tournament" in battle
        or "boss" in battle
        or "final_battle" in battle
        or "fightwithmay" in battle
    )


def load_catalog() -> dict:
    if not CATALOG_PATH.exists():
        raise FileNotFoundError(
            f"Missing {CATALOG_PATH}. Run `python modding/pipeline/build_opponent_catalog.py` first."
        )
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _load_gear_items(slot: str) -> list[dict]:
    filename, key, _ = GEAR_CATALOGS[slot]
    path = GAMEDATA_DIR / filename
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get(key) or data.get("items") or []


def _random_gear_id(slot: str) -> str | None:
    valid = [it["id"] for it in _load_gear_items(slot) if it.get("id")]
    return random.choice(valid) if valid else None


def resolve_weapon_group(catalog: dict, query: str | None) -> str | None:
    groups_meta = catalog.get("weapon_groups_meta", {})
    by_group = catalog.get("by_weapon_group", {})
    if not groups_meta:
        raise RuntimeError("opponents_catalog.json has no weapon_groups_meta. Re-run build_opponent_catalog.py.")

    allowed_counts = {
        g: sum(1 for e in by_group.get(g, []) if is_allowed_fight(e))
        for g in groups_meta
    }
    valid_groups = [g for g, cnt in allowed_counts.items() if cnt > 0]

    if query:
        q = query.lower().strip()
        for g in valid_groups:
            if g.lower() == q:
                return g
        matches = [g for g in valid_groups if q in g.lower()]
        if len(matches) == 1:
            return matches[0]
        if matches:
            options = [(g, f"{g} ({allowed_counts[g]} fights | {', '.join(groups_meta[g]['subtypes'])})") for g in matches]
            return scroll_select(f"Multiple weapon groups match '{query}'", options)
        print(f"[ERROR] No weapon group matching '{query}'.", file=sys.stderr)
        sys.exit(1)

    sorted_groups = sorted(valid_groups, key=lambda g: (-allowed_counts[g], g))
    options = [
        ("__RANDOM_REST__", "[Randomize Rest] Random opponent + random gear (still asks difficulty)"),
        ("__RANDOM_ANY__", "[Random] Pick any random opponent from the game (skips Step 2)"),
    ] + [
        (g, f"{g:<24s} | {allowed_counts[g]:3d} fights | subtypes: {', '.join(groups_meta[g]['subtypes'])}")
        for g in sorted_groups
    ]
    return scroll_select("Step 1/8 — Choose Opponent Weapon Group", options)


def resolve_opponent_fight(
    catalog: dict, weapon_group: str, fight_arg: str | None, use_random: bool
) -> tuple[dict | None, bool]:
    entries = [e for e in catalog.get("by_weapon_group", {}).get(weapon_group, []) if is_allowed_fight(e)]
    if not entries:
        print(f"[ERROR] No Tournament/Boss fights found for weapon group '{weapon_group}'.", file=sys.stderr)
        sys.exit(1)

    if fight_arg:
        for e in entries:
            if e["fight_id"].lower() == fight_arg.lower():
                return e, False
        if fight_arg in catalog.get("fights", {}):
            f = catalog["fights"][fight_arg]
            cand = {"fight_id": fight_arg, **f.get("opponent", {}), "zone": f.get("zone"), "battle": f.get("battle"), "stage": f.get("stage"), "arena": f.get("arena")}
            if not is_allowed_fight(cand):
                print(f"[ERROR] Fight '{fight_arg}' is not a Tournament or Boss fight ({cand.get('battle')}).", file=sys.stderr)
                sys.exit(1)
            return cand, False
        print(f"[ERROR] Fight '{fight_arg}' not found.", file=sys.stderr)
        sys.exit(1)

    if use_random:
        return random.choice(entries), False

    options = [
        ("__RANDOM_REST__", f"[Randomize Rest] Random opponent in {weapon_group} + random gear (still asks difficulty)"),
        ("__RANDOM__", f"[Random] Pick a random opponent from {weapon_group} ({len(entries)} fights)"),
    ]
    for e in entries:
        wdisp = e.get("weapon_name") or e.get("weapon", "")
        wave_tag = f" [W{e['wave']}]" if e.get("wave") else ""
        label = (
            f"{e['name']:<14s}{wave_tag} | {wdisp:<22s} | "
            f"{e['zone']}/{e['battle']}#{e['stage']} | arena:{e.get('arena') or '?'} | "
            f"R:{e.get('ranged', 'NoRanged')} M:{e.get('magic', 'NoMagic')}"
        )
        options.append((e["fight_id"], label))

    picked = scroll_select(f"Step 2/8 — Choose Opponent in '{weapon_group}'", options)
    if picked is None:
        return None, False
    if picked == "__RANDOM_REST__":
        return random.choice(entries), True
    if picked == "__RANDOM__":
        return random.choice(entries), False
    for e in entries:
        if e["fight_id"] == picked:
            return e, False
    return None, False


def resolve_player_weapon(cli_val: str | None, randomize_rest: bool = False) -> tuple[str | None, bool]:
    """Two-step player weapon picker: broader weapon group first, then weapon."""
    if cli_val is not None:
        return (None if cli_val.upper() == "KEEP" else cli_val), randomize_rest
    if randomize_rest:
        return _random_gear_id("weapon"), True

    from modding.pipeline.build_opponent_catalog import build_weapon_groups, load_weapon_type_map

    weapons = _load_gear_items("weapon")
    if not weapons:
        return resolve_gear_slot("weapon", None, "Step 4/8 — Choose Player Weapon", randomize_rest)

    wtype_map = load_weapon_type_map()
    subtypes = [wtype_map.get(w.get("id", ""), w.get("id", "")) for w in weapons if w.get("id")]
    subtype_to_group, groups_meta = build_weapon_groups(subtypes)

    grouped: dict[str, list[dict]] = {}
    for w in weapons:
        wid = w.get("id", "")
        if not wid:
            continue
        wtype = wtype_map.get(wid, wid)
        wgroup = subtype_to_group.get(wtype, wtype)
        grouped.setdefault(wgroup, []).append(w)

    cat_options = [
        ("KEEP", "Keep currently equipped"),
        ("NULL", "Unequip — Fists (Unequip)"),
        ("__RANDOM_REST__", "[Randomize Rest] Random weapon + random armor, helm, ranged, magic"),
        ("__RANDOM_ANY__", f"[Random] Pick any random weapon from the game ({len(weapons)} weapons)"),
        ("__ALL__", f"All Weapons ({len(weapons)} weapons)"),
    ]
    for gname, items in sorted(grouped.items(), key=lambda x: (-len(x[1]), x[0])):
        subs = ", ".join(groups_meta.get(gname, {}).get("subtypes", []))
        cat_options.append((gname, f"{gname:<26s} | {len(items):2d} weapons | {subs}"))

    picked_group = scroll_select("Step 4/8 — Choose Player Weapon Category", cat_options)
    if picked_group is None or picked_group == "KEEP":
        return None, False
    if picked_group == "NULL":
        return "NULL", False
    if picked_group == "__RANDOM_REST__":
        valid = [w["id"] for w in weapons if w.get("id")]
        return (random.choice(valid) if valid else None), True
    if picked_group == "__RANDOM_ANY__":
        valid = [w["id"] for w in weapons if w.get("id")]
        return (random.choice(valid) if valid else None), False

    pool = weapons if picked_group == "__ALL__" else grouped.get(picked_group, weapons)
    weapon_options = [
        ("KEEP", "Keep currently equipped"),
        ("__RANDOM_REST__", f"[Randomize Rest] Random weapon from '{picked_group}' + random armor, helm, ranged, magic"),
        ("__RANDOM_IN_GROUP__", f"[Random] Pick a random weapon from '{picked_group}' ({len(pool)} weapons)"),
    ]
    for w in pool:
        wid = w.get("id", "")
        dname = w.get("display_name") or ""
        label = f"{dname:<28s} ({wid})" if dname else wid
        weapon_options.append((wid, label))

    title = (
        "Step 4/8 — Choose Player Weapon (All)"
        if picked_group == "__ALL__"
        else f"Step 4/8 — Choose Player Weapon in '{picked_group}'"
    )
    picked_weapon = scroll_select(title, weapon_options)
    if picked_weapon is None or picked_weapon == "KEEP":
        return None, False
    if picked_weapon == "__RANDOM_REST__":
        valid = [w["id"] for w in pool if w.get("id")]
        return (random.choice(valid) if valid else None), True
    if picked_weapon == "__RANDOM_IN_GROUP__":
        valid = [w["id"] for w in pool if w.get("id")]
        return (random.choice(valid) if valid else None), False
    return picked_weapon, False


def resolve_gear_slot(
    slot: str, cli_val: str | None, step_label: str, randomize_rest: bool = False
) -> tuple[str | None, bool]:
    if cli_val is not None:
        return (None if cli_val.upper() == "KEEP" else cli_val), randomize_rest
    if randomize_rest:
        return _random_gear_id(slot), True

    _, _, unequip_label = GEAR_CATALOGS[slot]
    options = [
        ("KEEP", "Keep currently equipped"),
        ("NULL", f"Unequip — {unequip_label}"),
    ]
    items = _load_gear_items(slot)
    if items:
        options.append(("__RANDOM_REST__", f"[Randomize Rest] Random {slot} + all remaining gear"))
        options.append(("__RANDOM__", f"[Random] Pick a random {slot} ({len(items)} {slot}s)"))
    for item in items:
        iid = item.get("id", "")
        dname = item.get("display_name") or ""
        label = f"{dname:<28s} ({iid})" if dname else iid
        options.append((iid, label))

    picked = scroll_select(step_label, options)
    if picked is None or picked == "KEEP":
        return None, False
    if picked == "__RANDOM_REST__":
        valid = [it["id"] for it in items if it.get("id")]
        return (random.choice(valid) if valid else None), True
    if picked == "__RANDOM__":
        valid = [it["id"] for it in items if it.get("id")]
        return (random.choice(valid) if valid else None), False
    return picked, False


def main() -> None:
    parser = argparse.ArgumentParser(description="Interactive & CLI weapon-group opponent picker for Shadow Fight 2")
    parser.add_argument("-g", "--weapon-group", type=str, default=None, help="Opponent weapon group (e.g. 'Katanas', 'Spears & Polearms')")
    parser.add_argument("-f", "--fight", type=str, default=None, help="Specific FightIDS to launch")
    parser.add_argument("--random", action="store_true", help="Pick a random opponent from the chosen weapon group")
    parser.add_argument("-d", "--difficulty", type=str, default=None, help="Difficulty preset (easy/medium/hard/insane/impossible) or numeric factor")
    parser.add_argument("--weapon", type=str, default=None, help="Player weapon ID/query, 'NULL' to unequip, or 'KEEP'")
    parser.add_argument("--armor", type=str, default=None, help="Player armor ID/query, 'NULL' to unequip, or 'KEEP'")
    parser.add_argument("--helm", type=str, default=None, help="Player helm ID/query, 'NULL' to unequip, or 'KEEP'")
    parser.add_argument("--ranged", type=str, default=None, help="Player ranged ID/query, 'NULL' to unequip, or 'KEEP'")
    parser.add_argument("--magic", type=str, default=None, help="Player magic ID/query, 'NULL' to unequip, or 'KEEP'")
    parser.add_argument("--fill-magic", action="store_true", help="Fill player magic bar to 100%% at round start")
    parser.add_argument("--freeze", action="store_true", help="Leave physics frozen at tick 1 (default: unfreeze to play)")
    parser.add_argument("--no-keep-alive", action="store_true", help="Detach Frida immediately after starting (disables difficulty hook)")
    parser.add_argument("--dry-run", action="store_true", help="Print selected fight & loadout without launching BlueStacks")
    args = parser.parse_args()

    catalog = load_catalog()

    weapon_group = resolve_weapon_group(catalog, args.weapon_group)
    if not weapon_group:
        print("Cancelled.")
        return

    auto_random_opp = False
    randomize_rest = False
    if weapon_group in ("__RANDOM_ANY__", "__RANDOM_REST__"):
        randomize_rest = weapon_group == "__RANDOM_REST__"
        valid_groups = [
            g for g, entries in catalog.get("by_weapon_group", {}).items()
            if any(is_allowed_fight(e) for e in entries)
        ]
        weapon_group = random.choice(valid_groups)
        auto_random_opp = True

    opp_entry, opp_rand_rest = resolve_opponent_fight(catalog, weapon_group, args.fight, args.random or auto_random_opp)
    randomize_rest = randomize_rest or opp_rand_rest
    if not opp_entry:
        print("Cancelled.")
        return

    difficulty = args.difficulty
    if difficulty is None:
        difficulty = scroll_select("Step 3/8 — Choose Difficulty", DIFFICULTY_OPTIONS, default_index=1)
        if difficulty is None:
            print("Cancelled.")
            return
        if difficulty == "__RANDOM__":
            difficulty = random.choice(["easy", "medium", "hard", "insane", "impossible"])
        elif difficulty == "CUSTOM":
            while True:
                raw = input("\nEnter custom difficulty scaling factor (positive number, e.g. 2.5): ").strip()
                if not raw:
                    print("Cancelled.")
                    return
                try:
                    val = float(raw)
                    if val > 0:
                        difficulty = raw
                        break
                except ValueError:
                    pass
                print("Please enter a valid positive number (e.g. 0.5, 2.5, 8.0).")

    non_interactive = args.random or args.fight is not None
    if non_interactive and not randomize_rest:
        p_weapon = None if (args.weapon is None or args.weapon.upper() == "KEEP") else args.weapon
        p_armor = None if (args.armor is None or args.armor.upper() == "KEEP") else args.armor
        p_helm = None if (args.helm is None or args.helm.upper() == "KEEP") else args.helm
        p_ranged = None if (args.ranged is None or args.ranged.upper() == "KEEP") else args.ranged
        p_magic = None if (args.magic is None or args.magic.upper() == "KEEP") else args.magic
    else:
        p_weapon, randomize_rest = resolve_player_weapon(args.weapon, randomize_rest)
        p_armor, randomize_rest = resolve_gear_slot("armor", args.armor, "Step 5/8 — Choose Player Armor", randomize_rest)
        p_helm, randomize_rest = resolve_gear_slot("helm", args.helm, "Step 6/8 — Choose Player Helm", randomize_rest)
        p_ranged, randomize_rest = resolve_gear_slot("ranged", args.ranged, "Step 7/8 — Choose Player Ranged", randomize_rest)
        p_magic, randomize_rest = resolve_gear_slot("magic", args.magic, "Step 8/8 — Choose Player Magic", randomize_rest)

    replay_parts = [
        r".venv\Scripts\python.exe",
        r"scripts\pick_fight.py",
        "-g",
        f'"{weapon_group}"',
        "-f",
        f'"{opp_entry["fight_id"]}"',
        "-d",
        str(difficulty),
    ]
    for flag, val in (
        ("--weapon", p_weapon),
        ("--armor", p_armor),
        ("--helm", p_helm),
        ("--ranged", p_ranged),
        ("--magic", p_magic),
    ):
        if val is not None:
            replay_parts.extend([flag, f'"{val}"' if " " in val else val])
    if args.fill_magic:
        replay_parts.append("--fill-magic")
    if args.freeze:
        replay_parts.append("--freeze")
    replay_cmd = " ".join(replay_parts)

    print("\n=== Match Configuration ===")
    print(f"  Weapon Group : {weapon_group}")
    print(f"  Fight ID     : {opp_entry['fight_id']}")
    print(f"  Opponent     : {opp_entry.get('name')} ({opp_entry.get('weapon_name') or opp_entry.get('weapon')})")
    print(f"  Location     : {opp_entry.get('zone')} / {opp_entry.get('battle')} #{opp_entry.get('stage')} | Arena: {opp_entry.get('arena')}")
    print(f"  Difficulty   : {difficulty}")
    print(f"  Player Gear  : W={p_weapon or 'KEEP'} | A={p_armor or 'KEEP'} | H={p_helm or 'KEEP'} | R={p_ranged or 'KEEP'} | M={p_magic or 'KEEP'}")
    print(f"  Fill Magic   : {args.fill_magic} | Frozen: {args.freeze}")
    print(f"\n  Replay Cmd   : {replay_cmd}")

    if args.dry_run:
        print("\n[dry-run] Skipping BlueStacks launch.")
        return

    from rl_env import ShadowFightEnv

    env = ShadowFightEnv()
    try:
        env.start(
            fight_id=opp_entry["fight_id"],
            difficulty=difficulty,
            helm=p_helm,
            armor=p_armor,
            weapon=p_weapon,
            ranged=p_ranged,
            magic=p_magic,
            fill_magic=args.fill_magic,
        )
        if not args.freeze:
            env.unfreeze()
            if not args.no_keep_alive:
                import time

                print("\nFight is LIVE in BlueStacks! Keeping difficulty hook active (press Ctrl+C to detach)...")
                try:
                    while True:
                        time.sleep(1.0)
                except KeyboardInterrupt:
                    print("\nDetaching...")
            else:
                print("\nFight is LIVE in BlueStacks (detached; difficulty hook inactive).")
        else:
            print("\nFight started and frozen at tick 1.")
    finally:
        env.close()


if __name__ == "__main__":
    main()
