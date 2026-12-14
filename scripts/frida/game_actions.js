'use strict';

/**
 * Shadow Fight 2 — Native In-Engine Game Actions Hook.
 * Executes pause, resume, and exit_fight synchronously inside Unity's main-thread Update loop.
 * Zero ADB / screen taps required. Fully headless compatible.
 */



if (!il2cppBase) {
    send({ error: "Could not locate libil2cpp.so base in memory" });
} else {
    send({ status: "READY", base: il2cppBase.toString() });

    // FCJBEKHDLAF.OANGGKCBAOJ(battleCtrl, int actionId) - RVA 0x33F3AD8
    // actionId: 0 = ButtonPause, 1 = ButtonPauseSurrender, 2 = ButtonPausePlay
    var onButtonAction = new NativeFunction(il2cppBase.add(0x33F3AD8), 'void', ['pointer', 'int']);

    // FCJBEKHDLAF.LPIEJMLPFBF(battleCtrl, int gameOverType) - RVA 0x33EE838
    // gameOverType: -1 = GAME_OVER_SURRENDER
    var surrenderAction = new NativeFunction(il2cppBase.add(0x33EE838), 'void', ['pointer', 'int']);

    // InfoBattle.OnFightButtonClick(infoBattle) - RVA 0x3417184
    var onFightButtonClick = new NativeFunction(il2cppBase.add(0x3417184), 'void', ['pointer']);

    // InfoBattle.EEGOPNGLBMJ(infoBattle, AFFHKININGD fight) - RVA 0x3417CEC
    var startSpecificFight = new NativeFunction(il2cppBase.add(0x3417CEC), 'void', ['pointer', 'pointer']);

    // Static fight launcher EEGOPNGLBMJ(AFFHKININGD fight, bool isEclipse, OOMHDDBCBJP battle, bool, bool, bool) - RVA 0x33FEDCC
    // Bypasses Sensei rule popups, equipment requirement dialogs, and map locks.
    var startFightDirect = new NativeFunction(il2cppBase.add(0x33FEDCC), 'void', ['pointer', 'uint8', 'pointer', 'uint8', 'uint8', 'uint8']);

    // OOMHDDBCBJP.DHBIECBOKMB() -> List<AFFHKININGD> (lazy-populates all fights in a battle) - RVA 0x3286568
    var getFightsLazy = new NativeFunction(il2cppBase.add(0x3286568), 'pointer', ['pointer']);

    // Static story zones getter BLNDKLMBIPN() -> List<MEJIKMPNBNL> - RVA 0x31F3A98
    var getStoryZones = new NativeFunction(il2cppBase.add(0x31F3A98), 'pointer', []);

    // Shop/Item database FAABNBIPNPN() -> DOPEEDABNEK (RVA 0x31EEFBC)
    var getShopDb = new NativeFunction(il2cppBase.add(0x31EEFBC), 'pointer', []);
    // Player getter KEIKDAIFHDE() -> PJKHAJKEHEL (RVA 0x3205BAC)
    var getPlayerProfile = new NativeFunction(il2cppBase.add(0x3205BAC), 'pointer', []);
    // PJKHAJKEHEL.CGNPHPDFKJG(player, string slotName, HOOAAGABMBL item) (RVA 0x3045490)
    var equipPlayerSlot = new NativeFunction(il2cppBase.add(0x3045490), 'void', ['pointer', 'pointer', 'pointer']);
    var il2cppStringNew = new NativeFunction(Module.findGlobalExportByName("il2cpp_string_new"), 'pointer', ['pointer']);

    var SLOT_OFFSETS = [
        { slot: "Weapon", offset: 0x10 },
        { slot: "Armor",  offset: 0x18 },
        { slot: "Helm",   offset: 0x20 },
        { slot: "Ranged", offset: 0x28 },
        { slot: "Magic",  offset: 0x30 }
    ];

    function findShopItem(query, slotFilter) {
        var shop = getShopDb();
        if (!shop || shop.isNull()) return null;
        var q = (query || "").toLowerCase().trim();
        var exact = null;
        var partial = null;
        for (var si = 0; si < SLOT_OFFSETS.length; si++) {
            var entry = SLOT_OFFSETS[si];
            if (slotFilter && entry.slot.toLowerCase() !== slotFilter.toLowerCase()) continue;
            var items = readList(shop.add(entry.offset).readPointer());
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                var nm = readIl2cppString(it.add(0x18).readPointer());
                if (!nm) continue;
                var nmLow = nm.toLowerCase();
                if (nmLow === q) {
                    exact = { item: it, name: nm, slot: entry.slot };
                    break;
                }
                if (!partial && nmLow.indexOf(q) !== -1) {
                    partial = { item: it, name: nm, slot: entry.slot };
                }
            }
            if (exact) break;
        }
        return exact || partial;
    }

    function listShopItems(slotFilter, query) {
        var shop = getShopDb();
        if (!shop || shop.isNull()) return [];
        var q = (query || "").toLowerCase().trim();
        var out = [];
        for (var si = 0; si < SLOT_OFFSETS.length; si++) {
            var entry = SLOT_OFFSETS[si];
            if (slotFilter && entry.slot.toLowerCase() !== slotFilter.toLowerCase()) continue;
            var items = readList(shop.add(entry.offset).readPointer());
            for (var i = 0; i < items.length; i++) {
                var nm = readIl2cppString(items[i].add(0x18).readPointer());
                if (!nm) continue;
                if (!q || nm.toLowerCase().indexOf(q) !== -1) {
                    out.push({ name: nm, slot: entry.slot });
                }
            }
        }
        return out;
    }

    // FightScene.RestartFight(fightScene) - RVA 0x3237250
    var restartFight = new NativeFunction(il2cppBase.add(0x3237250), 'void', ['pointer']);

    function readIl2cppString(strPtr) {
        try {
            if (!strPtr || strPtr.isNull()) return null;
            var len = strPtr.add(0x10).readS32();
            if (len < 0 || len > 512) return null;
            return strPtr.add(0x14).readUtf16String(len);
        } catch (e) {
            return null;
        }
    }

    function readList(listPtr) {
        var out = [];
        if (!listPtr || listPtr.isNull()) return out;
        try {
            var items = listPtr.add(0x10).readPointer();
            var size = listPtr.add(0x18).readS32();
            if (items.isNull() || size <= 0 || size > 2000) return out;
            for (var i = 0; i < size; i++) {
                out.push(items.add(0x20 + i * 8).readPointer());
            }
        } catch (e) {}
        return out;
    }

    function normalizeFightId(s) {
        return (s || "").toLowerCase().replace(/\|/g, "_").trim();
    }

    function findFightById(targetId) {
        var targetNorm = normalizeFightId(targetId);
        var zones = readList(getStoryZones());
        for (var zi = 0; zi < zones.length; zi++) {
            var battles = readList(zones[zi].add(0x30).readPointer());
            for (var bi = 0; bi < battles.length; bi++) {
                var fightsPtr = null;
                try {
                    fightsPtr = getFightsLazy(battles[bi]);
                } catch (e) {
                    fightsPtr = battles[bi].add(0xA0).readPointer();
                }
                var fights = readList(fightsPtr);
                for (var fi = 0; fi < fights.length; fi++) {
                    var f = fights[fi];
                    var fIdsPtr = f.add(0x10).readPointer();
                    if (!fIdsPtr.isNull()) {
                        var full = readIl2cppString(fIdsPtr.add(0x28).readPointer());
                        if (full === targetId || normalizeFightId(full) === targetNorm) {
                            return f;
                        }
                    }
                }
            }
        }
        return null;
    }

    // ── Normalized Difficulty & Scaling Factor (Nekki-Aligned Ratio) ─────────
    // Maps Nekki's DifficultyPanel thresholds (<0.82 Easy, 0.82-1.30 Normal, 1.30-2.60 Hard, 2.60-5.20 Insane, >=5.20 Impossible)
    // onto normalized per-hit damage so all opponents (Monkey -> Fiend -> Shogun) behave consistently.
    var decObscuredFloat = new NativeFunction(il2cppBase.add(0x1BC1F2C), 'float', ['pointer']);
    var setFighterHealth = new NativeFunction(il2cppBase.add(0x303F858), 'void', ['pointer', 'float']);

    var DIFFICULTY_FACTORS = {
        easy:       0.5,
        medium:     1.0,
        normal:     1.0,
        hard:       1.8,
        insane:     3.5,
        impossible: 6.0
    };
    var activeDifficulty = null;   // string label or numeric string
    var activeScaleFactor = null;  // float > 0, or null when unscaled
    var lastScaledCtrl = null;

    // Shared BSS address for persisting active battle pointers & scaling factor across script connections
    var sharedBss = il2cppBase.add(0x445f020);
    // [0x0]: battleCtrl, [0x8]: currentScene, [0x10]: preFight, [0x18]: float32 scaling factor (<=0 means disabled)
    try {
        var savedFactor = sharedBss.add(24).readFloat();
        if (savedFactor > 0.01 && savedFactor < 1000.0) {
            activeScaleFactor = savedFactor;
            activeDifficulty = savedFactor.toString();
        }
    } catch (e) {}

    var autoFillMagic = false;
    var pendingFillMagic = false;
    var magicLastCtrl = null;
    var magicSawLowHp = false;

    function jsDecFloat(obs) {
        var k = obs.readS32();
        var h = obs.add(4).readS32();
        var tmp = Memory.alloc(4);
        tmp.writeS32(h ^ k);
        return tmp.readFloat();
    }

    function encObscuredFloat(obs, val) {
        var k = obs.readS32();
        var tmp = Memory.alloc(4);
        tmp.writeFloat(val);
        var bits = tmp.readS32();
        obs.add(4).writeS32(bits ^ k);
    }

    // OLKKAIFGGAK.NJDCEAPMLJP(fighter, float val) - RVA 0x34EB584 (native ObscuredFloat setter for 0x3B0)
    // OLKKAIFGGAK.JPFGODGJKNP(fighter) - RVA 0x34EB3B8 (refreshes HUD ProgressButton)
    var setMagicNative = new NativeFunction(il2cppBase.add(0x34EB584), 'void', ['pointer', 'float']);
    var refreshMagicUiNative = new NativeFunction(il2cppBase.add(0x34EB3B8), 'void', ['pointer']);

    function fillPlayerMagicNow(bc) {
        if (!bc || bc.isNull()) return false;
        try {
            var pPtr = bc.add(0xB0).readPointer();
            if (pPtr.isNull()) return false;
            setMagicNative(pPtr, 1.0);
            refreshMagicUiNative(pPtr);
            return true;
        } catch (e) {
            return false;
        }
    }

    function checkRoundStartMagic(bc) {
        if (!autoFillMagic || !bc || bc.isNull() || lastUpdateTick < 450) return;
        try {
            if (!magicLastCtrl || !magicLastCtrl.equals(bc)) {
                magicLastCtrl = bc;
                magicSawLowHp = false;
                pendingFillMagic = true;
            }
            var pPtr = bc.add(0xB0).readPointer();
            if (pPtr.isNull()) return;
            var param = pPtr.add(0x148).readPointer();
            if (!param.isNull()) {
                var hp = jsDecFloat(param.add(0x208));
                if (hp < 0.99) {
                    magicSawLowHp = true;
                } else if (magicSawLowHp && hp >= 0.999) {
                    magicSawLowHp = false;
                    pendingFillMagic = true;
                }
            }
        } catch (e) {}
    }

    function decObscuredLong(ptr) {
        return ptr.readS64().xor(ptr.add(8).readS64()).toNumber();
    }

    function encObscuredLong(ptr, val) {
        var k = ptr.readS64();
        ptr.add(8).writeS64(k.xor(int64(val)));
        ptr.add(16).writeS64(int64(val));
    }

    function getItemPower(fighter, offset) {
        try {
            var it = fighter.add(offset).readPointer();
            if (it.isNull()) return 0;
            return decObscuredLong(it.add(0x108));
        } catch (e) { return 0; }
    }

    function setItemPower(fighter, offset, val) {
        try {
            var it = fighter.add(offset).readPointer();
            if (it.isNull()) return;
            encObscuredLong(it.add(0x108), Math.max(0, Math.round(val)));
        } catch (e) {}
    }

    function scaleEquipmentStats(p1, p2, diffName) {
        if (!diffName || diffName === "impossible") return;
        var p1W = Math.max(1, getItemPower(p1, 0xC0));
        var p1A = getItemPower(p1, 0xC8);
        var p1H = getItemPower(p1, 0xD0);
        if (diffName === "easy") {
            setItemPower(p2, 0xC0, Math.max(1, p1W * 0.35));
            setItemPower(p2, 0xC8, 0);
            setItemPower(p2, 0xD0, 0);
        } else if (diffName === "medium" || diffName === "normal") {
            setItemPower(p2, 0xC0, Math.max(1, p1W * 0.75));
            setItemPower(p2, 0xC8, p1A * 0.75);
            setItemPower(p2, 0xD0, p1H * 0.75);
        } else if (diffName === "hard") {
            setItemPower(p2, 0xC0, p1W);
            setItemPower(p2, 0xC8, p1A);
            setItemPower(p2, 0xD0, p1H);
        } else if (diffName === "insane") {
            setItemPower(p2, 0xC0, p1W * 1.4);
            setItemPower(p2, 0xC8, Math.max(10, p1A * 1.4));
            setItemPower(p2, 0xD0, Math.max(10, p1H * 1.4));
        }
    }

    var inSetHealthHook = false;
    var inApplyDamage = false;
    var activeP1Param = null;
    var activeP2Param = null;

    function refreshFighterParams(bc) {
        if (!bc || bc.isNull()) return;
        try {
            var pPtr = bc.add(0xB0).readPointer();
            var oPtr = bc.add(0xB8).readPointer();
            if (!pPtr.isNull()) activeP1Param = pPtr.add(0x148).readPointer();
            if (!oPtr.isNull()) activeP2Param = oPtr.add(0x148).readPointer();
        } catch (e) {}
    }

    // Track FCJBEKHDLAF.IKKHECKCEJC(battleCtrl, fighter, float damage) - RVA 0x33E7024
    // Distinguishes real hits (even when rawDmg underflows float32 to 0 on Zone 6/7 bosses) from round resets.
    Interceptor.attach(il2cppBase.add(0x33E7024), {
        onEnter: function() { inApplyDamage = true; },
        onLeave: function() { inApplyDamage = false; }
    });

    // Normalize Shock (disarm) probability in FCJBEKHDLAF.BNGIPHBMKNM(hitInfo) - RVA 0x33EA8E8
    // High-zone opponents (Fiend, Shogun, Titan) have extreme raw power ratios that set StrikeData+0x6A (isShock)
    // to 1 on nearly every head/heavy hit. Cap player shock rate when difficulty scaling is active.
    Interceptor.attach(il2cppBase.add(0x33EA8E8), {
        onEnter: function(args) {
            if (!activeScaleFactor || !battleCtrl || battleCtrl.isNull()) return;
            try {
                var hitInfo = args[1];
                if (!hitInfo || hitInfo.isNull()) return;
                var defender = hitInfo.add(0x18).readPointer();
                var pPtr = battleCtrl.add(0xB0).readPointer();
                if (defender.isNull() || pPtr.isNull() || !defender.equals(pPtr)) return;

                var strikeData = hitInfo.add(0x20).readPointer();
                if (strikeData.isNull()) return;
                if (strikeData.add(0x6A).readU8() !== 0) {
                    if (activeScaleFactor <= 0.6 || Math.random() > 0.05) {
                        strikeData.add(0x6A).writeU8(0);
                    }
                }
            } catch (e) {}
        }
    });

    // Intercept PJKHAJKEHEL.MCEMJDBACFG (RVA 0x303F858, set_Health) so damage is normalized & scaled BEFORE KO check
    Interceptor.attach(il2cppBase.add(0x303F858), {
        onEnter: function(args) {
            if (inSetHealthHook || !activeScaleFactor) return;
            this.self = args[0];
            try {
                this.prevHp = decObscuredFloat(this.self.add(0x208));
            } catch (e) {
                this.prevHp = -1.0;
            }
        },
        onLeave: function() {
            if (inSetHealthHook || !activeScaleFactor || !this.self || this.prevHp <= 0.0) return;
            try {
                refreshFighterParams(battleCtrl);
                var isP1 = activeP1Param && !activeP1Param.isNull() && this.self.equals(activeP1Param);
                var isP2 = activeP2Param && !activeP2Param.isNull() && this.self.equals(activeP2Param);
                if (!isP1 && !isP2) return;

                var newHp = decObscuredFloat(this.self.add(0x208));
                var rawDmg = this.prevHp - newHp;
                if (rawDmg <= 0.000001) {
                    if (!inApplyDamage || newHp > this.prevHp + 0.000001) return; // Heal, no-op, or round reset
                    rawDmg = 0.0;
                }
                // Normalize raw damage across all opponents (Monkey -> Fiend) into a 7%..12% baseline hit
                var normDmg = Math.max(0.07, Math.min(0.12, rawDmg));
                var mult = Math.sqrt(activeScaleFactor);
                var scaledDmg = isP1
                    ? Math.min(0.45, normDmg * mult)
                    : Math.max(0.015, Math.min(0.45, normDmg / mult));

                var targetHp = Math.max(0.0, Math.min(1.0, this.prevHp - scaledDmg));
                if (Math.abs(targetHp - newHp) > 0.0001) {
                    inSetHealthHook = true;
                    try {
                        setFighterHealth(this.self, targetHp);
                    } finally {
                        inSetHealthHook = false;
                    }
                }
            } catch (e) {}
        }
    });

    function applyDifficultyScaling(bc) {
        if (!activeScaleFactor || !bc || bc.isNull()) return;
        refreshFighterParams(bc);
    }

    var currentScene = null;
    var currentSceneName = "Unknown";
    var battleCtrl = null;
    var preFight = null;
    var isPaused = false;
    var inFight = false;
    var lastUpdateTick = 0;
    var pendingAction = null;
    var pendingFightId = null;
    var actionResult = null;

    try {
        var savedCtrl = sharedBss.readPointer();
        if (!savedCtrl.isNull()) {
            battleCtrl = savedCtrl;
            currentScene = sharedBss.add(8).readPointer();
            preFight = sharedBss.add(16).readPointer();
            inFight = true;
            currentSceneName = "FightScene";
            if (!preFight.isNull()) {
                var pauseScreenPtr = preFight.add(0x90).readPointer();
                isPaused = (!pauseScreenPtr.isNull());
            }
        }
    } catch(e) {}

    function processFightFrame(scenePtr) {
        currentScene = scenePtr;
        currentSceneName = "FightScene";
        inFight = true;
        lastUpdateTick++;

        try {
            var bCtrl = currentScene.add(0x90).readPointer();
            var pFight = currentScene.add(0x98).readPointer();

            if (!bCtrl.isNull() && !pFight.isNull()) {
                battleCtrl = bCtrl;
                preFight = pFight;

                // Save to persistent BSS
                sharedBss.writePointer(bCtrl);
                sharedBss.add(8).writePointer(currentScene);
                sharedBss.add(16).writePointer(pFight);

                var pauseScreenPtr = preFight.add(0x90).readPointer();
                isPaused = (!pauseScreenPtr.isNull());

                applyDifficultyScaling(bCtrl);
                checkRoundStartMagic(bCtrl);

                if (pendingFillMagic && lastUpdateTick >= 450 && fillPlayerMagicNow(bCtrl)) {
                    pendingFillMagic = false;
                }

                if (pendingAction !== null) {
                    executeQueuedAction();
                }
            }
        } catch(e) {
            battleCtrl = null;
            preFight = null;
        }
    }

    function processMapFrame(scenePtr) {
        currentScene = scenePtr;
        currentSceneName = "MapScene";
        lastUpdateTick = 0;
        inFight = false;
        isPaused = false;
        battleCtrl = null;
        preFight = null;
        lastUpdateTick++;

        // Clear BSS when on Map
        try {
            sharedBss.writePointer(ptr(0));
        } catch(e) {}

        if (pendingAction === 'start_fight') {
            pendingAction = null;
            var targetFight = pendingFightId;
            pendingFightId = null;
            try {
                var infoBattle = currentScene.add(0xD0).readPointer();
                if (!infoBattle.isNull()) {
                    if (targetFight) {
                        var fightPtr = findFightById(targetFight);
                        if (fightPtr && !fightPtr.isNull()) {
                            var battlePtr = fightPtr.add(0x40).readPointer();
                            var isEclipse = targetFight.toUpperCase().indexOf('ECLIPSE') !== -1 ? 1 : 0;
                            if (battlePtr && !battlePtr.isNull()) {
                                startFightDirect(fightPtr, isEclipse, battlePtr, 0, 0, 0);
                            } else {
                                startSpecificFight(infoBattle, fightPtr);
                            }
                            actionResult = { action: 'start_fight', success: true, fight_id: targetFight };
                            send({ event: 'action_completed', action: 'start_fight', success: true, fight_id: targetFight });
                        } else {
                            send({ event: 'action_completed', action: 'start_fight', success: false, error: "Fight ID not found: " + targetFight });
                        }
                    } else {
                        onFightButtonClick(infoBattle);
                        actionResult = { action: 'start_fight', success: true };
                        send({ event: 'action_completed', action: 'start_fight', success: true });
                    }
                } else {
                    send({ event: 'action_completed', action: 'start_fight', success: false, error: "InfoBattle pointer is null" });
                }
            } catch(e) {
                send({ event: 'action_completed', action: 'start_fight', success: false, error: e.toString() });
            }
        }
    }

    function executeQueuedAction() {
        if (!pendingAction) return;
        var act = pendingAction;
        pendingAction = null;

        if (act === 'pause') {
            if (battleCtrl && !battleCtrl.isNull()) {
                onButtonAction(battleCtrl, 0);
                actionResult = { action: 'pause', success: true };
                send({ event: 'action_completed', action: 'pause', success: true });
            }
        } else if (act === 'resume') {
            if (battleCtrl && !battleCtrl.isNull()) {
                onButtonAction(battleCtrl, 2);
                isPaused = false;
                actionResult = { action: 'resume', success: true };
                send({ event: 'action_completed', action: 'resume', success: true });
            }
        } else if (act === 'exit') {
            if (battleCtrl && !battleCtrl.isNull()) {
                surrenderAction(battleCtrl, -1);
                inFight = false;
                isPaused = false;
                actionResult = { action: 'exit', success: true };
                send({ event: 'action_completed', action: 'exit', success: true });
            }
        } else if (act === 'start_fight') {
            if (currentScene && !currentScene.isNull()) {
                restartFight(currentScene);
                actionResult = { action: 'start_fight', success: true, restarted: true };
                send({ event: 'action_completed', action: 'start_fight', success: true, restarted: true });
            }
        }
    }

    // 1. Hook FightScene.FixedUpdate (RVA 0x3237268)
    var fightFixedUpdateAddr = il2cppBase.add(0x3237268);
    Interceptor.attach(fightFixedUpdateAddr, {
        onEnter: function(args) {
            processFightFrame(args[0]);
        }
    });

    // 2. Hook MapScene.Update (RVA 0x3589494)
    var mapUpdateAddr = il2cppBase.add(0x3589494);
    Interceptor.attach(mapUpdateAddr, {
        onEnter: function(args) {
            processMapFrame(args[0]);
        }
    });

    // 3. Hook GlobalTimer.Update (RVA 0x1D03DD0) - Runs at 60Hz even while combat is paused
    var globalTimerUpdateAddr = il2cppBase.add(0x1D03DD0);
    Interceptor.attach(globalTimerUpdateAddr, {
        onEnter: function(args) {
            if (pendingAction !== null && battleCtrl && !battleCtrl.isNull()) {
                executeQueuedAction();
            }
        }
    });

    // ── Round Count Patcher ──────────────────────────────────────────────────
    // The ELF file offsets in APK (0x33E7D80, 0x33E9444, 0x33EA8E4) are mapped
    // into virtual runtime memory with a +0x4000 ELF load bias (p_vaddr - p_offset):
    //   0x33EBD80 - FCJBEKHDLAF.DHKCOFBMIEL  -> mov w22, #N  (match victory target)
    //   0x33ED444 - FCJBEKHDLAF.AIFOMGABBBA  -> mov w8,  #N  (round end threshold)
    //   0x33EE8E4 - FCJBEKHDLAF.LPIEJMLPFBF  -> mov w1,  #N  (RoundModel target)
    var roundPatches = [
        { rva: 0x33EBD80, reg: 22 },  // mov w22, #N
        { rva: 0x33ED444, reg: 8  },  // mov w8,  #N
        { rva: 0x33EE8E4, reg: 1  },  // mov w1,  #N
    ];
    var currentRounds = null;

    // Safety: restore original instructions if previously patched at raw file offsets
    try {
        Memory.patchCode(il2cppBase.add(0x33e7d80), 4, function(code) { code.writeU32(0xb0006b00); });
        Memory.patchCode(il2cppBase.add(0x33e9444), 4, function(code) { code.writeU32(0x52800021); });
        Memory.patchCode(il2cppBase.add(0x33ea8e4), 4, function(code) { code.writeU32(0x979b03f9); });
    } catch(e) {}

    function arm64Movz(reg, imm) {
        // MOVZ Wd, #imm  =>  0x52800000 | (imm << 5) | reg
        // ARM64 MOVZ immediate is 16-bit (0..65535). Clamp to 65535 to avoid bit-overflow.
        var val = Math.max(1, Math.min(65535, imm));
        return (0x52800000 | ((val & 0xFFFF) << 5) | (reg & 0x1F)) >>> 0;
    }

    function patchRounds(n) {
        for (var i = 0; i < roundPatches.length; i++) {
            (function(addr, instr) {
                Memory.patchCode(addr, 4, function(code) {
                    code.writeU32(instr);
                });
            })(il2cppBase.add(roundPatches[i].rva), arm64Movz(roundPatches[i].reg, n));
        }
        currentRounds = n;
    }

    rpc.exports = {
        setRounds: function(n) {
            try {
                patchRounds(n);
                return { success: true, rounds: currentRounds };
            } catch(e) {
                return { success: false, error: e.toString() };
            }
        },
        getRounds: function() {
            return { rounds: currentRounds };
        },
        pause: function() {
            if (!inFight || !battleCtrl || battleCtrl.isNull()) {
                return { success: false, error: "Not in active fight (current scene: " + currentSceneName + ")" };
            }
            actionResult = null;
            pendingAction = 'pause';
            return { success: true, queued: true };
        },
        resume: function() {
            if (!inFight || !battleCtrl || battleCtrl.isNull()) {
                return { success: false, error: "Not in active fight (current scene: " + currentSceneName + ")" };
            }
            actionResult = null;
            pendingAction = 'resume';
            return { success: true, queued: true };
        },
        exitFight: function() {
            if (!inFight || !battleCtrl || battleCtrl.isNull()) {
                return { success: false, error: "Not in active fight (current scene: " + currentSceneName + ")" };
            }
            actionResult = null;
            pendingAction = 'exit';
            return { success: true, queued: true };
        },
        startFight: function(fightId) {
            if (currentSceneName !== "MapScene" && currentSceneName !== "FightScene") {
                return { success: false, error: "Cannot start fight from scene: " + currentSceneName };
            }
            actionResult = null;
            pendingFightId = fightId || null;
            pendingAction = 'start_fight';
            return { success: true, queued: true, fight_id: pendingFightId };
        },
        setDifficulty: function(level) {
            if (!level || level === "none" || level === "default") {
                activeDifficulty = null;
                activeScaleFactor = null;
                try { sharedBss.add(24).writeFloat(0.0); } catch (e) {}
                return { success: true, difficulty: null, scaling_factor: null };
            }
            var key = String(level).toLowerCase().trim();
            var factor = DIFFICULTY_FACTORS[key];
            if (!factor) {
                var parsed = parseFloat(key);
                if (!isNaN(parsed) && parsed > 0.0) {
                    factor = parsed;
                }
            }
            if (!factor) {
                return { success: false, error: "Unknown difficulty or scaling factor: " + level };
            }
            activeDifficulty = key;
            activeScaleFactor = factor;
            try { sharedBss.add(24).writeFloat(factor); } catch (e) {}
            return { success: true, difficulty: activeDifficulty, scaling_factor: activeScaleFactor };
        },
        getDifficulty: function() {
            return { difficulty: activeDifficulty, scaling_factor: activeScaleFactor };
        },
        setFillMagic: function(enabled) {
            autoFillMagic = !!enabled;
            pendingFillMagic = autoFillMagic;
            if (autoFillMagic && inFight && battleCtrl && !battleCtrl.isNull() && lastUpdateTick >= 450) {
                if (fillPlayerMagicNow(battleCtrl)) {
                    pendingFillMagic = false;
                }
            }
            return { success: true, fill_magic: autoFillMagic };
        },
        fillMagic: function() {
            pendingFillMagic = true;
            var filledNow = false;
            if (inFight && battleCtrl && !battleCtrl.isNull()) {
                filledNow = fillPlayerMagicNow(battleCtrl);
                if (filledNow) pendingFillMagic = false;
            }
            return { success: true, filled_now: filledNow };
        },
        equipItem: function(query, slotFilter) {
            try {
                var match = findShopItem(query, slotFilter || null);
                if (!match) {
                    return { success: false, error: "Item not found matching: " + query };
                }
                var player = getPlayerProfile();
                if (!player || player.isNull()) {
                    return { success: false, error: "Player profile not loaded" };
                }
                var slotStr = il2cppStringNew(Memory.allocUtf8String(match.slot));
                equipPlayerSlot(player, slotStr, match.item);
                return { success: true, item: match.name, slot: match.slot };
            } catch (e) {
                return { success: false, error: e.toString() };
            }
        },
        listEquipment: function(slotFilter, query) {
            try {
                return { success: true, items: listShopItems(slotFilter || null, query || null) };
            } catch (e) {
                return { success: false, error: e.toString(), items: [] };
            }
        },
        getStatus: function() {
            return {
                scene: currentSceneName,
                in_fight: inFight,
                is_paused: isPaused,
                ticks: lastUpdateTick,
                difficulty: activeDifficulty
            };
        }
    };
}
