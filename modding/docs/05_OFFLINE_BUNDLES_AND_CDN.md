# Document 05: Offline Asset Bundles, CDN & Pack Delivery

This document explains why the game prompts for downloads, how external asset bundles are cataloged and fetched from Nekki's CDN, and how all 30 game asset packs were pre-bundled inside the APK for 100% offline play.

---

## 1. Why The Game Requests Downloads

When installed on a clean device, *Shadow Fight 2* does not contain all graphics, animations, and story chapters inside the base APK:
1. Google Play and third-party stores historically enforce a ~150 MB base package limit.
2. The game defers downloading Act 2 through Act 7, high-resolution animations, and weekly events until the player reaches those chapters or enters the shop.
3. On first launch, if `/sdcard/Android/data/<package>/files/gamedata/bundles/` is missing required files, the game calculates their combined byte size and displays the modal:
   ```text
   LOADING REQUIRED!
   Some content is missing and needs to be updated:
   SIZE: 31.58 MB
   [DOWNLOAD]
   ```

---

## 2. Complete Inventory of Bundled Asset Packages

Our standalone APK (`333.23 MB`) embeds **all 30 game asset packages** (~188 MB uncompressed) in `assets/gamedata/`:

### A. Core Engine & Versional Bundles (3 Packs)
* **`ANIMATIONS`** (6.06 MB): High-framerate weapon swings, character kicks, boss signature moves.
* **`VERSIONAL_CONFIGS`** (6.44 MB): Equipment statistics, weapon balancing, damage curves, level tables.
* **`VERSIONAL_ASSETS`** (4.57 MB): Shared UI widgets, HUD icons, font tables.

