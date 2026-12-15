# Document 11: Weapon-Categorized Opponent Catalog & Selective Loader (Method 2)

> **Status**: 🟢 Core Implementation Complete & Verified (Catalog expandable via `--limit` / incremental resume)  
> **Goal**: Categorize all *Shadow Fight 2* opponents by weapon type, magic, and ranged loadout from game configs, and add a programmatic mechanism to load any chosen opponent on demand for RL training and data collection.  
> **Started**: 2026-12-09 11:53 (UTC+5:30)  
> **Completed**: 2026-12-09 12:19 (UTC+5:30) (~26 minutes)

---

## 1. What We Know So Far (Baseline Knowledge)

1. **Existing Fight Lifecycle Control (`scripts/frida/game_actions.js`)**:
   - Currently hooks `FightScene.FixedUpdate` (`0x3237268`) and `MapScene.Update` (`0x3237xxx` / scene pointer).
   - Starts fights by calling `InfoBattle.OnFightButtonClick(infoBattle)` (`RVA 0x3417184`), where `infoBattle` is read from `MapScene + 0xD0`.
   - Can `start`, `pause`, `resume`, `exit` (surrender), and `RestartFight(fightScene)` (`RVA 0x3237250`), **but cannot yet choose which opponent or fight ID is loaded**.
2. **Existing Telemetry (`scripts/frida/telemetry_streamer.js`)**:
   - Already extracts live `EQUIPMENT_INFO` (weapons, armors, helms, ranged, magic) for both `player` and `opponent`, plus `STATE` (HP, 3D Vector3, distance, facing, active moves) and hit badges.
3. **Game Configs (`modding/assets/downloaded_gamedata/bundles/VERSIONAL_CONFIGS`)**:
   - Unity AssetBundle containing `TextAsset` XML configuration files (e.g., localized strings `eng`, items, fights, enemies, zones).
   - `modding/pipeline/catalog_gamedata.py` already loads `VERSIONAL_CONFIGS` with `UnityPy`.
4. **Save & Fight IDs (`modding/docs/04_SAVE_PROFILES_AND_PROGRESSION.md`)**:
   - Fights are identified by `FightIDS` strings such as `ZONE_1|BOSS_LYNX|1`, `ZONE_1|Tournament|1`, `ZONE_6|BOSS_SAMURAI|6`, etc.
   - `libil2cpp.so` save checksum validation is already bypassed (`CFJANHACGMG.AMELFFLEPNF` patched to `mov w0, #1; ret`).
5. **IL2CPP Symbols (`modding/build_cache/il2cpp_dump/dump.cs`)**:
   - Full C# class/method/field dump is available locally for inspecting `MapScene`, `InfoBattle`, `PreFight`, `FightScene`, and fight-config / enemy-loader classes.

---

## 2. Implementation Plan (Method 2)

1. **Phase 1 — Extract & Categorize All Opponents (`VERSIONAL_CONFIGS`)**:
   - List all `TextAsset` files inside `VERSIONAL_CONFIGS`.
   - Parse the fight/enemy/item XMLs to extract every opponent's ID, localized display name, zone/mode, weapon, armor, helm, ranged weapon, magic, and perks.
   - Group opponents by **weapon class / weapon**, **magic**, and **ranged**, and save a machine-readable JSON catalog (e.g., `modding/assets/downloaded_gamedata/opponents_catalog.json`) plus a readable summary.
2. **Phase 2 — Reverse Engineer Opponent / Fight Selection (`dump.cs`)**:
   - Inspect `InfoBattle`, `MapScene`, `PreFight`, and fight-manager classes in `dump.cs` to find how a `FightIDS` (or enemy config) is selected and passed into `OnFightButtonClick` / `FightScene` initialization.
3. **Phase 3 — Implement Selective Opponent Loader**:
   - Add an RPC/action in `scripts/frida/game_actions.js` and `scripts/game_actions.py` (and expose it in `rl_env/shadow_fight_env.py`) such as `start_fight(fight_id=...)` or `select_opponent(...)`.
   - Verify live in BlueStacks using `bluestacks-instant-screenshot` and `stream_telemetry.py` (`EQUIPMENT_INFO`) that loading two different opponents by ID actually spawns the requested opponents with their respective weapons.

---

## 3. Progress Log

