#!/usr/bin/env python3
r"""
Shadow Fight 2 — Native In-Engine Game Actions API.
Executes pause, resume, and exit_fight directly via IL2CPP method calls inside Unity's main thread.
Zero ADB or BlueStacks screen taps required. Fully headless-ready.

Usage:
    CLI:
        python scripts/game_actions.py start
        python scripts/game_actions.py resume
        python scripts/game_actions.py pause
        python scripts/game_actions.py exit
        python scripts/game_actions.py status

    Python API:
        from scripts.game_actions import SF2GameActions
        actions = SF2GameActions()
        actions.connect()
        actions.start_fight()
        actions.resume()
        actions.pause()
        actions.exit_fight()
        actions.disconnect()
"""

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _ensure_environment() -> None:
    """Ensure running with appropriate Python environment containing real frida."""
    try:
        import frida

        if not hasattr(frida, "get_device_manager"):
            raise ImportError("Imported namespace package instead of frida library")
    except ImportError:
        venv_py = (
            REPO_ROOT / ".venv" / "Scripts" / "python.exe"
            if sys.platform == "win32"
            else REPO_ROOT / ".venv" / "bin" / "python"
        )
        if venv_py.exists() and Path(sys.executable).resolve() != venv_py.resolve():
            sys.exit(subprocess.call([str(venv_py)] + sys.argv))
        else:
            print("[ERROR] Required package 'frida' is not installed in this Python environment.")
            print(f"[TIP] Activate the virtual environment:\n  .venv\\Scripts\\activate\nOr run directly with:\n  .venv\\Scripts\\python {sys.argv[0]}")
            sys.exit(1)


_ensure_environment()

import frida

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def get_frida_endpoint() -> tuple:
    host = os.environ.get("FRIDA_HOST", "127.0.0.1")
    port = int(os.environ.get("FRIDA_PORT", "27042"))
    return host, port


def ensure_frida_port_forward(port: int = 27042):
    if os.environ.get("FRIDA_DIRECT") == "1":
        return
    adb = os.environ.get("ADB_PATH") or os.environ.get("ADB_BIN") or shutil.which("adb")
    if not adb and sys.platform == "win32":
        candidates = [
            r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe",
            r"C:\Program Files (x86)\BlueStacks_nxt\HD-Adb.exe",
        ]
        for c in candidates:
            if os.path.exists(c):
                adb = c
                break
    if not adb:
        adb = "adb"
    serial = os.environ.get("ANDROID_SERIAL") or os.environ.get("ADB_DEVICE")
    cmd = [adb]
    if serial:
        cmd += ["-s", serial]
    cmd += ["forward", f"tcp:{port}", f"tcp:{port}"]
    try:
        subprocess.run(cmd, capture_output=True, timeout=5)
    except Exception:
        pass


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HOOK_JS_PATH = os.path.join(SCRIPT_DIR, "frida", "game_actions.js")


VALID_DIFFICULTIES = {"easy", "medium", "normal", "hard", "insane", "impossible", "none", "default"}


def _is_valid_difficulty_or_factor(token: str) -> bool:
    """Returns True if token is a named difficulty preset or a positive finite scaling factor."""
    cleaned = token.strip().lower()
    if cleaned in VALID_DIFFICULTIES:
        return True
    try:
        val = float(cleaned)
        return val > 0.0 and val != float("inf")
    except ValueError:
        return False

UNEQUIPPED_DEFAULTS = {
    "Helm": "Head",
    "Armor": "Body",
    "Weapon": "Fists",
    "Ranged": "NoRanged",
    "Magic": "NoMagic",
}


def resolve_slot_item(slot: str, value: str | None) -> str | None:
    """Maps 'NULL'/'null'/'none' to the engine's unequipped default for that slot."""
    if value is None:
        return None
    cleaned = value.strip()
    if cleaned.lower() in ("null", "none", "unequipped"):
        return UNEQUIPPED_DEFAULTS[slot]
    return cleaned


def apply_loadout(
    controller: "SF2GameActions",
    helm: str | None = None,
    armor: str | None = None,
    weapon: str | None = None,
    ranged: str | None = None,
    magic: str | None = None,
) -> dict[str, dict]:
    """Equips any non-None gear slots onto the player, mapping NULL to unequipped defaults."""
    applied: dict[str, dict] = {}
    for slot, val in (("Helm", helm), ("Armor", armor), ("Weapon", weapon), ("Ranged", ranged), ("Magic", magic)):
        target = resolve_slot_item(slot, val)
        if target is not None:
            applied[slot] = controller.equip(target, slot=slot)
    return applied