### B. Story Campaign Chapters (10 Packs)
* **`ZONE_1`** (34.85 MB): Act 1 (Lynx's domain, Tournament, Survival, Dojo).
* **`ZONE_2`** (14.78 MB): Act 2 (Hermit's domain).
* **`ZONE_3`** (14.51 MB): Act 3 (Butcher's domain).
* **`ZONE_4`** (12.96 MB): Act 4 (Wasp's domain).
* **`ZONE_5`** (14.66 MB): Act 5 (Widow's domain).
* **`ZONE_6`** (25.03 MB): Act 6 (Shogun's domain).
* **`ZONE_7`** (12.65 MB): Act 7, Part 1 (Titan's domain / Gates of Shadows).
* **`ZONE_7_2`** (3.30 MB): Act 7, Part 2.
* **`ZONE_7_3`** (14.79 MB): Act 7, Part 3.
* **`ZONE_IM`** (4.27 MB): Interlude campaign.

### C. Live Events & Seasonal Festivals (5 Packs - 23.58 MB)
* **`MA_FEST_26`** (13.54 MB): Martial Arts Festival 2026 event.
* **`SUMMER_FEST_25`** (6.51 MB): Summer Festival assets.
* **`SUMMER_FEST_26`** (1.20 MB): Summer Festival 2026 raid arena.
* **`SUMMER_FEST_CHEST`** (1.06 MB): Event chest rewards and loot graphics.
* **`EVENTS_COMMON`** (0.18 MB): Shared event UI frames and timers.

### D. Weekly Weapon & Armor Offers (12 Packs - 8.05 MB)
* **`WEEKLY_OFFER_12`** through **`22`**: Contains level 1 through level 52 promotional weapon sets (God Eater Glaive, Futurist Magic, Agnis Seal).
* *Note: The sum of `EVENTS` ($23.58\text{ MB}$) and `OFFERS` ($8.05\text{ MB}$) equals **$31.63\text{ MB}$**, resolving the exact **31.58 MiB** download prompt!*

---

## 3. The Catalog Manifests: `config_cdn.xml` vs. `packs.xml`

### `config_cdn.xml` (The Master CDN Catalog)
Located in `modding/assets/downloaded_gamedata/config_cdn.xml`. Contains 100+ items with direct CDN URLs:
```xml
<item 
  Name="ZONE_2" 
  Url="https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_2_..._android" 
  Size="15497050" 
  Hash="1768D4E15B5B8147419D3146CAE67F1C" 
  MinVersion="2.46.0" />
```

### `packs.xml` (The Client Local Registry)
Located in `modding/assets/downloaded_gamedata/packs.xml`. Read by the game engine on startup:
```xml
<Packs>
  <Pack 
    Name="ZONE_2" 
    Url="..." 
    Version="2.46.0" 
    Attach="1" 
    Hash="1768D4E15B5B8147419D3146CAE67F1C" 
    Priority="0" />
</Packs>
```
* **The `Attach="1"` Attribute**: Informs the engine that the bundle is mounted and ready for immediate memory mapping without calling network APIs.
* **The `packs.xml.hash` Companion**: Stores `MD5(packs.xml)`. If this hash is missing or mismatched, the game wipes `packs.xml` and attempts to re-download from the CDN.

---

## 4. "Changing What Changes What" (Adding New Packs)

If a future game mode (such as Underworld raids) requests new downloads:

### Option A: Use the Automated Content Downloader Script
```powershell
# Search and download any raid bundles
.venv\Scripts\python .agents/skills/game-content-downloader/scripts/download_packs.py --pattern RAID
```
This automatically downloads the files, verifies hashes, updates `packs.xml`, and recalculates `packs.xml.hash`.

### Option B: Capture via ADB Pull from BlueStacks
If BlueStacks downloads new files during a live game session:
```powershell
& "C:\Program Files\BlueStacks_nxt\HD-Adb.exe" pull /sdcard/Android/data/com.nekki.catblasters/files/gamedata/bundles/ modding/assets/downloaded_gamedata/bundles/
& "C:\Program Files\BlueStacks_nxt\HD-Adb.exe" pull /sdcard/Android/data/com.nekki.catblasters/files/gamedata/packs.xml modding/assets/downloaded_gamedata/packs.xml
& "C:\Program Files\BlueStacks_nxt\HD-Adb.exe" pull /sdcard/Android/data/com.nekki.catblasters/files/gamedata/packs.xml.hash modding/assets/downloaded_gamedata/packs.xml.hash
```

### Then Rebuild:
Update `AssetExtractor.smali` with the new file names, bump the marker (e.g. to `.all_packs_v3`), and run:
```powershell
.venv\Scripts\python modding\pipeline\build_cat_blasters.py
```

---

## Full 35-Pack CDN Inventory (Required vs. Optional & APK Size Optimization)

As of **`SF2_Modded_v12.apk`** (`567.87 MB`), `modding/assets/downloaded_gamedata/bundles/` contains **35 packs totaling `454.61 MB` (`476,696,140` bytes)** on top of the `162.75 MB` base `SF2_OG.apk`.

To keep future APKs well under 1 GB (or shrink them down for lightweight RL training builds), use the tier classification below to decide which packs to keep vs. strip.

### Size Summary by Tier

| Tier | Classification | Pack Count | Disk Size | APK Impact / Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Tier 1: Core Engine & Configs** | **Strictly Required** | 3 | `17.07 MB` | Required for game boot, `moves.xml`, `list.xml`, UI, and base animations. |
| **Tier 2: Shared Models** | **Required for Gear/Magic** | 1 | `77.29 MB` | Contains shared weapon, armor, helm, ranged, and magic models (e.g., `mdl_magic_asteroid`). |
| **Tier 3: Story Zones (Acts 1–7 + Interlude)** | **Required for Full Story** | 10 | `151.80 MB` | Only `ZONE_1` (`34.85 MB`) is needed for Act 1 / Dojo RL; `ZONE_2`–`ZONE_7_3` + `ZONE_IM` (`116.95 MB`) are optional if training only in Act 1. |
| **Tier 4: Raid, Clan & Special Sets (`v12`)** | **Selective / Optional** | 4 | `178.33 MB` | `ZONE_RAID` (`98.39 MB`) is **required for `MAGIC_ASTEROID`** and Raid/Underworld magics; `CLANS` (`68.74 MB`), `VOLCANO_SET` (`7.82 MB`), and `AZTEC_24` (`3.38 MB`) are optional. |
| **Tier 5: Seasonal Events** | **Optional** | 5 | `22.49 MB` | Festival/event arenas, chests, and cosmetics (`MA_FEST_26`, `SUMMER_FEST_*`). Safe to drop. |
| **Tier 6: Weekly Offers** | **Optional** | 12 | `7.63 MB` | Time-limited store offer bundles (`WEEKLY_OFFER_*`, `AGNISSEAL_OFFER`). Safe to drop unless testing specific offer items. |
| **Total (All 35 Packs)** | — | **35** | **`454.61 MB`** | Produces **`567.87 MB`** signed APK (`SF2_Modded_v12.apk`). |

> [!TIP]
> **Quick Size-Trimming Recipes:**
> - **Slim Full-Combat Build (keep Story + `MAGIC_ASTEROID`, drop Clans/Events/Offers/Sets):** Remove `CLANS`, `VOLCANO_SET`, `AZTEC_24`, all `EVENTS/*`, and all `OFFERS/*` -> saves **`110.06 MB`** (`~344.55 MB` bundles).
> - **Minimal Act 1 + `MAGIC_ASTEROID` RL Build:** Keep only Tier 1 (`ANIMATIONS`, `VERSIONAL_CONFIGS`, `VERSIONAL_ASSETS`), `MODELS`, `ZONE_1`, and `ZONE_RAID` -> **`227.60 MB`** bundles (saves **`227.01 MB`**).
> - **Ultra-Minimal Act 1 RL Build (no Raid magic):** Keep only Tier 1 + `MODELS` + `ZONE_1` -> **`129.21 MB`** bundles (saves **`325.40 MB`**).

---

### Complete Pack-by-Pack Reference

#### Tier 1: Core Engine & Configs (Strictly Required)
| Pack Name | Status | Size | Purpose / What Breaks If Removed | CDN URL |
| :--- | :--- | :---: | :--- | :--- |
| `ANIMATIONS` | **Required** | `6.06 MB` (`6,355,087 B`) | Core combat, unarmed, weapon, and base magic `.bytes` animations (`234` TextAssets). Game cannot run fights without it. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/animations_19-59-43_18_09_2026_7a2da5a269d40489b3a99573fc43f7b0_3580520704_android` |
| `VERSIONAL_CONFIGS` | **Required** | `6.44 MB` (`6,757,528 B`) | Encrypted `moves.xml`, `list.xml`, localization (`eng`), and item/opponent DBs (`18` TextAssets). Game fails to parse moves/shop without it. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/versional_configs_18-24-12_28_09_2026_9992a88f759f730f0885c05d8e24c266_1365267798_android` |
| `VERSIONAL_ASSETS` | **Required** | `4.57 MB` (`4,793,557 B`) | Versioned UI/shared textures and assets. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/versional_assets_12-53-54_31_01_2025_6b2b272b3ffa03004bd3222a62eb3da3_3848581497_android` |

#### Tier 2: Shared Models
| Pack Name | Status | Size | Purpose / What Breaks If Removed | CDN URL |
| :--- | :--- | :---: | :--- | :--- |
| `MODELS` | **Required (for full gear/magic)** | `77.29 MB` (`81,039,982 B`) | `427` shared weapon, armor, helm, ranged, and magic models (including `mdl_magic_asteroid`, `mdl_magic_fireball`, `mdl_magic_death_ray`). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/models_13-11-13_21_09_2026_6de7c56d02f04b7c96b209379216ff96_2602702795_android` |

#### Tier 3: Story Zones (Acts 1–7 + Interlude)
| Pack Name | Status | Size | Purpose / What Breaks If Removed | CDN URL |
| :--- | :--- | :---: | :--- | :--- |
| `ZONE_1` | **Required** | `34.85 MB` (`36,541,298 B`) | Act 1 (Lynx, Dojo, Tournament 1, core early-game moves & assets). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_1_16-37-26_06_06_2025_46e02e552ef30c0406537fdda39d8008_1654772078_android` |
| `ZONE_2` | Story Optional | `14.78 MB` (`15,497,050 B`) | Act 2 (Hermit, Village arena, Act 2 fighters & gear). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_2_13-20-21_24_11_2025_00872616b91397bc5a1b0fcd08bd0395_3946112396_android` |
| `ZONE_3` | Story Optional | `14.51 MB` (`15,216,705 B`) | Act 3 (Butcher, Act 3 arenas, fighters & gear). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_3_18-25-16_14_10_2025_894e0d5b67a3d9926c5b52631be04c8f_359814821_android` |
| `ZONE_4` | Story Optional | `12.96 MB` (`13,589,818 B`) | Act 4 (Wasp, Act 4 arenas, fighters & gear). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_4_19-50-48_25_11_2025_b4ff6b5ec6a149f167909426b77c49a3_3553739910_android` |
| `ZONE_5` | Story Optional | `14.66 MB` (`15,368,234 B`) | Act 5 (Widow, Act 5 arenas, fighters & gear). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_5_12-13-10_31_01_2024_aa8075bf987708c472c9fa8eebf7bacd_2260739885_android` |
| `ZONE_6` | Story Optional | `25.03 MB` (`26,240,767 B`) | Act 6 (Shogun, Act 6 arenas, fighters & gear). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_6_15-38-51_07_02_2025_36964cd81db8ac893305bd9f01ad65f8_3588992083_android` |
| `ZONE_7` | Story Optional | `12.65 MB` (`13,261,412 B`) | Act 7 Chapter 1 (Gates of Shadows / Incubator). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_7_19-59-43_18_09_2026_b48bdfbd46c547258cd35cd27fb87930_1476413529_android` |
| `ZONE_7_2` | Story Optional | `3.30 MB` (`3,460,593 B`) | Act 7 Chapter 2 (Ancient / Cypher). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_7_2_12-13-10_31_01_2024_828d76bf914930767431079f895a085c_3295614242_android` |
| `ZONE_7_3` | Story Optional | `14.79 MB` (`15,508,617 B`) | Act 7 Chapter 3 (May, Titan, spaceship finale & moves). | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_7_3_17-08-55_20_12_2024_7ccb51424b8b818af3b7fc9d8e2f3654_2691393839_android` |
| `ZONE_IM` | Story Optional | `4.27 MB` (`4,476,476 B`) | Interlude act assets and opponents. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_im_14-13-37_22_10_2024_68d671f3c4c5c60024952772056cda16_3698917337_android` |

#### Tier 4: Raid, Clan & Special Magic/Set Packs (Added in `v12`)
| Pack Name | Status | Size | Purpose / What Breaks If Removed | CDN URL |
| :--- | :--- | :---: | :--- | :--- |
| `ZONE_RAID` | **Required for `MAGIC_ASTEROID` & Raid Magics** | `98.39 MB` (`103,172,685 B`) | Contains `magic_asteroid_player.bytes`, `magic_asteroid_middle_1.bytes`, and Underworld/Raid moves (`MagicAsteroid`, `MagicDeathRay`, `MagicAcidCloud`, `MagicVolcano`). Without it, `CGALNIOABHK` skips those moves in `moves.xml`. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/zone_raid_14-22-21_12_05_2026_19706deb603ed26a2bc25e8538b3e855_740907506_android` |
| `CLANS` | **Optional** | `68.74 MB` (`72,076,851 B`) | Clan war UI, clan-exclusive gear/moves. Largest single optional pack if Clans mode isn't used. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/clans_18-24-12_28_09_2026_fc1c47555287f42f79c47b566c39d318_3884215909_android` |
| `VOLCANO_SET` | **Optional** | `7.82 MB` (`8,202,511 B`) | Volcano boss/set gear and associated move definitions in `moves.xml`. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/volcano_set_15-38-51_07_02_2025_d95b9c7d45cf3a13b491dfb8c5f91575_397318556_android` |
| `AZTEC_24` | **Optional** | `3.38 MB` (`3,541,659 B`) | Aztec event/set gear and associated move definitions in `moves.xml`. | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/aztec_24_15-38-51_07_02_2025_1d0222deb887ca0d6a4c5c91302a5a34_206887614_android` |

#### Tier 5: Seasonal Events (Optional — `22.49 MB` total)
| Pack Name | Status | Size | CDN URL |
| :--- | :--- | :---: | :--- |
| `EVENTS/EVENTS_COMMON` | Optional | `0.18 MB` (`185,974 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/events_common_17-10-53_11_02_2026_2748057eb90915eb18c988f5ac962a66_1503175109_android` |
| `EVENTS/SUMMER_FEST_CHEST` | Optional | `1.06 MB` (`1,111,079 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/summer_fest_chest_19-10-02_17_07_2026_bb5aa97b0a34fa563aced94bab3e3334_2667784451_android` |
| `EVENTS/SUMMER_FEST_25` | Optional | `6.51 MB` (`6,824,527 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/summer_fest_25_19-10-02_17_07_2026_9c290415ea64fdce191013a1bb54bdcd_1611062506_android` |
| `EVENTS/SUMMER_FEST_26` | Optional | `1.20 MB` (`1,261,294 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/summer_fest_26_16-46-54_12_08_2026_a56479517bdde6e5da1d0548955ffa18_572379351_android` |
| `EVENTS/MA_FEST_26` | Optional | `13.54 MB` (`14,193,197 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/ma_fest_26_18-31-06_21_09_2026_93dfc29dd33930ad2b77a53a9e06bc48_2966803602_android` |

#### Tier 6: Weekly Offers (Optional — `7.63 MB` total)
| Pack Name | Status | Size | CDN URL |
| :--- | :--- | :---: | :--- |
| `OFFERS/WEEKLYOFFER12` | Optional | `0.29 MB` (`299,181 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weeklyoffer12_19-23-15_28_02_2025_fb041148aedab3852cd347213282458c_722899742_android` |
| `OFFERS/WEEKLY_OFFER_13` | Optional | `0.48 MB` (`501,673 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_13_19-30-44_17_02_2025_8f3375f15e27137f46a5d7c3a8aad8f8_1767788240_android` |
| `OFFERS/WEEKLY_OFFER_14` | Optional | `0.53 MB` (`554,472 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_14_18-32-21_21_02_2025_5e4034b73d473f26742b67cbec19a2d9_1821469640_android` |
| `OFFERS/WEEKLY_OFFER_15` | Optional | `0.91 MB` (`952,762 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_15_16-07-36_28_02_2025_d55c0726a2bf920775693ae440451a6c_1162850311_android` |
| `OFFERS/WEEKLY_OFFER_16` | Optional | `1.24 MB` (`1,300,714 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_16_18-45-43_06_03_2025_ab1231f42767d77212ba404865f818d7_759874759_android` |
| `OFFERS/WEEKLY_OFFER_17` | Optional | `0.48 MB` (`505,405 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_17_14-35-54_14_03_2025_511877eb7f25b0527aea50603bd7282c_344669743_android` |
| `OFFERS/WEEKLY_OFFER_18` | Optional | `0.57 MB` (`595,632 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_18_18-17-19_21_03_2025_1597a88b01631c454788f6d8379bce42_807894845_android` |
| `OFFERS/WEEKLY_OFFER_19` | Optional | `0.97 MB` (`1,021,687 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_19_14-05-38_27_03_2025_9308c9ed225cca4e8f4515d1cf9adba9_3318561865_android` |
| `OFFERS/WEEKLY_OFFER_20_FUTURIST_MAGIC` | Optional | `1.12 MB` (`1,173,307 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_20_futurist_magic_19-36-12_27_03_2025_60adf0ef1ecde522d427600f5f0df3a4_1771268139_android` |
| `OFFERS/WEEKLY_OFFER_21` | Optional | `0.22 MB` (`234,113 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_21_19-34-46_26_03_2025_98a34643f563d558c9813b73ac73871a_3919438286_android` |
| `OFFERS/AGNISSEAL_OFFER` | Optional | `0.49 MB` (`516,262 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/agnisseal_offer_19-15-50_15_04_2025_dc3dc4b821401c4efea1b12ea16a3ec5_439968587_android` |
| `OFFERS/WEEKLY_OFFER_22_GLAIVE_GOD_EATER` | Optional | `0.35 MB` (`364,031 B`) | `https://assets.nekki.com/shadowfight/unity_packs/SF2_free/weekly_offer_22_glaive_god_eater_15-57-54_21_04_2025_81b561a87245fa59c25c14d0f4ffc4b7_2012754823_android` |

---

### How to Strip Optional Packs in Future Builds
1. Remove the unwanted bundle files from `modding/assets/downloaded_gamedata/bundles/`.
2. Remove their `<Pack>` entries from `modding/assets/downloaded_gamedata/packs.xml` and recompute the uppercase MD5 into `packs.xml.hash`.
3. Remove their `copyAsset` calls from `modding/assets/smali/AssetExtractor.smali` and bump the `.all_packs_v*` marker so upgraded installs do not retain stale files.
4. Clear `modding/build_cache/apktool_src/assets/gamedata/` before running `build_cat_blasters.py` (since `build_cat_blasters.py` copies into `apktool_src/assets/gamedata/` without deleting old files).