| Timestamp | Milestone / Action | Result / Notes |
| :--- | :--- | :--- |
| **11:53** | Created `11_OPPONENT_CATALOG_AND_SELECTOR.md` and reviewed `game_actions.js`, `catalog_gamedata.py`, `04_SAVE_PROFILES_AND_PROGRESSION.md`. | Confirmed `InfoBattle.OnFightButtonClick` (`0x3417184`) is current entry point; installing `UnityPy` in `.venv` to inspect `VERSIONAL_CONFIGS`. |
| **11:54** | Inspected `VERSIONAL_CONFIGS` (`18 TextAssets`) and `dump.cs` fight/map classes. | Found `VERSIONAL_CONFIGS` XMLs (`list`, `moves`, `packs`, `perks`, `tacticSettings`) are base64-encrypted (`3h3zuLic...`). Found `MapScene.ActiveBattleByFightIDS(DNELIPCHKLK, bool, bool, bool)` at `RVA 0x35893C4`, `BLNDKLMBIPN()` (`RVA 0x31F3A98`) returning `List<MEJIKMPNBNL>` (9 Zones), `OOMHDDBCBJP` (Battle), `AFFHKININGD` (Fight), `JBCGDIEHOHH` (Wave/Enemy), `MCCHIAKPFEL` (Enemy template), `JHBHHHKEFOO` (Loadout/Stats). |
| **11:59** | Ran live Frida dump via `BLNDKLMBIPN()` (`0x31F3A98`) on BlueStacks. | Successfully dumped 9 zones (`Punchbag`, `ZONE_T`, `ZONE_1`..`ZONE_7`), including `ZONE_1` (`32 fights`: `BOSS_LYNX|1..6`, `Tournament|1..24`, `Duel|1`) and 55 total `FightIDS` across Zones 1–7. |
| **12:01** | Tested `InfoBattle.EEGOPNGLBMJ(infoBattle, fightPtr)` (`RVA 0x3417CEC`) on `ZONE_1|Tournament|3`. | **Success!** Bypassed map selection UI and launched `SHADOW vs JESTER` directly into `FightScene` (visually verified via screenshot). |
| **12:04** | Tested `InfoBattle.EEGOPNGLBMJ` on `ZONE_2|BOSS_HERMIT|6` from Act 1 Map. | **Success!** Directly launched Boss Hermit from Act 1 Map without zone switching or unlocking (visually verified via screenshot). |
| **12:05** | Implementing selective opponent loader in `game_actions.js`, `game_actions.py`, and `shadow_fight_env.py`, then probing fights for `opponents_catalog.json`. | Wired `startFight(fightId)` in `game_actions.js`, `start_fight(fight_id=...)` + `--fight` in `game_actions.py`, and `start(fight_id=...)` + `--fight` in `shadow_fight_env.py`. |
| **12:08–12:18** | Built and debugged `modding/pipeline/build_opponent_catalog.py`. | Fixed two race conditions: (1) skipped locked fights that don't enter `FightScene`, and (2) attached a fresh `SF2TelemetryStreamer` *inside* active `FightScene` so `EQUIPMENT_INFO` is never stale from a previous fight. |
| **12:19** | Verified end-to-end unshifted catalog probing on `ZONE_1|BOSS_LYNX|1` (Shin / `WEAPON_KUNAI`), `ZONE_1|Tournament|1` (Monkey / `Fists`), and `ZONE_1|Tournament|3` (Jester / `WEAPON_KNIVES`). | **Success!** 3/3 fights matched cleanly with zero warnings and saved to `modding/assets/downloaded_gamedata/opponents_catalog.json`. |
| **12:30–12:38** | Implemented **Difficulty Balancer** (`easy`, `medium`/`normal`, `hard`, `insane`, `impossible`) and pipe-delimited `fight_id` normalization (`zone_1|tournament|24|easy`). | Verified `PJKHAJKEHEL.MCEMJDBACFG` (`RVA 0x303F858`) safely updates `ObscuredFloat` HP without triggering cheat detection. |
| **13:08–13:25** | Diagnosed innate difficulty (`PINMGKELLJI` `0x34013DC`, `DifficultyPanel` `0x30F1898`) and fixed 0-damage & 1-hit KO issues. | Lowered `MCEMJDBACFG` `onLeave` threshold from `0.0005` to `1e-6` so tiny raw hits against high-level opponents (e.g., Fiend's `66,947` power ratio) still trigger scaling; capped `insane` (`25%`/hit) and `impossible` (`35%`/hit). Verified Shadow dealt `8%`/hit to Fiend on `easy` and took `35%`/hit on `impossible`. |
| **13:26–13:33** | Implemented **Player Equipment Selector** via `FAABNBIPNPN()` (`0x31EEFBC`, `DOPEEDABNEK`: 223 weapons, 184 armors, 201 helms, 87 ranged, 80 magic) + `PJKHAJKEHEL.CGNPHPDFKJG` (`0x3045490`). | Verified `sf2-env gear --slot Weapon --query spear` and `sf2-env equip WEAPON_KATANA` live against Fiend (`PLAYER: SHADOW | Weapon: WEAPON_KATANA`). |
| **18:13–18:22** | Fixed invisible cross-zone weapon/boss models (`WEAPON_KATANA`, `HEAD_HERMIT`, `WEAPON_HERMIT_SWORDS`) by locating & bundling the missing `MODELS` AssetBundle (`81.0 MB`, `427 TextAssets`) from `config_cdn.xml`. | Added `MODELS` to `download_all_story_packs.py`, updated `packs.xml` + `packs.xml.hash`, pushed to BlueStacks, and visually verified `WEAPON_KATANA` rendering cleanly on Shadow in `zone_1|tournament|1`. |
| **18:35–18:45** | Normalized difficulty scaling across all opponents & added user-selectable numeric `scaling_factor` aligned with Nekki's `DifficultyPanel` (`<0.82` Easy, `0.82–1.30` Normal, `1.30–2.60` Hard, `2.60–5.20` Insane, `>=5.20` Impossible). | Replaced static caps in `MCEMJDBACFG` with opponent-agnostic normalization (`normDmg = clamp(rawDmg, 0.07, 0.12)`) scaled symmetrically by `sqrt(factor)`. Verified live on `impossible` (`6.0`): Monkey (`zone_1|tournament|1`) dealt `17.1%`/hit (`2.9–4.9%` taken) and Fiend (`zone_1|tournament|24`) dealt `29.4%`/hit (`2.9%` taken); verified numeric factor `2.5` & pipe syntax `zone_1|tournament|24|3.5`. |
| **19:55–20:33** | Implemented `--fill-magic` / `fill_magic()` on the Unity main thread (`OLKKAIFGGAK.NJDCEAPMLJP` `0x34EB584` + `JPFGODGJKNP` `0x34EB3B8`) and diagnosed `MAGIC_ASTEROID` & `libhoudini` crashes. | Confirmed raw writes to `ObscuredFloat` `0x3B0` trigger `ObscuredCheatingDetector` / `libhoudini` `SIGSEGV`, whereas calling `NJDCEAPMLJP(p1, 1.0)` + `JPFGODGJKNP(p1)` inside `FightScene.FixedUpdate` fills the Magic HUD button to 100% gold cleanly at round start. Confirmed `MAGIC_LIGHTNING_ARROW` casts cleanly (`verify_lightning_cast.png`), while `MAGIC_ASTEROID` fails to fire because its Act 7 (`ZONE_7_2`/`ZONE_7_3`) effect assets are not loaded in Act 1. |
| **21:42–22:00** | Unlocked all zones and modes via `OOMHDDBCBJP.DHBIECBOKMB()` (`RVA 0x3286568`) + `EEGOPNGLBMJ` (`RVA 0x33FEDCC`), dumped all 761 `FightIDS` across 9 zones, and added `list-opponents` / `sf2-env opponents`. | Replaced raw `0xA0` fight-list reads in `findFightById` with lazy `DHBIECBOKMB()` and switched `startFight` to `0x33FEDCC(..., 0, 0, 0)` to bypass Sensei challenge/requirement popups and map locks. Verified live launches across `ZONE_1\|Survival\|1`, `ZONE_2\|Challenge\|1`, `ZONE_3\|Survival\|1`, `ZONE_5\|BOSS_HUNTRESS\|6`, `ZONE_6\|BOSS_SAMURAI_INTERMISSION\|1`, `ZONE_1\|Tournament_ECLIPSEMODE\|1`, `ZONE_7\|C3_FightWithMay\|1`, and `ZONE_7\|C3_BOSS_TITAN\|6` (761 total fights in `opponents_raw_dump.json`). Note: `Punchbag\|Training\|1` uses a separate Dojo scene and is not launchable from `MapScene`. |
| **22:21–22:32** | Fixed Zone 6/7 zero-damage float32 underflow and constant Shock/disarm triggers on Fiend, Shogun, and Titan. | Added `inApplyDamage` tracking on `FCJBEKHDLAF.IKKHECKCEJC` (`RVA 0x33E7024`) so `MCEMJDBACFG` (`RVA 0x303F858`) still scales hits when `rawDmg` underflows `float32` to `0.0` against high-level bosses. Added `StrikeData+0x6A` (`isShock`) normalization in `FCJBEKHDLAF.BNGIPHBMKNM` (`RVA 0x33EA8E8`) (0% on `easy`, ~5% cap otherwise). Verified live on `ZONE_6\|BOSS_SAMURAI\|6` (`o_hp=0.9010`, `shocks=0`) and `ZONE_7\|C3_BOSS_TITAN\|6` (`p_hp=0.9151`, `o_hp=0.9010`, `shocks=0`) on `easy`. |
| **2026-12-10 01:17** | Upgraded `build_opponent_catalog.py` with direct IL2CPP in-memory extraction (`BLNDKLMBIPN` -> `DHBIECBOKMB` -> `AFFHKININGD.MECHOBPGHFJ`) and rebuilt `opponents_catalog.json`. | Extracted **761/761** fights in ~2s across **9 zones**, **42 arenas/stages**, **85 weapons**, and **121 unique opponents** (`by_weapon`, `by_opponent`, `by_zone`, `by_arena`, `by_magic`, `by_ranged`, `fights`), enriched with localized gear display names and per-wave loadouts. |
| **2026-12-10 01:28** | Added moveset-based weapon grouping (`by_weapon_group`, `by_weapon_type`, `weapon_groups_meta`) to `build_opponent_catalog.py` using `moves.xml` (`Jaccard >= 0.45` on `<Move Name>` or `>= 0.50` on `.bytes` `FileName`). | Clustered the **85** weapons / **54** `SubType`s into **27** combat-moveset families (e.g., `Spears & Polearms` = `Spear`/`Naginata`/`Trident`/`MagariYari`; `Nunchaku & Knobsticks` = `Nunchaku`/`Knobsticks`; `Katanas` = `Katana`/`NinjaSword`/`ShogunKatana`; `Dual Swords & Sabers` = 6 dual-blade subtypes). Rebuilt `opponents_catalog.json` (`761/761` valid). |

---

## 4. How to Use & Expand (Handoff Guide)

### A. Launch Any Specific Opponent, Difficulty & Full Loadout
From `MapScene`, you can launch any discovered `FightIDS` with `--opponent` (or `--fight`), `--difficulty`, and per-slot player equipment flags (`--helm`, `--armor`, `--weapon`, `--ranged`, `--magic`). Passing `NULL` for any gear slot unequips it (`Head`, `Body`, `Fists`, `NoRanged`, `NoMagic`):

```powershell
# Full loadout + opponent + difficulty + instant full magic bar at round start:
sf2-env start --opponent "zone_1|tournament|24" --difficulty easy --helm HELM_CYBER_SAMURAI --armor ARMOR_MEMBRANE_CUIRASS --weapon WEAPON_SUPER_COMPOSITE_SWORD --ranged RANGED_THORNS --magic MAGIC_LIGHTNING_ARROW --fill-magic --keep-alive

# Or using scripts/game_actions.py directly:
.venv\Scripts\python.exe scripts/game_actions.py start --opponent "zone_1|tournament|1" --difficulty medium --weapon WEAPON_YARI --magic MAGIC_LIGHTNING_ARROW --fill-magic
```

In Python:
```python
from rl_env import ShadowFightEnv

env = ShadowFightEnv()
state = env.start(
    fight_id="zone_1|tournament|24",
    difficulty="easy",
    helm="NULL",
    armor="NULL",
    weapon="WEAPON_KATANA",
    ranged="shuriken",
    magic="NULL",
)
```

### A2. Exported Equipment Catalogs (`modding/assets/downloaded_gamedata/`)
* `weapons_catalog.json` (223 weapons)
* `helms_catalog.json` (201 helms)
* `armors_catalog.json` (184 armors)
* `ranged_catalog.json` (87 ranged weapons)
* `magic_catalog.json` (80 magic spells)

#### Normalized Difficulty Scaling (`DifficultyPanel`-Aligned `scaling_factor`)

> [!IMPORTANT]
> **CRITICAL: Frida Session Must Stay Alive for Difficulty Scaling & Shock Normalization!**
> The normalized difficulty scaler (`MCEMJDBACFG` at `RVA 0x303F858`) and Shock cap (`FCJBEKHDLAF.BNGIPHBMKNM` at `RVA 0x33EA8E8`) are **live Frida Interceptor hooks**, NOT permanent binary patches in `libil2cpp.so`.
> - As soon as the Python/Frida process exits or calls `env.close()`, Frida detaches and **all difficulty scaling immediately stops** — reverting high-zone opponents (e.g., Wasp, Shroud, Shogun, Titan) to raw Act 4–7 stats (`0` damage dealt, `1`-hit KO taken).
> - For manual play, **always keep the Python process running** until the fight ends (`scripts/pick_fight.py` does this automatically by default; `sf2-env start` requires `--keep-alive`). Do not pass `--no-keep-alive` when testing difficulty.

Because Nekki's innate difficulty ratio (`PINMGKELLJI` at `0x34013DC`) is computed statically from save-file player level vs. fight power (`0.1436` for Monkey vs. `66,947.05` for Fiend), `MCEMJDBACFG` (`RVA 0x303F858`) normalizes every raw hit to a uniform baseline (`normDmg = clamp(rawDmg, 0.07, 0.12)`) and scales symmetrically using `mult = sqrt(scaling_factor)`:
* **Player damage taken**: `min(0.45, normDmg * mult)`
* **Opponent damage taken**: `clamp(normDmg / mult, 0.015, 0.45)`

You can pass either a named preset (matching `DifficultyPanel.get_DifficultyEvaluation()` thresholds `[0, 0.82, 1.30, 2.60, 5.20]`) or any positive numeric `scaling_factor` (e.g., `--difficulty 2.5` or `--opponent "zone_1|tournament|24|3.5"`):
* `easy` (`0.5`, Nekki `< 0.82`): `mult = 0.707x` — Player takes `~4.9–8.5%`/hit, Opponent takes `~9.9–17.0%`/hit.
* `medium` / `normal` (`1.0`, Nekki `0.82–1.30`): `mult = 1.000x` — Player & Opponent trade `~7.0–12.0%`/hit evenly.
* `hard` (`1.8`, Nekki `1.30–2.60`): `mult = 1.342x` — Player takes `~9.4–16.1%`/hit, Opponent takes `~5.2–8.9%`/hit.
* `insane` (`3.5`, Nekki `2.60–5.20`): `mult = 1.871x` — Player takes `~13.1–22.4%`/hit, Opponent takes `~3.7–6.4%`/hit.
* `impossible` (`6.0`, Nekki `>= 5.20`): `mult = 2.449x` — Player takes `~17.1–29.4%`/hit (~4–6 hits to KO across both Monkey & Fiend), Opponent takes `~2.9–4.9%`/hit.

### A2. Equip Any Weapon, Armor, Helm, Ranged, or Magic on Shadow
Browse all items in the live `DOPEEDABNEK` database (223 weapons, 184 armors, 201 helms, 87 ranged, 80 magic) and equip any item by exact ID or substring match:

```powershell
# List all spears in the game:
sf2-env gear --slot Weapon --query spear

# Equip any weapon/gear onto Shadow before starting a fight:
sf2-env equip WEAPON_KATANA
sf2-env equip spear
```

In Python:
```python
env.equip("WEAPON_KATANA")          # or env.equip("spear")
env.start("zone_1|tournament|24|medium")
```

### B. Expand the Weapon-Categorized Catalog
All 55 discovered `FightIDS` across `ZONE_1`–`ZONE_7` are listed in `modding/assets/downloaded_gamedata/opponents_raw_dump.json`. To probe remaining fights and categorize them by `by_weapon`, `by_magic`, `by_ranged`, and `by_zone` into `modding/assets/downloaded_gamedata/opponents_catalog.json`:

```powershell
# Probe all remaining unprobed fights (saves incrementally after every fight):
.venv\Scripts\python.exe modding/pipeline/build_opponent_catalog.py

# Or probe in batches (e.g., 10 at a time):
.venv\Scripts\python.exe modding/pipeline/build_opponent_catalog.py --limit 10
```

### C. Key IL2CPP Offsets Discovered (v2.46.0)
* `BLNDKLMBIPN()` (`RVA 0x31F3A98`): Static getter returning `List<MEJIKMPNBNL>` (Story Zones).
* `InfoBattle.EEGOPNGLBMJ(AFFHKININGD)` (`RVA 0x3417CEC`): Launches a specific `AFFHKININGD` fight directly from `MapScene`.
* `MapScene.ActiveBattleByFightIDS(DNELIPCHKLK, bool, bool, bool)` (`RVA 0x35893C4`): Highlights/selects a battle on the map by `FightIDS`.

### D. Next Steps (For Future Method 1 / Full Roster)
1. Run `build_opponent_catalog.py` to finish probing the remaining `ZONE_1`–`ZONE_7` fights.
2. Note that `BOSS_LYNX|2..6` and some higher-zone fights may be gated by story progression in `users.xml`; unlocking them in `users.xml` (similar to `prepare_shogun_save.py`) or decrypting `list` in `VERSIONAL_CONFIGS` will expose all 100+ fights.
3. For **Method 1 (Custom Character Builder)**: hook `PJKHAJKEHEL` / `FighterModel` equipment slots (`0xC0` Weapon, `0xC8` Armor, `0xD0` Helm, `0xD8` Ranged, `0xE0` Magic) right before `FightScene` spawns the opponent.