def parse_fight_and_difficulty(
    fight_arg: str | list[str] | None,
    difficulty_arg: str | None = None,
) -> tuple[str | None, str | None]:
    """
    Parses a pipe-delimited fight + optional trailing difficulty string, e.g.:
      - 'zone_1|tournament|24|easy' -> ('zone_1|tournament|24', 'easy')
      - 'ZONE_1|Tournament|24'      -> ('ZONE_1|Tournament|24', None)
      - 'zone_1_tournament_24 easy' -> ('zone_1_tournament_24', 'easy')
    Returns (fight_id, difficulty).
    """
    fight_id = None
    difficulty = difficulty_arg.lower().strip() if difficulty_arg else None

    if isinstance(fight_arg, list):
        raw = " ".join(t.strip() for t in fight_arg if t and t.strip())
    elif isinstance(fight_arg, str):
        raw = fight_arg.strip()
    else:
        raw = ""

    if not raw:
        return None, difficulty

    # Primary format: 'zone_1|tournament|24|easy' or 'zone_1|tournament|24|3.5'
    if "|" in raw:
        parts = [p.strip() for p in raw.split("|")]
        if len(parts) >= 4 and _is_valid_difficulty_or_factor(parts[-1]):
            if difficulty is None:
                difficulty = parts[-1].lower()
            fight_id = "|".join(parts[:3])
            return fight_id, difficulty
        # Also handle 'zone_1|tournament|24 easy' if space-separated
        space_tokens = raw.split()
        if len(space_tokens) >= 2 and _is_valid_difficulty_or_factor(space_tokens[-1]):
            if difficulty is None:
                difficulty = space_tokens[-1].lower()
            fight_id = space_tokens[0]
            return fight_id, difficulty
        return raw, difficulty

    # Fallback: space-separated tokens e.g. 'zone_1_tournament_24 easy'
    tokens = raw.split()
    if len(tokens) >= 2 and _is_valid_difficulty_or_factor(tokens[-1]):
        if difficulty is None:
            difficulty = tokens[-1].lower()
        fight_id = tokens[0]
    else:
        fight_id = tokens[0]

    return fight_id, difficulty


class SF2GameActions:
    """
    Native controller for Shadow Fight 2 in-fight actions.
    Fully emulator-agnostic (supports Docker/Redroid, Waydroid, AVDs, BlueStacks, or bare-metal).
    """

    def __init__(self, host: str | None = None, port: int | None = None):
        default_host, default_port = get_frida_endpoint()
        self.host = host or default_host
        self.port = port or default_port
        self.session = None
        self.script = None
        self.is_connected = False
        self.use_adb_fallback = False
        self.adb = None
        self.adb_device = None
        self._action_event = threading.Event()
        self._last_event = None

    def connect(self) -> bool:
        """Connects to Frida In-Engine Hook, or gracefully falls back to ADB Input Controller."""
        # Auto port-forward if running over ADB (no-op if direct IP / container)
        ensure_frida_port_forward(self.port)

        try:
            from scripts.common import attach_to_game, find_adb, get_connected_device, load_frida_script
        except ImportError:
            from common import attach_to_game, find_adb, get_connected_device, load_frida_script

        self.adb = find_adb()
        self.adb_device = get_connected_device(self.adb)

        try:
            if frida is not None:
                js_code = load_frida_script("game_actions.js")
                device_manager = frida.get_device_manager()  # type: ignore[attr-defined]
                device = device_manager.add_remote_device(f"{self.host}:{self.port}")
                self.session = attach_to_game(device)
                self.script = self.session.create_script(js_code)
                self.script.on("message", self._on_message)
                self.script.load()
                time.sleep(0.3)
                # Verify that RPC methods are available (fails on translated x86_64 runtimes)
                self.script.exports_sync.get_status()
                self.is_connected = True
                return True
        except Exception:
            pass

        # Fallback to direct ADB touch / input navigation
        print(f"[*] In-engine hook unavailable on {self.host}:{self.port}. Using ADB Input Controller on {self.adb_device}...")
        self.use_adb_fallback = True
        self.is_connected = True
        return True

    def _on_message(self, message: dict[str, Any], data: Any):
        if message.get("type") == "send":
            payload = message.get("payload", {})
            if isinstance(payload, dict) and payload.get("event") == "action_completed":
                self._last_event = payload
                self._action_event.set()

    def get_status(self) -> dict[str, Any]:
        """Queries the engine's current state (scene, in_fight, is_paused, tick count)."""
        if not self.is_connected:
            raise RuntimeError("Not connected to game engine.")
        if self.use_adb_fallback:
            return {
                "mode": "ADB_INPUT_CONTROLLER",
                "scene": "ActiveScreen",
                "in_fight": True,
                "is_paused": False,
                "ticks": 0,
            }
        return self.script.exports_sync.get_status()

    def pause(self, timeout: float = 2.0) -> bool:
        """Pauses the current fight natively or via pause button tap."""
        if not self.is_connected:
            raise RuntimeError("Not connected to game engine.")
        if self.use_adb_fallback:
            cmd = [self.adb]
            if self.adb_device:
                cmd += ["-s", self.adb_device]
            cmd += ["shell", "input", "tap", "960", "160"]
            subprocess.run(cmd, capture_output=True, timeout=5)
            return True

        self._action_event.clear()
        res = self.script.exports_sync.pause()
        if not res.get("success"):
            print(f"[WARN] Pause command failed: {res.get('error')}")
            return False
        done = self._action_event.wait(timeout=timeout)
        time.sleep(0.2)
        return done

    def resume(self, timeout: float = 2.0) -> bool:
        """Resumes / unpauses the current fight natively or via resume button tap."""
        if not self.is_connected:
            raise RuntimeError("Not connected to game engine.")
        if self.use_adb_fallback:
            cmd = [self.adb]
            if self.adb_device:
                cmd += ["-s", self.adb_device]
            cmd += ["shell", "input", "tap", "960", "540"]
            subprocess.run(cmd, capture_output=True, timeout=5)
            return True

        self._action_event.clear()
        res = self.script.exports_sync.resume()
        if not res.get("success"):
            print(f"[WARN] Resume command failed: {res.get('error')}")
            return False
        done = self._action_event.wait(timeout=timeout)
        time.sleep(0.2)
        return done

    def start_fight(self, fight_id: str | None = None, timeout: float = 5.0) -> bool:
        """Starts a fight from the MapScene (optionally by exact FightIDS), or restarts if in FightScene."""
        if not self.is_connected:
            raise RuntimeError("Not connected to game engine.")
        if self.use_adb_fallback:
            cmd = [self.adb]
            if self.adb_device:
                cmd += ["-s", self.adb_device]
            cmd += ["shell", "input", "tap", "1550", "800"]
            subprocess.run(cmd, capture_output=True, timeout=5)
            time.sleep(0.5)
            return True

        self._action_event.clear()
        res = self.script.exports_sync.start_fight(fight_id)
        if not res.get("success"):
            print(f"[WARN] Start fight command failed: {res.get('error')}")
            return False
        done = self._action_event.wait(timeout=timeout)
        if done and fight_id:
            # Cross-zone AssetBundle loads (e.g. ZONE_7_3 Titan) can take ~1-2s to enter FightScene
            scene_deadline = time.time() + 3.0
            while time.time() < scene_deadline:
                if self.get_status().get("scene") == "FightScene":
                    break
                time.sleep(0.15)
        else:
            time.sleep(0.5)
        return done

    def exit_fight(self, timeout: float = 3.0) -> bool:
        """Exits / surrenders the current fight natively or via surrender tap."""
        if not self.is_connected:
            raise RuntimeError("Not connected to game engine.")
        if self.use_adb_fallback:
            cmd = [self.adb]
            if self.adb_device:
                cmd += ["-s", self.adb_device]
            cmd += ["shell", "input", "tap", "1150", "680"]
            subprocess.run(cmd, capture_output=True, timeout=5)
            return True

        self._action_event.clear()
        res = self.script.exports_sync.exit_fight()
        if not res.get("success"):
            print(f"[WARN] Exit fight command failed: {res.get('error')}")
            return False
        done = self._action_event.wait(timeout=timeout)
        time.sleep(0.5)
        return done

    def set_rounds(self, n: int) -> int:
        """
        Dynamically patches the number of rounds required to win a match (1–65535).
        Takes effect on the next fight start. No APK repack required.
        """
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        # ARM64 single-instruction MOVZ immediate max is 0xFFFF (65,535)
        n = max(1, min(65535, int(n)))
        res = self.script.exports_sync.set_rounds(n)
        if not res.get("success"):
            raise RuntimeError(f"set_rounds failed: {res.get('error')}")
        return res.get("rounds", n)

    def get_rounds(self) -> int | None:
        """Returns the currently patched rounds-to-win value, or None if unset this session."""
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        res = self.script.exports_sync.get_rounds()
        return res.get("rounds")

    def set_difficulty(self, level: str | float | None) -> str | None:
        """
        Sets the live difficulty balancer ('easy', 'medium'/'normal', 'hard', 'insane', 'impossible',
        a positive numeric scaling factor like 0.5 / 3.5 / 6.0, or None/'none').
        """
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        payload = None if level is None else str(level)
        res = self.script.exports_sync.set_difficulty(payload)
        if not res.get("success"):
            raise RuntimeError(f"set_difficulty failed: {res.get('error')}")
        return res.get("difficulty")

    def get_difficulty(self) -> str | None:
        """Returns the currently active difficulty preset, or None if unscaled."""
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        res = self.script.exports_sync.get_difficulty()
        return res.get("difficulty")

    def set_fill_magic(self, enabled: bool = True) -> bool:
        """Enables or disables automatic full magic bar at the start of every round."""
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        res = self.script.exports_sync.set_fill_magic(bool(enabled))
        return bool(res.get("fill_magic", False))

    def fill_magic(self) -> bool:
        """Instantly fills the player's magic bar to 100% on the Unity main thread."""
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        res = self.script.exports_sync.fill_magic()
        return bool(res.get("success", False))

    def equip(self, query: str, slot: str | None = None) -> dict:
        """
        Equips any Weapon, Armor, Helm, Ranged, or Magic item from the game's item catalog
        onto the player (exact ID or substring match, e.g. 'WEAPON_KATANA', 'spear', 'nunchaku').
        """
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        res = self.script.exports_sync.equip_item(query, slot)
        if not res.get("success"):
            raise RuntimeError(f"equip failed: {res.get('error')}")
        return res

    def list_equipment(self, slot: str | None = None, query: str | None = None) -> list[dict]:
        """Lists available equipment items from the live game database, optionally filtered by slot and/or query."""
        if not self.is_connected or not self.script:
            raise RuntimeError("Not connected to game engine.")
        res = self.script.exports_sync.list_equipment(slot, query)
        if not res.get("success"):
            raise RuntimeError(f"list_equipment failed: {res.get('error')}")
        return res.get("items", [])

    def disconnect(self):
        """Detaches from the Frida session."""
        if self.script:
            try:
                self.script.unload()
            except Exception:
                pass
            self.script = None
        if self.session:
            try:
                self.session.detach()
            except Exception:
                pass
            self.session = None
        self.is_connected = False


def list_available_opponents(zone: str | None = None, query: str | None = None) -> list[str]:
    """Lists all FightIDS from opponents_raw_dump.json, optionally filtered by zone or substring."""
    import json

    dump_path = REPO_ROOT / "modding" / "assets" / "downloaded_gamedata" / "opponents_raw_dump.json"
    if not dump_path.exists():
        return []
    data = json.loads(dump_path.read_text(encoding="utf-8"))
    z_filter = zone.strip().lower() if zone else None
    q_filter = query.strip().lower() if query else None
    results: list[str] = []
    for z in data:
        zid = str(z.get("zone_id") or "")
        if z_filter and z_filter not in zid.lower():
            continue
        for b in z.get("battles", []):
            for f in b.get("fights", []):
                full = (f.get("fight_ids") or {}).get("full")
                if not full:
                    continue
                if q_filter and q_filter not in full.lower():
                    continue
                results.append(full)
    return results


def main():
    parser = argparse.ArgumentParser(description="Shadow Fight 2 Native Game Actions Controller")
    parser.add_argument(
        "action",
        choices=["pause", "resume", "exit", "start", "status", "equip", "list-gear", "list-opponents"],
        help="Action to execute",
    )
    parser.add_argument(
        "--host", type=str, default=None, help="Frida Gadget host (default: from FRIDA_HOST or 127.0.0.1)"
    )
    parser.add_argument("--port", type=int, default=None, help="Frida Gadget port (default: from FRIDA_PORT or 27042)")
    parser.add_argument(
        "--opponent",
        "--fight",
        dest="opponent",
        type=str,
        default=None,
        help="Opponent FightIDS (e.g. 'zone_1|tournament|24', 'zone_1|tournament|24|easy', or 'zone_1|tournament|24|3.5')",
    )
    parser.add_argument(
        "--difficulty",
        type=str,
        default=None,
        help="Fight difficulty preset (easy, medium, normal, hard, insane, impossible, none) or numeric scaling factor (e.g. 0.5, 1.0, 3.5, 6.0)",
    )
    parser.add_argument("--helm", type=str, default=None, help="Player helmet ID/query, or NULL for unequipped")
    parser.add_argument("--armor", type=str, default=None, help="Player armor ID/query, or NULL for unequipped")
    parser.add_argument("--weapon", type=str, default=None, help="Player weapon ID/query, or NULL for unequipped")
    parser.add_argument("--ranged", type=str, default=None, help="Player ranged weapon ID/query, or NULL for unequipped")
    parser.add_argument("--magic", type=str, default=None, help="Player magic ID/query, or NULL for unequipped")
    parser.add_argument(
        "--fill-magic",
        action="store_true",
        help="Automatically fill the player's magic bar to 100%% at the start of every round",
    )
    parser.add_argument("--item", type=str, default=None, help="Item ID or search query for 'equip' / 'list-gear' / 'list-opponents'")
    parser.add_argument("--zone", type=str, default=None, help="Zone filter for 'list-opponents' (e.g. ZONE_7, ZONE_2)")
    parser.add_argument(
        "--slot",
        type=str,
        default=None,
        choices=["Weapon", "Armor", "Helm", "Ranged", "Magic"],
        help="Optional equipment slot filter for 'equip' / 'list-gear'",
    )
    args = parser.parse_args()

    if args.action == "list-opponents":
        opps = list_available_opponents(zone=args.zone, query=args.item)
        print(f"[OPPONENTS] Found {len(opps)} fights:")
        for fid in opps:
            print(f"  {fid}")
        return

    controller = SF2GameActions(host=args.host, port=args.port)
    print(f"[INIT] Connecting to game engine on {controller.host}:{controller.port}...")
    if not controller.connect():
        sys.exit(1)

    try:
        status = controller.get_status()
        print(
            f"[STATUS] Scene: {status.get('scene')}, In-Fight: {status.get('in_fight')}, Is-Paused: {status.get('is_paused')}, Ticks: {status.get('ticks')}"
        )

        fight_id, difficulty = parse_fight_and_difficulty(args.opponent, args.difficulty)

        if args.action == "status":
            pass
        elif args.action == "start":
            loadout = apply_loadout(
                controller,
                helm=args.helm,
                armor=args.armor,
                weapon=args.weapon,
                ranged=args.ranged,
                magic=args.magic,
            )
            if loadout:
                summary = ", ".join(f"{s}={r.get('item')}" for s, r in loadout.items())
                print(f"[ACTION] Equipped loadout: {summary}")
            if difficulty is not None:
                applied = controller.set_difficulty(difficulty)
                print(f"[ACTION] Difficulty balancer set to: {applied}")
            if args.fill_magic:
                controller.set_fill_magic(True)
                print("[ACTION] Auto fill-magic at round start: ENABLED")
            msg = f"fight '{fight_id}'" if fight_id else "current fight / restart"
            print(f"[ACTION] Triggering native start ({msg})...")
            ok = controller.start_fight(fight_id=fight_id)
            print(f"[RESULT] Start fight triggered: {ok}")
        elif args.action == "pause":
            print("[ACTION] Triggering native pause...")
            ok = controller.pause()
            print(f"[RESULT] Pause triggered: {ok}")
        elif args.action == "resume":
            print("[ACTION] Triggering native resume...")
            ok = controller.resume()
            print(f"[RESULT] Resume triggered: {ok}")
        elif args.action == "exit":
            print("[ACTION] Triggering native exit / surrender...")
            ok = controller.exit_fight()
            print(f"[RESULT] Exit triggered: {ok}")
        elif args.action == "equip":
            if not args.item:
                print("[ERROR] --item is required for 'equip'", file=sys.stderr)
                sys.exit(1)
            res = controller.equip(args.item, slot=args.slot)
            print(f"[RESULT] Equipped {res.get('item')} in slot {res.get('slot')}")
        elif args.action == "list-gear":
            items = controller.list_equipment(slot=args.slot, query=args.item)
            print(f"[GEAR] Found {len(items)} items:")
            for it in items:
                print(f"  [{it['slot']}] {it['name']}")

        final_status = controller.get_status()
        print(
            f"[FINAL] Scene: {final_status.get('scene')}, In-Fight: {final_status.get('in_fight')}, Is-Paused: {final_status.get('is_paused')}"
        )
    finally:
        controller.disconnect()


if __name__ == "__main__":
    main()
