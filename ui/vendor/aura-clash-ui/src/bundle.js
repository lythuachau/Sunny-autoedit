// Auto-bundled single-request ES module for Aura Clash UI (eliminates 22-file HTTP waterfall).

// --- styles.css.js ---
const css = (() => {
return "/* Aura Clash UI: the stylesheet every control's shadow root adopts.\n   Made once from the original showcase page. .ac-body stands in for the page's <body>, so\n   \".ac-body.dark\" is Midnight theme and \".ac-body[data-el=thunder]\" is the Thunder element. */\n:host { display: block; position: relative; }\n:host([hidden]) { display: none; }\n.ac-body {\n  font: 15px/1.45 ui-sans-serif, system-ui, -apple-system, \"Segoe UI\", Roboto, \"Noto Sans JP\", sans-serif;\n  color: var(--ink);\n  -webkit-font-smoothing: antialiased;\n}\n.ac-body *, .ac-body *::before, .ac-body *::after { box-sizing: border-box; }\n.ac-body [hidden] { display: none !important; }\n.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }\n.ac-body {\n    --bg: #f6f1e7;\n    --bg-grid: rgba(23, 18, 31, 0.035);\n    --surface: #ffffff;\n    --surface-sub: #efe8da;\n    --ink: #17121f;\n    --muted: #686074;\n    --line: rgba(23, 18, 31, 0.14);\n    --crimson: #e8194a;\n    --gold: #ffbe2e;\n    --gold-hi: #ffe98a;\n    --cyan: #1fc8f0;\n    --violet: #7b4dff;\n    --emerald: #14d898;\n    --pill-bg: #171c36;\n    --shadow-ink: #17121f;\n  }\n\n  .ac-body.dark {\n    --bg: #0b0d17;\n    --bg-grid: rgba(145, 165, 255, 0.04);\n    --surface: #15192b;\n    --surface-sub: #101322;\n    --ink: #f4f2fc;\n    --muted: #9894b2;\n    --line: rgba(255, 255, 255, 0.12);\n    --pill-bg: #0d1020;\n    --shadow-ink: #05060c;\n  }\n\n  * { box-sizing: border-box; }\n\n  /* Header */\n\n  /* Main showcase grid */\n\n  .cell {\n    position: relative;\n    padding: 18px 0 16px;\n    min-height: 340px;\n    display: flex;\n    flex-direction: column;\n  }\n  .cell.hot { z-index: 6; }\n  .cell-head {\n    display: flex;\n    justify-content: space-between;\n    align-items: baseline;\n    gap: 12px;\n  }\n  .cell h2 {\n    margin: 0;\n    font-size: 14px;\n    font-weight: 800;\n    color: var(--ink);\n  }\n  .cell .move-tag {\n    font-size: 11.5px;\n    font-weight: 700;\n    color: var(--muted);\n    letter-spacing: 0.02em;\n  }\n  .stage {\n    position: relative;\n    flex: 1;\n    display: grid;\n    place-items: center;\n    min-height: 245px;\n  }\n  .line {\n    margin: 4px 0 0;\n    min-height: 2.85em;\n    line-height: 1.4;\n    font-size: 13.5px;\n    color: var(--muted);\n    text-align: center;\n  }\n\n  /* =====================================================================\n     01 \u00b7 PRIMARY BUTTON (UNLEASH \u2014 FINISHING IMPACT FLASH)\n     ===================================================================== */\n  .unleash {\n    position: relative;\n    z-index: 3;\n    font: inherit;\n    font-size: 22px;\n    font-weight: 900;\n    font-style: italic;\n    letter-spacing: 0.03em;\n    color: #fff;\n    background: linear-gradient(180deg, #ff335f 0%, #e5134d 58%, #bd0b3d 100%);\n    border: 3px solid var(--shadow-ink);\n    border-radius: 14px;\n    padding: 14px 40px;\n    box-shadow: 0 6px 0 var(--shadow-ink), inset 0 3px 0 rgba(255, 255, 255, 0.34), inset 0 -5px 0 rgba(0, 0, 0, 0.2);\n    cursor: pointer;\n    overflow: hidden;\n    user-select: none;\n    transition: transform 95ms cubic-bezier(.2, 1.6, .4, 1), box-shadow 95ms ease;\n  }\n  .unleash::after {\n    content: \"\";\n    position: absolute;\n    inset: 0;\n    background: linear-gradient(112deg, transparent 20%, rgba(255,255,255,0.45) 48%, transparent 70%);\n    transform: translateX(-130%);\n    pointer-events: none;\n  }\n  .unleash.sheen::after {\n    animation: btn-sheen 420ms ease-out forwards;\n  }\n  @keyframes btn-sheen {\n    from { transform: translateX(-120%); }\n    to   { transform: translateX(130%); }\n  }\n  .unleash.down {\n    transform: translateY(5px) scale(1.06, 0.91);\n    box-shadow: 0 1px 0 var(--shadow-ink), inset 0 -4px 0 rgba(0, 0, 0, 0.25);\n  }\n  .unleash.rebound {\n    transform: translateY(-3px) scale(0.97, 1.05);\n  }\n  .unleash:focus-visible { outline: 3px solid var(--cyan); outline-offset: 5px; }\n\n  /* =====================================================================\n     02 \u00b7 SLIDER (CONCEPT A \u00b7 ESCALATING DUAL ENERGY BEAM CLASH)\n     ===================================================================== */\n  .clash-wrap {\n    position: relative;\n    width: min(440px, 88vw);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n  }\n  .clash {\n    position: relative;\n    width: 100%;\n    height: 196px;\n    user-select: none;\n  }\n  .clash .rail {\n    position: absolute;\n    left: 16px;\n    right: 16px;\n    top: 98px;\n    height: 28px;\n    border: 3px solid var(--shadow-ink);\n    border-radius: 999px;\n    background: var(--pill-bg);\n    box-shadow: 0 4.5px 0 var(--shadow-ink);\n    z-index: 3;\n    transition: box-shadow 160ms ease, border-color 160ms ease;\n  }\n  .ac-body.dark .clash .rail {\n    border-color: rgba(255, 255, 255, 0.28);\n    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.7);\n  }\n  .clash.ovp-cyan .rail {\n    border-color: #78f2ff;\n    box-shadow: 0 0 0 2.5px var(--shadow-ink), 0 4.5px 0 var(--shadow-ink), 0 0 26px rgba(40, 224, 255, 0.72);\n    animation: clash-hum 0.10s steps(2) infinite;\n  }\n  .clash.ovp-red .rail {\n    border-color: #ffe588;\n    box-shadow: 0 0 0 2.5px var(--shadow-ink), 0 4.5px 0 var(--shadow-ink), 0 0 26px rgba(255, 148, 24, 0.75);\n    animation: clash-hum 0.10s steps(2) infinite;\n  }\n  .clash.brk-cyan .rail {\n    border-color: #ffffff;\n    box-shadow: 0 0 0 3px var(--shadow-ink), 0 5px 0 var(--shadow-ink), 0 0 38px rgba(56, 228, 255, 0.96), 0 0 72px rgba(255, 200, 46, 0.65);\n    animation: clash-hum-max 0.065s steps(2) infinite;\n  }\n  .clash.brk-red .rail {\n    border-color: #ffffff;\n    box-shadow: 0 0 0 3px var(--shadow-ink), 0 5px 0 var(--shadow-ink), 0 0 38px rgba(255, 190, 46, 0.96), 0 0 72px rgba(232, 25, 74, 0.75);\n    animation: clash-hum-max 0.065s steps(2) infinite;\n  }\n  @keyframes clash-hum {\n    0%   { transform: translate(-0.8px, -0.5px); }\n    50%  { transform: translate(0.9px, 0.5px); }\n    100% { transform: translate(-0.4px, 0.6px); }\n  }\n  @keyframes clash-hum-max {\n    0%   { transform: translate(-1.9px, -1.1px) scale(1.005, 0.995); }\n    50%  { transform: translate(1.9px, 1.1px) scale(0.995, 1.006); }\n    100% { transform: translate(-1.0px, 1.2px) scale(1.004, 0.996); }\n  }\n  .clash .thumb {\n    position: absolute;\n    top: 89px;\n    left: 50%;\n    width: 15px;\n    height: 46px;\n    margin-left: -7.5px;\n    border-radius: 8px;\n    background: linear-gradient(180deg, #323c6e 0%, #171c36 55%, #0c1022 100%);\n    border: 3px solid var(--shadow-ink);\n    box-shadow: 0 3px 0 var(--shadow-ink), inset 0 2px 0 rgba(255, 255, 255, 0.28);\n    z-index: 6;\n    pointer-events: none;\n    transition: opacity 140ms ease, border-color 140ms ease, box-shadow 140ms ease;\n  }\n  .ac-body.dark .clash .thumb {\n    border-color: rgba(255, 255, 255, 0.45);\n    box-shadow: 0 0 12px rgba(56, 228, 255, 0.45);\n  }\n  .clash.brk-cyan .thumb,\n  .clash.brk-red .thumb {\n    opacity: 0;\n  }\n  .clash .val {\n    position: absolute;\n    z-index: 16;\n    top: 28px;\n    font-family: \"Noto Sans CJK JP Black\", \"Noto Sans CJK JP\", ui-sans-serif, system-ui, sans-serif;\n    font-weight: 900;\n    font-style: italic;\n    font-size: 16px;\n    letter-spacing: 0.02em;\n    background: var(--surface);\n    color: var(--ink);\n    border: 2.5px solid var(--shadow-ink);\n    border-radius: 9px;\n    padding: 2px 10px;\n    transform: translateX(-50%) skewX(-10deg);\n    box-shadow: 3px 3px 0 var(--cyan);\n    pointer-events: none;\n    white-space: nowrap;\n    transition: box-shadow 120ms ease, background-color 140ms ease, color 140ms ease, font-size 140ms ease;\n  }\n  .clash .val.red-lead { box-shadow: 3px 3px 0 var(--crimson); }\n  .clash.brk-cyan .val,\n  .clash.brk-red .val {\n    font-size: 20px;\n    background: #17121f;\n    color: #fff6b8;\n    border-color: #ffffff;\n    box-shadow: 3px 3px 0 var(--crimson), 0 0 22px rgba(255, 200, 46, 0.9);\n  }\n  .clash.brk-cyan .val {\n    box-shadow: 3px 3px 0 #24dcff, 0 0 24px rgba(56, 228, 255, 0.95);\n  }\n  .clash input[type=\"range\"] {\n    position: absolute;\n    left: 6px;\n    right: 6px;\n    top: 72px;\n    height: 78px;\n    width: calc(100% - 12px);\n    margin: 0;\n    opacity: 0;\n    cursor: ew-resize;\n    touch-action: pan-y;\n    z-index: 14;\n  }\n  .clash:focus-within .rail { outline: 3px solid var(--cyan); outline-offset: 5px; }\n  .clash-chips {\n    position: relative;\n    display: flex;\n    gap: 6px;\n    margin-top: 2px;\n    z-index: 12;\n  }\n\n  /* =====================================================================\n     03 \u00b7 LOADING BAR (SUPER METER \u00b7 LV.0 \u2192 LV.3)\n     ===================================================================== */\n  .meter-wrap {\n    position: relative;\n    width: min(440px, 88vw);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n  }\n  .meter {\n    position: relative;\n    width: 100%;\n    height: 220px;\n    cursor: pointer;\n    user-select: none;\n  }\n  .meter:focus-visible { outline: 3px solid var(--cyan); outline-offset: 6px; border-radius: 12px; }\n  .meter .lv {\n    position: absolute;\n    left: 6px;\n    top: 74px;\n    font-family: \"Noto Sans CJK JP Black\", \"Noto Sans CJK JP\", \"Noto Sans JP\", ui-sans-serif, system-ui, sans-serif;\n    font-weight: 900;\n    font-style: italic;\n    font-size: 21px;\n    letter-spacing: 0.03em;\n    z-index: 11;\n    transform-origin: left center;\n    paint-order: stroke fill;\n    -webkit-text-stroke: 4px var(--bg);\n    transition: transform 140ms cubic-bezier(.2, 1.7, .4, 1), color 140ms;\n  }\n  .meter.l1 .lv {\n    font-size: 22px;\n    color: #fff2b2;\n    -webkit-text-stroke: 4.5px #17121f;\n    text-shadow: 2px 2px 0 #d95d00;\n  }\n  .meter.l2 .lv {\n    font-size: 25px;\n    color: #fff2a8;\n    -webkit-text-stroke: 5px #17121f;\n    text-shadow: 2.5px 2.5px 0 #e8194a, 0 0 16px rgba(255, 165, 24, 0.9);\n    animation: lv2-pulse 0.32s ease-in-out infinite alternate;\n  }\n  @keyframes lv2-pulse {\n    from { transform: scale(1.0) rotate(-2deg); }\n    to   { transform: scale(1.07) rotate(-4.5deg); }\n  }\n  .meter.l3 .lv {\n    font-size: 28px;\n    color: #fff8cc;\n    -webkit-text-stroke: 6px #17121f;\n    text-shadow: 3px 3px 0 #e8194a, 0 0 24px rgba(255, 200, 60, 1), 0 0 44px rgba(56, 228, 255, 0.8);\n    animation: lv3-pulse 0.19s ease-in-out infinite alternate;\n  }\n  @keyframes lv3-pulse {\n    from { transform: scale(1.0) rotate(-3deg); }\n    to   { transform: scale(1.13) rotate(-6deg); }\n  }\n  .meter .lv.pop { transform: scale(1.52) rotate(-8deg); }\n\n  .meter .pill {\n    position: absolute;\n    left: 0;\n    right: 0;\n    top: 140px;\n    height: 36px;\n    border: 3px solid var(--shadow-ink);\n    border-radius: 18px;\n    background: var(--pill-bg);\n    overflow: hidden;\n    z-index: 3;\n    box-shadow: 0 4.5px 0 var(--shadow-ink);\n    transition: box-shadow 180ms ease, right 260ms cubic-bezier(.2, 1.2, .35, 1);\n  }\n  .meter.has-dragon .pill {\n    right: 112px;\n  }\n  .chip.active {\n    border-color: var(--crimson);\n    color: var(--crimson);\n    background: rgba(232, 25, 74, 0.08);\n  }\n  .ac-body.dark .chip.active {\n    border-color: var(--gold);\n    color: var(--gold);\n    background: rgba(255, 190, 46, 0.12);\n  }\n  .ac-body.dark .meter .pill {\n    border-color: rgba(255, 255, 255, 0.25);\n    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.65);\n  }\n  .meter.l2 .pill {\n    border-color: #ffe588;\n    box-shadow:\n      0 0 0 2.5px var(--shadow-ink),\n      0 4.5px 0 var(--shadow-ink),\n      0 0 24px rgba(255, 148, 24, 0.72),\n      0 0 44px rgba(232, 25, 74, 0.38);\n    animation: pill-hum-l2 0.11s steps(2) infinite;\n  }\n  @keyframes pill-hum-l2 {\n    0%   { transform: translate(-0.9px, -0.5px); }\n    50%  { transform: translate(0.9px, 0.5px); }\n    100% { transform: translate(-0.4px, 0.6px); }\n  }\n  .meter.l3 .pill {\n    border-color: #ffffff;\n    box-shadow:\n      0 0 0 3px var(--shadow-ink),\n      0 5px 0 var(--shadow-ink),\n      0 0 36px rgba(255, 200, 46, 0.98),\n      0 0 68px rgba(232, 25, 74, 0.72),\n      0 0 96px rgba(56, 228, 255, 0.45);\n    animation: pill-hum 0.065s steps(2) infinite;\n  }\n  @keyframes pill-hum {\n    0%   { transform: translate(-2.0px, -1.2px) scale(1.006, 0.994); }\n    50%  { transform: translate(2.0px, 1.1px) scale(0.995, 1.008); }\n    100% { transform: translate(-1.1px, 1.4px) scale(1.004, 0.996); }\n  }\n\n  .meter .fill {\n    position: absolute;\n    left: 0;\n    top: 0;\n    bottom: 0;\n    width: 0%;\n    border-right: 2.5px solid var(--shadow-ink);\n    background:\n      linear-gradient(108deg, transparent 0 38%, rgba(255, 255, 255, 0.65) 47%, rgba(255, 255, 255, 0) 56%) 0 0 / 160px 100% repeat-x,\n      linear-gradient(180deg, #fff09e 0%, #ffc42c 44%, #f2880a 100%);\n    box-shadow: inset 0 6px 0 rgba(255, 255, 230, 0.62), inset 0 -5px 0 rgba(205, 74, 0, 0.45);\n    animation: meter-sheen 1.1s linear infinite;\n  }\n  @keyframes meter-sheen {\n    from { background-position: 0 0, 0 0; }\n    to   { background-position: 160px 0, 0 0; }\n  }\n  .meter.l2 .fill {\n    background:\n      linear-gradient(108deg, transparent 0 34%, rgba(255, 255, 255, 0.78) 46%, rgba(255, 255, 255, 0) 58%) 0 0 / 135px 100% repeat-x,\n      linear-gradient(180deg, #fff7c2 0%, #ffd23a 42%, #ff7d14 100%);\n  }\n  .meter.l3 .fill {\n    border-right: 0;\n    background:\n      linear-gradient(108deg, transparent 0 30%, rgba(255, 255, 255, 0.9) 45%, rgba(255, 255, 255, 0) 58%) 0 0 / 110px 100% repeat-x,\n      linear-gradient(180deg, #ffffff 0%, #ffef8a 34%, #ffaa1e 76%, #ff4e26 100%);\n    animation-duration: 0.65s;\n  }\n  .meter .seg {\n    position: absolute;\n    top: 0;\n    bottom: 0;\n    width: 2.5px;\n    background: var(--shadow-ink);\n    opacity: 0.6;\n    z-index: 2;\n  }\n  .meter .num {\n    position: absolute;\n    top: 50%;\n    transform: translate(-50%, -50%);\n    font-size: 13px;\n    font-weight: 900;\n    font-style: italic;\n    color: #eef0ff;\n    mix-blend-mode: difference;\n    z-index: 3;\n    pointer-events: none;\n  }\n  .meter-chips {\n    position: relative;\n    display: flex;\n    gap: 6px;\n    margin-top: 2px;\n    z-index: 12;\n  }\n  .chip {\n    font: inherit;\n    font-size: 11px;\n    font-weight: 800;\n    padding: 3px 9px;\n    border-radius: 999px;\n    border: 2px solid var(--line);\n    background: var(--surface);\n    color: var(--muted);\n    cursor: pointer;\n    transition: border-color 140ms, color 140ms, transform 90ms;\n  }\n  .chip:hover { border-color: var(--ink); color: var(--ink); transform: translateY(-1px); }\n\n  /* =====================================================================\n     04 \u00b7 CHECKBOXES (CONCEPT F \u00b7 PERFECT PARRY / GUARD CRUSH / 3x CHAIN)\n     ===================================================================== */\n  .parry-wrap {\n    position: relative;\n    width: min(372px, 86vw);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    padding: 34px 18px 18px;\n  }\n  .parry-list {\n    position: relative;\n    z-index: 4;\n    width: 100%;\n    display: flex;\n    flex-direction: column;\n    gap: 11px;\n  }\n  .parry-row {\n    position: relative;\n    display: flex;\n    align-items: center;\n    gap: 14px;\n    padding: 10px 16px 10px 12px;\n    border-radius: 14px;\n    background: linear-gradient(180deg, #1b243f 0%, #101628 100%);\n    border: 2.5px solid #0b0e18;\n    box-shadow: 0 4px 0 rgba(14, 10, 24, 0.85), inset 0 1px 0 rgba(160, 210, 255, 0.16);\n    color: #eef5ff;\n    cursor: pointer;\n    user-select: none;\n    transition: transform 130ms cubic-bezier(.2, 1.6, .4, 1), border-color 180ms, box-shadow 180ms;\n  }\n  .ac-body.dark .parry-row {\n    background: linear-gradient(180deg, #19213c 0%, #0d1224 100%);\n    border-color: rgba(118, 178, 255, 0.28);\n    box-shadow: 0 8px 22px rgba(0, 0, 0, 0.55), inset 0 1px 0 rgba(180, 232, 255, 0.18);\n  }\n  .parry-row:hover {\n    border-color: #38e4ff;\n    box-shadow: 0 4px 0 rgba(14, 10, 24, 0.85), 0 0 16px rgba(56, 228, 255, 0.35);\n  }\n  .parry-row.checked {\n    border-color: #38e4ff;\n    box-shadow: 0 4px 0 rgba(14, 10, 24, 0.85), 0 0 18px rgba(56, 228, 255, 0.32), inset 0 0 18px rgba(56, 228, 255, 0.12);\n  }\n  .parry-row.crushed.checked {\n    border-color: #ffcf38;\n    box-shadow: 0 4px 0 rgba(14, 10, 24, 0.85), 0 0 20px rgba(255, 207, 56, 0.38), inset 0 0 18px rgba(255, 190, 46, 0.14);\n  }\n  .parry-row.chained {\n    border-color: #ffe278;\n    box-shadow: 0 4px 0 rgba(14, 10, 24, 0.85), 0 0 24px rgba(56, 228, 255, 0.45), 0 0 12px rgba(255, 207, 56, 0.42);\n  }\n  .parry-row input { position: absolute; opacity: 0; width: 1px; height: 1px; }\n  .parry-row .box {\n    position: relative;\n    z-index: 4;\n    width: 30px;\n    height: 30px;\n    border-radius: 8px;\n    border: 2.5px solid rgba(118, 220, 255, 0.62);\n    background: #0b1020;\n    box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.7);\n    flex: none;\n    transition: transform 130ms cubic-bezier(.2, 1.7, .4, 1), border-color 160ms, background-color 160ms, box-shadow 160ms;\n  }\n  .parry-row .box.on {\n    background: #102438;\n    border-color: #58ecff;\n    box-shadow: 0 0 14px rgba(56, 228, 255, 0.65), inset 0 0 10px rgba(56, 228, 255, 0.25);\n  }\n  .parry-row.crushed .box.on {\n    background: #221c14;\n    border-color: #ffcf38;\n    box-shadow: 0 0 16px rgba(255, 207, 56, 0.72), inset 0 0 10px rgba(255, 207, 56, 0.28);\n  }\n  .parry-row .box.punch { transform: scale(1.28) rotate(-5deg); }\n  .parry-row input:focus-visible + .box { outline: 3px solid var(--cyan); outline-offset: 4px; }\n  .parry-row .box svg {\n    position: absolute;\n    left: -7px;\n    top: -12px;\n    width: 44px;\n    height: 44px;\n    overflow: visible;\n    pointer-events: none;\n    filter: drop-shadow(0 0 6px rgba(56, 232, 255, 0.75));\n  }\n  .parry-row.crushed .box svg {\n    left: -9px;\n    top: -16px;\n    width: 52px;\n    height: 52px;\n    filter: drop-shadow(0 0 8px rgba(255, 207, 56, 0.85)) drop-shadow(0 0 14px rgba(232, 25, 74, 0.55));\n  }\n  .parry-row .box path {\n    fill: none;\n    stroke-linecap: round;\n    stroke-linejoin: round;\n    stroke-dasharray: 76;\n    stroke-dashoffset: 76;\n  }\n  .parry-row .box .ink  { stroke: #0d0a16; stroke-width: 9.2; }\n  .parry-row .box .hot  { stroke: #24dcff; stroke-width: 5.8; }\n  .parry-row .box .core { stroke: #f2ffff; stroke-width: 2.2; }\n  .parry-row.crushed .box .hot  { stroke: #ffbe2e; stroke-width: 6.4; }\n  .parry-row.crushed .box .core { stroke: #fffde6; stroke-width: 2.6; }\n  .parry-row .word {\n    position: relative;\n    z-index: 3;\n    font-size: 16.5px;\n    font-weight: 800;\n    letter-spacing: -0.005em;\n    color: #f3f7ff;\n    white-space: nowrap;\n  }\n  .parry-row.checked .word {\n    color: #ffffff;\n    text-shadow: 0 0 10px rgba(88, 236, 255, 0.35);\n  }\n  .parry-tag {\n    margin-left: auto;\n    font-size: 10px;\n    font-weight: 900;\n    letter-spacing: 0.11em;\n    text-transform: uppercase;\n    padding: 3px 8px;\n    border-radius: 999px;\n    opacity: 0;\n    transform: scale(0.75) translateX(6px);\n    transition: opacity 140ms ease, transform 180ms cubic-bezier(.2, 1.8, .4, 1);\n    pointer-events: none;\n    white-space: nowrap;\n  }\n  .parry-tag.show { opacity: 1; transform: scale(1) translateX(0); }\n  .parry-tag.t-parry {\n    background: linear-gradient(135deg, #18d4ff, #2660ff);\n    color: #ffffff;\n    border: 1.5px solid #0b0e18;\n    box-shadow: 0 0 12px rgba(36, 220, 255, 0.65);\n  }\n  .parry-tag.t-crush {\n    background: linear-gradient(135deg, #ffbe2e, #e8194a);\n    color: #ffffff;\n    border: 1.5px solid #0b0e18;\n    box-shadow: 0 0 14px rgba(255, 160, 32, 0.7);\n  }\n  .parry-tag.t-chain {\n    background: linear-gradient(135deg, #ffe268, #24dcff);\n    color: #0b0e18;\n    border: 1.5px solid #0b0e18;\n    box-shadow: 0 0 16px rgba(255, 224, 104, 0.78);\n  }\n  .all-clear-pill {\n    position: absolute;\n    top: -6px;\n    right: 12px;\n    z-index: 14;\n    padding: 5px 13px;\n    border-radius: 999px;\n    font-size: 11px;\n    font-weight: 900;\n    letter-spacing: 0.12em;\n    text-transform: uppercase;\n    background: linear-gradient(135deg, #fff4a8 0%, #ffbe2e 48%, #24dcff 100%);\n    color: #0d0c18;\n    border: 2.5px solid #0e0b18;\n    box-shadow: 0 4px 18px rgba(255, 196, 46, 0.62), 0 0 18px rgba(36, 220, 255, 0.55);\n    opacity: 0;\n    transform: scale(0.6) rotate(-4deg);\n    pointer-events: none;\n    transition: opacity 180ms ease, transform 240ms cubic-bezier(.2, 1.85, .4, 1);\n  }\n  .all-clear-pill.show { opacity: 1; transform: scale(1) rotate(-3deg); }\n  .parry-chips {\n    position: relative;\n    z-index: 8;\n    display: flex;\n    flex-wrap: wrap;\n    justify-content: center;\n    gap: 6px;\n    margin-top: 16px;\n  }\n\n  /* =====================================================================\n     05 \u00b7 TOGGLE SWITCH (CONCEPT E \u00b7 FLASH-STEP & SONIC BOOM)\n     ===================================================================== */\n  .tp-wrap {\n    position: relative;\n    width: min(360px, 86vw);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    padding: 36px 24px 16px;\n  }\n  .tp-row {\n    position: relative;\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    gap: 10px;\n    padding: 28px 54px;\n  }\n  .tp-cap {\n    position: relative;\n    z-index: 5;\n    font-size: 12px;\n    font-weight: 900;\n    letter-spacing: 0.20em;\n    text-transform: uppercase;\n    color: var(--ink);\n    opacity: 0.72;\n    transition: color 180ms, opacity 180ms, text-shadow 180ms;\n  }\n  .ac-body.dark .tp-cap { color: #b8c6ea; }\n  .tp-row.on .tp-cap {\n    opacity: 0;\n  }\n  .tp-row.dashing .tp-cap {\n    opacity: 0.85;\n    transform: translateY(0);\n    color: #1698d8;\n  }\n  .ac-body.dark .tp-row.dashing .tp-cap {\n    color: #66f0ff;\n    text-shadow: 0 0 12px rgba(56, 232, 255, 0.65);\n  }\n  .tp {\n    position: relative;\n    z-index: 4;\n    width: 148px;\n    height: 68px;\n    border-radius: 999px;\n    border: 2.5px solid #161d36;\n    background: linear-gradient(180deg, #19213c 0%, #0d1224 100%);\n    box-shadow: inset 0 2px 8px rgba(0, 0, 0, 0.72), inset 0 -1.5px 0 rgba(130, 185, 255, 0.16);\n    cursor: pointer;\n    padding: 0;\n    transition: background 160ms ease, border-color 160ms ease, box-shadow 160ms ease;\n  }\n  .ac-body.dark .tp {\n    border-color: rgba(140, 198, 255, 0.34);\n    box-shadow: inset 0 2px 10px rgba(0, 0, 0, 0.85), inset 0 -1px 0 rgba(160, 220, 255, 0.22);\n  }\n  .tp[aria-checked=\"true\"]:not(.dashing) {\n    background: linear-gradient(100deg, #0ea5e9 0%, #2a48d8 48%, #7b35ff 100%);\n    border-color: #54ecff;\n    box-shadow:\n      0 0 24px rgba(36, 220, 255, 0.65),\n      0 0 44px rgba(126, 58, 255, 0.45),\n      inset 0 2px 10px rgba(205, 250, 255, 0.48);\n  }\n  .tp:focus-visible { outline: 3px solid var(--cyan); outline-offset: 6px; }\n  .tp-on-txt {\n    position: absolute;\n    left: 22px;\n    top: 50%;\n    transform: translateY(-50%) scale(0.8);\n    font-size: 20px;\n    font-weight: 900;\n    letter-spacing: 0.08em;\n    color: #ffffff;\n    text-shadow: 0 0 12px rgba(255, 255, 255, 0.85), 0 0 22px rgba(56, 232, 255, 0.9);\n    opacity: 0;\n    pointer-events: none;\n    transition: opacity 140ms ease, transform 200ms cubic-bezier(.2, 1.7, .4, 1);\n  }\n  .tp[aria-checked=\"true\"]:not(.dashing) .tp-on-txt { opacity: 1; transform: translateY(-50%) scale(1); }\n  .tp .k,\n  .tp .ghost {\n    position: absolute;\n    top: 6px;\n    width: 51px;\n    height: 51px;\n    border-radius: 50%;\n    pointer-events: none;\n  }\n  .tp .k {\n    left: 7px;\n    z-index: 4;\n    border: 2.5px solid #16182c;\n    background: radial-gradient(circle at 38% 34%, #ffffff 0%, #f0f9ff 62%, #bfeaff 100%);\n    box-shadow: 0 0 14px rgba(200, 245, 255, 0.7);\n  }\n  .tp[aria-checked=\"true\"] .k {\n    left: 84px;\n    border-color: #e8fcff;\n    box-shadow: 0 0 22px #ffffff, 0 0 36px rgba(56, 232, 255, 0.98);\n  }\n  .tp .ghost {\n    display: none;\n    z-index: 2;\n    background: rgba(56, 232, 255, 0.55);\n    border: 2.5px solid rgba(56, 232, 255, 0.85);\n  }\n  .tp-chips {\n    position: relative;\n    z-index: 8;\n    display: flex;\n    flex-wrap: wrap;\n    justify-content: center;\n    gap: 6px;\n    margin-top: 12px;\n  }\n\n  /* =====================================================================\n     06 \u00b7 TABS (TAG-IN ENERGY SLASH + STANCE KI AURA)\n     ===================================================================== */\n  .tabs-wrap {\n    position: relative;\n    padding: 46px 20px 12px;\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n  }\n  .tabs {\n    position: relative;\n    z-index: 3;\n    display: flex;\n    border-bottom: 3px solid var(--shadow-ink);\n  }\n  .ac-body.dark .tabs { border-bottom-color: rgba(255, 255, 255, 0.28); }\n  .tabs button {\n    position: relative;\n    z-index: 2;\n    font: inherit;\n    font-weight: 900;\n    font-size: 16px;\n    padding: 10px 22px;\n    min-width: 108px;\n    background: var(--surface);\n    color: var(--muted);\n    border: 3px solid var(--shadow-ink);\n    border-bottom: 0;\n    margin-right: -3px;\n    border-radius: 11px 11px 0 0;\n    cursor: pointer;\n    transition: transform 150ms cubic-bezier(.2, 1.6, .4, 1), background-color 140ms, color 140ms;\n  }\n  .ac-body.dark .tabs button { border-color: rgba(255, 255, 255, 0.25); }\n  .tabs button[aria-selected=\"true\"] {\n    z-index: 4;\n    color: var(--ink);\n    background: #fff8df;\n    transform: translateY(-5px);\n    box-shadow: inset 0 -4px 0 var(--gold);\n  }\n  .ac-body.dark .tabs button[aria-selected=\"true\"] {\n    background: #222842;\n    color: #fff;\n  }\n  .tabs button[data-stance=\"volt\"][aria-selected=\"true\"] {\n    box-shadow: inset 0 -4px 0 var(--cyan);\n  }\n  .tabs button[data-stance=\"void\"][aria-selected=\"true\"] {\n    box-shadow: inset 0 -4px 0 var(--violet);\n  }\n  .tabs button:focus-visible { outline: 3px solid var(--cyan); outline-offset: 2px; }\n  .tabpanel {\n    margin-top: 14px;\n    font-weight: 800;\n    font-size: 14.5px;\n    text-align: center;\n    min-height: 1.4em;\n  }\n\n  /* =====================================================================\n     07 \u00b7 TEXT INPUT (KI AURA POWER CHARGE + LEVITATING PEBBLES)\n     ===================================================================== */\n  .ki {\n    position: relative;\n    width: min(350px, 84vw);\n    padding: 44px 18px 22px;\n  }\n  .ki input {\n    position: relative;\n    z-index: 4;\n    width: 100%;\n    font: inherit;\n    font-size: 17px;\n    font-weight: 700;\n    padding: 13px 16px;\n    border: 3px solid var(--shadow-ink);\n    border-radius: 12px;\n    background: var(--surface);\n    color: var(--ink);\n    box-shadow: 0 4.5px 0 var(--shadow-ink);\n    caret-color: var(--crimson);\n    transition: border-color 160ms, box-shadow 160ms;\n  }\n  .ac-body.dark .ki input { border-color: rgba(255, 255, 255, 0.28); }\n  .ki input:focus {\n    outline: none;\n    border-color: #d97800;\n    box-shadow: 0 4.5px 0 var(--shadow-ink), 0 0 18px rgba(255, 190, 46, 0.42);\n  }\n  .ac-body.dark .ki input:focus {\n    border-color: var(--gold);\n    box-shadow: 0 0 22px rgba(255, 190, 46, 0.55);\n  }\n  .ki input::placeholder { color: var(--muted); opacity: 0.72; }\n\n  /* =====================================================================\n     08 \u00b7 RADIO GROUP (HOMING KI-BOLT LOCK-ON)\n     ===================================================================== */\n  .radio-wrap {\n    position: relative;\n    width: min(320px, 84vw);\n    padding: 20px 10px 20px 88px;\n  }\n  .radio {\n    position: relative;\n    z-index: 3;\n    border: 0;\n    padding: 0;\n    margin: 0;\n    display: grid;\n    gap: 15px;\n  }\n  .radio label {\n    position: relative;\n    display: flex;\n    align-items: center;\n    gap: 14px;\n    font-size: 20px;\n    font-weight: 900;\n    cursor: pointer;\n    user-select: none;\n  }\n  .radio input { position: absolute; opacity: 0; width: 1px; height: 1px; }\n  .radio .dot {\n    position: relative;\n    z-index: 3;\n    width: 30px;\n    height: 30px;\n    border-radius: 50%;\n    border: 3px solid var(--shadow-ink);\n    background: var(--surface);\n    box-shadow: 2.5px 2.5px 0 var(--shadow-ink);\n    flex: none;\n    transition: transform 140ms cubic-bezier(.2, 1.7, .4, 1);\n  }\n  .ac-body.dark .radio .dot { border-color: rgba(255, 255, 255, 0.34); }\n  .radio .dot::after {\n    content: \"\";\n    position: absolute;\n    inset: 4.5px;\n    border-radius: 50%;\n    background: var(--crimson);\n    transform: scale(0);\n    transition: transform 180ms cubic-bezier(.2, 1.8, .4, 1);\n  }\n  .radio label[data-el=\"Volt\"] .dot::after { background: #1e7eff; }\n  .radio label[data-el=\"Gale\"] .dot::after { background: #12c48c; }\n  .radio label.lit .dot::after { transform: scale(1); }\n  .radio label.hit .dot { transform: scale(1.24); }\n  .radio input:focus-visible + .dot { outline: 3px solid var(--cyan); outline-offset: 4px; }\n\n  /* =====================================================================\n     09 \u00b7 HOLD TO CONFIRM (CONCEPT B \u00b7 SELF-CONTAINED SINGULARITY HOLD)\n     ===================================================================== */\n  .seal-wrap {\n    position: relative;\n    width: min(440px, 88vw);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n  }\n  .seal {\n    position: relative;\n    width: 100%;\n    height: 316px;\n    display: flex;\n    align-items: center;\n    justify-content: center;\n    touch-action: none;\n    user-select: none;\n  }\n  .seal-btn {\n    position: relative;\n    z-index: 5;\n    width: 230px;\n    height: 56px;\n    border-radius: 999px;\n    border: 3px solid var(--shadow-ink);\n    background: linear-gradient(180deg, #2d3766 0%, #171c36 52%, #0c1022 100%);\n    color: #ffffff;\n    box-shadow:\n      0 5px 0 var(--shadow-ink),\n      inset 0 2px 0 rgba(210, 228, 255, 0.25),\n      inset 0 -4px 8px rgba(0, 0, 0, 0.55);\n    cursor: pointer;\n    display: flex;\n    align-items: center;\n    justify-content: center;\n    gap: 8px;\n    margin-top: -16px;\n    overflow: hidden;\n    transition: transform 110ms ease, box-shadow 160ms ease, border-color 160ms ease;\n    -webkit-tap-highlight-color: transparent;\n  }\n  .ac-body.dark .seal-btn {\n    border-color: rgba(185, 200, 255, 0.42);\n    box-shadow: 0 6px 24px rgba(0, 0, 0, 0.78), inset 0 2px 0 rgba(210, 228, 255, 0.24);\n  }\n  .seal-btn:focus-visible { outline: 3px solid var(--cyan); outline-offset: 6px; }\n  .seal-btn .seal-fill {\n    position: absolute;\n    inset: 0;\n    width: 0%;\n    background: linear-gradient(90deg, rgba(255, 190, 46, 0.24) 0%, rgba(168, 85, 247, 0.36) 58%, rgba(56, 228, 255, 0.56) 94%, rgba(255, 255, 255, 0.85) 100%);\n    box-shadow: 0 0 14px rgba(100, 232, 255, 0.55);\n    pointer-events: none;\n    z-index: 0;\n    transition: opacity 260ms ease;\n  }\n  .seal-btn.done .seal-fill { opacity: 0; }\n  .seal-btn .en {\n    position: relative;\n    z-index: 2;\n    font-family: ui-sans-serif, system-ui, -apple-system, sans-serif;\n    font-size: 16px;\n    font-weight: 900;\n    letter-spacing: 0.09em;\n    text-transform: uppercase;\n    text-shadow: 0 2px 0 #090a16;\n    white-space: nowrap;\n  }\n  .seal-btn.charging {\n    border-color: #ffcf48;\n    box-shadow: 0 3px 0 var(--shadow-ink), 0 0 22px rgba(255, 180, 46, 0.65);\n  }\n  .seal-btn.imploding {\n    border-color: #78f2ff;\n    box-shadow:\n      0 0 0 2.5px var(--shadow-ink),\n      0 3px 0 var(--shadow-ink),\n      0 0 28px rgba(155, 86, 255, 0.85),\n      0 0 48px rgba(56, 228, 255, 0.55);\n  }\n  .seal-btn.done {\n    background: linear-gradient(180deg, #283058 0%, #151932 55%, #0c1022 100%);\n    border-color: #58ecff;\n    transform: translateY(-5px);\n    box-shadow:\n      0 5px 0 var(--shadow-ink),\n      0 0 22px rgba(56, 228, 255, 0.45),\n      inset 0 2px 0 rgba(160, 245, 255, 0.32);\n  }\n  .seal-btn.done .en {\n    color: #d6fbff;\n    text-shadow: 0 0 12px rgba(56, 228, 255, 0.65);\n  }\n  .seal-chips {\n    position: relative;\n    display: flex;\n    flex-wrap: wrap;\n    justify-content: center;\n    gap: 6px;\n    margin-top: -10px;\n    z-index: 12;\n  }\n\n  /* =====================================================================\n     10 \u00b7 NOTIFICATION (SUPER CUT-IN & KATANA BISECT DISMISS)\n     ===================================================================== */\n  .nm-outer {\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    width: min(440px, 88vw);\n  }\n  .nm {\n    position: relative;\n    width: 100%;\n    height: 268px;\n    border: 3px solid var(--shadow-ink);\n    border-radius: 18px;\n    background: var(--surface-sub);\n    overflow: hidden;\n    box-shadow: inset 0 2px 10px rgba(0,0,0,0.06);\n  }\n  .ac-body.dark .nm {\n    border-color: rgba(255, 255, 255, 0.22);\n    background: #0f1221;\n  }\n  .nm .dim {\n    position: absolute;\n    inset: 0;\n    background: #0c0f22;\n    opacity: 0;\n    pointer-events: none;\n    z-index: 3;\n  }\n  /* Slanted Super Cut-In Strip (pure crisp CSS + SVG vector art) */\n  .nm .cutin {\n    position: absolute;\n    left: -18%;\n    right: -18%;\n    top: 34%;\n    height: 76px;\n    background: linear-gradient(90deg, #0b0e20 0%, #1d1545 45%, #e8194a 85%, #ffbe2e 100%);\n    border-top: 3px solid #fff;\n    border-bottom: 3px solid #34d8ff;\n    transform: rotate(-7deg) translateX(-115%);\n    opacity: 0;\n    z-index: 5;\n    pointer-events: none;\n    display: flex;\n    align-items: center;\n    justify-content: center;\n    overflow: hidden;\n    box-shadow: 0 0 28px rgba(232, 25, 74, 0.65);\n  }\n  .nm .cutin svg {\n    width: 100%;\n    height: 100%;\n  }\n\n  .nm .toast-slot {\n    position: absolute;\n    left: 18px;\n    right: 18px;\n    top: 66px;\n    z-index: 7;\n  }\n  .nm .toast {\n    position: relative;\n    display: flex;\n    gap: 12px;\n    align-items: center;\n    padding: 13px 42px 13px 14px;\n    background: linear-gradient(180deg, #1f2547 0%, #141831 100%);\n    color: #fff;\n    border: 3px solid #090b18;\n    border-radius: 14px;\n    box-shadow: 0 0 0 2px var(--crimson), 0 6px 0 #090b18;\n    opacity: 0;\n    pointer-events: none;\n  }\n  .nm .toast.up { pointer-events: auto; }\n  .nm .toast .ico {\n    flex: none;\n    width: 36px;\n    height: 36px;\n    border-radius: 50%;\n    background: linear-gradient(180deg, #ff3860, #cf1042);\n    border: 2.5px solid #090b18;\n    display: grid;\n    place-items: center;\n    font-weight: 900;\n    font-size: 18px;\n    box-shadow: 0 0 12px rgba(232, 25, 74, 0.6);\n  }\n  .nm .toast b {\n    display: block;\n    font-size: 16px;\n    font-style: italic;\n    font-weight: 900;\n    letter-spacing: 0.04em;\n    transform: skewX(-8deg);\n    text-shadow: 2px 2px 0 var(--crimson);\n  }\n  .nm .toast .msg {\n    display: block;\n    font-size: 13.5px;\n    color: #d7dcf5;\n  }\n  .nm .toast .x {\n    position: absolute;\n    right: 8px;\n    top: 8px;\n    width: 30px;\n    height: 30px;\n    border: 0;\n    border-radius: 8px;\n    background: rgba(255, 255, 255, 0.08);\n    color: #fff;\n    font-size: 19px;\n    font-weight: 800;\n    cursor: pointer;\n    transition: background-color 120ms, transform 120ms;\n  }\n  .nm .toast .x:hover { background: var(--crimson); transform: scale(1.08); }\n  .nm .toast .x:focus-visible { outline: 3px solid var(--cyan); outline-offset: 2px; }\n\n  .nm .half {\n    position: absolute;\n    inset: 0;\n    pointer-events: none;\n    z-index: 8;\n  }\n  .nm-send {\n    margin-top: 14px;\n    font: inherit;\n    font-weight: 900;\n    font-size: 14px;\n    padding: 9px 18px;\n    border: 3px solid var(--shadow-ink);\n    border-radius: 11px;\n    background: var(--surface);\n    color: var(--ink);\n    box-shadow: 0 3.5px 0 var(--shadow-ink);\n    cursor: pointer;\n    transition: transform 90ms, box-shadow 90ms;\n  }\n  .ac-body.dark .nm-send { border-color: rgba(255, 255, 255, 0.3); }\n  .nm-send:hover { transform: translateY(-1px); box-shadow: 0 4.5px 0 var(--shadow-ink); }\n  .nm-send:active { transform: translateY(2px); box-shadow: 0 1px 0 var(--shadow-ink); }\n  .nm-send:focus-visible { outline: 3px solid var(--cyan); outline-offset: 3px; }\n\n  /* Solo inspection mode (?only=meter etc.) */\n\n  /* Studio X-video showcase stage (?only=meter&x=1) \u2014 clean 16:9 hero framing */\n\n  /* =====================================================================\n     11 \u00b7 METEOR FILE DROPZONE (CONCEPT G \u00b7 INK FLAME HOVER, CEL SMOKE & PILLAR)\n     ===================================================================== */\n  .drop-wrap {\n    position: relative;\n    width: min(400px, 88vw);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    padding: 58px 20px 18px;\n  }\n  .drop-stage {\n    position: relative;\n    width: 260px;\n    height: 172px;\n    display: flex;\n    align-items: center;\n    justify-content: center;\n  }\n  .drop-zone {\n    position: relative;\n    z-index: 4;\n    width: 242px;\n    height: 152px;\n    border-radius: 18px;\n    background: linear-gradient(155deg, #1b223d 0%, #0e1326 100%);\n    border: 2.5px solid #12172c;\n    box-shadow: inset 0 2px 10px rgba(0, 0, 0, 0.72), inset 0 1px 0 rgba(160, 198, 255, 0.14);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    justify-content: center;\n    gap: 10px;\n    color: #eef4ff;\n    cursor: pointer;\n    user-select: none;\n    transition: transform 220ms cubic-bezier(.2, 1.45, .35, 1), border-color 180ms ease, box-shadow 180ms ease, opacity 160ms ease;\n  }\n  .ac-body.dark .drop-zone {\n    border-color: rgba(145, 185, 255, 0.28);\n    box-shadow: inset 0 2px 14px rgba(0, 0, 0, 0.84), inset 0 1px 0 rgba(180, 220, 255, 0.18);\n  }\n  .drop-zone::before {\n    content: \"\";\n    position: absolute;\n    inset: 8px;\n    border-radius: 12px;\n    border: 1.8px dashed rgba(168, 134, 255, 0.45);\n    pointer-events: none;\n    transition: border-color 180ms ease;\n  }\n  .drop-zone:hover,\n  .drop-zone.hover {\n    border-color: #b458ff;\n    box-shadow: 0 0 26px rgba(168, 72, 255, 0.52), inset 0 0 22px rgba(152, 58, 255, 0.24);\n  }\n  .drop-zone.hover {\n    transform: rotate(-5deg) scale(1.02);\n  }\n  .drop-zone.locking {\n    border-color: #e478ff;\n    box-shadow: 0 0 38px rgba(196, 76, 255, 0.78), inset 0 0 32px rgba(176, 62, 255, 0.44);\n    transform: scale(0.98);\n  }\n  .drop-zone.hover::before { border-color: rgba(212, 160, 255, 0.85); }\n  .drop-zone.locking::before { border-color: rgba(255, 220, 255, 0.95); }\n  .drop-zone.hidden {\n    opacity: 0;\n    transform: scale(0.76);\n    pointer-events: none;\n  }\n  .drop-zone svg {\n    width: 28px;\n    height: 28px;\n    stroke: #9b82ff;\n    fill: none;\n    stroke-width: 2.2;\n    stroke-linecap: round;\n    stroke-linejoin: round;\n    transition: stroke 180ms, transform 180ms, opacity 160ms ease;\n  }\n  .drop-zone.hover svg {\n    stroke: #e4b4ff;\n    transform: translateY(-2px);\n  }\n  .drop-zone .dz-lbl {\n    font-size: 15px;\n    font-weight: 800;\n    letter-spacing: 0.01em;\n    color: rgba(238, 244, 255, 0.88);\n    transition: opacity 160ms ease;\n  }\n  .drop-zone.hover .dz-lbl,\n  .drop-zone.hover svg,\n  .drop-zone.locking .dz-lbl,\n  .drop-zone.locking svg {\n    opacity: 0;\n  }\n  .drop-file {\n    position: absolute;\n    z-index: 12;\n    top: 50%;\n    left: 50%;\n    width: 86px;\n    height: 98px;\n    margin-left: -43px;\n    margin-top: -49px;\n    border-radius: 6px 15px 6px 15px;\n    background: linear-gradient(155deg, #273156 0%, #11172c 100%);\n    border: 2.2px solid #b86eff;\n    box-shadow: 0 0 18px rgba(164, 72, 255, 0.44), inset 0 1px 0 rgba(255, 255, 255, 0.22);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    justify-content: center;\n    gap: 5px;\n    padding: 8px 6px;\n    color: #ffffff;\n    font-size: 11px;\n    font-weight: 800;\n    letter-spacing: 0.01em;\n    cursor: grab;\n    user-select: none;\n    touch-action: none;\n    opacity: 1;\n    transform: translate(var(--fx, -142px), var(--fy, -118px)) rotate(var(--frot, -7deg)) scale(var(--fsc, 1));\n    transition: box-shadow 180ms ease, border-color 180ms ease, opacity 140ms ease;\n  }\n  .drop-file:hover {\n    border-color: #df9eff;\n    box-shadow: 0 0 26px rgba(196, 86, 255, 0.72), inset 0 1px 0 rgba(255, 255, 255, 0.28);\n  }\n  .drop-file.dragging {\n    cursor: grabbing;\n    border-color: #eebcff;\n    box-shadow: 0 0 32px rgba(208, 92, 255, 0.88), inset 0 0 16px rgba(186, 72, 255, 0.35);\n  }\n  .drop-file.dissolving {\n    pointer-events: none;\n    border-color: #ffffff;\n    background: linear-gradient(155deg, #d878ff 0%, #6c1eff 100%);\n    box-shadow: 0 0 42px rgba(216, 98, 255, 0.96), inset 0 0 22px rgba(255, 255, 255, 0.85);\n  }\n  .drop-file.gone {\n    opacity: 0;\n    pointer-events: none;\n  }\n  .drop-file .df-ico {\n    width: 22px;\n    height: 22px;\n    stroke: #d2a4ff;\n    fill: none;\n    stroke-width: 2;\n    margin-bottom: 2px;\n  }\n  .drop-file .df-hint {\n    font-size: 8.5px;\n    font-weight: 900;\n    letter-spacing: 0.12em;\n    text-transform: uppercase;\n    color: #c692ff;\n    opacity: 0.9;\n  }\n  .drop-file.dragging .df-hint,\n  .drop-file.dissolving .df-hint { opacity: 0; }\n  .drop-file::after {\n    content: \"\";\n    position: absolute;\n    left: 12px;\n    right: 12px;\n    top: 6px;\n    height: 2.5px;\n    border-radius: 99px;\n    background: var(--el-grad);\n    opacity: 0.85;\n    box-shadow: 0 0 8px var(--el-glow);\n    pointer-events: none;\n  }\n  .drop-cursor {\n    position: absolute;\n    z-index: 18;\n    top: 50%;\n    left: 50%;\n    width: 26px;\n    height: 26px;\n    margin-left: -4px;\n    margin-top: -4px;\n    pointer-events: none;\n    opacity: 0;\n    transform: translate(var(--cx, -142px), var(--cy, -118px));\n    transition: opacity 150ms ease;\n    filter: drop-shadow(0 2px 6px rgba(10, 6, 22, 0.55));\n  }\n  .drop-cursor.show { opacity: 1; }\n  .drop-verified {\n    position: absolute;\n    z-index: 10;\n    display: inline-flex;\n    align-items: center;\n    gap: 11px;\n    padding: 11px 22px 11px 13px;\n    border-radius: 999px;\n    background: linear-gradient(180deg, #1b1631 0%, #0d0a1a 100%);\n    border: 2px solid #9d5cff;\n    box-shadow: 0 0 24px rgba(164, 72, 255, 0.48), inset 0 1px 0 rgba(236, 206, 255, 0.24);\n    color: #f8f4ff;\n    font-size: 15.5px;\n    font-weight: 800;\n    letter-spacing: 0.01em;\n    white-space: nowrap;\n    opacity: 0;\n    pointer-events: none;\n    cursor: pointer;\n    transform: scale(0.72);\n    transition: opacity 220ms ease, transform 280ms cubic-bezier(.2, 1.7, .4, 1);\n  }\n  .drop-verified.show {\n    opacity: 1;\n    pointer-events: auto;\n    transform: scale(1);\n  }\n  .drop-verified .dv-crest {\n    width: 28px;\n    height: 28px;\n    flex-shrink: 0;\n    display: block;\n    filter: drop-shadow(0 0 8px rgba(196, 98, 255, 0.85));\n  }\n  .drop-verified .dv-meta {\n    color: rgba(206, 184, 240, 0.78);\n    font-weight: 700;\n  }\n  .drop-chips {\n    position: relative;\n    z-index: 8;\n    margin-top: 26px;\n    display: flex;\n    flex-wrap: wrap;\n    justify-content: center;\n    gap: 6px;\n    margin-top: 16px;\n  }\n\n  /* =====================================================================\n     12 \u00b7 THUNDERCLAP COPY BAR (CONCEPT H \u00b7 GROUND ARCS + LIGHTNING FLASH)\n     ===================================================================== */\n  .copy-wrap {\n    position: relative;\n    width: min(420px, 90vw);\n    display: flex;\n    flex-direction: column;\n    align-items: center;\n    padding: 58px 14px 20px;\n  }\n  .copy-stage {\n    position: relative;\n    width: min(392px, 86vw);\n    height: 62px;\n    display: flex;\n    align-items: center;\n    justify-content: center;\n  }\n  .copy-bar {\n    position: relative;\n    z-index: 5;\n    width: 100%;\n    height: 60px;\n    padding: 0 9px 0 22px;\n    border-radius: 15px;\n    background: linear-gradient(155deg, #171f38 0%, #0d1224 100%);\n    border: 2px solid #243054;\n    box-shadow: inset 0 1px 0 rgba(168, 212, 255, 0.14), inset 0 -2px 8px rgba(0, 0, 0, 0.52);\n    display: flex;\n    align-items: center;\n    justify-content: space-between;\n    gap: 14px;\n    transition: transform 150ms cubic-bezier(.2, 1.5, .4, 1), border-color 180ms ease, box-shadow 180ms ease;\n  }\n  .ac-body.dark .copy-bar {\n    background: linear-gradient(155deg, rgba(22, 30, 56, 0.92) 0%, rgba(12, 16, 32, 0.94) 100%);\n    border-color: rgba(132, 178, 240, 0.28);\n  }\n  .copy-bar.stance {\n    border-color: #2ceeff;\n    transform: translateY(1.5px) scale(0.994);\n    box-shadow: 0 0 24px rgba(36, 236, 255, 0.36), inset 0 0 18px rgba(36, 236, 255, 0.14);\n  }\n  .copy-bar.cleaving {\n    border-color: #ffe26a;\n    transform: scale(1.015);\n    box-shadow: 0 0 34px rgba(255, 198, 42, 0.65), 0 0 20px rgba(36, 244, 255, 0.55);\n  }\n  .copy-bar.copied {\n    border-color: rgba(96, 236, 224, 0.48);\n    box-shadow: 0 0 18px rgba(72, 232, 218, 0.22), inset 0 1px 0 rgba(196, 255, 244, 0.16);\n  }\n  .copy-code {\n    font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, monospace;\n    font-size: 14.5px;\n    font-weight: 700;\n    letter-spacing: 0.01em;\n    color: #eef5ff;\n    white-space: nowrap;\n    overflow: hidden;\n    text-overflow: ellipsis;\n    user-select: all;\n  }\n  .copy-code .cc-cmd { color: #54e8d4; }\n  .copy-code .cc-pkg { color: #f6fbff; }\n  .copy-code .cc-arg { color: #b8c9ee; }\n  .copy-btn {\n    position: relative;\n    flex-shrink: 0;\n    min-width: 102px;\n    height: 40px;\n    padding: 0 16px;\n    border-radius: 999px;\n    border: 1.8px solid rgba(154, 188, 244, 0.34);\n    background: linear-gradient(180deg, #253055 0%, #141b33 100%);\n    color: #f4f8ff;\n    font-family: inherit;\n    font-size: 12.5px;\n    font-weight: 900;\n    letter-spacing: 0.10em;\n    text-transform: uppercase;\n    display: inline-flex;\n    align-items: center;\n    justify-content: center;\n    gap: 6px;\n    cursor: pointer;\n    transition: transform 140ms cubic-bezier(.2, 1.6, .4, 1), background 180ms ease, border-color 180ms ease, color 180ms ease, box-shadow 180ms ease;\n  }\n  .copy-btn:hover,\n  .copy-bar.stance .copy-btn {\n    border-color: #46f6ff;\n    background: linear-gradient(180deg, #1b3656 0%, #10203a 100%);\n    color: #ffffff;\n    box-shadow: 0 0 18px rgba(56, 244, 255, 0.48), inset 0 0 12px rgba(64, 244, 255, 0.22);\n  }\n  .copy-btn.copied {\n    border-color: #ffe28a;\n    background: linear-gradient(180deg, #d8fff8 0%, #98f2e8 100%);\n    color: #0b1929;\n    box-shadow: 0 0 22px rgba(130, 255, 236, 0.65), 0 0 14px rgba(255, 214, 102, 0.55);\n  }\n  .ac-body.dark .copy-btn.copied {\n    border-color: #ffe89a;\n    background: linear-gradient(180deg, rgba(64, 148, 152, 0.82) 0%, rgba(34, 86, 98, 0.88) 100%);\n    color: #ffffff;\n    box-shadow: 0 0 24px rgba(84, 248, 236, 0.58), 0 0 14px rgba(255, 224, 128, 0.50), inset 0 0 12px rgba(176, 255, 246, 0.28);\n  }\n  .copy-btn .cb-chk {\n    display: none;\n    font-size: 14px;\n    font-weight: 900;\n  }\n  .copy-btn.copied .cb-chk { display: inline; }\n  .copy-cursor {\n    position: absolute;\n    z-index: 18;\n    top: 50%;\n    left: 50%;\n    width: 24px;\n    height: 24px;\n    margin-left: -4px;\n    margin-top: -4px;\n    pointer-events: none;\n    opacity: 0;\n    transform: translate(var(--cx, 180px), var(--cy, 38px));\n    transition: opacity 150ms ease;\n    filter: drop-shadow(0 2px 6px rgba(10, 6, 22, 0.55));\n  }\n  .copy-cursor.show { opacity: 1; }\n  .copy-chips {\n    position: relative;\n    z-index: 8;\n    display: flex;\n    flex-wrap: wrap;\n    justify-content: center;\n    gap: 6px;\n    margin-top: 18px;\n  }\n  .ac-body.dark .x-top .x-theme {\n    background: rgba(255, 255, 255, 0.05);\n    border-color: rgba(255, 255, 255, 0.14);\n    color: #b8b6d4;\n  }\n  .ac-body.dark .x-steps span.on[data-st=\"2\"] {\n    color: var(--el-sec);\n  }\n  .ac-body.dark .x-steps span.on[data-st=\"3\"] {\n    color: var(--el-pri);\n  }\n\n  /* =====================================================================\n     UNIFIED DESIGN SYSTEM \u00b7 OBSIDIAN GLASS + GLOBAL ELEMENT SWITCHER\n    \n     ===================================================================== */\n  .ac-body,\n  .ac-body[data-el=\"arcane\"] {\n    --el-pri: #a84dff;\n    --el-sec: #f056ff;\n    --el-deep: #4c129e;\n    --el-hot: #fae8ff;\n    --el-glow: rgba(176, 84, 255, 0.52);\n    --el-glow-soft: rgba(168, 72, 255, 0.24);\n    --el-grad: linear-gradient(100deg, #6e22e8 0%, #a83dff 52%, #e852ff 100%);\n    --el-pill-bg: linear-gradient(180deg, #ecd2ff 0%, #c88eff 100%);\n    --el-pill-fg: #18082e;\n    --el-pill-bg-dark: linear-gradient(180deg, rgba(134, 62, 224, 0.85) 0%, rgba(74, 24, 148, 0.90) 100%);\n    --el-tint: #d8a4ff;\n    --shell-bg: linear-gradient(155deg, #1a203a 0%, #0d1122 100%);\n    --shell-bg-dark: linear-gradient(155deg, rgba(22, 28, 52, 0.94) 0%, rgba(11, 14, 28, 0.96) 100%);\n    --shell-border: rgba(154, 178, 236, 0.26);\n    --shell-spec: inset 0 1px 0 rgba(226, 236, 255, 0.16), inset 0 -2px 10px rgba(0, 0, 0, 0.56);\n  }\n  .ac-body[data-el=\"thunder\"] {\n    --el-pri: #24f0ff;\n    --el-sec: #ffca2c;\n    --el-deep: #0e4c86;\n    --el-hot: #fffee8;\n    --el-glow: rgba(40, 240, 255, 0.48);\n    --el-glow-soft: rgba(40, 236, 255, 0.22);\n    --el-grad: linear-gradient(100deg, #0ea5e9 0%, #24e4ff 52%, #ffca2c 100%);\n    --el-pill-bg: linear-gradient(180deg, #d8fff8 0%, #98f2e8 100%);\n    --el-pill-fg: #0b1929;\n    --el-pill-bg-dark: linear-gradient(180deg, rgba(58, 146, 154, 0.84) 0%, rgba(30, 82, 98, 0.90) 100%);\n    --el-tint: #54f0e0;\n  }\n  .ac-body[data-el=\"solar\"] {\n    --el-pri: #ff3454;\n    --el-sec: #ffbe2e;\n    --el-deep: #7a0c26;\n    --el-hot: #fff6dc;\n    --el-glow: rgba(255, 62, 86, 0.50);\n    --el-glow-soft: rgba(255, 118, 46, 0.24);\n    --el-grad: linear-gradient(100deg, #cf1240 0%, #ff3856 50%, #ffbe2e 100%);\n    --el-pill-bg: linear-gradient(180deg, #ffefc2 0%, #ffba66 100%);\n    --el-pill-fg: #240810;\n    --el-pill-bg-dark: linear-gradient(180deg, rgba(196, 42, 66, 0.86) 0%, rgba(114, 18, 38, 0.92) 100%);\n    --el-tint: #ffae68;\n  }\n  .ac-body[data-el=\"sunny\"] {\n    --el-pri: #f0c46a;\n    --el-sec: #18d8a0;\n    --el-deep: #6b4a10;\n    --el-hot: #fff8e2;\n    --el-glow: rgba(240, 196, 106, 0.50);\n    --el-glow-soft: rgba(24, 216, 160, 0.24);\n    --el-grad: linear-gradient(100deg, #b88324 0%, #f0c46a 55%, #18d8a0 100%);\n    --el-pill-bg: linear-gradient(180deg, #fff4d2 0%, #ebd090 100%);\n    --el-pill-fg: #1b1407;\n    --el-pill-bg-dark: linear-gradient(180deg, rgba(184, 131, 36, 0.86) 0%, rgba(107, 74, 16, 0.92) 100%);\n    --el-tint: #f5d896;\n  }\n\n  /* Refined Header & Global Element Switcher Pill Rail */\n\n  /* Unified stage jump chips (sleek, zero clunky offset shadows) */\n  .chip {\n    border: 1.5px solid var(--line);\n    box-shadow: none;\n    background: var(--surface);\n    color: var(--muted);\n    transition: border-color 140ms ease, color 140ms ease, box-shadow 140ms ease, transform 100ms ease;\n  }\n  .chip:hover {\n    color: var(--ink);\n    border-color: var(--el-pri);\n    box-shadow: 0 0 12px var(--el-glow-soft);\n    transform: translateY(-1px);\n  }\n  .chip:active { transform: translateY(0); }\n\n  /* 01 \u00b7 Primary Button -> Unified Obsidian Glass Pill with Luminous Element Rim */\n  .unleash {\n    background: var(--shell-bg);\n    border: 2px solid var(--el-pri);\n    border-radius: 999px;\n    padding: 13px 40px;\n    font-size: 18px;\n    font-style: normal;\n    letter-spacing: 0.12em;\n    text-transform: uppercase;\n    color: #ffffff;\n    box-shadow: 0 0 24px var(--el-glow), var(--shell-spec);\n    transition: transform 110ms cubic-bezier(.2, 1.6, .4, 1), box-shadow 160ms ease, border-color 160ms ease;\n  }\n  .unleash:hover {\n    border-color: var(--el-sec);\n    box-shadow: 0 0 32px var(--el-glow), inset 0 0 16px var(--el-glow-soft);\n    transform: translateY(-1px);\n  }\n  .unleash.down {\n    transform: translateY(2px) scale(0.97);\n    box-shadow: 0 0 38px var(--el-glow), inset 0 0 22px var(--el-glow-soft);\n  }\n\n  /* 02 \u00b7 Beam Clash Slider -> Unified Obsidian Glass Rail & Badge */\n  .clash .rail {\n    border: 2px solid var(--shell-border);\n    background: var(--shell-bg);\n    box-shadow: var(--shell-spec);\n  }\n  .clash .thumb {\n    border: 2px solid var(--el-pri);\n    box-shadow: 0 0 14px var(--el-glow), inset 0 1px 0 rgba(255, 255, 255, 0.28);\n  }\n  .clash .val {\n    background: var(--shell-bg);\n    color: #ffffff;\n    border: 1.8px solid var(--el-pri);\n    border-radius: 999px;\n    padding: 3px 12px;\n    font-style: normal;\n    font-size: 14px;\n    transform: translateX(-50%);\n    box-shadow: 0 0 16px var(--el-glow);\n  }\n  .clash .val.red-lead {\n    border-color: var(--el-sec);\n    box-shadow: 0 0 18px var(--el-glow);\n  }\n\n  /* 04 \u00b7 Parry Checkboxes -> Element-Reactive Luminous Rim & Check */\n  .parry-row {\n    background: var(--shell-bg);\n    border: 2px solid var(--shell-border);\n    box-shadow: var(--shell-spec);\n  }\n  .parry-row.checked {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 22px var(--el-glow-soft), var(--shell-spec);\n  }\n  .parry-row.crushed {\n    border-color: var(--el-sec);\n    box-shadow: 0 0 26px var(--el-glow), var(--shell-spec);\n  }\n  .parry-row .box .hot { stroke: var(--el-pri); }\n  .parry-row.crushed .box .hot { stroke: var(--el-sec); }\n  .parry-row .box svg { filter: drop-shadow(0 0 7px var(--el-glow)); }\n  .parry-tag.t-parry { background: var(--el-grad); border-color: rgba(255, 255, 255, 0.22); box-shadow: 0 0 12px var(--el-glow); }\n  .parry-tag.t-crush,\n  .parry-tag.t-chain { background: var(--el-pill-bg); color: var(--el-pill-fg); border-color: rgba(255, 255, 255, 0.28); box-shadow: 0 0 14px var(--el-glow); }\n\n  /* 05 \u00b7 Flash-Step Toggle -> Element-Reactive Active Track & Thumb */\n  .tp {\n    border: 2px solid var(--shell-border);\n    background: var(--shell-bg);\n    box-shadow: var(--shell-spec);\n  }\n  .tp[aria-checked=\"true\"]:not(.dashing) {\n    background: var(--el-grad);\n    border-color: var(--el-pri);\n    box-shadow: 0 0 26px var(--el-glow), inset 0 1px 10px rgba(255, 255, 255, 0.35);\n  }\n  .tp[aria-checked=\"true\"] .k {\n    box-shadow: 0 0 18px #ffffff, 0 0 30px var(--el-glow);\n  }\n\n  /* 06 \u00b7 Stance Tabs -> Unified Sleek Obsidian Segmented Rail */\n  .tabs {\n    border: 2px solid var(--shell-border);\n    border-radius: 16px;\n    padding: 5px;\n    gap: 5px;\n    background: var(--shell-bg);\n    box-shadow: var(--shell-spec);\n  }\n  .tabs button {\n    font-size: 13.5px;\n    font-weight: 800;\n    letter-spacing: 0.08em;\n    text-transform: uppercase;\n    padding: 9px 20px;\n    min-width: 102px;\n    background: transparent;\n    color: rgba(214, 224, 248, 0.65);\n    border: 1.5px solid transparent;\n    margin-right: 0;\n    border-radius: 11px;\n    transition: transform 140ms ease, background 160ms ease, color 160ms ease, border-color 160ms ease, box-shadow 160ms ease;\n  }\n  .tabs button:hover { color: #ffffff; }\n  .tabs button[aria-selected=\"true\"],\n  .ac-body.dark .tabs button[aria-selected=\"true\"],\n  .tabs button[data-stance=\"volt\"][aria-selected=\"true\"],\n  .tabs button[data-stance=\"void\"][aria-selected=\"true\"] {\n    color: #ffffff;\n    background: rgba(255, 255, 255, 0.09);\n    border-color: var(--el-pri);\n    transform: translateY(0);\n    box-shadow: 0 0 20px var(--el-glow), inset 0 0 12px var(--el-glow-soft);\n  }\n\n  /* 07 \u00b7 Command Input -> Unified Obsidian Command Bar */\n  .ki input {\n    font-size: 15.5px;\n    font-weight: 700;\n    padding: 14px 18px;\n    border: 2px solid var(--shell-border);\n    border-radius: 15px;\n    background: var(--shell-bg);\n    color: #f4f7ff;\n    box-shadow: var(--shell-spec);\n    caret-color: var(--el-pri);\n  }\n  .ki input::placeholder { color: rgba(186, 198, 232, 0.56); opacity: 1; }\n  .ki input:focus,\n  .ac-body.dark .ki input:focus {\n    outline: none;\n    border-color: var(--el-pri);\n    box-shadow: 0 0 24px var(--el-glow), inset 0 0 14px var(--el-glow-soft), var(--shell-spec);\n  }\n\n  /* 08 \u00b7 Radio Group -> Unified Obsidian Lock-On Option Pills */\n  .radio-wrap {\n    width: min(350px, 88vw);\n    padding: 16px 12px 16px 46px;\n  }\n  .radio { gap: 10px; }\n  .radio label {\n    padding: 10px 16px;\n    border-radius: 14px;\n    background: var(--shell-bg);\n    border: 2px solid var(--shell-border);\n    box-shadow: var(--shell-spec);\n    color: rgba(232, 238, 255, 0.85);\n    font-size: 15.5px;\n    font-weight: 800;\n    transition: border-color 160ms ease, box-shadow 160ms ease, color 160ms ease, transform 120ms ease;\n  }\n  .radio label.lit {\n    border-color: var(--el-pri);\n    color: #ffffff;\n    box-shadow: 0 0 20px var(--el-glow-soft), var(--shell-spec);\n  }\n  .radio .dot {\n    width: 24px;\n    height: 24px;\n    border: 2px solid rgba(186, 204, 245, 0.42);\n    background: rgba(12, 16, 30, 0.85);\n    box-shadow: none;\n  }\n  .radio label.lit .dot {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 12px var(--el-glow);\n  }\n  .radio .dot::after,\n  .radio label[data-el=\"Volt\"] .dot::after,\n  .radio label[data-el=\"Gale\"] .dot::after {\n    inset: 4px;\n    background: var(--el-pri);\n    box-shadow: 0 0 10px var(--el-glow);\n  }\n\n  /* 09 \u00b7 Singularity Hold -> Unified Obsidian Pill (zero offset shadow, element rim!) */\n  .seal-btn {\n    border: 2px solid var(--shell-border);\n    background: var(--shell-bg);\n    box-shadow: var(--shell-spec);\n  }\n  .seal-btn .seal-fill {\n    background: var(--el-grad);\n    opacity: 0.42;\n    box-shadow: 0 0 16px var(--el-glow);\n  }\n  .seal-btn.charging,\n  .seal-btn.imploding,\n  .seal-btn.done {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 28px var(--el-glow), var(--shell-spec);\n    transform: translateY(-2px);\n  }\n  .seal-btn.done .en {\n    color: var(--el-hot);\n    text-shadow: 0 0 12px var(--el-glow);\n  }\n\n  /* 10 \u00b7 Cut-In Alert -> Unified Obsidian Glass Stage & Toast */\n  .nm {\n    border: 1.5px solid var(--line);\n    border-radius: 18px;\n    background: rgba(14, 18, 34, 0.04);\n    box-shadow: none;\n  }\n  .ac-body.dark .nm {\n    background: rgba(16, 20, 38, 0.42);\n    border-color: rgba(255, 255, 255, 0.10);\n  }\n  .nm .cutin {\n    background: var(--el-grad);\n    border-top-color: #ffffff;\n    border-bottom-color: var(--el-sec);\n    box-shadow: 0 0 28px var(--el-glow);\n  }\n  .nm .toast {\n    background: var(--shell-bg);\n    border: 2px solid var(--el-pri);\n    border-radius: 16px;\n    box-shadow: 0 0 24px var(--el-glow), var(--shell-spec);\n  }\n  .nm .toast .ico {\n    background: var(--el-grad);\n    border: 1.5px solid rgba(255, 255, 255, 0.45);\n    box-shadow: 0 0 14px var(--el-glow);\n  }\n  .nm .toast b {\n    font-style: normal;\n    transform: none;\n    text-shadow: 0 0 12px var(--el-glow);\n  }\n  .nm .toast .x:hover { background: var(--el-pri); }\n  .nm-send {\n    border: 1.5px solid var(--shell-border);\n    border-radius: 999px;\n    background: var(--shell-bg);\n    color: #f4f7ff;\n    padding: 8px 18px;\n    font-size: 12.5px;\n    letter-spacing: 0.06em;\n    text-transform: uppercase;\n    box-shadow: var(--shell-spec);\n  }\n  .nm-send:hover {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 16px var(--el-glow-soft), var(--shell-spec);\n    transform: translateY(-1px);\n  }\n\n  /* 11 \u00b7 Dropzone -> Dynamic Global Element Bindings */\n  .drop-zone {\n    background: var(--shell-bg);\n    border-color: var(--shell-border);\n    box-shadow: var(--shell-spec);\n  }\n  .drop-zone::before { border-color: var(--el-glow-soft); }\n  .drop-zone svg { stroke: var(--el-tint); }\n  .drop-zone:hover,\n  .drop-zone.hover {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 26px var(--el-glow), inset 0 0 20px var(--el-glow-soft);\n  }\n  .drop-zone.hover::before { border-color: var(--el-pri); }\n  .drop-zone.locking {\n    border-color: var(--el-sec);\n    box-shadow: 0 0 38px var(--el-glow), inset 0 0 30px var(--el-glow-soft);\n  }\n  .drop-file {\n    background: var(--shell-bg);\n    border-color: var(--el-pri);\n    box-shadow: 0 0 18px var(--el-glow-soft), var(--shell-spec);\n  }\n  .drop-file .df-ico { stroke: var(--el-tint); }\n  .drop-file .df-hint { color: var(--el-tint); }\n  .drop-file.dragging {\n    border-color: var(--el-sec);\n    box-shadow: 0 0 30px var(--el-glow), inset 0 0 14px var(--el-glow-soft);\n  }\n  .drop-file.dissolving {\n    background: var(--el-grad);\n    box-shadow: 0 0 42px var(--el-glow), inset 0 0 22px rgba(255, 255, 255, 0.85);\n  }\n  .drop-verified {\n    background: var(--shell-bg);\n    border-color: var(--el-pri);\n    box-shadow: 0 0 24px var(--el-glow), var(--shell-spec);\n  }\n  .drop-verified .dv-crest {\n    filter: drop-shadow(0 0 8px var(--el-glow));\n  }\n\n  /* 12 \u00b7 Copy Bar -> Dynamic Global Element Bindings */\n  .copy-bar {\n    background: var(--shell-bg);\n    border-color: var(--shell-border);\n    box-shadow: var(--shell-spec);\n  }\n  .copy-code .cc-cmd { color: var(--el-tint); }\n  .copy-bar.stance {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 24px var(--el-glow), inset 0 0 16px var(--el-glow-soft);\n  }\n  .copy-bar.cleaving {\n    border-color: var(--el-sec);\n    box-shadow: 0 0 34px var(--el-glow);\n  }\n  .copy-bar.copied {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 18px var(--el-glow-soft), var(--shell-spec);\n  }\n  .copy-btn:hover,\n  .copy-bar.stance .copy-btn {\n    border-color: var(--el-pri);\n    box-shadow: 0 0 18px var(--el-glow), inset 0 0 12px var(--el-glow-soft);\n  }\n  .copy-btn.copied {\n    border-color: var(--el-sec);\n    background: var(--el-pill-bg);\n    color: var(--el-pill-fg);\n    box-shadow: 0 0 22px var(--el-glow);\n  }\n  .ac-body.dark .copy-btn.copied {\n    border-color: var(--el-sec);\n    background: var(--el-pill-bg-dark);\n    color: #ffffff;\n    box-shadow: 0 0 24px var(--el-glow), inset 0 0 12px var(--el-glow-soft);\n  }\n\n  /* =====================================================================\n     UPGRADE 04 \u00b7 UNIFIED WEBGL2 FIELD + REFRACTIVE SMOKED OBSIDIAN GLASS\n     ===================================================================== */\n  .ac-body.dark {\n    --shell-bg: linear-gradient(155deg, rgba(20, 26, 52, 0.68) 0%, rgba(10, 13, 28, 0.78) 100%);\n    --shell-border: rgba(186, 206, 255, 0.30);\n    --shell-spec: inset 0 1px 0 rgba(242, 248, 255, 0.24), inset 0 -1px 0 rgba(255, 255, 255, 0.06), inset 0 -4px 14px rgba(0, 0, 0, 0.52);\n  }\n  .unleash,\n  .clash .rail,\n  .meter .pill,\n  .parry-row,\n  .tp,\n  .tabs,\n  .ki input,\n  .radio label,\n  .seal-btn,\n  .nm .toast,\n  .drop-zone,\n  .drop-verified,\n  .copy-bar {\n    backdrop-filter: blur(14px) saturate(1.45);\n    -webkit-backdrop-filter: blur(14px) saturate(1.45);\n  }\n  .ac-body.dark .meter .pill {\n    background: var(--shell-bg);\n    border-color: var(--shell-border);\n    box-shadow: var(--shell-spec), 0 0 22px var(--el-glow-soft);\n  }\n  .meter .fill,\n  .meter.l2 .fill,\n  .meter.l3 .fill {\n    background:\n      linear-gradient(108deg, transparent 0 32%, rgba(255, 255, 255, 0.72) 46%, rgba(255, 255, 255, 0) 58%) 0 0 / 128px 100% repeat-x,\n      var(--el-grad);\n    box-shadow: inset 0 2px 0 rgba(255, 255, 255, 0.36), 0 0 20px var(--el-glow);\n  }\n  .meter .lv {\n    color: var(--el-hot);\n    text-shadow: 0 2px 0 var(--shadow-ink), 0 0 18px var(--el-glow);\n  }\n  .meter .num {\n    mix-blend-mode: normal;\n    font-family: var(--font-anime);\n    color: #ffffff;\n    text-shadow: var(--ink-stroke-sm), 0 0 8px rgba(0, 0, 0, 0.65);\n  }\n  .tabs-wrap [role=\"tabpanel\"] {\n    position: relative;\n    z-index: 4;\n    margin-top: 26px;\n  }\n\n  /* =====================================================================\n     ANIME-EXPRESSIVE KINETIC BLADE SHAPES & DISPLAY TYPOGRAPHY\n     Angled fighting-game blade geometry\n     + heavy italic outlined arcade lettering fused with Obsidian Glass!\n     ===================================================================== */\n  .ac-body {\n    --font-anime: \"Noto Sans CJK JP Black\", \"Noto Sans JP\", \"Arial Black\", \"Impact\", ui-sans-serif, system-ui, sans-serif;\n    --ink-stroke: -1.5px -1.5px 0 #090612, 1.5px -1.5px 0 #090612, -1.5px 1.5px 0 #090612, 2px 2.5px 0 #090612;\n    --ink-stroke-sm: -1px -1px 0 #090612, 1px -1px 0 #090612, -1px 1px 0 #090612, 1.5px 1.8px 0 #090612;\n  }\n\n  /* 01 \u00b7 UNLEASH \u2014 Sculpted Kinetic Katana-Bevel Super Trigger */\n  .unleash {\n    font-family: var(--font-anime);\n    font-size: 22px;\n    font-weight: 900;\n    font-style: italic;\n    letter-spacing: 0.09em;\n    padding: 13px 46px 13px 40px;\n    border-radius: 5px 22px 5px 22px;\n    transform: skewX(-10deg);\n    text-shadow: var(--ink-stroke), 0 0 14px var(--el-glow);\n    box-shadow: 0 0 26px var(--el-glow), inset 0 1px 0 rgba(255, 255, 255, 0.34), inset 0 -4px 14px rgba(0, 0, 0, 0.62);\n  }\n  .unleash::before {\n    content: \"\";\n    position: absolute;\n    left: 7px;\n    top: 7px;\n    bottom: 7px;\n    width: 4.5px;\n    border-radius: 2px;\n    background: var(--el-grad);\n    box-shadow: 0 0 12px var(--el-glow), 0 0 4px #ffffff;\n    pointer-events: none;\n  }\n  .unleash:hover {\n    transform: skewX(-12deg) translateY(-2px) scale(1.03);\n    border-color: var(--el-sec);\n    box-shadow: 0 0 34px var(--el-glow), inset 0 0 18px var(--el-glow-soft);\n  }\n  .unleash.down {\n    transform: skewX(-14deg) translateY(2px) scale(0.96, 0.92);\n    box-shadow: 0 0 42px var(--el-glow), inset 0 0 24px var(--el-glow-soft);\n  }\n  .unleash.rebound {\n    transform: skewX(-7deg) translateY(-4px) scale(1.04, 1.07);\n  }\n\n  /* 02 \u00b7 Beam Clash Rail \u2014 Recessed Slim Track so Pointed Power Beams Never Show Cropped Bar Behind */\n  .clash .rail {\n    left: 38px;\n    right: 38px;\n    top: 107px;\n    height: 10px;\n    border: 1px solid rgba(154, 178, 236, 0.16);\n    background: rgba(10, 14, 28, 0.34);\n    box-shadow: none;\n    opacity: 0.45;\n    transition: opacity 180ms ease;\n  }\n  .clash.ovp-cyan .rail,\n  .clash.ovp-red .rail,\n  .clash.brk-cyan .rail,\n  .clash.brk-red .rail {\n    opacity: 0;\n    border-color: transparent;\n    box-shadow: none;\n    animation: none;\n  }\n\n  /* 02 \u00b7 Beam Clash Badge \u2014 Kinetic Chamfered Arcade Readout */\n  .clash .val {\n    font-family: var(--font-anime);\n    font-size: 16px;\n    font-weight: 900;\n    font-style: italic;\n    letter-spacing: 0.05em;\n    padding: 4px 18px 4px 13px;\n    border-radius: 4px 14px 4px 14px;\n    border: 2px solid var(--el-pri);\n    text-shadow: var(--ink-stroke-sm), 0 0 10px var(--el-glow);\n    box-shadow: 0 0 18px var(--el-glow), inset 0 1px 0 rgba(255, 255, 255, 0.28);\n  }\n\n  /* 04 \u00b7 Checkboxes \u2014 Expressive Fighting-Game Combat Badges & Blade Rows */\n  .parry-wrap {\n    width: min(418px, 92vw);\n    padding: 42px 18px 18px;\n  }\n  .parry-row {\n    border-radius: 4px 16px 4px 16px;\n    gap: 12px;\n    padding: 10px 16px 10px 13px;\n    overflow: hidden;\n  }\n  .parry-row::before {\n    content: \"\";\n    position: absolute;\n    left: 0;\n    top: 0;\n    bottom: 0;\n    width: 3.5px;\n    background: var(--el-grad);\n    opacity: 0;\n    transition: opacity 160ms ease;\n    pointer-events: none;\n  }\n  .parry-row.checked::before,\n  .parry-row.crushed::before {\n    opacity: 1;\n    box-shadow: 0 0 10px var(--el-glow);\n  }\n  .parry-row .box {\n    border-radius: 4px 9px 4px 9px;\n    transform: skewX(-6deg);\n  }\n  .parry-row .box.punch {\n    transform: skewX(-10deg) scale(1.28) rotate(-4deg);\n  }\n  .parry-row .word {\n    font-weight: 850;\n    letter-spacing: 0.01em;\n    transition: transform 140ms ease, text-shadow 140ms ease;\n  }\n  .parry-row.checked .word {\n    font-style: italic;\n    text-shadow: 0 1px 0 #090612, 0 0 12px var(--el-glow-soft);\n  }\n\n  /* Expressive Skewed Katana-Slash Combat Callouts: PARRY! / GUARD CRUSH! / 3x CHAIN (balanced italic padding, zero clipping!) */\n  .parry-tag {\n    position: relative;\n    flex: none;\n    overflow: hidden;\n    font-family: var(--font-anime);\n    font-size: 11px;\n    font-weight: 900;\n    font-style: italic;\n    letter-spacing: 0.07em;\n    padding: 4px 16px 4px 13px;\n    border-radius: 3px 11px 3px 11px;\n    border: 2px solid #0b0816;\n    transform: skewX(-12deg) scale(0.75) translateX(8px);\n    text-shadow: var(--ink-stroke-sm);\n    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.45), 0 0 14px var(--el-glow);\n  }\n  .parry-tag::after {\n    content: \"\";\n    position: absolute;\n    top: -4px;\n    bottom: -4px;\n    left: -35%;\n    width: 34%;\n    background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.55), transparent);\n    transform: skewX(-22deg);\n    pointer-events: none;\n  }\n  .parry-tag.show {\n    opacity: 1;\n    transform: skewX(-12deg) scale(1) translateX(0);\n  }\n  .parry-tag.show::after {\n    animation: tag-sheen 620ms ease-out 1;\n  }\n  @keyframes tag-sheen {\n    from { left: -40%; }\n    to   { left: 125%; }\n  }\n  .parry-tag.t-parry {\n    background: var(--el-grad);\n    color: #ffffff;\n    border-color: rgba(255, 255, 255, 0.55);\n    text-shadow: var(--ink-stroke-sm), 0 0 8px var(--el-glow);\n  }\n  .parry-tag.t-crush {\n    background: linear-gradient(125deg, #ffe670 0%, #ff9818 52%, #e8194a 100%);\n    color: #ffffff;\n    border-color: #fff2b2;\n    text-shadow: var(--ink-stroke-sm);\n    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.55), 0 0 16px rgba(255, 168, 34, 0.72);\n  }\n  .parry-tag.t-chain {\n    background: linear-gradient(125deg, #ffffff 0%, var(--el-sec) 52%, var(--el-pri) 100%);\n    color: #ffffff;\n    border-color: #ffffff;\n    text-shadow: var(--ink-stroke-sm), 0 0 10px var(--el-glow);\n    box-shadow: inset 0 1.5px 0 rgba(255, 255, 255, 0.72), 0 0 18px var(--el-glow);\n  }\n\n  /* Expressive Fighting-Game KO Banner: ALL CLEAR \u00b7 3\u00d7 CHAIN (Zero header overlap!) */\n  .all-clear-pill {\n    top: 4px;\n    right: 20px;\n    padding: 5px 19px 5px 15px;\n    border-radius: 3px 13px 3px 13px;\n    font-family: var(--font-anime);\n    font-size: 12.5px;\n    font-weight: 900;\n    font-style: italic;\n    letter-spacing: 0.10em;\n    color: #ffffff;\n    background: linear-gradient(115deg, var(--el-deep) 0%, var(--el-pri) 46%, var(--el-sec) 100%);\n    border: 2px solid #ffffff;\n    text-shadow: var(--ink-stroke-sm), 0 0 10px var(--el-glow);\n    box-shadow: inset 0 2px 0 rgba(255, 255, 255, 0.50), 0 0 22px var(--el-glow), 0 0 8px rgba(255, 255, 255, 0.45);\n    transform: skewX(-13deg) scale(0.65) rotate(-2deg);\n  }\n  .all-clear-pill::before {\n    content: \"\u25b8 \";\n    color: var(--el-hot);\n  }\n  .all-clear-pill::after {\n    content: \" \u25c2\";\n    color: var(--el-hot);\n  }\n  .all-clear-pill.show {\n    opacity: 1;\n    transform: skewX(-13deg) scale(1) rotate(-2deg);\n  }\n\n  /* 06 \u00b7 Stance Tabs \u2014 Chamfered Kinetic Stance Blade Rail */\n  .tabs {\n    border-radius: 6px 18px 6px 18px;\n    transform: skewX(-5deg);\n  }\n  .tabs button {\n    font-family: var(--font-anime);\n    font-size: 13.5px;\n    font-weight: 900;\n    font-style: italic;\n    letter-spacing: 0.08em;\n    border-radius: 4px 12px 4px 12px;\n  }\n  .tabs button[aria-selected=\"true\"],\n  .ac-body.dark .tabs button[aria-selected=\"true\"],\n  .tabs button[data-stance=\"volt\"][aria-selected=\"true\"],\n  .tabs button[data-stance=\"void\"][aria-selected=\"true\"] {\n    text-shadow: var(--ink-stroke-sm), 0 0 12px var(--el-glow);\n  }\n\n  /* 08 \u00b7 Lock-On Radio \u2014 Chamfered Kinetic Option Blades */\n  .radio label {\n    border-radius: 4px 16px 4px 16px;\n    font-family: var(--font-anime);\n    font-style: italic;\n    font-weight: 900;\n    letter-spacing: 0.04em;\n  }\n  .radio label.lit {\n    transform: skewX(-4deg) translateX(3px);\n    text-shadow: var(--ink-stroke-sm), 0 0 10px var(--el-glow);\n  }\n\n  /* 09 \u00b7 Singularity Hold \u2014 Kinetic Katana Trigger */\n  .seal-btn {\n    border-radius: 6px 22px 6px 22px;\n    transform: skewX(-7deg);\n  }\n  .seal-btn .en {\n    font-family: var(--font-anime);\n    font-style: italic;\n    font-weight: 900;\n    letter-spacing: 0.08em;\n    text-shadow: var(--ink-stroke-sm), 0 0 10px var(--el-glow);\n  }\n  .seal-btn.charging,\n  .seal-btn.imploding,\n  .seal-btn.done {\n    transform: skewX(-10deg) translateY(-2px);\n  }\n\n  /* 10 \u00b7 Cut-In Trigger & 12 \u00b7 Copy Button + Header CTA \u2014 Matching Blade Geometry & Optical Italic Spacing */\n  .nm-send {\n    font-family: var(--font-anime);\n    font-style: italic;\n    font-weight: 900;\n    letter-spacing: 0.07em;\n    padding-left: 16px;\n    padding-right: 20px;\n    border-radius: 4px 14px 4px 14px;\n    transform: skewX(-9deg);\n    text-shadow: var(--ink-stroke-sm);\n  }\n  .nm-send:hover {\n    transform: skewX(-11deg) translateY(-1px);\n  }\n  .copy-btn {\n    font-family: var(--font-anime);\n    font-style: italic;\n    font-weight: 900;\n    letter-spacing: 0.09em;\n    padding-left: 15px;\n    padding-right: 19px;\n    border-radius: 4px 12px 4px 12px;\n    transform: skewX(-9deg);\n    text-shadow: var(--ink-stroke-sm);\n  }\n  .copy-btn:hover {\n    transform: skewX(-11deg) translateY(-1px);\n  }\n  .copy-btn.copied {\n    color: #ffffff;\n    background: var(--el-grad);\n    border-color: #ffffff;\n    text-shadow: var(--ink-stroke-sm), 0 0 10px var(--el-glow);\n  }\n\n  /* =====================================================================\n     AAA WOW-FACTOR UPGRADE SUITE:\n     1) Localized 125ms Chromatic Aberration Impact Recoil (.rgb-hit)\n     2) Pointer-Tracked 3D Obsidian Glass Parallax & Live Specular Spotlight\n     3) Control 06 Sliding Blade Indicator & flash-step Ghost Afterimages\n     4) Control 07 Fighting-Game Typing Combo Counter (.ki-combo)\n     5) Control 10 Glowing 14-deg Katana Bisect Seam (.bisect-seam)\n     ===================================================================== */\n  @keyframes sakuga-rgb-hit {\n    0%   { filter: drop-shadow(-3.4px 0 0 rgba(255, 34, 96, 0.94)) drop-shadow(3.4px 0 0 rgba(46, 240, 255, 0.94)) brightness(1.20); }\n    38%  { filter: drop-shadow(2.2px -1px 0 rgba(255, 34, 96, 0.75)) drop-shadow(-2.2px 1px 0 rgba(46, 240, 255, 0.75)) brightness(1.08); }\n    72%  { filter: drop-shadow(-1.1px 0 0 rgba(255, 34, 96, 0.42)) drop-shadow(1.1px 0 0 rgba(46, 240, 255, 0.42)); }\n    100% { filter: none; }\n  }\n  .rgb-hit {\n    animation: sakuga-rgb-hit 130ms steps(3, end) 1;\n  }\n  .cell {\n    transform-style: preserve-3d;\n    transform: rotateX(var(--rx, 0deg)) rotateY(var(--ry, 0deg));\n    transition: transform 240ms cubic-bezier(0.2, 0.85, 0.3, 1), border-color 180ms ease, box-shadow 220ms ease;\n    will-change: transform;\n  }\n  .cell::after {\n    content: \"\";\n    position: absolute;\n    inset: 0;\n    border-radius: inherit;\n    pointer-events: none;\n    z-index: 1;\n    opacity: var(--glint, 0);\n    background: radial-gradient(\n      290px circle at var(--mx, 50%) var(--my, 50%),\n      rgba(255, 255, 255, 0.14) 0%,\n      var(--el-glow-soft) 28%,\n      transparent 66%\n    );\n    transition: opacity 220ms ease;\n  }\n  .ac-body:not(.dark) .cell::after {\n    background: radial-gradient(\n      270px circle at var(--mx, 50%) var(--my, 50%),\n      rgba(255, 255, 255, 0.52) 0%,\n      var(--el-glow-soft) 26%,\n      transparent 64%\n    );\n  }\n  .cell > * {\n    position: relative;\n    z-index: 2;\n  }\n\n  /* 06 \u00b7 Stance Tabs \u2014 Sliding Glowing Blade Slider & Chromatic Afterimages */\n  .tabs {\n    position: relative;\n    overflow: visible;\n  }\n  .tabs .tab-slider {\n    position: absolute;\n    top: 4px;\n    bottom: 4px;\n    left: 4px;\n    width: 96px;\n    z-index: 1;\n    border-radius: 4px 12px 4px 12px;\n    background: var(--el-grad);\n    border: 1.5px solid rgba(255, 255, 255, 0.72);\n    box-shadow: 0 0 22px var(--el-glow), inset 0 1.5px 0 rgba(255, 255, 255, 0.55);\n    pointer-events: none;\n    transition:\n      left 240ms cubic-bezier(0.18, 1.48, 0.34, 1),\n      width 240ms cubic-bezier(0.18, 1.48, 0.34, 1),\n      box-shadow 180ms ease;\n  }\n  .tabs .tab-ghost {\n    position: absolute;\n    top: 4px;\n    bottom: 4px;\n    z-index: 0;\n    border-radius: 4px 12px 4px 12px;\n    pointer-events: none;\n    mix-blend-mode: screen;\n  }\n  .tabs button {\n    position: relative;\n    z-index: 3;\n    background: transparent !important;\n    border-color: transparent !important;\n    box-shadow: none !important;\n  }\n  .tabs button[aria-selected=\"true\"],\n  .ac-body.dark .tabs button[aria-selected=\"true\"],\n  .tabs button[data-stance=\"volt\"][aria-selected=\"true\"],\n  .tabs button[data-stance=\"void\"][aria-selected=\"true\"] {\n    background: transparent !important;\n    color: #ffffff !important;\n    transform: translateY(-1px);\n    box-shadow: none !important;\n    text-shadow: var(--ink-stroke-sm), 0 0 14px var(--el-glow);\n  }\n\n  /* 07 \u00b7 Command Input \u2014 Slanted Arcade Fighting-Game Typing Combo Counter */\n  .ki-combo {\n    position: absolute;\n    top: -4px;\n    right: 16px;\n    z-index: 10;\n    display: flex;\n    align-items: baseline;\n    gap: 5px;\n    padding: 4px 17px 4px 12px;\n    border-radius: 3px 12px 3px 12px;\n    background: linear-gradient(125deg, rgba(16, 14, 34, 0.90) 0%, var(--el-deep) 65%, var(--el-pri) 100%);\n    border: 2px solid rgba(255, 255, 255, 0.72);\n    box-shadow: 0 0 20px var(--el-glow), inset 0 1px 0 rgba(255, 255, 255, 0.45);\n    transform: skewX(-13deg) scale(0.55) translateY(8px);\n    opacity: 0;\n    pointer-events: none;\n    transition: opacity 150ms ease, transform 180ms cubic-bezier(0.2, 1.85, 0.35, 1), box-shadow 180ms ease;\n  }\n  .ki-combo.show {\n    opacity: 1;\n    transform: skewX(-13deg) scale(1) translateY(0);\n  }\n  .ki-combo.pop {\n    transform: skewX(-16deg) scale(1.22, 0.90) translateY(-3px);\n    box-shadow: 0 0 32px var(--el-glow), 0 0 12px #ffffff;\n  }\n  .ki-combo.finisher {\n    background: linear-gradient(120deg, #ffffff 0%, var(--el-hot) 28%, var(--el-sec) 72%, var(--el-pri) 100%);\n    border-color: #ffffff;\n    box-shadow: 0 0 36px var(--el-glow), 0 0 18px #ffffff;\n  }\n  .ki-combo .kc-lbl {\n    font-family: var(--font-anime);\n    font-style: italic;\n    font-size: 10px;\n    font-weight: 900;\n    letter-spacing: 0.12em;\n    color: var(--el-hot);\n    text-shadow: var(--ink-stroke-sm);\n  }\n  .ki-combo .kc-num {\n    font-family: var(--font-anime);\n    font-style: italic;\n    font-size: 24px;\n    line-height: 1;\n    font-weight: 900;\n    color: #ffffff;\n    text-shadow: var(--ink-stroke), 0 0 14px var(--el-glow);\n  }\n  .ki-combo .kc-hits {\n    font-family: var(--font-anime);\n    font-style: italic;\n    font-size: 11px;\n    font-weight: 900;\n    letter-spacing: 0.08em;\n    color: #ffffff;\n    text-shadow: var(--ink-stroke-sm);\n  }\n\n  /* 10 \u00b7 Cut-In Alert \u2014 Molten 14-deg Diagonal Katana Bisect Seam Flash */\n  .nm .bisect-seam {\n    position: absolute;\n    left: -14%;\n    right: -14%;\n    top: 50%;\n    height: 5px;\n    z-index: 12;\n    pointer-events: none;\n    border-radius: 999px;\n    background: linear-gradient(90deg, transparent 0%, var(--el-pri) 12%, #ffffff 48%, var(--el-sec) 86%, transparent 100%);\n    box-shadow: 0 0 16px #ffffff, 0 0 30px var(--el-glow), 0 0 48px var(--el-pri);\n    transform: translateY(-50%) rotate(-10.5deg) scaleX(0);\n    opacity: 0;\n  }\n  .nm .toast.half {\n    box-shadow: 0 0 22px var(--el-glow), inset 0 1px 0 rgba(255, 255, 255, 0.36);\n  }\n\n/* \u2500\u2500 drop-in overrides: a control is just its stage, no gallery card \u2500\u2500 */\n.ac-body .cell { padding: 0; min-height: 0; transform: none; will-change: auto; }\n.ac-body .cell::after { display: none; }\n.ac-body .cell-head { display: none; }\n.ac-body .line { display: none; }\n:host([status]) .ac-body .line { display: block; }\n\n/* demo-only parts: the gallery's preset buttons, and the dropzone's pretend file */\n:host(:not([demo])) .ac-body :is(.meter-chips, .clash-chips, .seal-chips, .tp-chips, .parry-chips, .drop-chips, .copy-chips) { display: none !important; }\n:host(:not([demo])) .ac-body .drop-file { visibility: hidden; pointer-events: none; }\n:host(:not([demo])) .ac-body .nm-send { display: none; }\n\n/* Hidden option cleanup for partial radio/tab option sets */\n.radio label[hidden],\n.tabs button[hidden] { display: none !important; }\n\n/* compact drop-in mode for embedded studio toolbars & rows */\n:host([compact]) .ac-body .cell {\n  background: transparent !important;\n  border: 0 !important;\n  box-shadow: none !important;\n  border-radius: 0 !important;\n  padding: 0 !important;\n  min-height: 0 !important;\n}\n:host([compact]) .ac-body .stage {\n  min-height: 0 !important;\n  padding: 0 !important;\n  place-items: stretch;\n}\n:host([compact]) .ac-body .line,\n:host([compact]) .ac-body .tabpanel { display: none !important; }\n\n/* 01 \u00b7 Button */\n:host([compact]) .ac-body .unleash {\n  font-size: 13px;\n  letter-spacing: 0.06em;\n  padding: 9px 18px;\n  min-height: 38px;\n  width: 100%;\n  border-width: 2px;\n  box-shadow: 0 0 16px var(--el-glow-soft), var(--shell-spec);\n}\n\n/* 02 \u00b7 Slider (200px -> 46px inline toolbar slider) */\n:host([compact]) .ac-body .clash-wrap { width: 100%; min-width: 196px; max-width: 240px; }\n:host([compact]) .ac-body .clash { height: 46px; }\n:host([compact]) .ac-body .clash .rail { left: 8px; right: 8px; top: 22px; height: 14px; border-width: 2px; }\n:host([compact]) .ac-body .clash .thumb { top: 16px; width: 12px; height: 26px; margin-left: -6px; border-width: 2px; border-radius: 6px; }\n:host([compact]) .ac-body .clash .val { top: 0; font-size: 10.5px; padding: 1px 7px; border-width: 1.5px; }\n:host([compact]) .ac-body .clash input[type=\"range\"] { top: 10px; height: 32px; }\n\n/* 03 \u00b7 Super Meter (224px -> 66px) */\n:host([compact]) .ac-body .meter-wrap { width: 100%; max-width: 100%; }\n:host([compact]) .ac-body .meter { height: 66px; }\n:host([compact]) .ac-body .meter .lv { top: 4px; left: 4px; font-size: 14px; -webkit-text-stroke: 2.5px var(--bg); }\n:host([compact]) .ac-body .meter.l1 .lv,\n:host([compact]) .ac-body .meter.l2 .lv,\n:host([compact]) .ac-body .meter.l3 .lv { font-size: 15px; }\n:host([compact]) .ac-body .meter .pill { top: 30px; height: 24px; border-radius: 12px; border-width: 2px; }\n:host([compact]) .ac-body .meter.has-dragon .pill { right: 64px; }\n:host([compact]) .ac-body .meter.is-progress-mode { cursor: default; }\n:host([compact]) .ac-body .meter.is-progress-mode .lv,\n:host([compact]) .ac-body .meter.is-progress-mode.l1 .lv,\n:host([compact]) .ac-body .meter.is-progress-mode.l2 .lv,\n:host([compact]) .ac-body .meter.is-progress-mode.l3 .lv {\n  top: 2px;\n  left: 4px;\n  right: 4px;\n  max-width: calc(100% - 12px);\n  font-style: normal;\n  font-size: 13.5px;\n  letter-spacing: 0.04em;\n  text-transform: uppercase;\n  white-space: nowrap;\n  overflow: hidden;\n  text-overflow: ellipsis;\n  color: #f6fbff;\n  -webkit-text-stroke: 2px var(--bg);\n  text-shadow: 0 1px 8px rgba(0, 0, 0, 0.9), 0 0 14px var(--el-glow-soft);\n}\n:host([compact]) .ac-body .meter.is-progress-mode .num {\n  font-family: inherit;\n  font-style: normal;\n  font-size: 10.5px;\n  font-weight: 750;\n  letter-spacing: 0.02em;\n  mix-blend-mode: normal;\n  color: #f8fafc;\n  white-space: nowrap;\n  max-width: 31%;\n  overflow: hidden;\n  text-overflow: ellipsis;\n  text-shadow: 0 1px 3px rgba(0, 0, 0, 0.92);\n  pointer-events: none;\n}\n\n/* 04 \u00b7 Parry Checkboxes (248px -> ~136px) */\n:host([compact]) .ac-body .parry-wrap { width: 100%; max-width: 100%; padding: 4px 0; }\n:host([compact]) .ac-body .parry-list { gap: 6px; }\n:host([compact]) .ac-body .parry-row { padding: 8px 12px; gap: 10px; border-radius: 11px; border-width: 1.5px; }\n:host([compact]) .ac-body .parry-row .box { width: 22px; height: 22px; border-radius: 6px; border-width: 2px; }\n:host([compact]) .ac-body .parry-row .box svg { left: -5px; top: -9px; width: 32px; height: 32px; }\n:host([compact]) .ac-body .parry-row .word { font-size: 13px; white-space: normal; }\n:host([compact]) .ac-body .all-clear-pill { top: -8px; right: 8px; font-size: 9.5px; padding: 3px 9px; }\n\n/* 05 \u00b7 Toggle Switch (225px -> 48px horizontal labeled pill card) */\n:host([compact]) .ac-body .tp-wrap { width: 100%; max-width: 100%; padding: 0; }\n:host([compact]) .ac-body .tp-row {\n  flex-direction: row-reverse;\n  justify-content: space-between;\n  width: 100%;\n  gap: 10px;\n  padding: 8px 12px;\n  border-radius: 12px;\n  background: rgba(14, 18, 36, 0.82);\n  border: 1px solid rgba(186, 206, 255, 0.18);\n}\n:host([compact]) .ac-body .tp-cap {\n  font-size: 12px;\n  font-weight: 700;\n  letter-spacing: 0.01em;\n  text-transform: none;\n  opacity: 0.94 !important;\n  color: #e6ecff !important;\n  text-align: left;\n}\n:host([compact]) .ac-body .tp { width: 58px; height: 30px; flex: none; border-width: 2px; }\n:host([compact]) .ac-body .tp-on-txt { left: 8px; font-size: 10px; letter-spacing: 0.04em; }\n:host([compact]) .ac-body .tp .k,\n:host([compact]) .ac-body .tp .ghost { top: 3px; width: 20px; height: 20px; border-width: 2px; }\n:host([compact]) .ac-body .tp .k { left: 4px; }\n:host([compact]) .ac-body .tp[aria-checked=\"true\"] .k { left: 30px; }\n\n/* 06 \u00b7 Tabs (116px -> ~56px) */\n:host([compact]) .ac-body .tabs-wrap { width: 100%; min-width: 0; padding: 10px 0 4px; }\n:host([compact]) .ac-body .tabs { width: 100%; display: flex; }\n:host([compact]) .ac-body .tabs button { flex: 1; min-width: 0; font-size: 13.5px; padding: 9px 14px; white-space: nowrap; }\n\n/* 07 \u00b7 Text Input (44px compact single-line) */\n:host([compact]) .ac-body .ki { width: 100%; max-width: 100%; padding: 0; }\n:host([compact]) .ac-body .ki input { height: 44px; box-sizing: border-box; font-size: 13.5px; font-weight: 600; padding: 0 14px; border-width: 2px; border-radius: 10px; box-shadow: 0 2.5px 0 var(--shadow-ink); }\n\n/* 08 \u00b7 Radio Group (44px horizontal 2-col, single-line) */\n:host([compact]) .ac-body .radio-wrap { width: 100%; max-width: 100%; padding: 0; }\n:host([compact]) .ac-body .radio { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }\n:host([compact]) .ac-body .radio label { height: 44px; min-height: 44px; box-sizing: border-box; font-size: 12px; font-style: normal; font-weight: 800; padding: 0 10px; gap: 7px; border-radius: 10px; white-space: nowrap; }\n:host([compact]) .ac-body .radio .dot { width: 16px; height: 16px; border-width: 2px; }\n:host([compact]) .ac-body .radio .dot::after { inset: 2.5px; }\n\n/* 09 \u00b7 Hold to Confirm (320px -> 42px inline button) */\n:host([compact]) .ac-body .seal-wrap { width: auto; min-width: 148px; }\n:host([compact]) .ac-body .seal { height: 40px; width: auto; }\n:host([compact]) .ac-body .seal-btn { width: auto; min-width: 148px; height: 36px; padding: 0 16px; margin-top: 0; font-size: 12px; border-width: 2px; }\n\n/* 10 \u00b7 Cut-In Toast (borderless floating toast) */\n:host([compact]) .ac-body .nm-outer { width: 100%; max-width: 100%; }\n:host([compact]) .ac-body .nm { height: 108px; border: 0 !important; background: transparent !important; box-shadow: none !important; overflow: visible; }\n:host([compact]) .ac-body .nm .dim { display: none; }\n:host([compact]) .ac-body .nm .cutin { top: 18%; height: 50px; }\n:host([compact]) .ac-body .nm .toast-slot { left: 4px; right: 4px; top: 16px; }\n:host([compact]) .ac-body .nm .toast { padding: 10px 36px 10px 12px; border-width: 2px; border-radius: 12px; }\n:host([compact]) .ac-body .nm .toast b { font-size: 13px; }\n:host([compact]) .ac-body .nm .toast .msg { font-size: 12.5px; }\n\n/* 11 \u00b7 Dropzone (full-width ~108px elemental alchemy banner) */\n:host([compact]) .ac-body .drop-wrap { width: 100%; max-width: 100%; padding: 6px 0; }\n:host([compact]) .ac-body .drop-stage { width: 100%; height: 100px; }\n:host([compact]) .ac-body .drop-zone {\n  width: 100%;\n  height: 92px;\n  border-radius: 14px;\n  gap: 6px;\n  border: 1.5px dashed color-mix(in srgb, var(--el-pri) 58%, rgba(186, 206, 255, 0.35));\n  background: radial-gradient(circle at 50% 0%, var(--el-glow-soft), transparent 68%), linear-gradient(160deg, rgba(16, 20, 42, 0.92), rgba(9, 11, 24, 0.94));\n  box-shadow: 0 0 20px var(--el-glow-soft), inset 0 0 24px color-mix(in srgb, var(--el-pri) 10%, transparent);\n  transition: border-color 0.2s ease, box-shadow 0.22s ease, transform 0.18s ease;\n}\n:host([compact]) .ac-body .drop-zone::before {\n  inset: 6px;\n  border-color: color-mix(in srgb, var(--el-pri) 36%, transparent);\n}\n:host([compact]) .ac-body .drop-zone svg {\n  filter: drop-shadow(0 0 8px var(--el-glow));\n}\n:host([compact]) .ac-body .drop-zone:hover,\n:host([compact]) .ac-body .drop-zone.hover {\n  transform: scale(1.006);\n  border-style: solid;\n  border-color: var(--el-pri);\n  box-shadow: 0 0 28px var(--el-glow), inset 0 0 26px var(--el-glow-soft);\n}\n:host([compact]) .ac-body .drop-zone:hover::before,\n:host([compact]) .ac-body .drop-zone.hover::before {\n  border-color: var(--el-sec);\n}\n:host([compact]) .ac-body .drop-file,\n:host([compact]) .ac-body .drop-cursor,\n:host([compact]) .ac-body .drop-chips {\n  display: none !important;\n}\n:host([compact]) .ac-body .drop-stage > canvas {\n  opacity: 0;\n  transition: opacity 0.18s ease;\n}\n:host([compact]) .ac-body .drop-stage:has(.drop-zone.hover, .drop-zone.locking, .drop-zone.hidden, .drop-verified.show) > canvas {\n  opacity: 1;\n}\n\n/* 12 \u00b7 Copy Bar (144px -> 54px full-width) */\n:host([compact]) .ac-body .copy-wrap { width: 100%; max-width: 100%; padding: 6px 0; }\n:host([compact]) .ac-body .copy-stage { width: 100%; max-width: 100%; height: 44px; }\n:host([compact]) .ac-body .copy-bar { height: 42px; padding: 0 6px 0 14px; border-radius: 11px; }\n:host([compact]) .ac-body .copy-code { font-size: 12.5px; }\n:host([compact]) .ac-body .copy-btn { height: 30px; min-width: 84px; font-size: 11px; padding: 0 12px; }\n";

})();

// --- engine/aura-gl.js ---
const { AURA_PALETTES, AURA_MODES, AuraLayer, registerAura } = (() => {
// AuraGL: Single shared WebGL2 anime compositing VFX shader engine.
// Sculpted calligraphic fluid-curl Sakuga fire (zero sawtooth spikes, zero noise grit),
// spectral perimeter flames, vertical ki shrouds, real-time dual energy beam clash,
// strictly uncropped arcane vortex seal, and radial finishing-blow ki burst.

const VS = `#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() {
  vUv = aPos * 0.5 + 0.5;
  gl_Position = vec4(aPos, 0.0, 1.0);
}`;

const FS = `#version 300 es
precision highp float;

uniform vec2 uRes;
uniform float uTime;
uniform float uDpr;
uniform float uDark;     // 0.0 = warm paper light, 1.0 = midnight dojo dark
uniform int uMode;       // 0=flameBar, 1=spectralRing, 2=kiAura, 3=beamClash, 4=sealVortex, 5=burstFlare
uniform vec4 uBox;       // cx, cy, hw, hh (CSS px, y-down)
uniform float uRad;      // corner radius (CSS px)
uniform float uLit;      // global visibility 0..1
uniform float uLevel;    // intensity / progress 0..3
uniform float uHeight;   // flame/aura reach (CSS px)
uniform float uSpeed;    // animation speed multiplier
uniform float uParam1;   // mode-specific
uniform float uParam2;   // mode-specific
uniform float uParam3;   // mode-specific
uniform vec3 uOuter;
uniform vec3 uMid;
uniform vec3 uCore;
uniform vec3 uRim;

layout(location = 0) out vec4 outColor;
layout(location = 1) out vec4 outBloom;

// --- Clean isotropic 2D Simplex Noise ---
vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec2 mod289(vec2 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec3 permute(vec3 x) { return mod289(((x * 34.0) + 1.0) * x); }

float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439,
                     -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy));
  vec2 x0 = v - i + dot(i, C.xx);
  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod289(i);
  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
  vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
  m = m * m;
  m = m * m;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
  vec3 g;
  g.x = a0.x * x0.x + h.x * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}

const mat2 ROT = mat2(0.80, 0.60, -0.60, 0.80);

// Smooth 2-octave painterly noise (sculptural anime silhouettes, ZERO pixel grit!)
float fbm2(vec2 p) {
  float f = 0.64 * (snoise(p) * 0.5 + 0.5);
  p = ROT * p * 2.02 + vec2(11.3, 7.1);
  f += 0.36 * (snoise(p) * 0.5 + 0.5);
  return f;
}

// 3-octave fluid noise for internal flow & beam plasma
float fbm3(vec2 p) {
  float f = 0.56 * (snoise(p) * 0.5 + 0.5);
  p = ROT * p * 2.04 + vec2(17.3, 9.2);
  f += 0.29 * (snoise(p) * 0.5 + 0.5);
  p = ROT * p * 2.08 + vec2(5.7, 13.4);
  f += 0.15 * (snoise(p) * 0.5 + 0.5);
  return f;
}

float ridged2(vec2 p) {
  float n1 = 1.0 - abs(snoise(p));
  p = ROT * p * 2.05 + vec2(6.1, 14.3);
  float n2 = 1.0 - abs(snoise(p));
  return 0.68 * n1 * n1 + 0.32 * n2 * n2;
}

float hash21(vec2 p) {
  p = fract(p * vec2(234.34, 435.345));
  p += dot(p, p + 34.23);
  return fract(p.x * p.y);
}

vec2 hash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}

// Fast 2D Voronoi cellular F1 distance (drives Stylized-Sword-Aura & Godot-style cel flame erosion)
float voronoiF1(vec2 x) {
  vec2 n = floor(x);
  vec2 f = fract(x);
  float md = 8.0;
  for (int j = -1; j <= 1; j++) {
    for (int i = -1; i <= 1; i++) {
      vec2 g = vec2(float(i), float(j));
      vec2 o = hash22(n + g);
      vec2 r = g + o - f;
      md = min(md, dot(r, r));
    }
  }
  return sqrt(md);
}

float sdRR(vec2 p, vec2 b, float r) {
  vec2 q = abs(p) - b + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// Unified cel-fire compositing shader language across ALL 12 controls!):
// Razor-sharp 3-band stepped cel tiers + deep shadow-tip curl + bold dark-ink calligraphic outline
// on BOTH Warm Paper and Midnight Dojo + selective optical outer halo strictly outside the ink contour.
vec4 shadeSakuga(float field, float temp, float distFromCore, float glowReach) {
  float aa = 0.032;
  float body = smoothstep(-aa, aa, field);

  // Crisp calligraphic anime dark-ink contour tracing every flame tongue on BOTH Paper & Dark!
  float inkW = mix(0.115, 0.095, uDark);
  float innerBody = smoothstep(inkW - aa, inkW + aa, field);
  vec3 cInk   = mix(uRim * 0.72, uRim * 0.34, uDark);
  vec3 cDeep  = mix(uOuter * 0.62, mix(uRim * 0.85, uOuter * 0.72, 0.5), uDark);
  vec3 cOuter = mix(uOuter * 0.94, uOuter * 1.12, uDark);
  vec3 cHot   = mix(uCore, vec3(1.0, 0.996, 0.98), 0.86);

  // Razor-sharp stepped anime luminance ladder (shadow curl -> primary -> neon mid -> white-hot heart!)
  float bandPri  = smoothstep(0.14, 0.19, temp);
  float bandMid  = smoothstep(0.38, 0.43, temp);
  float bandCore = smoothstep(0.66, 0.71, temp);
  float bandHot  = smoothstep(0.84, 0.88, temp);

  vec3 col = mix(cDeep, cOuter, bandPri);
  col = mix(col, uMid, bandMid);
  col = mix(col, uCore, bandCore);
  col = mix(col, cHot, bandHot);
  col = mix(cInk, col, innerBody);

  // Selective luminous optical bloom strictly behind the crisp dark-ink silhouette
  float outside = max(0.0, -field);
  float haloFall = exp(-outside * mix(6.8, 3.6, uDark)) * (1.0 - smoothstep(0.0, glowReach, distFromCore));
  float haloA = (1.0 - body) * haloFall * mix(0.16, 0.48, uDark);
  vec3 haloCol = mix(uOuter, uMid, 0.52);

  float a = clamp(body + haloA * (1.0 - body), 0.0, 1.0);
  vec3 rgb = (col * body + haloCol * haloA * (1.0 - body)) / max(a, 0.0001);
  return vec4(rgb, a);
}

// =========================================================================
// MODE 0: SCULPTED CALLIGRAPHIC SAKUGA FIRE ON SUPER METER & TOAST
// Escalates dramatically from calm LV.1 edge lick -> LV.2 billowing plumes
// -> LV.3 MAX OVERDRIVE (double-layer overdrive aura shroud, side plasma
// jets, vertical ki wind-streaks, incandescent reactor core, detached wisps).
// =========================================================================
vec4 modeFlameBar(vec2 px, vec2 sizeCss) {
  vec2 rel = px - uBox.xy;
  float d = sdRR(rel, uBox.zw, uRad);
  float dOut = max(0.0, d);

  // Smooth boundary safety margin so flames NEVER crop at the canvas edge
  float mFade = smoothstep(0.0, 38.0, px.x) * smoothstep(sizeCss.x, sizeCss.x - 38.0, px.x)
              * smoothstep(0.0, 48.0, px.y) * smoothstep(sizeCss.y, sizeCss.y - 28.0, px.y);

  // Escalation kicks into overdrive EARLY — starting right at the 2nd notch (LV.2)!
  float od2 = smoothstep(1.35, 2.05, uLevel); // 0 at LV.1, 1.0 at LV.2+
  float od3 = smoothstep(2.25, 3.00, uLevel); // ramps into ULTRA GOD MODE at LV.3!
  float od  = clamp(od2 * 0.52 + od3 * 0.68, 0.0, 1.2);

  float xLeft = uBox.x - uBox.z;
  float xHot = uParam1;
  float sideReachPad = 24.0 + od2 * 44.0 + od3 * 64.0;
  float xMask = smoothstep(xLeft - sideReachPad, xLeft + 2.0, px.x)
              * smoothstep(xHot + sideReachPad, xHot - 4.0, px.x);
  if (xMask < 0.002) return vec4(0.0);

  float above = max(0.0, -rel.y - uBox.w);
  float below = max(0.0, rel.y - uBox.w);
  float topFace = smoothstep(uBox.w * 0.45, -uBox.w * 0.55, rel.y);
  float t = uTime * uSpeed;

  // Fluid S-curve curl warp: strictly capped so flames stay razor-graphic — ZERO woodgrain marbling!
  float hotDist = abs(px.x - xHot);
  float hotBoost = exp(-(hotDist * hotDist) / (1050.0 + uLevel * 380.0)) * (0.45 + 0.25 * uParam3);
  float wind = uParam2 * (0.26 + 0.24 * hotBoost);

  float xNorm = clamp(rel.x / max(uBox.z, 1.0), -1.6, 1.6);
  float fanOut = (od2 * 0.10 + od3 * 0.14) * xNorm * above;

  float curlAmp = min(22.0 + 4.0 * od3, 9.0 + above * 0.16);
  float curlX = snoise(vec2(px.x * 0.016, px.y * 0.011 + t * 1.75)) * curlAmp;
  float curlY = snoise(vec2(px.x * 0.017 + 13.7, px.y * 0.012 + t * 1.55)) * min(9.0, 4.5 + above * 0.05);
  vec2 q = vec2(px.x + curlX - above * wind - fanOut, px.y + curlY);

  // Sculptural rolling flame billows (2-octave smooth noise -> sweeping anime tongues!)
  float macroBillow = fbm2(vec2(q.x * 0.013 - t * 0.48, t * 0.85));
  float lickShape   = fbm2(vec2(q.x * 0.031, q.y * 0.014 + t * 2.35));
  float sharpTip    = pow(clamp(fbm2(vec2(q.x * 0.045 + 4.2, q.y * 0.019 + t * 3.0)), 0.0, 1.0), 1.45);

  float fullBarMix = smoothstep(0.85, 1.55, uLevel);
  float leadFocus = mix(exp(-pow(max(0.0, xHot - px.x) / 105.0, 1.5)), 1.0, fullBarMix);
  float edgeTaper = smoothstep(xLeft - (16.0 * od2 + 34.0 * od3), xLeft + 18.0, px.x)
                  * smoothstep(xHot + 16.0 + (22.0 * od2 + 44.0 * od3), xHot - 12.0, px.x);
  float arch = 1.0 - (0.14 * od2 + 0.16 * od3) * clamp(xNorm * xNorm, 0.0, 1.3);

  // Furious reactor throb at LV.2 -> LV.3 ULTRA!
  float pulse = 1.0 + od2 * (0.08 * sin(t * 14.0)) + od3 * (0.15 * sin(t * 19.0) + 0.09 * sin(t * 31.0));

  float localH = uHeight * arch * (0.40 + 0.74 * macroBillow) * (0.50 + 0.90 * lickShape)
               * (1.0 + hotBoost) * pulse * (0.36 + 0.64 * edgeTaper) * (0.30 + 0.70 * leadFocus);

  // MASSIVE blazing wing-jets blasting horizontally & diagonally outward off BOTH rounded caps!
  float capSide = smoothstep(uBox.z - 16.0, uBox.z + 10.0, abs(rel.x));
  float capBand = exp(-pow((rel.y + 4.0 * od3) / (26.0 + 18.0 * od3), 2.0));
  float jetStream = fbm2(vec2(abs(rel.x) * 0.030 - t * (3.6 + 2.2 * od3), rel.y * 0.055 + sign(rel.x) * 4.3));
  float jetTip    = fbm2(vec2(abs(rel.x) * 0.052 - t * 5.2, rel.y * 0.085));
  float capJet = capSide * capBand * ((28.0 + 26.0 * jetStream) * od2 + (46.0 + 44.0 * jetStream * (0.6 + 0.6 * jetTip)) * od3) * pulse;

  // Under-bar blazing flames hugging & licking violently around the underside at LV.2 -> LV.3!
  float underNoise = fbm2(vec2(q.x * 0.044, q.y * 0.035 - t * 3.2));
  float rimBot = (2.6 + uLevel * 1.4 + od2 * 8.0 * underNoise + od3 * 16.0 * underNoise)
               * smoothstep(uBox.w + 8.0 + od2 * 14.0 + od3 * 22.0, -uBox.w * 0.2, rel.y);
  float flameReach = max(rimBot, max(capJet, localH * topFace));

  float rawField = (flameReach - dOut) / max(flameReach, 1.0);
  float tipCarve = smoothstep(0.16, 0.92, above / max(uHeight, 1.0));
  // Voronoi crescent anime flame erosion (matches fire!)
  float vorBar = voronoiF1(vec2(q.x * 0.025, (q.y + t * (82.0 + 48.0 * od)) * 0.021));
  float vorCarve = ((1.0 - vorBar) - 0.52) * (0.42 + 0.38 * tipCarve);
  float field = rawField + ((sharpTip - 0.38) * 0.32 + vorCarve) * max(topFace, capSide * od2);

  // Detached calligraphic teardrop flame droplets flying high out of the inferno
  vec2 dq = vec2(q.x * 0.040, (q.y + t * (62.0 + 45.0 * od)) * 0.025);
  float dropN = snoise(dq);
  float dropZone = (1.0 - smoothstep(uHeight * 0.44, uHeight * 1.65, above))
                 * smoothstep(10.0, 26.0, above) * edgeTaper * topFace;
  if (dropZone > 0.02) {
    float dropField = (dropN - (0.65 - 0.08 * od)) * 3.9;
    field = max(field, mix(-2.0, dropField, dropZone));
  }

  // Internal temperature: white-hot ionized reactor core -> electric neon mid -> saturated primary -> shadow curl tips!
  float contact = exp(-dOut / (8.0 + uLevel * 3.0 + od3 * 8.0)) * (0.44 + 0.56 * topFace + 0.30 * od);
  float innerFlow = fbm2(vec2(q.x * 0.036, q.y * 0.017 + t * 2.9));
  float temp = clamp(field * 0.52 + contact * (0.58 + 0.22 * od) + (innerFlow - 0.46) * 0.28, 0.0, 1.0);

  vec4 res = shadeSakuga(field, temp, dOut, uHeight * (1.35 + 0.45 * od));

  // --- OVERDRIVE VERTICAL KI SPIRES (STARTS AT LV.2, GOES NUCLEAR AT LV.3 ULTRA!) ---
  if (od > 0.02) {
    float sx = (rel.x - fanOut * 0.55) * 0.035 + sin(above * 0.028 + t * 5.8) * 0.24;
    float s1 = pow(clamp(1.0 - abs(snoise(vec2(sx, (px.y + t * (145.0 + 75.0 * od3)) * 0.0042))), 0.0, 1.0), 2.2);
    float s2 = pow(clamp(1.0 - abs(snoise(vec2(sx * 1.95 + 8.7, (px.y + t * (215.0 + 95.0 * od3)) * 0.0062))), 0.0, 1.0), 2.5);
    float spires = max(s1, s2 * 0.88);

    float spireMaxH = uHeight * (1.30 + 0.42 * od3) * arch * (0.52 + 0.68 * s1) * pulse;
    float hMask = smoothstep(spireMaxH, 6.0, above) * smoothstep(2.0, 16.0, above)
                * smoothstep(uBox.z + 32.0 + 36.0 * od3, uBox.z * 0.45, abs(rel.x)) * topFace;

    float spireBody = smoothstep(0.24, 0.50, spires * (0.50 + 0.98 * hMask)) * hMask;
    float spireCore = smoothstep(0.52, 0.76, spires * (0.58 + 0.98 * hMask)) * hMask;
    // Element-reactive overdrive spires (Arcane violet / Thunder cyan-gold / Solar crimson-gold!)
    vec3 spireLow = mix(uOuter, uOuter * 1.18, uDark);
    vec3 spireMid = mix(uMid, mix(uMid, uCore, 0.35), uDark);
    vec3 spireCol = mix(spireLow, spireMid, smoothstep(0.20, 0.56, spires));
    vec3 hotTip   = mix(uCore, vec3(1.0, 0.99, 0.96), 0.55 + od3 * 0.30);
    spireCol = mix(spireCol, hotTip, spireCore * mix(0.75, 1.0, uDark));

    float backGlow = exp(-dOut / (38.0 + 22.0 * od3 + 18.0 * uDark)) * smoothstep(uBox.w + 20.0, -uBox.w, rel.y)
                   * edgeTaper * od * mix(0.28, 0.52, uDark);
    float spireA = clamp(spireBody * mix(0.84, 0.92, uDark) * clamp(od * 1.1, 0.0, 1.0) + backGlow, 0.0, 1.0);
    vec3 backCol = mix(uMid, spireCol, clamp(spireBody * 1.5, 0.0, 1.0));

    float outA = clamp(res.a + spireA * (1.0 - res.a), 0.0, 1.0);
    res.rgb = (res.rgb * res.a + backCol * spireA * (1.0 - res.a)) / max(outA, 0.0001);
    res.a = outA;
  }

  // Rising glowing ember streaks (dense blazing storm from LV.2 -> LV.3!)
  vec2 spGrid = vec2(px.x / (22.0 - 7.0 * clamp(od, 0.0, 1.0)), (px.y + t * (58.0 + 62.0 * od)) / 26.0);
  vec2 si = floor(spGrid), sf = fract(spGrid) - 0.5;
  float sh = hash21(si + vec2(3.1, 7.7));
  if (sh > (0.85 - 0.14 * clamp(od, 0.0, 1.0))) {
    vec2 dp = sf - (vec2(hash21(si + 1.3), hash21(si + 9.1)) - 0.5) * 0.45;
    dp.x += dp.y * (0.20 - 0.14 * clamp(od, 0.0, 1.0));
    float sd = length(vec2(dp.x * 3.2, dp.y * 0.9));
    float sLife = smoothstep(uHeight * (2.0 + 0.6 * od), 8.0, above) * smoothstep(3.0, 14.0, above) * edgeTaper;
    float sp = (1.0 - smoothstep(0.05, 0.15, sd)) * sLife;
    res.rgb = mix(res.rgb, mix(uCore, vec3(1.0), 0.85), sp);
    res.a = max(res.a, sp * 0.98);
  }

  float outsidePill = smoothstep(-1.5, 1.0, d);
  res.a *= outsidePill * xMask * mFade;
  return res;
}

// =========================================================================
// MODE 1: SLEEK SPECTRAL GHOST-FLAME PERIMETER (CHECKBOX OVERDRIVE)
// =========================================================================
vec4 modeSpectralRing(vec2 px, vec2 sizeCss) {
  vec2 rel = px - uBox.xy;
  float d = sdRR(rel, uBox.zw, uRad);
  float dOut = max(0.0, d);
  float mFade = smoothstep(0.0, 12.0, px.x) * smoothstep(sizeCss.x, sizeCss.x - 12.0, px.x)
              * smoothstep(0.0, 14.0, px.y) * smoothstep(sizeCss.y, sizeCss.y - 10.0, px.y);

  float t = uTime * uSpeed;
  float above = max(0.0, -rel.y - uBox.w);
  float topBias = smoothstep(uBox.w * 0.45, -uBox.w * 0.85, rel.y);

  // Smooth calligraphic sway for ghost-flame crest (zero speckled noise!)
  float swayX = snoise(vec2(rel.x * 0.032, rel.y * 0.025 + t * 1.7)) * (7.0 + above * 0.32);
  vec2 q = vec2(rel.x + swayX, rel.y);

  float crestWave = fbm2(vec2(q.x * 0.052, q.y * 0.030 + t * 2.1));
  float centerTaper = exp(-(rel.x * rel.x) / (uBox.z * uBox.z * 1.35));
  float topReach = uHeight * (0.42 + 0.82 * centerTaper) * (0.55 + 0.75 * crestWave);

  // Crisp glowing aura rim hugging all 4 sides, licking slightly upward on sides, clean bottom!
  float rimWob = fbm2(vec2(q.x * 0.06 + q.y * 0.05, t * 2.3));
  float rimWidth = (3.8 + 3.4 * rimWob) * (0.62 + 0.48 * topBias);

  float onSide = smoothstep(uBox.z - 4.0, uBox.z + 2.0, abs(rel.x)) * smoothstep(uBox.w * 0.55, -uBox.w * 0.4, rel.y);
  float sideLick = fbm2(vec2(sign(rel.x) * 2.5, (rel.y + t * 40.0) * 0.055));
  float sideReach = onSide * (4.5 + 8.5 * sideLick);

  float topZone = smoothstep(uBox.z + 10.0, uBox.z * 0.3, abs(rel.x)) * smoothstep(4.0, -uBox.w * 0.5, rel.y);
  float reach = max(rimWidth, max(sideReach, topReach * topZone));

  float field = (reach - dOut) / max(reach, 1.0);
  // Smooth sharp tip pinch on top ghost tongue
  float tipPinch = fbm2(vec2(q.x * 0.068 + 3.1, q.y * 0.036 + t * 2.6));
  field += (tipPinch - 0.46) * (0.24 + 0.28 * smoothstep(4.0, uHeight, above));

  // Clean detached soul teardrop rising cleanly off the crest
  float wispZone = smoothstep(uHeight * 1.75, uHeight * 0.55, above)
                 * smoothstep(10.0, 22.0, above)
                 * smoothstep(uBox.z + 8.0, 0.0, abs(rel.x));
  float wn = snoise(vec2(q.x * 0.068, (q.y + t * 48.0) * 0.048));
  field = max(field, (wn - 0.68) * 3.8 * wispZone - (1.0 - wispZone) * 2.0);

  float contact = exp(-dOut / 5.5);
  float temp = clamp(field * 0.72 + contact * 0.56 + (crestWave - 0.45) * 0.24, 0.0, 1.0);

  vec4 res = shadeSakuga(field, temp, dOut, uHeight * 1.4);
  res.a *= smoothstep(-1.4, 1.0, d) * mFade;
  return res;
}

// =========================================================================
// MODE 2: VERTICAL KI POWER-CHARGE SHROUD (TEXT INPUT & ACTIVE TAB)
// =========================================================================
vec4 modeKiAura(vec2 px, vec2 sizeCss) {
  vec2 rel = px - uBox.xy;
  float d = sdRR(rel, uBox.zw, uRad);
  float dOut = max(0.0, d);
  float mFade = smoothstep(0.0, 14.0, px.x) * smoothstep(sizeCss.x, sizeCss.x - 14.0, px.x)
              * smoothstep(0.0, 18.0, px.y) * smoothstep(sizeCss.y, sizeCss.y - 10.0, px.y);

  float t = uTime * uSpeed;
  float above = max(0.0, -rel.y - uBox.w);
  float topBias = smoothstep(uBox.w * 0.45, -uBox.w * 0.85, rel.y);

  // Smooth calligraphic upward-sweeping ki curtains (arched naturally, ZERO flat top ceiling!)
  float sway = snoise(vec2(rel.x * 0.022, rel.y * 0.014 + t * 1.8)) * (8.0 + above * 0.24);
  vec2 q = vec2(rel.x + sway, rel.y);

  // Natural hero arch: taller irregular pillars across the width, gracefully tapering toward corners
  float xNorm = clamp(rel.x / max(uBox.z + 8.0, 1.0), -1.0, 1.0);
  float arch = 0.52 + 0.48 * (1.0 - xNorm * xNorm * 0.68);
  float pillars = fbm2(vec2(q.x * 0.036, q.y * 0.013 + t * 2.2));
  float streaks = fbm2(vec2(q.x * 0.062 + 7.1, q.y * 0.016 + t * 2.9));

  float topReach = uHeight * arch * (0.42 + 0.88 * pillars) * (0.65 + 0.55 * streaks) * topBias;
  float rimReach = (3.4 + 3.0 * pillars) * (1.0 - smoothstep(-uBox.w * 0.4, uBox.w + 8.0, rel.y));
  float reach = max(rimReach, topReach);

  // Voronoi crescent cel flame carving (matches Tabs & Command Input!)
  float vorKi = voronoiF1(vec2(q.x * 0.032, (q.y + t * 78.0) * 0.024));
  float field = (reach - dOut) / max(reach, 1.0)
              + ((streaks - 0.48) * 0.26 + ((1.0 - vorKi) - 0.52) * 0.44) * topBias;
  float contact = exp(-dOut / 6.0);
  float temp = clamp(field * 0.54 + contact * 0.62 + (streaks - 0.48) * 0.24, 0.0, 1.0);

  vec4 res = shadeSakuga(field, temp, dOut, uHeight * 1.4);

  // Floating ink-rimmed 4-point anime diamond mana sparks rising off the cel ki shroud!
  vec2 spK = vec2(q.x / 26.0, (-rel.y - t * 48.0) / 28.0);
  vec2 ki = floor(spK), kf = fract(spK) - 0.5;
  if (hash21(ki + vec2(5.1, 8.7)) > 0.78) {
    vec2 dp = kf - (hash22(ki + 2.7) - 0.5) * 0.44;
    float dDia = abs(dp.x) * 2.1 + abs(dp.y) * 1.15;
    float sZone = smoothstep(6.0, 22.0, above) * (1.0 - smoothstep(uHeight * 1.0, uHeight * 1.65, above))
                * (1.0 - smoothstep(uBox.z * 0.82, uBox.z * 1.18, abs(rel.x)));
    if (sZone > 0.02) {
      float diaOut = (1.0 - smoothstep(0.14, 0.19, dDia)) * sZone;
      float diaIn  = (1.0 - smoothstep(0.07, 0.11, dDia)) * sZone;
      vec3 cInkK = mix(uRim * 0.72, uRim * 0.34, uDark);
      vec3 dCol = mix(cInkK, mix(uMid, vec3(1.0), 0.72), diaIn);
      res.rgb = mix(res.rgb, dCol, diaOut);
      res.a = clamp(res.a + diaOut * (1.0 - res.a), 0.0, 1.0);
    }
  }

  res.a *= smoothstep(-1.2, 1.1, d) * mFade;
  return res;
}

// =========================================================================
// MODE 3: REAL-TIME DUAL ENERGY BEAM CLASH (SLIDER)
// =========================================================================
// =========================================================================
// MODE 3: REAL-TIME DUAL ENERGY BEAM CLASH (CONCEPT A · SLIDER)
// Left = Electric Cyan-Blue beam flowing RIGHTWARD
// Right = Blazing Solar Crimson-Gold beam flowing LEFTWARD
// uLevel: 0.0 (Deadlock) -> 1.0 (Overpowering) -> 2.0 (Beam Break Finish!)
// uParam1: clash X (CSS px), uParam2: push (-1..1), uParam3: surge (0..1.6)
// =========================================================================
vec4 modeBeamClash(vec2 px, vec2 sizeCss) {
  float cx = uParam1;
  float cy = uBox.y;
  float x0 = uBox.x - uBox.z;
  float x1 = uBox.x + uBox.z;
  float push = clamp(uParam2, -1.0, 1.0);
  float surge = clamp(uParam3, 0.0, 1.6);
  float ovp = smoothstep(0.18, 0.95, uLevel); // 0->1 overpowering
  float brk = smoothstep(1.15, 2.00, uLevel); // 0->1 BEAM BREAK FINISH!
  float t = uTime * uSpeed;

  // Generous self-contained feather so beams & explosions NEVER crop on canvas edges
  float mFade = smoothstep(0.0, 44.0, px.x) * smoothstep(sizeCss.x, sizeCss.x - 44.0, px.x)
              * smoothstep(0.0, 38.0, px.y) * smoothstep(sizeCss.y, sizeCss.y - 38.0, px.y);

  float dy = px.y - cy;
  float ady = abs(dy);
  float dx = px.x - cx;

  // Parabolic bow-shock curve bending violently away from the overpowering beam
  float bowOffset = (dy * dy) * (-0.011 * push * (1.0 + 0.5 * ovp) + 0.002 * sin(t * 16.0));
  float seamDx = dx - bowOffset;
  float nearCore = exp(-(seamDx * seamDx) / (1550.0 + 900.0 * ovp));
  float pulse = 1.0 + ovp * 0.07 * sin(t * 18.0) + brk * (0.14 * sin(t * 25.0) + 0.08 * sin(t * 39.0));

  float cyanWin = smoothstep(0.05, 0.45, push);
  float redWin  = smoothstep(-0.05, -0.45, push);

  // When BEAM BREAK hits at right cap (cyanWin) or left cap (redWin), super-beam blasts PAST the rail!
  float blastReachR = 118.0 * brk * cyanWin;
  float blastReachL = 118.0 * brk * redWin;

  // --- LEFT BEAM: Electric Cyan-Blue flowing RIGHTWARD (tapered aerodynamic anime spear tips!) ---
  float tipLx = x0 - 44.0;
  float uTipL = clamp((px.x - tipLx) / 92.0, 0.0, 1.0);
  float pointL = pow(uTipL, 0.72); // smooth pointed spear cone from 0px tip to full beam body!
  float uBlastR = clamp((x1 + blastReachR - px.x) / max(42.0, blastReachR * 0.92), 0.0, 1.0);
  float pointBlastR = mix(1.0, pow(uBlastR, 0.72), brk * cyanWin);
  float endTaperL = pointL * pointBlastR;

  float leftActive = smoothstep(tipLx - 2.0, tipLx + 4.0, px.x)
                   * mix(1.0 - smoothstep(-5.0, 10.0, seamDx), 1.0 - smoothstep(x1 + blastReachR - 4.0, x1 + blastReachR + 4.0, px.x), brk * cyanWin);
  float nL1 = fbm2(vec2(px.x * 0.022 - t * (6.2 + 3.8 * ovp + 2.8 * brk), dy * 0.055));
  float nL2 = fbm2(vec2(px.x * 0.042 - t * (9.5 + 4.5 * brk), dy * 0.088 + (nL1 - 0.5) * 0.85));
  float baseL = (11.5 + 3.5 * surge + 6.8 * ovp * cyanWin + 12.0 * brk * cyanWin + 6.5 * nearCore * (1.0 - brk * 0.5)) * pulse;
  float halfHL = baseL * (0.76 + 0.44 * nL1) * endTaperL;
  halfHL += exp(-pow(max(0.0, -seamDx) / 34.0, 1.5)) * (8.0 + 8.0 * surge + 6.0 * ovp) * nL2 * (1.0 - brk * 0.5) * endTaperL;
  // Crisp contained cap flare where the beam blows out the endcap!
  float capFlareR = exp(-pow((px.x - x1) / 36.0, 2.0)) * exp(-ady / 44.0) * brk * cyanWin * (18.0 + 12.0 * nL2) * pointBlastR;
  halfHL += capFlareR;
  float safeHL = max(halfHL, 0.35);
  float fieldL = (halfHL - ady) / safeHL + (nL2 - 0.48) * (0.22 + 0.10 * ovp) * smoothstep(0.08, 0.45, endTaperL);
  // Keep pointed spear tips razor-clean with crisp outline
  float tipCleanL = smoothstep(0.02, 0.12, endTaperL);
  float maskL = smoothstep(-0.05, 0.05, fieldL) * leftActive * tipCleanL;
  float coreL = smoothstep(0.30, 0.70, fieldL + (1.0 - ady / max(safeHL * 0.58, 0.35)) * 0.48) * leftActive * tipCleanL;
  float hotL  = smoothstep(0.66, 0.90, fieldL + exp(-ady / (4.4 + 3.6 * brk * cyanWin)) * 0.62) * leftActive * tipCleanL;

  vec3 colL = mix(vec3(0.08, 0.34, 0.98), vec3(0.14, 0.88, 1.0), smoothstep(0.16, 0.52, fieldL + nL1 * 0.22));
  // At BEAM BREAK, add incandescent golden-white energy edge inside the cyan energy blast!
  colL = mix(colL, vec3(1.0, 0.86, 0.32), brk * cyanWin * smoothstep(x1 - 22.0, x1 + 48.0, px.x) * (1.0 - coreL) * 0.55);
  colL = mix(colL, vec3(0.78, 0.98, 1.0), coreL);
  colL = mix(colL, vec3(1.0, 1.0, 1.0), hotL);
  colL = mix(colL, vec3(0.05, 0.10, 0.34), maskL * (1.0 - smoothstep(0.03, 0.13, fieldL)) * mix(0.62, 0.34, uDark));
  float haloL = (1.0 - maskL) * exp(-max(0.0, -fieldL) * mix(5.4, 3.2, uDark)) * exp(-ady / 54.0) * leftActive * endTaperL * mix(0.24 + 0.12 * brk, 0.64, uDark);

  // --- RIGHT BEAM: Blazing Solar Crimson-Gold flowing LEFTWARD (tapered aerodynamic anime spear tips!) ---
  float tipRx = x1 + 44.0;
  float uTipR = clamp((tipRx - px.x) / 92.0, 0.0, 1.0);
  float pointR = pow(uTipR, 0.72);
  float uBlastL = clamp((px.x - (x0 - blastReachL)) / max(42.0, blastReachL * 0.92), 0.0, 1.0);
  float pointBlastL = mix(1.0, pow(uBlastL, 0.72), brk * redWin);
  float endTaperR = pointR * pointBlastL;

  float rightActive = (1.0 - smoothstep(tipRx - 4.0, tipRx + 2.0, px.x))
                    * mix(smoothstep(-10.0, 5.0, seamDx), smoothstep(x0 - blastReachL - 4.0, x0 - blastReachL + 4.0, px.x), brk * redWin);
  // Suppress losing beam completely during opponent's BEAM BREAK
  leftActive  *= (1.0 - brk * redWin);
  rightActive *= (1.0 - brk * cyanWin);

  float nR1 = fbm2(vec2(px.x * 0.022 + t * (6.2 + 3.8 * ovp + 2.8 * brk), dy * 0.055 + 7.3));
  float nR2 = fbm2(vec2(px.x * 0.042 + t * (9.5 + 4.5 * brk), dy * 0.088 + (nR1 - 0.5) * 0.85));
  float baseR = (11.5 + 3.5 * surge + 6.8 * ovp * redWin + 12.0 * brk * redWin + 6.5 * nearCore * (1.0 - brk * 0.5)) * pulse;
  float halfHR = baseR * (0.76 + 0.44 * nR1) * endTaperR;
  halfHR += exp(-pow(max(0.0, seamDx) / 34.0, 1.5)) * (8.0 + 8.0 * surge + 6.0 * ovp) * nR2 * (1.0 - brk * 0.5) * endTaperR;
  float capFlareL = exp(-pow((px.x - x0) / 36.0, 2.0)) * exp(-ady / 44.0) * brk * redWin * (18.0 + 12.0 * nR2) * pointBlastL;
  halfHR += capFlareL;
  float safeHR = max(halfHR, 0.35);
  float fieldR = (halfHR - ady) / safeHR + (nR2 - 0.48) * (0.22 + 0.10 * ovp) * smoothstep(0.08, 0.45, endTaperR);
  float tipCleanR = smoothstep(0.02, 0.12, endTaperR);
  float maskR = smoothstep(-0.05, 0.05, fieldR) * rightActive * tipCleanR;
  float coreR = smoothstep(0.30, 0.70, fieldR + (1.0 - ady / max(safeHR * 0.58, 0.35)) * 0.48) * rightActive * tipCleanR;
  float hotR  = smoothstep(0.66, 0.90, fieldR + exp(-ady / (4.4 + 3.6 * brk * redWin)) * 0.62) * rightActive * tipCleanR;

  vec3 colR = mix(vec3(0.92, 0.09, 0.32), vec3(1.0, 0.70, 0.12), smoothstep(0.16, 0.52, fieldR + nR1 * 0.22));
  colR = mix(colR, vec3(1.0, 0.95, 0.58), coreR);
  colR = mix(colR, vec3(1.0, 0.995, 0.96), hotR);
  colR = mix(colR, vec3(0.30, 0.04, 0.12), maskR * (1.0 - smoothstep(0.03, 0.13, fieldR)) * mix(0.62, 0.34, uDark));
  float haloR = (1.0 - maskR) * exp(-max(0.0, -fieldR) * mix(5.4, 3.2, uDark)) * exp(-ady / 54.0) * rightActive * endTaperR * mix(0.24 + 0.12 * brk, 0.64, uDark);

  // --- CLASH CORE REACTOR ORB / SHATTERED CAP EXPLOSION CORE ---
  float orbX = mix(cx, cyanWin > 0.5 ? x1 + 2.0 : x0 - 2.0, brk);
  vec2 cRel = px - vec2(orbX, cy);
  float r = length(cRel);
  float ang = atan(cRel.y, cRel.x);
  float spikes = ridged2(vec2(cos(ang) * 2.2 + t * 2.6, sin(ang) * 2.2 - t * 2.2));
  float clashR = (18.0 + 5.5 * surge + 7.5 * ovp + 18.0 * brk) * (0.78 + 0.46 * spikes) * pulse;
  float coreField = (clashR - r) / max(clashR, 1.0);
  float coreBody = smoothstep(-0.05, 0.05, coreField);
  float coreWhite = smoothstep(0.24, 0.60, coreField);
  float sideMix = smoothstep(-6.0, 6.0, seamDx);
  vec3 clashCyan = vec3(0.18, 0.86, 1.0);
  vec3 clashGold = vec3(1.0, 0.62, 0.14);
  vec3 sphereEdge = mix(mix(clashCyan, clashGold, sideMix), cyanWin > 0.5 ? vec3(1.0, 0.78, 0.22) : vec3(1.0, 0.34, 0.18), brk);
  vec3 sphereCol = mix(sphereEdge, vec3(1.0, 0.995, 0.95), coreWhite);
  sphereCol = mix(sphereCol, mix(vec3(0.07, 0.16, 0.45), vec3(0.36, 0.05, 0.18), sideMix),
                  coreBody * (1.0 - smoothstep(0.04, 0.14, coreField)) * mix(0.44, 0.08, uDark));
  float sphereHalo = (1.0 - coreBody) * exp(-max(0.0, -coreField) * mix(4.8, 2.8, uDark)) * exp(-r / 68.0) * mix(0.32 + 0.16 * brk, 0.74, uDark);

  float aL = clamp(maskL + haloL, 0.0, 1.0);
  vec3 rgbL = (colL * maskL + vec3(0.16, 0.72, 1.0) * haloL) / max(aL, 0.0001);
  float aR = clamp(maskR + haloR, 0.0, 1.0);
  vec3 rgbR = (colR * maskR + vec3(1.0, 0.48, 0.16) * haloR) / max(aR, 0.0001);

  float wL = aL * (1.0 - sideMix * 0.5 * (1.0 - brk));
  float wR = aR * (0.5 + sideMix * 0.5);
  float beamA = clamp(aL + aR * (1.0 - aL * 0.6), 0.0, 1.0);
  vec3 beamRgb = (rgbL * wL + rgbR * wR) / max(wL + wR, 0.0001);

  float aS = clamp(coreBody + sphereHalo, 0.0, 1.0);
  vec3 rgbS = (sphereCol * coreBody + sphereEdge * sphereHalo) / max(aS, 0.0001);

  float outA = clamp(aS + beamA * (1.0 - coreBody), 0.0, 1.0);
  vec3 outRgb = mix(beamRgb, rgbS, clamp(coreBody + sphereHalo * (1.0 - beamA * 0.5), 0.0, 1.0));
  return vec4(outRgb, outA * mFade);
}

// =========================================================================
// MODE 4: CONCEPT B · SINGULARITY HOLD (SELF-CONTAINED ZERO-CROP VORTEX & FLAME RING)
// uLevel: hold progress 0..1 (0..0.36 Awakening golden-crimson flames -> 0.36..1.0 Gravity Implosion)
// uParam1: blast 0..1 (Domain Detonation starburst & dome)
// =========================================================================
vec4 modeSealVortex(vec2 px, vec2 sizeCss) {
  vec2 rel = px - uBox.xy;
  float r = length(rel);
  float maxR = min(sizeCss.x, sizeCss.y) * 0.45;
  float ringR = uBox.z; // ~66px golden arcane ring radius
  float prog = clamp(uLevel, 0.0, 1.0);
  float blast = clamp(uParam1, 0.0, 1.0);
  float t = uTime * uSpeed;

  // Strict radial safety feather so ZERO glow or flame ever touches the canvas edge
  float env = smoothstep(maxR, maxR * 0.62, r);
  if (env < 0.002) return vec4(0.0);

  vec4 res = vec4(0.0);

  if (prog > 0.005 && blast < 0.85) {
    float chargeVis = smoothstep(0.0, 0.08, prog) * (1.0 - blast);
    float imp = smoothstep(0.32, 0.56, prog); // 0 = Awakening flame ring, 1 = Gravity Implosion
    float pinch = smoothstep(0.88, 1.0, prog);
    float ang = atan(rel.y, rel.x);

    // --- STAGE 1: ELEMENT-SYNCED VORONOI CEL CURLING FLAMES AROUND THE RUNES ---
    float flameFade = (1.0 - imp * 0.72) * chargeVis;
    if (flameFade > 0.01) {
      float swirlDist = r - ringR;
      float curlA = ang - t * 1.35 - max(0.0, swirlDist) * 0.026;
      float lick1 = fbm2(vec2(cos(curlA) * 1.85 + t * 0.65, sin(curlA) * 1.85 - t * 0.72));
      float lick2 = fbm2(vec2(cos(curlA * 2.0 + 2.4) * 2.1 - t * 1.05, sin(curlA * 2.0) * 2.1 + t * 0.85));
      float vorS = voronoiF1(vec2(cos(curlA) * 3.1 + t * 0.9, sin(curlA) * 3.1 - t * 0.9));
      float flameReach = (28.0 + 20.0 * smoothstep(0.0, 0.35, prog)) * (0.44 + 0.96 * lick1 * lick2);
      float outerBand = (flameReach - max(0.0, swirlDist)) / max(flameReach, 1.0);
      float innerCut = smoothstep(ringR - 12.0, ringR - 2.0, r);
      float fField = (outerBand + (lick2 - 0.44) * 0.36 + ((1.0 - vorS) - 0.52) * 0.44) * innerCut - (1.0 - innerCut) * 1.8;
      float fTemp = clamp(fField * 0.56 + exp(-abs(swirlDist) / 10.0) * 0.68, 0.0, 1.0);
      vec4 fRes = shadeSakuga(fField, fTemp, max(0.0, swirlDist), 56.0);
      fRes.a *= flameFade * env;
      res = fRes;
    }

    // --- STAGE 2: SELF-CONTAINED INWARD GRAVITY SINGULARITY VORTEX (Element-Synced!) ---
    if (imp > 0.01) {
      vec2 pillRel = rel / vec2(1.56, 0.84);
      float pr = length(pillRel);
      float swirlAng = atan(pillRel.y, pillRel.x) + log(max(pr, 16.0)) * (2.6 + imp * 1.6) + t * (4.4 + imp * 3.8);
      vec2 sp = vec2(cos(swirlAng), sin(swirlAng)) * (2.2 + (pr / maxR) * 3.0);
      float wisp = fbm2(sp + vec2(t * 1.2, -t * 0.9));
      float reach = mix(ringR * 1.56, ringR * 0.98, pinch);
      float band = smoothstep(ringR * 0.44, ringR * 0.84, pr) * (1.0 - smoothstep(ringR * 0.78, reach, pr));
      float vField = (band * (0.58 + 0.88 * wisp) - 0.32) * 2.5;
      float vBody = smoothstep(-0.06, 0.06, vField);
      float armPhase = sin(swirlAng * 2.0);
      vec3 vCol = mix(uOuter, uMid, smoothstep(-0.25, 0.25, armPhase));
      vCol = mix(uRim * 1.25, vCol, smoothstep(0.18, 0.72, vField));
      vCol = mix(vCol, mix(uCore, vec3(1.0), 0.75), smoothstep(0.68, 0.96, vField) * 0.60 + pinch * 0.45);
      float vHalo = exp(-abs(pr - ringR * 0.86) / (14.0 + 8.0 * imp)) * (0.24 + 0.30 * imp) * mix(0.30, 0.72, uDark);
      float va = clamp((vBody * mix(0.46, 0.62, uDark) + vHalo) * imp * chargeVis * env, 0.0, 0.90);
      vec3 vrgb = mix(uOuter, vCol, clamp(vBody + 0.35, 0.0, 1.0));
      res.rgb = mix(res.rgb, vrgb, va);
      res.a = clamp(res.a + va * (1.0 - res.a * 0.50), 0.0, 1.0);
    }
  }

  // --- STAGE 3: SELF-CONTAINED DOMAIN DETONATION STARBURST & ENERGY DOME (Element-Synced!) ---
  if (blast > 0.001) {
    float ease = 1.0 - pow(1.0 - blast, 3.0);
    float domeR = mix(ringR * 0.72, maxR * 0.86, ease);
    float fade = 1.0 - smoothstep(0.38, 1.0, blast);
    float ang = atan(rel.y, rel.x);
    float edgeNoise = snoise(vec2(cos(ang) * 3.6, sin(ang) * 3.6 + t * 5.0)) * 3.5 * (1.0 - blast * 0.5);
    float rd = r + edgeNoise;

    float shell = exp(-abs(rd - domeR) / (7.0 + 9.0 * (1.0 - blast)));
    float innerGlow = exp(-r / (52.0 * (1.0 - blast * 0.45))) * (1.0 - blast * 0.7);
    vec3 domeCol = mix(uOuter, uMid, smoothstep(0.25, 0.75, shell + innerGlow));
    domeCol = mix(domeCol, mix(uCore, vec3(1.0), 0.85), smoothstep(0.45, 0.88, shell + innerGlow));
    float domeA = clamp((shell * 0.92 + innerGlow * 0.78) * fade * env, 0.0, 1.0);

    res.rgb = mix(res.rgb, domeCol, domeA);
    res.a = clamp(res.a + domeA * (1.0 - res.a * 0.35), 0.0, 1.0);
  }
  return res;
}

// =========================================================================
// MODE 5: RADIAL FINISHING-BLOW KI FLARE BURST (UNLEASH PRIMARY BUTTON)
// =========================================================================
vec4 modeBurstFlare(vec2 px, vec2 sizeCss) {
  vec2 rel = px - uBox.xy;
  float r = length(rel);
  float maxR = min(sizeCss.x, sizeCss.y) * 0.48;
  float k = clamp(uParam1, 0.0, 1.0);
  float t = uTime * uSpeed;

  float env = smoothstep(maxR, maxR * 0.65, r);
  if (env < 0.002 || k <= 0.001 || k >= 0.999) return vec4(0.0);

  float ang = atan(rel.y, rel.x);
  float easeOut = 1.0 - pow(1.0 - k, 3.0);
  float fade = 1.0 - smoothstep(0.48, 1.0, k);

  float petals = ridged2(vec2(cos(ang) * 3.4, sin(ang) * 3.4) + vec2(r * 0.014 - k * 3.2, t * 0.4));
  float sub    = fbm2(vec2(cos(ang) * 5.2 + 4.1, sin(ang) * 5.2) - vec2(k * 3.6));

  float outerR = mix(26.0, maxR * 0.96, easeOut) * (0.64 + 0.62 * petals);
  float innerHole = mix(0.0, maxR * 0.56, smoothstep(0.18, 0.95, k)) * (0.80 + 0.32 * sub);

  float field = min((outerR - r) / max(outerR, 1.0), (r - innerHole) / max(outerR * 0.4, 1.0));
  field += (petals - 0.5) * 0.38;

  float temp = clamp(field * 0.72 + (1.0 - k) * 0.52 + (sub - 0.45) * 0.28, 0.0, 1.0);
  vec4 res = shadeSakuga(field, temp, max(0.0, r - outerR * 0.5), maxR * 0.5);
  res.a *= fade * env;
  return res;
}

// =========================================================================
// MODE 6: UPGRADE 01 · RISING 3-BAND STEPPED CEL-ERODED KI AURA (CONTROL 01)
// Inspired by IRCSS/Stylized-Sword-Aura & GDQuest/godot-shaders:
// Voronoi-eroded organic rising anime flame tongues with crisp 3-band stepped
// cel shading, bold dark-ink calligraphic outline, and detached diamond sparks.
// =========================================================================
vec4 modeCelKiFlame(vec2 px, vec2 sizeCss) {
  vec2 rel = px - uBox.xy;
  float dPill = sdRR(rel, uBox.zw, uRad);
  float t = uTime * uSpeed;
  float lvl = clamp(uLevel, 0.25, 1.65);

  // Soft canvas margin fade so curling tips never clip cleanly
  float mFade = smoothstep(0.0, 18.0, px.x) * (1.0 - smoothstep(sizeCss.x - 18.0, sizeCss.x, px.x))
              * smoothstep(0.0, 22.0, px.y) * (1.0 - smoothstep(sizeCss.y - 12.0, sizeCss.y, px.y));
  if (mFade < 0.002) return vec4(0.0);

  // Coordinate measured upward from the pill top lip (yUp = 0 at pill center, > hh above pill)
  float yUp = -rel.y;
  float above = max(0.0, yUp - uBox.w * 0.45);
  float flameH = uHeight * (0.72 + 0.46 * lvl);
  float hNorm = above / max(flameH, 1.0);

  // Sculptural multi-fingered S-curve flame sway + curling tips (closer to
  float sway = snoise(vec2(rel.x * 0.017, yUp * 0.015 - t * 2.2)) * (13.0 + above * 0.28)
             + sin(yUp * 0.055 - t * 4.9) * (4.5 + above * 0.10);
  float xTaper = 1.0 + hNorm * 0.68;
  vec2 q = vec2((rel.x + sway) * xTaper, yUp);

  // Hero multi-tongue flame crown: tall curling central spire + twin flanking curling hook tongues!
  float xHalf = uBox.z * (0.96 + 0.08 * lvl);
  float xEnv = 1.0 - pow(abs(q.x) / max(xHalf, 1.0), 1.85);
  float centralArch = exp(-pow(q.x / (xHalf * 0.42), 2.0)) * 0.56;
  float sideTongues = exp(-pow((abs(q.x) - xHalf * 0.58) / (xHalf * 0.22), 2.0)) * 0.40;

  // Dual-scale Voronoi + scrolling FBM cel erosion (carves dramatic concave anime flame bites & curling fingers!)
  float vor1 = voronoiF1(vec2(q.x * 0.026, (yUp - t * 82.0) * 0.020));
  float vor2 = voronoiF1(vec2(q.x * 0.044 + 4.3, (yUp - t * 116.0) * 0.032));
  float fbm  = fbm2(vec2(q.x * 0.030 + 3.1, (yUp - t * 94.0) * 0.023));
  float erode = (1.0 - vor1) * 0.52 + (1.0 - vor2) * 0.24 + fbm * 0.42;

  // Smooth vertical reach profile (ZERO hard box cutoff, ZERO side horizontal smudge!)
  float horizEnv = 1.0 - smoothstep(xHalf * 0.78, xHalf * 1.08, abs(rel.x));
  float maxReach = flameH * clamp(xEnv * 0.58 + centralArch + sideTongues, 0.0, 1.36) * horizEnv;
  float baseField = (maxReach - above) / max(flameH * 0.44, 1.0);
  float erodeMask = smoothstep(0.05, 0.30, hNorm);
  float field = baseField + (erode - 0.55) * (0.58 + 0.56 * erodeMask) * horizEnv;
  // Pull far-side pixels cleanly negative so no horizontal ink smudge ever appears off-shoulder!
  field = mix(-2.2, field, smoothstep(0.02, 0.22, horizEnv));

  // Crisp bottom hug so flame wraps around pill shoulders without spilling below bottom edge
  float belowCut = smoothstep(-uBox.w * 0.25, uBox.w * 0.62, yUp);
  field = mix(-2.2, field, belowCut);

  // Detached curling upper flame wisp tongue floating cleanly above the peak!
  float wispMask = (1.0 - smoothstep(flameH * 0.72, flameH * 1.55, above)) * horizEnv * belowCut;
  if (wispMask > 0.01) {
    float wispY = yUp - (uBox.w + flameH * 0.98);
    float wispX = rel.x + sin(t * 2.8) * 9.0 + sway * 0.55;
    float wispR = length(vec2(wispX * 1.55, wispY * 0.66));
    float wispN = snoise(vec2(wispX * 0.05, (wispY - t * 55.0) * 0.04));
    float wispField = (16.0 * lvl - wispR) / 14.0 + wispN * 0.45;
    field = max(field, mix(-2.2, wispField, wispMask));
  }

  // --- RAZOR-SHARP 4-TIER STEPPED CEL SHADING + DEEP SHADOW CURL + BOLD DARK-INK OUTLINE ---
  float aa = 0.028;
  float outerMask = smoothstep(-aa, aa, field);
  // Crisp anime sumi/deep-indigo ink outline around the outer silhouette!
  float inkWidth = mix(0.115, 0.10, uDark);
  float innerBody = smoothstep(inkWidth - aa, inkWidth + aa, field);

  // Stepped internal temperature (deep shadow outer curl tips -> royal primary -> vivid neon mid -> jagged white mini-flame!)
  float lipHeat = exp(-above / max(flameH * 0.26, 1.0)) * (1.0 - smoothstep(xHalf * 0.10, xHalf * 0.84, abs(rel.x)));
  float coreCurl = fbm2(vec2(q.x * 0.040 + 7.4, (yUp - t * 124.0) * 0.032));
  float temp = clamp(field * 0.36 + lipHeat * 0.78 + (coreCurl - 0.48) * 0.28, 0.0, 1.0);

  float bandPri = smoothstep(0.16, 0.21, temp);
  float bandMid = smoothstep(0.42, 0.47, temp);
  float bandHot = smoothstep(0.76, 0.81, temp);

  vec3 cDeep  = mix(uOuter * 0.58, mix(uRim * 0.90, uOuter * 0.62, 0.55), uDark);
  vec3 cOuter = mix(uOuter * 0.94, uOuter * 1.12, uDark);
  vec3 cMid   = uMid;
  vec3 cHot   = mix(uCore, vec3(1.0, 0.996, 0.99), 0.90);
  vec3 cInk   = mix(uRim * 0.72, uRim * 0.32, uDark);

  vec3 bodyCol = mix(cDeep, cOuter, bandPri);
  bodyCol = mix(bodyCol, cMid, bandMid);
  bodyCol = mix(bodyCol, cHot, bandHot);
  vec3 fillCol = mix(cInk, bodyCol, innerBody);

  // Subtle luminous optical outer aura ONLY behind the dark-ink contour (strictly bounded horizontally!)
  float outside = max(0.0, -field);
  float glowFall = exp(-outside * mix(6.2, 3.4, uDark)) * (1.0 - smoothstep(0.0, flameH * 1.45, above)) * belowCut * horizEnv;
  float glowA = (1.0 - outerMask) * glowFall * mix(0.18, 0.56, uDark);
  vec3 glowCol = mix(uOuter, uMid, 0.55);

  float a = clamp(outerMask + glowA * (1.0 - outerMask), 0.0, 1.0);
  vec3 rgb = (fillCol * outerMask + glowCol * glowA * (1.0 - outerMask)) / max(a, 0.0001);

  // --- DETACHED 4-POINT ANIME DIAMOND MANA SPARKS FLOATING AROUND THE FLAME! ---
  vec2 spGrid = vec2((rel.x + sway * 0.35) / 28.0, (yUp - t * 52.0) / 30.0);
  vec2 si = floor(spGrid), sf = fract(spGrid) - 0.5;
  float sh = hash21(si + vec2(4.7, 9.3));
  if (sh > 0.76) {
    vec2 jitter = (hash22(si + vec2(1.9, 6.1)) - 0.5) * 0.46;
    vec2 dp = sf - jitter;
    float dDia = abs(dp.x) * 2.15 + abs(dp.y) * 1.12;
    float sR = 0.14 + 0.10 * hash21(si + vec2(2.3, 5.1));
    float sZone = smoothstep(8.0, 28.0, above) * (1.0 - smoothstep(flameH * 1.15, flameH * 1.65, above))
                * (1.0 - smoothstep(xHalf * 0.85, xHalf * 1.42, abs(rel.x)));
    if (sZone > 0.02) {
      float diaOut = (1.0 - smoothstep(sR - 0.025, sR + 0.025, dDia)) * sZone;
      float diaIn  = (1.0 - smoothstep(sR * 0.58 - 0.02, sR * 0.58 + 0.02, dDia)) * sZone;
      vec3 diaCol  = mix(cInk, mix(uMid, vec3(1.0), 0.65), diaIn);
      float outA = clamp(a + diaOut * (1.0 - a), 0.0, 1.0);
      rgb = mix(rgb, diaCol, diaOut);
      a = outA;
    }
  }

  // Cleanly mask out the pill interior so the flame emerges seamlessly from behind the Obsidian rim
  float outPill = smoothstep(-2.0, 1.2, dPill);
  a *= outPill * mFade;
  return vec4(rgb, a);
}

// =========================================================================
// MODE 8: UPGRADE 03 · TAPERED UV-SCROLLED ELEMENTAL BRUSH RIBBONS
// Inspired by AvatarCastingAbilitiesThreeJS & stylized-components:
// Sweeping tilted elliptical calligraphic brushstroke wrapping around Obsidian UI
// pills (02 Slider, 05 Toggle, 06 Tabs) with Arcane Void Swirl (0), Thunder
// Zigzag Lightning Vein (1), or Solar Fire Tongues (2) + sumi ink rim.
// uParam1 = sweep phase/intensity (0..1), uParam2 = style (0=arcane,1=thunder,2=solar),
// uParam3 = depth pass (0=full with pill-front cut, -1=back, +1=front)
// =========================================================================
vec4 modeBrushRibbon(vec2 px, vec2 sizeCss) {
  vec2 rel = px - uBox.xy;
  float dPill = sdRR(rel, uBox.zw, uRad);
  float t = uTime * uSpeed;
  float lvl = clamp(uLevel, 0.0, 1.5);
  float style = uParam2;

  float mFade = smoothstep(0.0, 16.0, px.x) * (1.0 - smoothstep(sizeCss.x - 16.0, sizeCss.x, px.x))
              * smoothstep(0.0, 16.0, px.y) * (1.0 - smoothstep(sizeCss.y - 16.0, sizeCss.y, px.y));
  if (mFade < 0.002 || lvl < 0.01) return vec4(0.0);

  // Tilted 3D elliptical brushstroke orbit wrapping organically around the Obsidian Glass pill
  float tilt = -0.26;
  float ct = cos(tilt), st = sin(tilt);
  vec2 rp = vec2(rel.x * ct - rel.y * st, rel.x * st + rel.y * ct);

  float rx = max(uBox.z + 24.0, 48.0);
  float ry = max(uBox.w + 26.0, 34.0);
  vec2 ep = vec2(rp.x / rx, rp.y / ry);
  float eRad = length(ep);
  float ang = atan(ep.y, ep.x); // -PI..PI

  // Quick reject far from orbital band
  if (eRad < 0.35 || eRad > 1.72) return vec4(0.0);

  // Continuous sweeping arc head rotating smoothly (or surging faster on interaction uParam1!)
  float sweepHead = -t * (1.55 + uParam1 * 2.2);
  // Arc coordinate uArc in [0..1] along the 285-degree calligraphic stroke
  float dAng = mod(ang - sweepHead + 6.2831853, 6.2831853);
  float arcSpan = 4.95; // ~284 deg open calligraphic C-sweep (leaving a dramatic breathing gap!)
  float uArc = dAng / arcSpan;
  float inArc = smoothstep(0.0, 0.05, uArc) * (1.0 - smoothstep(0.95, 1.0, uArc));

  // Tapered calligraphic brush width: needle tail -> sweeping crest -> razor-whip leading tip!
  float taper = pow(sin(clamp(uArc, 0.0, 1.0) * 3.14159265), 0.70) * inArc;

  // Approximate Euclidean distance to ellipse curve (strictly bounded by eRad!)
  vec2 grad = vec2(ep.x / rx, ep.y / ry);
  float distToArc = (eRad - 1.0) / max(length(grad), 1e-4);

  // Organic calligraphic edge modulation per element style!
  float scrollU = uArc * 5.2 - t * 2.6;
  float edgeNoise = fbm2(vec2(scrollU * 1.4, distToArc * 0.05 + 2.3));
  float lick = 0.0;
  if (style > 1.5) {
    // Solar: curling stepped fire tongues licking off outer edge!
    float flameLick = fbm2(vec2(scrollU * 2.2, (distToArc - t * 22.0) * 0.055));
    lick = smoothstep(0.42, 0.85, flameLick) * 9.5 * smoothstep(-2.0, 8.0, distToArc);
  } else if (style > 0.5) {
    // Thunder: sharp angular electric notch spurs!
    float jag = abs(snoise(vec2(scrollU * 3.6, 1.7)));
    lick = smoothstep(0.55, 0.92, jag) * 5.2;
  } else {
    // Arcane Void: silky trailing speed-whip split strands!
    float silk = fbm2(vec2(scrollU * 1.9, distToArc * 0.08));
    lick = (silk - 0.45) * 6.5;
  }

  float halfW = (11.5 * lvl) * taper + lick * taper;
  float ribField = (halfW - abs(distToArc)) / max(halfW + 3.0, 1.0);

  // Secondary delicate trailing whip filament offset cleanly outside the main brush sweep!
  float distWhip = distToArc - (7.5 + 3.5 * sin(scrollU * 2.2));
  float whipW = (2.8 * lvl) * pow(sin(clamp(uArc * 1.08 - 0.04, 0.0, 1.0) * 3.14159265), 0.9) * inArc;
  float whipField = (whipW - abs(distWhip)) / max(whipW + 2.0, 1.0);
  float field = max(ribField, whipField * 0.85);

  float aa = 0.05;
  float outerMask = smoothstep(-aa, aa, field);
  // Bold Japanese calligraphy sumi-ink outline on EVERY ribbon edge (crisp on Paper & Dark!)
  float inkT = mix(0.20, 0.14, uDark);
  float innerBody = smoothstep(inkT - aa, inkT + aa, field);
  vec3 cInk = mix(vec3(0.08, 0.06, 0.12), uRim * 0.45, uDark);

  // Normalized cross-ribbon coordinate vRib in [-1..1]
  float vRib = clamp(distToArc / max(halfW, 1.0), -1.0, 1.0);
  vec3 ribCol = uOuter;

  if (style > 1.5) {
    // SOLAR: vermilion outer -> blazing gold mid -> incandescent core + black sumi inner swirl!
    float fireBand = fbm2(vec2(scrollU * 2.6, vRib * 1.8));
    float midStep = smoothstep(0.35, 0.45, (1.0 - abs(vRib)) * 0.72 + fireBand * 0.45);
    float hotStep = smoothstep(0.72, 0.80, (1.0 - abs(vRib)) * 0.88 + fireBand * 0.25);
    ribCol = mix(uOuter, uMid, midStep);
    ribCol = mix(ribCol, mix(uCore, vec3(1.0), 0.70), hotStep);
    // Crisp dark sumi calligraphic swirl line weaving inside the fire ribbon
    float sumiLine = (1.0 - smoothstep(0.04, 0.14, abs(vRib - 0.34 * sin(scrollU * 2.4)))) * smoothstep(0.25, 0.75, taper);
    ribCol = mix(ribCol, cInk, sumiLine * mix(0.82, 0.55, uDark));
  } else if (style > 0.5) {
    // THUNDER BREATHING: turquoise cyan body + RAZOR-SHARP GOLDEN-WHITE ZIGZAG LIGHTNING VEIN!
    float zig = sin(scrollU * 5.5) * 0.38 + (fract(scrollU * 2.1) - 0.5) * 0.42;
    float dVein = abs(vRib - zig * 0.65);
    float veinMask = 1.0 - smoothstep(0.12, 0.24, dVein);
    float veinCore = 1.0 - smoothstep(0.03, 0.10, dVein);
    float cyanBand = smoothstep(-0.3, 0.45, 0.55 - abs(vRib) + edgeNoise * 0.25);
    ribCol = mix(uOuter, mix(uMid, vec3(0.20, 0.94, 1.0), 0.5), cyanBand);
    ribCol = mix(ribCol, vec3(1.0, 0.84, 0.22), veinMask);
    ribCol = mix(ribCol, vec3(1.0, 1.0, 0.94), veinCore);
  } else {
    // ARCANE VOID: stepped royal violet -> orchid magenta -> razor white silk speed-streaks!
    float streak1 = 1.0 - smoothstep(0.10, 0.22, abs(vRib + 0.16 * sin(scrollU * 2.0)));
    float streak2 = 1.0 - smoothstep(0.05, 0.14, abs(vRib - 0.42));
    float midBand = smoothstep(0.26, 0.36, (1.0 - abs(vRib)) * 0.72 + edgeNoise * 0.34);
    ribCol = mix(uOuter, uMid, midBand);
    ribCol = mix(ribCol, mix(uCore, vec3(1.0), 0.88), max(streak1 * 0.85, streak2 * 0.55));
  }

  vec3 fillCol = mix(cInk, ribCol, innerBody);

  // Subtle luminous glow behind the ribbon on Midnight Dojo
  float outside = max(0.0, -field);
  float haloFall = exp(-outside * mix(7.0, 3.4, uDark)) * inArc;
  float haloA = (1.0 - outerMask) * haloFall * mix(0.14, 0.52, uDark);
  vec3 haloCol = mix(uOuter, uMid, 0.5);

  float a = clamp(outerMask + haloA * (1.0 - outerMask), 0.0, 1.0);
  vec3 rgb = (fillCol * outerMask + haloCol * haloA * (1.0 - outerMask)) / max(a, 0.0001);

  // Floating 4-point diamond sparks / embers orbiting just outside the brush ribbon!
  vec2 spP = vec2(uArc * 10.0 - t * 1.4, (distToArc + 14.0) / 14.0);
  vec2 si = floor(spP), sf = fract(spP) - 0.5;
  if (hash21(si + vec2(3.7, 8.1)) > 0.74 && inArc > 0.2) {
    vec2 dp = sf - (hash22(si + 2.1) - 0.5) * 0.45;
    float dDia = abs(dp.x) * 1.8 + abs(dp.y) * 1.8;
    float sM = (1.0 - smoothstep(0.12, 0.20, dDia)) * inArc;
    vec3 sCol = style > 0.5 ? vec3(1.0, 0.86, 0.28) : mix(uMid, vec3(1.0), 0.75);
    rgb = mix(rgb, sCol, sM);
    a = max(a, sM * 0.95);
  }

  // True 3D wrap illusion: keep pill interior text crisp while front lower sweep hugs outer rim cleanly!
  // (When uParam3 == -1 back half; when +1 front half; when 0 duck behind pill interior!)
  float isFrontHalf = smoothstep(-0.08, 0.14, rp.y);
  if (uParam3 < -0.5) {
    a *= (1.0 - isFrontHalf) * smoothstep(-2.0, 1.5, dPill);
  } else if (uParam3 > 0.5) {
    a *= isFrontHalf;
  } else {
    float insidePill = 1.0 - smoothstep(-1.5, 1.5, dPill);
    float hideBehind = mix(insidePill, insidePill * 0.82, isFrontHalf);
    a *= (1.0 - hideBehind);
  }

  a *= clamp(lvl, 0.0, 1.0) * mFade;
  return vec4(rgb, a);
}

void main() {
  vec2 sizeCss = uRes / uDpr;
  vec2 px = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y) / uDpr;

  vec4 c = vec4(0.0);
  if (uMode == 0)      c = modeFlameBar(px, sizeCss);
  else if (uMode == 1) c = modeSpectralRing(px, sizeCss);
  else if (uMode == 2) c = modeKiAura(px, sizeCss);
  else if (uMode == 3) c = modeBeamClash(px, sizeCss);
  else if (uMode == 4) c = modeSealVortex(px, sizeCss);
  else if (uMode == 5) c = modeBurstFlare(px, sizeCss);
  else if (uMode == 6) c = modeCelKiFlame(px, sizeCss);
  else if (uMode == 8) c = modeBrushRibbon(px, sizeCss);

  float alpha = clamp(c.a * uLit, 0.0, 1.0);
  outColor = vec4(c.rgb * alpha, alpha);

  // Selective HDR bloom extraction: incandescent cores & neon inner energy ONLY (never dark ink outlines!)
  float peak = max(c.r, max(c.g, c.b));
  float bMask = smoothstep(0.54, 0.94, peak) * alpha;
  float boost = 0.90 + 0.95 * smoothstep(0.84, 1.0, peak);
  outBloom = vec4(c.rgb * bMask * boost, bMask);
}`;

const KAWASE_FS = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uTex;
uniform vec2 uTexel;
uniform vec2 uUvMax;
uniform float uOff;
out vec4 fragColor;
vec2 cl(vec2 uv) {
  return clamp(uv, uTexel * 0.5, max(uTexel * 0.5, uUvMax - uTexel * 0.5));
}
void main() {
  vec2 uv = vUv * uUvMax;
  vec2 d = uTexel * uOff;
  vec4 c = texture(uTex, cl(uv)) * 0.25;
  c += texture(uTex, cl(uv + vec2( d.x,  d.y))) * 0.1875;
  c += texture(uTex, cl(uv + vec2(-d.x,  d.y))) * 0.1875;
  c += texture(uTex, cl(uv + vec2( d.x, -d.y))) * 0.1875;
  c += texture(uTex, cl(uv + vec2(-d.x, -d.y))) * 0.1875;
  fragColor = c;
}`;

const COMP_FS = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uScene;
uniform sampler2D uB1;
uniform sampler2D uB2;
uniform vec2 uScMax;
uniform vec2 uB1Max;
uniform vec2 uB2Max;
uniform vec2 uScTexel;
uniform vec2 uB1Texel;
uniform vec2 uB2Texel;
uniform float uDark;
out vec4 fragColor;

vec3 aces(vec3 x) {
  const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
  vec2 uvSc = clamp(vUv * uScMax, uScTexel * 0.5, max(uScTexel * 0.5, uScMax - uScTexel * 0.5));
  vec2 uvB1 = clamp(vUv * uB1Max, uB1Texel * 0.5, max(uB1Texel * 0.5, uB1Max - uB1Texel * 0.5));
  vec2 uvB2 = clamp(vUv * uB2Max, uB2Texel * 0.5, max(uB2Texel * 0.5, uB2Max - uB2Texel * 0.5));

  vec4 sc = texture(uScene, uvSc);
  vec3 b1 = texture(uB1, uvB1).rgb;
  vec3 b2 = texture(uB2, uvB2).rgb;
  vec3 bloom = b1 * 0.44 + b2 * 0.62;

  if (uDark > 0.5) {
    // Theatrical selective Dual-Kawase HDR bloom + ACES tone-mapping while preserving razor-sharp dark-ink strokes!
    vec3 straight = sc.a > 0.002 ? (sc.rgb / sc.a) : vec3(0.0);
    float darkInk = (1.0 - smoothstep(0.08, 0.24, max(straight.r, max(straight.g, straight.b)))) * sc.a;
    vec3 bloomAdd = bloom * 0.72 * (1.0 - darkInk * 0.85);
    vec3 hdrPremul = sc.rgb + bloomAdd;
    float bLum = max(bloomAdd.r, max(bloomAdd.g, bloomAdd.b));
    float outA = clamp(max(sc.a, bLum * 0.86), 0.0, 1.0);
    vec3 unpremul = outA > 0.002 ? (hdrPremul / outA) : vec3(0.0);
    vec3 mapped = mix(aces(unpremul * 1.12), straight, darkInk);
    fragColor = vec4(mapped * outA, outA);
  } else {
    // Warm Paper: ultra-crisp cel art + subtle incandescent core gleam (zero muddy bloom halo!)
    vec3 gleam = bloom * 0.20 * sc.a;
    vec3 rgb = clamp(sc.rgb + gleam, 0.0, sc.a);
    fragColor = vec4(rgb, sc.a);
  }
}`;

const hexToVec3 = (h) => [
  parseInt(h.slice(1, 3), 16) / 255,
  parseInt(h.slice(3, 5), 16) / 255,
  parseInt(h.slice(5, 7), 16) / 255,
];

const AURA_PALETTES = {
  solar:    { outer: '#e8194a', mid: '#ff9e18', core: '#fff5b8', rim: '#2a0610' },
  overdrive:{ outer: '#ff2442', mid: '#ffb420', core: '#fff5a8', rim: '#2e0812' },
  spectral: { outer: '#7b4dff', mid: '#14e09e', core: '#e6fff6', rim: '#160d34' },
  volt:     { outer: '#0ea5e9', mid: '#28f2ff', core: '#fffad0', rim: '#07182c' },
  arcane:   { outer: '#6e24f4', mid: '#e84aff', core: '#fff2ff', rim: '#16072c' },
  gale:     { outer: '#0fa880', mid: '#48f2b8', core: '#ecfff8', rim: '#092a22' },
  plasma:   { outer: '#7e3aff', mid: '#1ad8ff', core: '#ecfeff', rim: '#140b34' },
  parryGold:{ outer: '#14bfff', mid: '#ffcb30', core: '#fffbe0', rim: '#140e28' },
  sunny:    { outer: '#b88324', mid: '#f0c46a', core: '#fff8e2', rim: '#1e1606' },
};

const AURA_MODES = {
  flameBar: 0,
  spectralRing: 1,
  kiAura: 2,
  beamClash: 3,
  sealVortex: 4,
  burstFlare: 5,
  celKiFlame: 6,
  brushRibbon: 8,
};

class SharedGL {
  constructor() {
    this.cv = document.createElement('canvas');
    this.gl = this.cv.getContext('webgl2', {
      alpha: true,
      premultipliedAlpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'high-performance',
    });
    if (!this.gl) return;
    const gl = this.gl;
    let rendererStr = '';
    try {
      const dbg = gl.getExtension('WEBGL_debug_renderer_info');
      rendererStr = String(dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER) || '');
    } catch {}
    this.isSoftware = /SwiftShader|llvmpipe|Software|Basic Render Driver|Mesa OffScreen/i.test(rendererStr);
    this.halfFloat = !!gl.getExtension('EXT_color_buffer_float');
    this.internalFmt = this.halfFloat ? gl.RGBA16F : gl.RGBA8;
    this.texType = this.halfFloat ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE;

    const compile = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
        throw new Error('AuraGL shader error: ' + gl.getShaderInfoLog(s));
      }
      return s;
    };
    const link = (vsSrc, fsSrc) => {
      const pr = gl.createProgram();
      gl.attachShader(pr, compile(gl.VERTEX_SHADER, vsSrc));
      gl.attachShader(pr, compile(gl.FRAGMENT_SHADER, fsSrc));
      gl.linkProgram(pr);
      if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) {
        throw new Error('AuraGL link error: ' + gl.getProgramInfoLog(pr));
      }
      return pr;
    };

    this.pr = link(VS, FS);
    this.prKawase = link(VS, KAWASE_FS);
    this.prComp = link(VS, COMP_FS);

    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

    const getU = (pr, names) => {
      const m = {};
      for (const k of names) m[k] = gl.getUniformLocation(pr, k);
      return m;
    };
    this.u = getU(this.pr, [
      'uRes', 'uTime', 'uDpr', 'uDark', 'uMode', 'uBox', 'uRad', 'uLit',
      'uLevel', 'uHeight', 'uSpeed', 'uParam1', 'uParam2', 'uParam3',
      'uOuter', 'uMid', 'uCore', 'uRim',
    ]);
    this.uKawase = getU(this.prKawase, ['uTex', 'uTexel', 'uUvMax', 'uOff']);
    this.uComp = getU(this.prComp, ['uScene', 'uB1', 'uB2', 'uScMax', 'uB1Max', 'uB2Max', 'uScTexel', 'uB1Texel', 'uB2Texel', 'uDark']);

    this.w = 0;
    this.h = 0;
    this.targets = null;
  }

  _makeTex(w, h) {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, this.internalFmt, w, h, 0, gl.RGBA, this.texType, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  }

  _makeFbo(texs) {
    const gl = this.gl;
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    const bufs = [];
    texs.forEach((tex, i) => {
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, tex, 0);
      bufs.push(gl.COLOR_ATTACHMENT0 + i);
    });
    gl.drawBuffers(bufs);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return fbo;
  }

  _ensureTargets(W, H) {
    if (this.w >= W && this.h >= H && this.targets) return;
    const gl = this.gl;
    if (this.targets) {
      for (const k of Object.keys(this.targets)) {
        const t = this.targets[k];
        if (t.fbo) gl.deleteFramebuffer(t.fbo);
        if (t.tex) gl.deleteTexture(t.tex);
        if (t.tex2) gl.deleteTexture(t.tex2);
      }
    }
    this.w = Math.max(this.w, W);
    this.h = Math.max(this.h, H);
    this.cv.width = this.w;
    this.cv.height = this.h;

    const scTex = this._makeTex(this.w, this.h);
    const blTex = this._makeTex(this.w, this.h);
    const w1 = Math.max(4, this.w >> 1), h1 = Math.max(4, this.h >> 1);
    const w2 = Math.max(4, this.w >> 2), h2 = Math.max(4, this.h >> 2);
    const b1Tex = this._makeTex(w1, h1);
    const b2Tex = this._makeTex(w2, h2);
    this.targets = {
      scene: { fbo: this._makeFbo([scTex, blTex]), tex: scTex, tex2: blTex, w: this.w, h: this.h },
      b1: { fbo: this._makeFbo([b1Tex]), tex: b1Tex, w: w1, h: h1 },
      b2: { fbo: this._makeFbo([b2Tex]), tex: b2Tex, w: w2, h: h2 },
    };
  }

  renderTo(targetCtx, targetW, targetH, dpr, uniforms) {
    const gl = this.gl;
    if (!gl) return;
    this._ensureTargets(targetW, targetH);
    const T = this.targets;
    const w1 = Math.max(2, targetW >> 1), h1 = Math.max(2, targetH >> 1);
    const w2 = Math.max(2, targetW >> 2), h2 = Math.max(2, targetH >> 2);

    gl.disable(gl.BLEND);
    gl.enable(gl.SCISSOR_TEST);

    // Pass 1: Render Scene + Selective HDR Bloom Mask into MRT FBO
    gl.bindFramebuffer(gl.FRAMEBUFFER, T.scene.fbo);
    gl.viewport(0, 0, targetW, targetH);
    gl.scissor(0, 0, targetW, targetH);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(this.pr);

    const u = this.u;
    gl.uniform2f(u.uRes, targetW, targetH);
    gl.uniform1f(u.uTime, uniforms.time);
    gl.uniform1f(u.uDpr, dpr);
    gl.uniform1f(u.uDark, uniforms.dark ? 1.0 : 0.0);
    gl.uniform1i(u.uMode, uniforms.mode);
    gl.uniform4f(u.uBox, uniforms.box.cx, uniforms.box.cy, uniforms.box.hw, uniforms.box.hh);
    gl.uniform1f(u.uRad, uniforms.box.r ?? 12);
    gl.uniform1f(u.uLit, uniforms.lit);
    gl.uniform1f(u.uLevel, uniforms.level);
    gl.uniform1f(u.uHeight, uniforms.height);
    gl.uniform1f(u.uSpeed, uniforms.speed);
    gl.uniform1f(u.uParam1, uniforms.p1 ?? 0);
    gl.uniform1f(u.uParam2, uniforms.p2 ?? 0);
    gl.uniform1f(u.uParam3, uniforms.p3 ?? 0);
    gl.uniform3fv(u.uOuter, uniforms.pal.outer);
    gl.uniform3fv(u.uMid, uniforms.pal.mid);
    gl.uniform3fv(u.uCore, uniforms.pal.core);
    gl.uniform3fv(u.uRim, uniforms.pal.rim);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // Pass 2: Dual-Kawase Bloom Level 1 (1/2 res, strictly UV-clamped to sub-rect!)
    gl.bindFramebuffer(gl.FRAMEBUFFER, T.b1.fbo);
    gl.viewport(0, 0, w1, h1);
    gl.scissor(0, 0, w1, h1);
    gl.useProgram(this.prKawase);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, T.scene.tex2);
    gl.uniform1i(this.uKawase.uTex, 0);
    gl.uniform2f(this.uKawase.uTexel, 1 / T.scene.w, 1 / T.scene.h);
    gl.uniform2f(this.uKawase.uUvMax, targetW / T.scene.w, targetH / T.scene.h);
    gl.uniform1f(this.uKawase.uOff, 1.35);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // Pass 3: Dual-Kawase Bloom Level 2 (1/4 res)
    gl.bindFramebuffer(gl.FRAMEBUFFER, T.b2.fbo);
    gl.viewport(0, 0, w2, h2);
    gl.scissor(0, 0, w2, h2);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, T.b1.tex);
    gl.uniform2f(this.uKawase.uTexel, 1 / T.b1.w, 1 / T.b1.h);
    gl.uniform2f(this.uKawase.uUvMax, w1 / T.b1.w, h1 / T.b1.h);
    gl.uniform1f(this.uKawase.uOff, 1.95);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // Pass 4: ACES Filmic Composite to Screen Canvas
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, targetW, targetH);
    gl.scissor(0, 0, targetW, targetH);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(this.prComp);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, T.scene.tex);
    gl.uniform1i(this.uComp.uScene, 0);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, T.b1.tex);
    gl.uniform1i(this.uComp.uB1, 1);
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, T.b2.tex);
    gl.uniform1i(this.uComp.uB2, 2);
    gl.uniform2f(this.uComp.uScMax, targetW / T.scene.w, targetH / T.scene.h);
    gl.uniform2f(this.uComp.uB1Max, w1 / T.b1.w, h1 / T.b1.h);
    gl.uniform2f(this.uComp.uB2Max, w2 / T.b2.w, h2 / T.b2.h);
    gl.uniform2f(this.uComp.uScTexel, 1 / T.scene.w, 1 / T.scene.h);
    gl.uniform2f(this.uComp.uB1Texel, 1 / T.b1.w, 1 / T.b1.h);
    gl.uniform2f(this.uComp.uB2Texel, 1 / T.b2.w, 1 / T.b2.h);
    gl.uniform1f(this.uComp.uDark, uniforms.dark ? 1.0 : 0.0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.disable(gl.SCISSOR_TEST);

    targetCtx.clearRect(0, 0, targetW, targetH);
    targetCtx.drawImage(this.cv, 0, this.h - targetH, targetW, targetH, 0, 0, targetW, targetH);
  }
}

let shared = null;
const getSharedGL = () => (shared ||= new SharedGL());

class AuraLayer {
  constructor(parent, {
    mode = 'flameBar',
    palette = 'solar',
    height = 34,
    speed = 1.15,
    z = 1,
    quality = 1.0,
  } = {}) {
    this.cv = document.createElement('canvas');
    Object.assign(this.cv.style, {
      position: 'absolute',
      pointerEvents: 'none',
      zIndex: String(z),
      opacity: '0',
    });
    parent.appendChild(this.cv);
    this.ctx = this.cv.getContext('2d');
    this.mode = typeof mode === 'number' ? mode : AURA_MODES[mode];
    this.height = height;
    this.speed = speed;
    this.quality = quality;
    this.setPalette(palette);

    this.x = 0; this.y = 0; this.w = 0; this.h = 0;
    this.box = null;
    this.lit = 0;
    this.target = 0;
    this.level = 1;
    this.p1 = 0; this.p2 = 0; this.p3 = 0;
    this.visible = true;
    this.dirty = false;
    this.t0 = performance.now();
    this.stepped = false;
    this.dark = false;

    if (typeof IntersectionObserver !== 'undefined') {
      new IntersectionObserver((es) => {
        this.visible = es[0]?.isIntersecting ?? true;
      }, { rootMargin: '80px' }).observe(this.cv);
    }
  }

  setPalette(name) {
    const raw = typeof name === 'string' ? AURA_PALETTES[name] : name;
    this.pal = {
      outer: hexToVec3(raw.outer),
      mid: hexToVec3(raw.mid),
      core: hexToVec3(raw.core),
      rim: hexToVec3(raw.rim),
    };
  }

  place(x, y, w, h, box) {
    this.x = x; this.y = y; this.w = w; this.h = h; this.box = box;
    Object.assign(this.cv.style, {
      left: x + 'px',
      top: y + 'px',
      width: w + 'px',
      height: h + 'px',
    });
  }

  set on(v) { this.target = v ? 1 : 0; }
  snap(v) { this.lit = this.target = v; }

  render(now, dt) {
    if (!this.cv.isConnected || !this.box || this.w < 2 || this.h < 2) return;
    const rate = Math.min(1, dt * 10.5);
    this.lit += (this.target - this.lit) * rate;
    if (this.lit < 0.008 && this.target === 0) {
      this.lit = 0;
      if (this.dirty) {
        this.cv.style.opacity = '0';
        this.ctx.clearRect(0, 0, this.cv.width, this.cv.height);
        this.dirty = false;
      }
      return;
    }
    if (!this.visible) return;
    this.cv.style.opacity = '1';
    this.dirty = true;

    const glHost = getSharedGL();
    if (!glHost.gl) return;
    const dpr = glHost.isSoftware
      ? Math.min(0.5, this.quality)
      : Math.min(2.0, (window.devicePixelRatio || 1) * this.quality);
    const W = Math.max(2, Math.round(this.w * dpr));
    const H = Math.max(2, Math.round(this.h * dpr));
    if (this.cv.width !== W || this.cv.height !== H) {
      this.cv.width = W;
      this.cv.height = H;
    }

    let t = (now - this.t0) / 1000;
    if (this.stepped) t = Math.floor(t * 12) / 12;

    glHost.renderTo(this.ctx, W, H, dpr, {
      time: t,
      dark: this.dark,
      mode: this.mode,
      box: this.box,
      lit: Math.min(1, this.lit),
      level: this.level,
      height: this.height,
      speed: this.speed,
      p1: this.p1,
      p2: this.p2,
      p3: this.p3,
      pal: this.pal,
    });
  }
}

const layers = new Set();
let lastNow = performance.now();
let lastRenderAt = 0;
let lastTickMs = 0;
let started = false;

function tick(now) {
  const minGap = shared?.isSoftware
    ? Math.max(120, lastTickMs * 3)
    : (lastTickMs > 28 ? Math.min(120, lastTickMs * 2) : 0);
  if (now - lastRenderAt >= minGap) {
    const dt = Math.min(0.05, Math.max(0.001, (now - lastNow) / 1000));
    lastNow = now;
    const t0 = performance.now();
    for (const layer of layers) layer.render(now, dt);
    lastTickMs = performance.now() - t0;
    lastRenderAt = now;
  }
  requestAnimationFrame(tick);
}

function registerAura(layer) {
  layers.add(layer);
  if (!started) {
    started = true;
    lastNow = performance.now();
    requestAnimationFrame(tick);
  }
  return layer;
}

return { AURA_PALETTES, AURA_MODES, AuraLayer, registerAura };
})();

// --- engine/vfx-engine.js ---
const { VfxCanvas } = (() => {
// VfxEngine: High-DPI Canvas2D procedural Sakuga VFX engine.
// Renders realistic stepped-leader branching lightning, crescent energy slashes,
// hexagonal crystalline barrier shatters, 2-frame B&W impact starbursts, volumetric
// anime smoke, homing ki bolts, debris cubes, and progressive arcane seals.

const rnd = (a, b) => a + Math.random() * (b - a);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

function drawStar4(c, x, y, rLong, rShort, rot = 0) {
  c.save();
  c.translate(x, y);
  c.rotate(rot);
  c.beginPath();
  c.moveTo(0, -rLong);
  c.quadraticCurveTo(0, 0, rShort, 0);
  c.quadraticCurveTo(0, 0, 0, rLong);
  c.quadraticCurveTo(0, 0, -rShort, 0);
  c.quadraticCurveTo(0, 0, 0, -rLong);
  c.closePath();
  c.restore();
}

function buildFractalBolt(x1, y1, x2, y2, jag = 0.24, maxBranches = 5) {
  const L = Math.hypot(x2 - x1, y2 - y1) || 1;
  const branches = [];
  let branchCount = 0;

  function subdivide(ax, ay, bx, by, disp, depth, pts, level) {
    if (depth <= 0) {
      pts.push([bx, by]);
      return;
    }
    const dx = bx - ax, dy = by - ay;
    const segLen = Math.hypot(dx, dy) || 1;
    const nx = -dy / segLen, ny = dx / segLen;
    // Perpendicular offset + slight longitudinal kink for authentic stepped-leader plasma look
    const off = (Math.random() - 0.5) * disp;
    const along = 0.42 + Math.random() * 0.16;
    const mx = ax + dx * along + nx * off;
    const my = ay + dy * along + ny * off;

    subdivide(ax, ay, mx, my, disp * 0.54, depth - 1, pts, level);

    if (level < 2 && depth >= 2 && branchCount < maxBranches && Math.random() < (level === 0 ? 0.34 : 0.22)) {
      branchCount++;
      const baseAng = Math.atan2(by - ay, bx - ax);
      const forkAng = baseAng + (Math.random() < 0.5 ? -1 : 1) * rnd(0.32, 0.88);
      const forkLen = segLen * rnd(0.55, 1.05) * (level === 0 ? 0.85 : 0.65);
      const fx = mx + Math.cos(forkAng) * forkLen;
      const fy = my + Math.sin(forkAng) * forkLen;
      const bPts = [[mx, my]];
      subdivide(mx, my, fx, fy, disp * 0.58, Math.max(2, depth - 1), bPts, level + 1);
      branches.push({ pts: bPts, level: level + 1 });
    }

    subdivide(mx, my, bx, by, disp * 0.54, depth - 1, pts, level);
  }

  const main = [[x1, y1]];
  subdivide(x1, y1, x2, y2, L * jag * 1.15, 5, main, 0);
  return [{ pts: main, level: 0 }, ...branches];
}

// Single master RAF scheduler for all VfxCanvas instances
const canvases = new Set();
let rafStarted = false;

function masterTick(now) {
  for (const fx of canvases) fx.frame(now);
  requestAnimationFrame(masterTick);
}

class VfxCanvas {
  constructor(host, { z = 6, bleed = 0 } = {}) {
    this.host = host;
    this.bleed = bleed;
    this.cv = document.createElement('canvas');
    Object.assign(this.cv.style, {
      position: 'absolute',
      left: -bleed + 'px',
      top: -bleed + 'px',
      pointerEvents: 'none',
      zIndex: String(z),
    });
    host.appendChild(this.cv);
    this.ctx = this.cv.getContext('2d');
    this.items = [];
    this.persistent = [];
    this.stepped = false;
    this.dark = false;
    this.dirty = false;
    this.visible = true;

    if (typeof IntersectionObserver !== 'undefined') {
      new IntersectionObserver((es) => {
        this.visible = es[0]?.isIntersecting ?? true;
      }, { rootMargin: '120px' }).observe(this.cv);
    }

    canvases.add(this);
    if (!rafStarted) {
      rafStarted = true;
      requestAnimationFrame(masterTick);
    }
  }

  size() {
    const w = this.host.clientWidth + this.bleed * 2;
    const h = this.host.clientHeight + this.bleed * 2;
    const d = Math.min(2, window.devicePixelRatio || 1);
    const W = Math.max(2, Math.round(w * d));
    const H = Math.max(2, Math.round(h * d));
    if (this.cv.width !== W || this.cv.height !== H) {
      this.cv.width = W;
      this.cv.height = H;
      this.cv.style.width = w + 'px';
      this.cv.style.height = h + 'px';
    }
    this.ctx.setTransform(d, 0, 0, d, this.bleed * d, this.bleed * d);
  }

  add(item) {
    item.t0 = performance.now() + (item.delay || 0);
    this.items.push(item);
    return item;
  }

  addPersistent(drawFn) {
    this.persistent.push(drawFn);
    return () => {
      const i = this.persistent.indexOf(drawFn);
      if (i >= 0) this.persistent.splice(i, 1);
    };
  }

  clear() {
    this.items.length = 0;
    this.dirty = true;
  }

  destroy() {
    this.clear();
    this.persistent.length = 0;
    canvases.delete(this);
    this.cv?.remove();
  }

  frame(now) {
    const hasWork = this.items.length > 0 || this.persistent.length > 0;
    if (!hasWork) {
      if (this.dirty) {
        this.size();
        this.ctx.clearRect(-this.bleed, -this.bleed, this.host.clientWidth + this.bleed * 2, this.host.clientHeight + this.bleed * 2);
        this.dirty = false;
      }
      return;
    }
    if (!this.visible && this.items.length === 0) return;

    this.size();
    this.dirty = true;
    const c = this.ctx;
    c.clearRect(-this.bleed, -this.bleed, this.host.clientWidth + this.bleed * 2, this.host.clientHeight + this.bleed * 2);
    const T = this.stepped ? Math.floor(now / 83.33) * 83.33 : now;

    for (const fn of this.persistent) fn(c, T, this.dark);

    this.items = this.items.filter((it) => {
      const k = (T - it.t0) / it.dur;
      if (k >= 1) {
        if (it.onDone && !it._done) {
          it._done = true;
          it.onDone();
        }
        return false;
      }
      if (k >= 0) {
        c.save();
        it.draw(c, clamp(k, 0, 1), T, this.dark);
        c.restore();
      }
      return true;
    });
  }

  // -------------------------------------------------------------------------
  // 1. REALISTIC STEPPED-LEADER BRANCHING LIGHTNING WITH CONTACT NODES
  // -------------------------------------------------------------------------
  bolt(x1, y1, x2, y2, {
    dur = 270,
    width = 2.6,
    jag = 0.22,
    coreColor = '#ffffff',
    midColor = '#66e4ff',
    outerColor = '#2542e8',
    outerColorDark = '#3a86ff',
    anchorFlare = true,
    taper = 'both', // 'both' | 'tip' | 'none'
    delay = 0,
  } = {}) {
    let paths = buildFractalBolt(x1, y1, x2, y2, jag, 5);
    let lastRe = 0;

    // Realistic double-strike lightning strobe envelope:
    // blinding initial strike -> dim -> sudden re-strike -> ionized fadeout
    const strobe = (k) => {
      if (k < 0.14) return 1.0;
      if (k < 0.25) return 0.28;
      if (k < 0.40) return 0.96;
      if (k < 0.56) return 0.42;
      if (k < 0.66) return 0.78;
      return Math.max(0, (1 - (k - 0.66) / 0.34) * 0.72);
    };

    return this.add({
      dur,
      delay,
      draw(c, k, T, dark) {
        if (T - lastRe > 72 && k > 0.22 && k < 0.72 && Math.random() < 0.65) {
          paths = buildFractalBolt(x1, y1, x2, y2, jag * 1.08, 4);
          lastRe = T;
        }
        const a = strobe(k);
        if (a <= 0.01) return;

        c.lineCap = 'round';
        c.lineJoin = 'round';

        const drawPass = (strokeStyle, multW, alphaMult, comp = 'source-over') => {
          c.save();
          c.globalCompositeOperation = comp;
          c.strokeStyle = strokeStyle;
          for (const { pts, level } of paths) {
            const n = pts.length - 1;
            const lvScale = level === 0 ? 1.0 : level === 1 ? 0.52 : 0.30;
            for (let i = 0; i < n; i++) {
              const u = (i + 0.5) / n;
              let tap = 1.0;
              if (level > 0 || taper === 'tip') {
                tap = Math.max(0.18, 1.0 - u * 0.85);
              } else if (taper === 'both') {
                tap = 0.58 + 0.52 * Math.sin(u * Math.PI);
              }
              const w = Math.max(0.45, width * lvScale * tap * multW);
              c.globalAlpha = clamp(a * alphaMult * (level === 0 ? 1 : 0.82), 0, 1);
              c.lineWidth = w;
              c.beginPath();
              c.moveTo(pts[i][0], pts[i][1]);
              c.lineTo(pts[i + 1][0], pts[i + 1][1]);
              c.stroke();
            }
          }
          c.restore();
        };

        if (dark) {
          drawPass(outerColorDark, 4.6, 0.17, 'lighter');
          drawPass(midColor, 2.0, 0.56, 'lighter');
          drawPass(coreColor, 0.72, 1.0, 'lighter');
        } else {
          // Razor-sharp high-voltage anime lightning on Warm Paper:
          // subtle atmospheric blue corona + crisp cobalt channel + hair-thin blazing white core
          drawPass(outerColor, 3.6, 0.11, 'source-over');
          drawPass(outerColor, 1.65, 0.72, 'source-over');
          drawPass(midColor, 1.05, 0.94, 'source-over');
          drawPass(coreColor, 0.48, 1.0, 'source-over');
        }

        // Anchor contact star flares where the arc bites into the UI rim
        if (anchorFlare && k < 0.65) {
          const fs = (1 - k / 0.65) * a;
          const pts = [[x1, y1], [x2, y2]];
          for (const [ax, ay] of pts) {
            c.save();
            c.globalCompositeOperation = dark ? 'lighter' : 'source-over';
            c.globalAlpha = fs * 0.65;
            c.fillStyle = dark ? midColor : outerColor;
            drawStar4(c, ax, ay, 9 * fs + 3, 2.2 * fs + 0.8, 0.2);
            c.fill();
            c.globalAlpha = fs;
            c.fillStyle = '#ffffff';
            drawStar4(c, ax, ay, 5.5 * fs + 2, 1.3 * fs + 0.5, 0.2);
            c.fill();
            c.restore();
          }
        }
      },
    });
  }

  // -------------------------------------------------------------------------
  // 2. SAKUGA CRESCENT ENERGY SLASH (TABS, CHECKBOX, TOAST DISMISS)
  // -------------------------------------------------------------------------
  slash(x1, y1, x2, y2, {
    dur = 280,
    bend = -28,
    width = 16,
    color = '#e8194a',
    midColor = '#ffbe2e',
    coreColor = '#ffffff',
    inkColor = '#2a0918',
    delay = 0,
  } = {}) {
    const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
    const dx = x2 - x1, dy = y2 - y1;
    const L = Math.hypot(dx, dy) || 1;
    const nx = -dy / L, ny = dx / L;
    const cx = mx + nx * bend, cy = my + ny * bend;

    const ptAt = (u) => {
      const iu = 1 - u;
      return [
        iu * iu * x1 + 2 * iu * u * cx + u * u * x2,
        iu * iu * y1 + 2 * iu * u * cy + u * u * y2,
      ];
    };
    const normAt = (u) => {
      const tx = 2 * (1 - u) * (cx - x1) + 2 * u * (x2 - cx);
      const ty = 2 * (1 - u) * (cy - y1) + 2 * u * (y2 - cy);
      const tl = Math.hypot(tx, ty) || 1;
      return [-ty / tl, tx / tl];
    };

    const drawRibbon = (c, u0, u1, maxW, fill) => {
      const steps = 18;
      const top = [], bot = [];
      for (let i = 0; i <= steps; i++) {
        const f = i / steps;
        const u = u0 + (u1 - u0) * f;
        const [px, py] = ptAt(u);
        const [nnx, nny] = normAt(u);
        // Taper sharply at both ends, swell dramatically slightly ahead of middle (anime blade sweep!)
        const profile = Math.pow(Math.sin(f * Math.PI), 0.72) * (0.65 + 0.55 * f);
        const hw = maxW * profile * 0.5;
        top.push([px + nnx * hw, py + nny * hw]);
        bot.push([px - nnx * hw, py - nny * hw]);
      }
      c.beginPath();
      c.moveTo(top[0][0], top[0][1]);
      for (let i = 1; i < top.length; i++) c.lineTo(top[i][0], top[i][1]);
      for (let i = bot.length - 1; i >= 0; i--) c.lineTo(bot[i][0], bot[i][1]);
      c.closePath();
      c.fillStyle = fill;
      c.fill();
    };

    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        // Head rockets ahead quickly, tail chases and whips closed
        const head = clamp(Math.pow(k * 1.45, 0.55), 0, 1);
        const tail = clamp((k - 0.16) / 0.84, 0, 1);
        const fade = k < 0.6 ? 1 : 1 - (k - 0.6) / 0.4;
        if (head - tail < 0.02) return;

        const curW = width * (1 - k * 0.45);
        c.save();
        if (dark) {
          c.globalCompositeOperation = 'lighter';
          c.globalAlpha = fade * 0.35;
          drawRibbon(c, tail, head, curW * 2.1, color);
        } else {
          c.globalAlpha = fade * 0.25;
          drawRibbon(c, tail, head, curW * 1.75, color);
          c.globalAlpha = fade * 0.75;
          drawRibbon(c, tail, head, curW * 1.15, inkColor);
        }
        c.globalAlpha = fade * 0.96;
        drawRibbon(c, tail, head, curW, color);
        c.globalAlpha = fade;
        drawRibbon(c, tail, head, curW * 0.62, midColor);
        drawRibbon(c, tail, head, curW * 0.32, coreColor);
        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 3. HEXAGONAL CRYSTALLINE GUARD-BARRIER SHATTER (CHECKBOX OVERDRIVE)
  // -------------------------------------------------------------------------
  hexShatter(x, y, radius = 34, { dur = 580, delay = 0 } = {}) {
    // Pre-build 14 irregular crystal shards tiled radially around the hex barrier
    const shards = [];
    const n = 14;
    for (let i = 0; i < n; i++) {
      const a0 = (i / n) * Math.PI * 2 + rnd(-0.1, 0.1);
      const a1 = a0 + rnd(0.28, 0.56);
      const rIn = rnd(0.15, 0.48) * radius;
      const rOut = rnd(0.75, 1.12) * radius;
      const midA = (a0 + a1) / 2;
      const dist0 = (rIn + rOut) * 0.5;
      const px0 = Math.cos(midA) * dist0;
      const py0 = Math.sin(midA) * dist0;
      // Local vertices around shard centroid
      const poly = [
        [Math.cos(a0) * rIn - px0, Math.sin(a0) * rIn - py0],
        [Math.cos(a0) * rOut - px0, Math.sin(a0) * rOut - py0],
        [Math.cos(a1) * rOut - px0, Math.sin(a1) * rOut - py0],
        [Math.cos(a1) * rIn - px0, Math.sin(a1) * rIn - py0],
      ];
      shards.push({
        px0, py0, poly,
        vx: Math.cos(midA) * rnd(110, 235),
        vy: Math.sin(midA) * rnd(110, 235) - rnd(20, 65),
        rotSpd: rnd(-11, 11),
        flipSpd: rnd(5, 13),
        tint: i % 3 === 0 ? '#a8f8ff' : i % 3 === 1 ? '#3ee0ff' : '#c4a8ff',
      });
    }

    // Internal fracture crack spokes
    const cracks = [...Array(7)].map((_, i) => {
      const a = (i / 7) * Math.PI * 2 + rnd(-0.2, 0.2);
      const pts = [[0, 0]];
      let r = 0;
      for (let s = 1; s <= 3; s++) {
        r = (s / 3) * radius;
        const aa = a + rnd(-0.22, 0.22);
        pts.push([Math.cos(aa) * r, Math.sin(aa) * r]);
      }
      return pts;
    });

    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        if (k < 0.24) {
          // Phase 1: Glowing hexagonal shield flashes & cracks violently!
          const p = k / 0.24;
          c.save();
          c.translate(x, y);
          c.beginPath();
          for (let i = 0; i < 6; i++) {
            const a = (i / 6) * Math.PI * 2 - Math.PI / 6;
            const px = Math.cos(a) * radius * (0.94 + 0.1 * p);
            const py = Math.sin(a) * radius * (0.94 + 0.1 * p);
            i === 0 ? c.moveTo(px, py) : c.lineTo(px, py);
          }
          c.closePath();
          c.fillStyle = dark ? 'rgba(56, 224, 255, 0.24)' : 'rgba(32, 190, 240, 0.22)';
          c.fill();
          c.strokeStyle = dark ? '#7ef4ff' : '#1680c8';
          c.lineWidth = 2.6;
          c.stroke();

          // Luminous fracture lines shooting outward from impact point
          c.strokeStyle = '#ffffff';
          c.lineWidth = 2.2;
          for (const pts of cracks) {
            c.beginPath();
            c.moveTo(pts[0][0], pts[0][1]);
            for (let i = 1; i < pts.length; i++) c.lineTo(pts[i][0] * (0.4 + 0.65 * p), pts[i][1] * (0.4 + 0.65 * p));
            c.stroke();
          }
          c.restore();
          return;
        }

        // Phase 2: Rotating translucent 3D-foreshortened crystal shards explode outward!
        const pk = (k - 0.24) / 0.76;
        const t = pk * (dur * 0.76) / 1000;
        const fade = pk < 0.55 ? 1 : 1 - (pk - 0.55) / 0.45;
        const drag = (1 - Math.exp(-t * 3.8)) / 3.8;

        for (const s of shards) {
          const sx = x + s.px0 + s.vx * drag;
          const sy = y + s.py0 + s.vy * drag + 220 * t * t;
          const rot = s.rotSpd * t;
          const scaleY = 0.28 + 0.72 * Math.abs(Math.cos(s.flipSpd * t));

          c.save();
          c.translate(sx, sy);
          c.rotate(rot);
          c.scale(1, scaleY);
          c.globalAlpha = fade * 0.92;
          c.beginPath();
          c.moveTo(s.poly[0][0], s.poly[0][1]);
          for (let i = 1; i < s.poly.length; i++) c.lineTo(s.poly[i][0], s.poly[i][1]);
          c.closePath();
          c.fillStyle = s.tint;
          c.fill();
          // Bright crystalline facet edge + crisp dark refraction line on light paper
          c.strokeStyle = dark ? '#ffffff' : '#1b3b72';
          c.lineWidth = 1.4;
          c.stroke();
          c.restore();
        }
      },
    });
  }

  // -------------------------------------------------------------------------
  // 4. UPGRADE 02 · SAKUGA 2-FRAME POLAR SPEED-LINE IMPACT FLASH + REFRACTIVE GLASS SHOCKWAVE
  // Inspired by MirzaBeig/Anime-Speed-Lines & GarrettGunnell/Post-Processing:
  // Frame 1-2: Localized high-contrast B&W polar manga speed lines + jagged ink starburst
  //            + neon elemental shock ring + crackling electric fracture bolts!
  // Frame 3+:  Expanding chromatic glass shockwave bubble (warped lens grid + RGB rim split)
  //            + diagonal cel smoke wisps + drifting bokeh embers!
  // -------------------------------------------------------------------------
  impactFrame(x, y, { rMax = 136, spikes = 28, dur = 480, colors = ['#24f0ff', '#a84dff', '#ffca2c', '#ffffff'], delay = 0 } = {}) {
    const rays = [...Array(spikes)].map((_, i) => {
      const a = (i / spikes) * Math.PI * 2 + rnd(-0.08, 0.08);
      return {
        a,
        len: rnd(0.56, 1.06),
        w: rnd(0.028, 0.074),
        col: colors[i % colors.length],
      };
    });
    const speedLines = [...Array(56)].map((_, i) => ({
      a: (i / 56) * Math.PI * 2 + rnd(-0.025, 0.025),
      inR: rnd(0.32, 0.62),
      w: rnd(0.010, 0.036),
    }));
    const cracks = [...Array(4)].map((_, i) => {
      const baseA = i * (Math.PI * 0.5) + rnd(-0.35, 0.35);
      const pts = [];
      for (let s = 0; s <= 6; s++) {
        const u = s / 6;
        const a = baseA + (s > 0 && s < 6 ? rnd(-0.22, 0.22) : 0);
        pts.push({ a, r: u * 0.96 });
      }
      return pts;
    });
    const embers = [...Array(14)].map(() => ({
      a: rnd(0, Math.PI * 2),
      dist0: rnd(0.28, 0.62),
      dist1: rnd(0.88, 1.28),
      sz: rnd(2.2, 5.2),
      col: colors[Math.floor(rnd(0, colors.length))],
    }));

    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        const priCol = colors[0] || '#24f0ff';
        const secCol = colors[1] || '#a84dff';
        const goldCol = colors[2] || '#ffca2c';

        // BEAT 2 · FRAMES 1–2 (k < 0.24): Stark B&W Polar Manga Speed Lines + Elemental Halo + Cracks!
        if (k < 0.24) {
          const invertPhase = k < 0.12;
          const pop = 0.84 + 0.20 * (k / 0.24);
          const R = rMax * pop;

          c.save();
          c.translate(x, y);
          // Localized circular impact clip so the flash punches dramatically without covering the whole page
          c.beginPath();
          c.arc(0, 0, R, 0, Math.PI * 2);
          c.clip();

          // Stark high-contrast impact backdrop
          c.fillStyle = invertPhase ? '#ffffff' : '#0b0a14';
          c.fillRect(-R, -R, R * 2, R * 2);

          // 56 razor-sharp polar manga speed-line wedges converging from perimeter to core
          c.fillStyle = invertPhase ? '#090812' : '#ffffff';
          for (const sl of speedLines) {
            const rIn = R * sl.inR;
            c.beginPath();
            c.moveTo(Math.cos(sl.a - sl.w) * (R * 1.05), Math.sin(sl.a - sl.w) * (R * 1.05));
            c.lineTo(Math.cos(sl.a) * rIn, Math.sin(sl.a) * rIn);
            c.lineTo(Math.cos(sl.a + sl.w) * (R * 1.05), Math.sin(sl.a + sl.w) * (R * 1.05));
            c.closePath();
            c.fill();
          }

          // Jagged high-contrast anime impact explosion silhouette
          c.beginPath();
          for (let i = 0; i < spikes; i++) {
            const r1 = rays[i];
            const outerR = R * r1.len * 0.88;
            const innerR = R * (i % 2 === 0 ? 0.24 : 0.34);
            const aMid = r1.a + Math.PI / spikes;
            const ox = Math.cos(r1.a) * outerR, oy = Math.sin(r1.a) * outerR;
            const ix = Math.cos(aMid) * innerR, iy = Math.sin(aMid) * innerR;
            i === 0 ? c.moveTo(ox, oy) : c.lineTo(ox, oy);
            c.lineTo(ix, iy);
          }
          c.closePath();
          c.fillStyle = invertPhase ? '#090812' : '#ffffff';
          c.fill();

          // Blinding inner white/inverted impact burst core
          c.beginPath();
          c.arc(0, 0, R * (invertPhase ? 0.28 : 0.22), 0, Math.PI * 2);
          c.fillStyle = invertPhase ? '#ffffff' : '#090812';
          c.fill();

          // Luminous elemental neon shock ring slicing cleanly over the stark B&W speed lines!
          c.save();
          c.strokeStyle = priCol;
          c.lineWidth = 6.5;
          c.shadowColor = priCol;
          c.shadowBlur = 22;
          c.beginPath();
          c.arc(0, 0, R * 0.62, 0, Math.PI * 2);
          c.stroke();
          c.strokeStyle = '#ffffff';
          c.lineWidth = 2.0;
          c.stroke();
          c.restore();

          // Crackling jagged white/elemental fracture lightning cutting across the impact frame!
          c.save();
          c.strokeStyle = '#ffffff';
          c.shadowColor = priCol;
          c.shadowBlur = 12;
          c.lineWidth = 2.6;
          c.lineJoin = 'miter';
          for (const pts of cracks) {
            c.beginPath();
            for (let i = 0; i < pts.length; i++) {
              const px = Math.cos(pts[i].a) * R * pts[i].r;
              const py = Math.sin(pts[i].a) * R * pts[i].r;
              i === 0 ? c.moveTo(px, py) : c.lineTo(px, py);
            }
            c.stroke();
          }
          c.restore();

          c.restore();
          return;
        }

        // BEAT 3 · AFTERMATH (k >= 0.24): Chromatic Refractive Glass Shockwave Bubble + Ember Drift!
        const pk = (k - 0.24) / 0.76;
        const ease = 1 - Math.pow(1 - pk, 3);
        const fade = Math.pow(1 - pk, 1.25);
        const bubR = rMax * (0.44 + 0.72 * ease);

        c.save();
        c.translate(x, y);

        // 1. Subtle warped refractive lens-grid curves inside the glass shockwave sphere!
        if (fade > 0.08) {
          c.save();
          c.beginPath();
          c.arc(0, 0, bubR, 0, Math.PI * 2);
          c.clip();

          // Subtle luminous spherical glass interior gradient
          const gIn = c.createRadialGradient(0, 0, bubR * 0.52, 0, 0, bubR);
          gIn.addColorStop(0, 'rgba(255,255,255,0)');
          gIn.addColorStop(0.76, dark ? 'rgba(255,255,255,0.03)' : 'rgba(20,16,38,0.02)');
          gIn.addColorStop(0.94, priCol);
          gIn.addColorStop(1, 'rgba(255,255,255,0)');
          c.globalAlpha = fade * (dark ? 0.24 : 0.14);
          c.fillStyle = gIn;
          c.fillRect(-bubR, -bubR, bubR * 2, bubR * 2);

          // Warped fisheye refractive grid lines bending cleanly across the shockwave lens!
          c.strokeStyle = dark ? 'rgba(180, 232, 255, 0.22)' : 'rgba(40, 32, 68, 0.12)';
          c.lineWidth = 1;
          c.globalAlpha = fade * (1 - pk * 0.5);
          const step = Math.max(18, bubR * 0.26);
          for (let g = -bubR; g <= bubR; g += step) {
            const bend = (g / bubR) * bubR * 0.22 * (1 - pk * 0.4);
            c.beginPath();
            c.moveTo(-bubR, g);
            c.quadraticCurveTo(0, g + bend, bubR, g);
            c.stroke();
            c.beginPath();
            c.moveTo(g, -bubR);
            c.quadraticCurveTo(g + bend, 0, g, bubR);
            c.stroke();
          }

          // Diagonal translucent anime cel smoke wisp drifting across the glass sphere
          c.save();
          c.rotate(-0.62);
          const smGrad = c.createLinearGradient(-bubR, 0, bubR, 0);
          smGrad.addColorStop(0, 'rgba(255,255,255,0)');
          smGrad.addColorStop(0.5, dark ? 'rgba(220,235,255,0.28)' : 'rgba(60,55,88,0.14)');
          smGrad.addColorStop(1, 'rgba(255,255,255,0)');
          c.globalAlpha = fade * 0.65;
          c.fillStyle = smGrad;
          c.beginPath();
          c.ellipse(bubR * 0.15 * pk, -bubR * 0.08, bubR * 0.85, 11 * (1 - pk * 0.4), 0, 0, Math.PI * 2);
          c.fill();
          c.restore();

          c.restore();
        }

        // 2. Chromatic RGB Dispersion Shockwave Bubble Rim (shifted cyan/magenta/gold Fresnel edges!)
        if (dark) c.globalCompositeOperation = 'lighter';
        const rimW = Math.max(1.2, (7.5 - 5.5 * pk));
        // Shifted secondary chromatic edge (inner-offset)
        c.globalAlpha = fade * (dark ? 0.72 : 0.48);
        c.strokeStyle = secCol;
        c.lineWidth = rimW * 0.85;
        c.beginPath();
        c.arc(2.4 * (1 - pk * 0.5), 1.6 * (1 - pk * 0.5), Math.max(2, bubR - 2.2), 0, Math.PI * 2);
        c.stroke();

        // Outer primary luminous refractive glass edge
        c.globalAlpha = fade * (dark ? 0.92 : 0.72);
        c.strokeStyle = priCol;
        c.lineWidth = rimW;
        if (dark) { c.shadowColor = priCol; c.shadowBlur = 14; }
        c.beginPath();
        c.arc(0, 0, bubR, 0, Math.PI * 2);
        c.stroke();

        // Razor white Fresnel glass specular arcs (upper-left & lower-right)
        c.shadowBlur = 0;
        c.globalAlpha = fade * 0.88;
        c.strokeStyle = '#ffffff';
        c.lineWidth = Math.max(1.0, rimW * 0.36);
        c.beginPath();
        c.arc(0, 0, bubR - 0.5, -Math.PI * 0.82, -Math.PI * 0.24);
        c.stroke();
        c.beginPath();
        c.arc(0, 0, bubR - 0.5, Math.PI * 0.16, Math.PI * 0.64);
        c.stroke();

        // 3. Fast fading inner luminous speed rays (first half of aftermath)
        if (pk < 0.55) {
          const rk = pk / 0.55;
          for (let i = 0; i < rays.length; i += 2) {
            const r = rays[i];
            const rStart = rMax * (0.22 + 0.48 * rk);
            const rEnd = rMax * r.len * (0.68 + 0.38 * rk);
            const hw = r.w * (1 - rk * 0.75);
            c.globalAlpha = (1 - rk) * 0.68;
            c.beginPath();
            c.moveTo(Math.cos(r.a - hw) * rStart, Math.sin(r.a - hw) * rStart);
            c.lineTo(Math.cos(r.a) * rEnd, Math.sin(r.a) * rEnd);
            c.lineTo(Math.cos(r.a + hw) * rStart, Math.sin(r.a + hw) * rStart);
            c.closePath();
            c.fillStyle = r.col;
            c.fill();
          }
        }

        // 4. Drifting elongated golden/elemental bokeh embers around the glass shockwave
        for (const e of embers) {
          const dist = rMax * (e.dist0 + (e.dist1 - e.dist0) * ease);
          const ex = Math.cos(e.a) * dist;
          const ey = Math.sin(e.a) * dist - pk * 14;
          c.save();
          c.translate(ex, ey);
          c.rotate(e.a);
          c.globalAlpha = fade * 0.92;
          c.fillStyle = e.col;
          c.beginPath();
          c.ellipse(0, 0, e.sz * 1.45, e.sz * 0.58, 0, 0, Math.PI * 2);
          c.fill();
          c.fillStyle = '#ffffff';
          c.beginPath();
          c.ellipse(0, 0, e.sz * 0.65, e.sz * 0.25, 0, 0, Math.PI * 2);
          c.fill();
          c.restore();
        }

        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 4B. ANTICIPATION SPACE-COMPRESSION ARCS Panel 1!)
  // Concentric twin gravitational compression waves pulling inward on both sides of a pill
  // -------------------------------------------------------------------------
  compressRings(x, y, { hw = 74, hh = 26, dur = 360, pri = '#24f0ff', sec = '#a84dff', delay = 0 } = {}) {
    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        const pull = 1 - Math.pow(k, 1.5);
        const alpha = Math.sin(k * Math.PI) * (dark ? 0.82 : 0.62);
        if (alpha <= 0.01) return;
        c.save();
        c.translate(x, y);
        if (dark) c.globalCompositeOperation = 'lighter';
        for (let i = 0; i < 3; i++) {
          const pad = (12 + i * 16) * (0.28 + 0.72 * pull);
          const rx = hw + pad;
          const ry = hh + pad * 0.85;
          c.globalAlpha = alpha * (1 - i * 0.25);
          c.strokeStyle = i % 2 === 0 ? pri : sec;
          c.lineWidth = Math.max(1.1, 2.4 - i * 0.5);
          // Left inward compression parenthesis
          c.beginPath();
          c.ellipse(0, 0, rx, ry, 0, Math.PI * 0.64, Math.PI * 1.36);
          c.stroke();
          // Right inward compression parenthesis
          c.beginPath();
          c.ellipse(0, 0, rx, ry, 0, -Math.PI * 0.36, Math.PI * 0.36);
          c.stroke();
        }
        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 5. ANISOTROPIC SHOCKWAVE RING (CIRCULAR OR TILTED PERSPECTIVE WAVE)
  // -------------------------------------------------------------------------
  ring(x, y, {
    r0 = 12,
    r1 = 96,
    dur = 380,
    color = '#ffbe2e',
    outerColor = '#e8194a',
    width = 8,
    aspect = 1.0,
    tilt = 0,
    delay = 0,
  } = {}) {
    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        const ease = 1 - Math.pow(1 - k, 3);
        const r = r0 + (r1 - r0) * ease;
        const w = Math.max(0.8, width * (1 - k * 0.88));
        const a = 1 - k * k;

        c.save();
        c.translate(x, y);
        c.rotate(tilt);
        c.scale(1, aspect);
        if (dark) c.globalCompositeOperation = 'lighter';

        c.beginPath();
        c.arc(0, 0, r, 0, Math.PI * 2);

        // Soft outer luminous bloom (sleeker on light paper so it stays crisp and translucent)
        const paperThin = dark ? 1.0 : 0.68;
        c.strokeStyle = outerColor;
        c.globalAlpha = a * (dark ? 0.34 : 0.20);
        c.lineWidth = w * 2.4 * paperThin;
        c.stroke();

        // Crisp colored plasma shell
        c.strokeStyle = color;
        c.globalAlpha = a * (dark ? 0.94 : 0.85);
        c.lineWidth = w * 1.05 * paperThin;
        c.stroke();

        // Incandescent white-hot inner edge
        c.strokeStyle = '#ffffff';
        c.globalAlpha = a;
        c.lineWidth = Math.max(0.8, w * 0.36 * paperThin);
        c.stroke();
        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 6. MOTION-STRETCHED ANIME SPARKS & DEBRIS CUBES
  // -------------------------------------------------------------------------
  sparks(x, y, {
    n = 16,
    speed = 240,
    dur = 520,
    colors = ['#ffbe2e', '#ff2855', '#34d8ff', '#ffffff'],
    dir = 0,
    spread = Math.PI * 2,
    size = 4.5,
    gravity = 190,
    debris = false,
    delay = 0,
  } = {}) {
    const ps = [...Array(n)].map((_, i) => {
      const ang = dir + rnd(-spread / 2, spread / 2);
      const spd = speed * rnd(0.38, 1.15);
      return {
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd,
        col: colors[i % colors.length],
        sz: size * rnd(0.65, 1.35),
        rot: rnd(0, Math.PI * 2),
        rotV: rnd(-10, 10),
        isCube: debris && i % 3 === 0,
      };
    });

    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        const t = (k * dur) / 1000;
        const dragRate = 3.4;
        const dragDist = (1 - Math.exp(-t * dragRate)) / dragRate;
        const velFactor = Math.exp(-t * dragRate);
        const fade = k < 0.55 ? 1 : 1 - (k - 0.55) / 0.45;

        c.save();
        for (const p of ps) {
          const px = x + p.vx * dragDist;
          const py = y + p.vy * dragDist + 0.5 * gravity * t * t;

          if (p.isCube) {
            // Iconic rotating angular impact debris cube!
            const s = p.sz * 1.45 * (1 - k * 0.55);
            c.save();
            c.translate(px, py);
            c.rotate(p.rot + p.rotV * t);
            c.globalAlpha = fade;
            c.fillStyle = dark ? '#2a3048' : '#262033';
            c.fillRect(-s * 0.5, -s * 0.5, s, s * 0.72);
            c.fillStyle = p.col;
            c.fillRect(-s * 0.5, -s * 0.5, s, s * 0.26);
            c.restore();
            continue;
          }

          // Motion-stretched glowing spark streak
          const vxNow = p.vx * velFactor;
          const vyNow = p.vy * velFactor + gravity * t;
          const tailLen = 0.042;
          const tx = px - vxNow * tailLen;
          const ty = py - vyNow * tailLen;

          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          c.lineCap = 'round';
          // Outer streak glow
          c.strokeStyle = p.col;
          c.globalAlpha = fade * (dark ? 0.5 : 0.4);
          c.lineWidth = p.sz * 1.65 * (1 - k * 0.5);
          c.beginPath();
          c.moveTo(tx, ty);
          c.lineTo(px, py);
          c.stroke();

          // Vivid mid streak
          c.globalAlpha = fade * 0.95;
          c.lineWidth = p.sz * 0.85 * (1 - k * 0.5);
          c.stroke();

          // White-hot leading head
          c.strokeStyle = '#ffffff';
          c.globalAlpha = fade;
          c.lineWidth = Math.max(0.8, p.sz * 0.38 * (1 - k * 0.5));
          c.beginPath();
          c.moveTo((tx + px) * 0.5, (ty + py) * 0.5);
          c.lineTo(px, py);
          c.stroke();
          c.restore();
        }
        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 7. VOLUMETRIC CEL-COMPOSITED ANIME SMOKE BILLOWS
  // -------------------------------------------------------------------------
  smoke(x, y, { n = 8, dur = 760, r = 14, spread = 24, rise = 44, tint = 'cool', delay = 0 } = {}) {
    const puffs = [...Array(n)].map((_, i) => {
      const a = (i / n) * Math.PI * 2 + rnd(-0.35, 0.35);
      return {
        ox: Math.cos(a) * rnd(0.25, 1) * spread,
        oy: Math.sin(a) * rnd(0.2, 0.8) * spread * 0.6,
        vx: Math.cos(a) * rnd(18, 52),
        vy: -rnd(rise * 0.55, rise * 1.25),
        r: r * rnd(0.75, 1.38),
        phase: rnd(0, 6.28),
      };
    });

    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        const t = (k * dur) / 1000;
        const swell = k < 0.28 ? 0.45 + (k / 0.28) * 0.72 : 1.17 + (k - 0.28) * 0.32;
        const fade = k < 0.32 ? k / 0.32 : Math.pow(1 - (k - 0.32) / 0.68, 1.35);

        for (const p of puffs) {
          const px = x + p.ox + p.vx * t * 0.75 + Math.sin(t * 4 + p.phase) * 3;
          const py = y + p.oy + p.vy * t;
          const rad = p.r * swell;

          // Layered two-tone anime vapor puff: soft shaded core + warm top-lit rim
          const g = c.createRadialGradient(px - rad * 0.25, py - rad * 0.28, rad * 0.08, px, py, rad);
          if (dark) {
            const cHi = tint === 'spectral' ? `rgba(180, 245, 225, ${0.55 * fade})` : `rgba(210, 206, 232, ${0.52 * fade})`;
            const cLo = tint === 'spectral' ? `rgba(92, 74, 155, ${0.28 * fade})` : `rgba(108, 102, 134, ${0.26 * fade})`;
            g.addColorStop(0, cHi);
            g.addColorStop(0.62, cLo);
            g.addColorStop(1, 'rgba(80, 76, 110, 0)');
          } else {
            const cHi = tint === 'spectral' ? `rgba(145, 210, 194, ${0.65 * fade})` : `rgba(220, 214, 228, ${0.72 * fade})`;
            const cLo = tint === 'spectral' ? `rgba(96, 84, 136, ${0.42 * fade})` : `rgba(132, 124, 148, ${0.42 * fade})`;
            g.addColorStop(0, cHi);
            g.addColorStop(0.65, cLo);
            g.addColorStop(1, 'rgba(120, 112, 138, 0)');
          }
          c.fillStyle = g;
          c.beginPath();
          c.arc(px, py, rad, 0, Math.PI * 2);
          c.fill();
        }
      },
    });
  }

  // -------------------------------------------------------------------------
  // 8. HOMING CURVED KI BOLTS + HIT-SPARK DOME (RADIO GROUP)
  // -------------------------------------------------------------------------
  homingBolt(x1, y1, x2, y2, {
    dur = 300,
    bend = 55,
    color = '#ff2454',
    midColor = '#ffbe2e',
    onHit = null,
    delay = 0,
  } = {}) {
    const dx = x2 - x1, dy = y2 - y1;
    const L = Math.hypot(dx, dy) || 1;
    const nx = -dy / L, ny = dx / L;
    const c1x = x1 + dx * 0.28 + nx * bend;
    const c1y = y1 + dy * 0.28 + ny * bend;
    const c2x = x1 + dx * 0.72 + nx * (bend * 0.55);
    const c2y = y1 + dy * 0.72 + ny * (bend * 0.55);

    const pt = (u) => {
      const iu = 1 - u;
      return [
        iu * iu * iu * x1 + 3 * iu * iu * u * c1x + 3 * iu * u * u * c2x + u * u * u * x2,
        iu * iu * iu * y1 + 3 * iu * iu * u * c1y + 3 * iu * u * u * c2y + u * u * u * y2,
      ];
    };

    return this.add({
      dur,
      delay,
      onDone: onHit,
      draw(c, k, _T, dark) {
        const head = clamp(Math.pow(k, 0.78), 0, 1);
        const tail = clamp(head - 0.44, 0, 1);
        const steps = 16;

        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        c.lineCap = 'round';
        for (let i = 0; i < steps; i++) {
          const u0 = tail + ((head - tail) * i) / steps;
          const u1 = tail + ((head - tail) * (i + 1)) / steps;
          const p0 = pt(u0), p1 = pt(u1);
          const f = (i + 1) / steps;

          // Outer glow ribbon
          c.strokeStyle = color;
          c.globalAlpha = f * (dark ? 0.55 : 0.42);
          c.lineWidth = f * 12;
          c.beginPath(); c.moveTo(p0[0], p0[1]); c.lineTo(p1[0], p1[1]); c.stroke();

          // Vivid mid ribbon
          c.strokeStyle = midColor;
          c.globalAlpha = f * 0.95;
          c.lineWidth = f * 5.5;
          c.stroke();

          // White core
          c.strokeStyle = '#ffffff';
          c.globalAlpha = f;
          c.lineWidth = Math.max(1, f * 2.4);
          c.stroke();
        }

        // Blazing missile head star
        const [hx, hy] = pt(head);
        c.fillStyle = '#ffffff';
        c.globalAlpha = 1;
        drawStar4(c, hx, hy, 11, 3.4, head * 4);
        c.fill();
        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 9. FLASH-STEP SPEEDLINES (TOGGLE / CUT-IN)
  // -------------------------------------------------------------------------
  speedLines(x1, y1, x2, y2, { n = 9, spreadY = 22, dur = 240, color = '#24d8ff', delay = 0 } = {}) {
    const lines = [...Array(n)].map(() => ({
      oy: rnd(-spreadY, spreadY),
      s0: rnd(0, 0.25),
      s1: rnd(0.75, 1.08),
      w: rnd(1.2, 2.8),
    }));

    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        const fade = 1 - k;
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        for (const l of lines) {
          const u0 = l.s0 + (l.s1 - l.s0) * clamp(k * 0.9, 0, 1);
          const u1 = clamp(l.s1 + k * 0.15, 0, 1.15);
          const sx = x1 + (x2 - x1) * u0, sy = y1 + (y2 - y1) * u0 + l.oy;
          const ex = x1 + (x2 - x1) * u1, ey = y1 + (y2 - y1) * u1 + l.oy;
          const g = c.createLinearGradient(sx, sy, ex, ey);
          g.addColorStop(0, 'rgba(36, 216, 255, 0)');
          g.addColorStop(0.6, color);
          g.addColorStop(1, '#ffffff');
          c.strokeStyle = g;
          c.globalAlpha = fade * (dark ? 0.95 : 0.85);
          c.lineWidth = l.w * (1 - k * 0.4);
          c.beginPath();
          c.moveTo(sx, sy);
          c.lineTo(ex, ey);
          c.stroke();
        }
        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 10. 4-POINT ANIME SPECULAR GLINT STAR
  // -------------------------------------------------------------------------
  glint(x, y, { r = 24, dur = 240, color = '#ffbe2e', rot = 0.25, delay = 0 } = {}) {
    return this.add({
      dur,
      delay,
      draw(c, k, _T, dark) {
        const pop = k < 0.35 ? k / 0.35 : 1 - (k - 0.35) / 0.65;
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        c.globalAlpha = pop * 0.85;
        c.fillStyle = color;
        drawStar4(c, x, y, r * pop * 1.25, r * 0.22 * pop, rot + k * 0.35);
        c.fill();
        c.globalAlpha = pop;
        c.fillStyle = '#ffffff';
        drawStar4(c, x, y, r * pop * 0.85, r * 0.12 * pop, rot + k * 0.35);
        c.fill();
        c.restore();
      },
    });
  }

  // -------------------------------------------------------------------------
  // 11. PROGRESSIVE ARCANE PENTAGRAM SEAL + CRACKED CRATER IMPRINT (HOLD)
  // -------------------------------------------------------------------------
  drawPentagram(c, cx, cy, R, progress, time, dark) {
    if (progress <= 0.01) return;
    const p = clamp(progress, 0, 1);

    c.save();
    c.translate(cx, cy);
    if (dark) c.globalCompositeOperation = 'lighter';

    const outerGlow = dark ? '#7c3aed' : '#4a26d4';
    const midCol = dark ? '#c084fc' : '#8b3dff';
    const coreCol = '#eefaff';

    const strokeGlow = (fn, wMain) => {
      c.lineCap = 'round';
      c.lineJoin = 'round';
      // Wide plasma aura
      c.strokeStyle = outerGlow;
      c.globalAlpha = (dark ? 0.32 : 0.24) * Math.min(1, p * 2.2);
      c.lineWidth = wMain * 4.2;
      c.beginPath(); fn(); c.stroke();
      // Mid electric violet
      c.strokeStyle = midCol;
      c.globalAlpha = 0.88 * Math.min(1, p * 2.0);
      c.lineWidth = wMain * 1.7;
      c.beginPath(); fn(); c.stroke();
      // White-hot rune core
      c.strokeStyle = coreCol;
      c.globalAlpha = 0.96 * Math.min(1, p * 2.0);
      c.lineWidth = Math.max(1.0, wMain * 0.68);
      c.beginPath(); fn(); c.stroke();
    };

    // Outer arcane double ring draws smoothly around 0..1
    const ringSweep = Math.PI * 2 * clamp(p * 1.25, 0, 1);
    const spin = time * (0.45 + p * 0.9);
    strokeGlow(() => {
      c.arc(0, 0, R, -Math.PI / 2 + spin * 0.35, -Math.PI / 2 + spin * 0.35 + ringSweep);
    }, 2.4);

    if (p > 0.12) {
      const innerSweep = Math.PI * 2 * clamp((p - 0.12) * 1.3, 0, 1);
      strokeGlow(() => {
        c.arc(0, 0, R * 0.86, Math.PI / 2 - spin * 0.5, Math.PI / 2 - spin * 0.5 + innerSweep);
      }, 1.5);
    }

    // Arcane tick notches rotating between the two rings
    if (p > 0.22) {
      const tickCount = 24;
      const shown = Math.floor(tickCount * clamp((p - 0.22) / 0.68, 0, 1));
      c.save();
      c.rotate(spin * 0.25);
      strokeGlow(() => {
        for (let i = 0; i < shown; i++) {
          const a = (i / tickCount) * Math.PI * 2;
          const rIn = R * (i % 4 === 0 ? 0.82 : 0.87);
          const rOut = R * (i % 4 === 0 ? 1.03 : 0.98);
          c.moveTo(Math.cos(a) * rIn, Math.sin(a) * rIn);
          c.lineTo(Math.cos(a) * rOut, Math.sin(a) * rOut);
        }
      }, 1.2);
      c.restore();
    }

    // 5-Pointed Star (Pentagram) progressively drawing stroke-by-stroke from 0.15 -> 0.95!
    const starP = clamp((p - 0.15) / 0.80, 0, 1);
    if (starP > 0) {
      const order = [0, 2, 4, 1, 3, 0]; // classic continuous 5-stroke star order
      const verts = [...Array(5)].map((_, i) => {
        const a = -Math.PI / 2 + (i * Math.PI * 2) / 5 + spin * 0.15;
        return [Math.cos(a) * R * 0.84, Math.sin(a) * R * 0.84];
      });
      const totalSegs = 5;
      const progSeg = starP * totalSegs;

      strokeGlow(() => {
        for (let s = 0; s < totalSegs; s++) {
          const segF = clamp(progSeg - s, 0, 1);
          if (segF <= 0) break;
          const v0 = verts[order[s]];
          const v1 = verts[order[s + 1]];
          c.moveTo(v0[0], v0[1]);
          c.lineTo(v0[0] + (v1[0] - v0[0]) * segF, v0[1] + (v1[1] - v0[1]) * segF);
        }
      }, 2.6);

      // Glowing diamond rune nodes illuminating at each completed vertex
      for (let i = 0; i < 5; i++) {
        if (progSeg >= i + 0.25) {
          const [vx, vy] = verts[order[i]];
          c.save();
          c.globalAlpha = 0.95;
          c.fillStyle = '#ffffff';
          drawStar4(c, vx, vy, 9 + p * 6, 2.5 + p * 1.5, time * 2);
          c.fill();
          c.restore();
        }
      }
    }

    c.restore();
  }

  // Cracked stone crater imprint left behind after Hold-to-Confirm detonation
  drawCrater(c, cx, cy, R, alpha, dark) {
    if (alpha <= 0.01) return;
    c.save();
    c.translate(cx, cy);
    c.globalAlpha = alpha;

    // Scorched stone impact depression + inner crater lip shadow
    const g = c.createRadialGradient(0, 0, R * 0.35, 0, 0, R * 1.12);
    if (dark) {
      g.addColorStop(0, 'rgba(6, 5, 14, 0.8)');
      g.addColorStop(0.58, 'rgba(34, 26, 62, 0.42)');
      g.addColorStop(1, 'rgba(18, 14, 34, 0)');
    } else {
      g.addColorStop(0, 'rgba(36, 28, 48, 0.32)');
      g.addColorStop(0.55, 'rgba(72, 62, 86, 0.16)');
      g.addColorStop(1, 'rgba(72, 62, 86, 0)');
    }
    c.fillStyle = g;
    c.beginPath();
    c.arc(0, 0, R * 1.12, 0, Math.PI * 2);
    c.fill();

    // Jagged tapered manga fissure wedges (wide dark fracture at rim -> needle-sharp tips!)
    const fissures = [
      { a: 0.18, len: 1.02, w: 5.0, kinks: [0.06, -0.09, 0.07, -0.04], fork: 0.42 },
      { a: 0.92, len: 0.88, w: 4.2, kinks: [-0.08, 0.11, -0.05, 0.03], fork: -0.48 },
      { a: 1.62, len: 1.08, w: 5.4, kinks: [0.09, -0.07, 0.08, -0.06], fork: 0.38 },
      { a: 2.38, len: 0.82, w: 3.8, kinks: [-0.07, -0.05, 0.10, -0.03], fork: 0 },
      { a: 3.04, len: 1.04, w: 4.8, kinks: [0.05, 0.09, -0.10, 0.05], fork: -0.40 },
      { a: 3.82, len: 0.90, w: 4.2, kinks: [-0.09, 0.06, -0.08, 0.04], fork: 0.46 },
      { a: 4.62, len: 1.00, w: 5.0, kinks: [0.08, -0.10, 0.06, -0.05], fork: -0.44 },
      { a: 5.42, len: 0.86, w: 3.6, kinks: [-0.06, 0.08, -0.04, 0.03], fork: 0 },
    ];

    const crackCol = dark ? '#7e76a8' : '#241c30';
    const crackHi  = dark ? 'rgba(180,170,230,0.35)' : 'rgba(255,250,242,0.55)';

    for (const f of fissures) {
      const r0 = R * 0.46;
      const total = R * f.len * 0.68;
      const spine = [[Math.cos(f.a) * r0, Math.sin(f.a) * r0]];
      let ang = f.a;
      for (let s = 0; s < f.kinks.length; s++) {
        ang += f.kinks[s];
        const rr = r0 + (total * (s + 1)) / f.kinks.length;
        spine.push([Math.cos(ang) * rr, Math.sin(ang) * rr]);
      }

      // Build tapered wedge polygon along the jagged spine
      const left = [], right = [];
      for (let i = 0; i < spine.length; i++) {
        const u = i / (spine.length - 1);
        const hw = f.w * Math.pow(1 - u, 1.35) * 0.5;
        const pCur = spine[i];
        const pRef = spine[Math.min(spine.length - 1, i + 1)];
        const pPrev = spine[Math.max(0, i - 1)];
        const tx = pRef[0] - pPrev[0], ty = pRef[1] - pPrev[1];
        const tl = Math.hypot(tx, ty) || 1;
        const nx = -ty / tl, ny = tx / tl;
        left.push([pCur[0] + nx * hw, pCur[1] + ny * hw]);
        right.push([pCur[0] - nx * hw, pCur[1] - ny * hw]);
      }

      // Subtle light bevel along one lip of the crack
      c.strokeStyle = crackHi;
      c.lineWidth = 1.1;
      c.beginPath();
      c.moveTo(left[0][0] + 0.8, left[0][1] + 0.8);
      for (let i = 1; i < left.length; i++) c.lineTo(left[i][0] + 0.8, left[i][1] + 0.8);
      c.stroke();

      c.fillStyle = crackCol;
      c.beginPath();
      c.moveTo(left[0][0], left[0][1]);
      for (let i = 1; i < left.length; i++) c.lineTo(left[i][0], left[i][1]);
      for (let i = right.length - 1; i >= 0; i--) c.lineTo(right[i][0], right[i][1]);
      c.closePath();
      c.fill();

      // Secondary sharp tapered offshoot crack
      if (f.fork) {
        const origin = spine[2];
        const fa = f.a + f.fork;
        const fl = R * 0.24;
        const midX = origin[0] + Math.cos(fa + 0.08) * fl * 0.5;
        const midY = origin[1] + Math.sin(fa + 0.08) * fl * 0.5;
        const endX = origin[0] + Math.cos(fa - 0.06) * fl;
        const endY = origin[1] + Math.sin(fa - 0.06) * fl;
        const nx = -Math.sin(fa), ny = Math.cos(fa);
        c.beginPath();
        c.moveTo(origin[0] + nx * 1.4, origin[1] + ny * 1.4);
        c.lineTo(midX + nx * 0.7, midY + ny * 0.7);
        c.lineTo(endX, endY);
        c.lineTo(midX - nx * 0.7, midY - ny * 0.7);
        c.lineTo(origin[0] - nx * 1.4, origin[1] - ny * 1.4);
        c.closePath();
        c.fill();
      }
    }

    // Concentric broken impact lip arc segments right outside the medallion
    c.strokeStyle = dark ? 'rgba(130, 118, 172, 0.45)' : 'rgba(32, 24, 44, 0.5)';
    c.lineWidth = 2.0;
    for (let i = 0; i < 5; i++) {
      const a0 = i * 1.26 + 0.15;
      c.beginPath();
      c.arc(0, 0, R * 0.68, a0, a0 + 0.65);
      c.stroke();
    }

    // Two-tone anime faceted rubble stones scattered cleanly around crater lip
    const rocks = [
      [0.78, -0.32, 11, 7, 0.4], [-0.76, 0.36, 12, 8, -0.5], [0.40, 0.80, 10, 7, 1.1],
      [-0.52, -0.72, 11, 7, 0.8], [0.68, 0.58, 8, 5, -0.2], [-0.82, -0.20, 8, 5, 0.5],
      [0.14, -0.82, 9, 6, -0.9], [-0.22, 0.82, 8, 5, 0.3],
    ];
    for (const [rx, ry, rw, rh, rot] of rocks) {
      c.save();
      c.translate(rx * R * 0.9, ry * R * 0.9);
      c.rotate(rot);
      c.fillStyle = dark ? '#383254' : '#554c66';
      c.strokeStyle = dark ? '#110e1c' : '#1b1526';
      c.lineWidth = 1.5;
      c.beginPath();
      c.moveTo(-rw * 0.55, rh * 0.32);
      c.lineTo(-rw * 0.22, -rh * 0.58);
      c.lineTo(rw * 0.52, -rh * 0.22);
      c.lineTo(rw * 0.36, rh * 0.52);
      c.closePath();
      c.fill();
      // Top-lit rock facet highlight
      c.fillStyle = dark ? '#5b5282' : '#857b98';
      c.beginPath();
      c.moveTo(-rw * 0.52, rh * 0.1);
      c.lineTo(-rw * 0.22, -rh * 0.56);
      c.lineTo(rw * 0.48, -rh * 0.22);
      c.lineTo(0, -rh * 0.05);
      c.closePath();
      c.fill();
      c.stroke();
      c.restore();
    }

    c.restore();
  }
}

return { VfxCanvas };
})();

// --- engine/glass-field-gl.js ---
const { GlassFieldGL } = (() => {
// GlassFieldGL: Unified DOM-Synced WebGL2 Ambient Ki Field + Prismatic Obsidian Glass Refraction
// + 3-Level Dual-Kawase HDR Bloom (inspired by canvas-ui & X-PostProcessing-Library).
// Zero external dependencies. Runs behind the 12 Obsidian Glass controls and live-syncs to
// Global Element Switcher (Arcane / Thunder / Solar), Theme (Midnight Dojo / Warm Paper),
// and visible control bounding boxes without layout thrash.

const FULL_VS = `#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() {
  vUv = aPos * 0.5 + 0.5;
  gl_Position = vec4(aPos, 0.0, 1.0);
}`;

const SCENE_FS = `#version 300 es
precision highp float;

in vec2 vUv;
uniform vec2 uRes;
uniform float uTime;
uniform float uDark;
uniform float uSolo;
uniform vec3 uElPri;
uniform vec3 uElSec;
uniform vec3 uElDeep;
uniform vec3 uElHot;
uniform float uWaveU;
uniform vec3 uPrevPri;
uniform vec3 uPrevSec;
uniform vec3 uPrevDeep;
uniform int uPillCount;
uniform vec4 uPills[16];     // cx, cy, hw, hh (CSS px, y-down)
uniform vec4 uPillMeta[16];  // radius, energy, active, pad

layout(location = 0) out vec4 outColor;
layout(location = 1) out vec4 outBloom;

vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec2 mod289(vec2 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec3 permute(vec3 x) { return mod289(((x * 34.0) + 1.0) * x); }

float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439,
                     -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy));
  vec2 x0 = v - i + dot(i, C.xx);
  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod289(i);
  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
  vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
  m = m * m;
  m = m * m;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
  vec3 g;
  g.x = a0.x * x0.x + h.x * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}

const mat2 ROT = mat2(0.80, 0.60, -0.60, 0.80);

float fbm2(vec2 p) {
  float f = 0.64 * (snoise(p) * 0.5 + 0.5);
  p = ROT * p * 2.02 + vec2(13.1, 7.7);
  f += 0.36 * (snoise(p) * 0.5 + 0.5);
  return f;
}

float sdRR(vec2 p, vec2 b, float r) {
  vec2 q = abs(p) - b + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// Flowing multi-ribbon anime ki energy currents sweeping diagonally across the viewport
vec4 evalKiStreams(vec2 uv, float t, vec3 pri, vec3 sec, vec3 deep) {
  // Diagonal flow coordinate (bottom-left -> top-right, sweeping gently behind controls)
  vec2 p = vec2(uv.x * 1.45 - 0.22, uv.y * 1.15 - 0.08);
  float warpA = snoise(vec2(p.x * 1.35 - t * 0.16, p.y * 1.55 + t * 0.11));
  float warpB = fbm2(vec2(p.x * 2.4 - t * 0.28 + warpA * 0.45, p.y * 2.1 + t * 0.19));

  // Stream 1: Broad hero primary silk ribbon sweeping lower-left to upper-right
  float y1 = 0.72 - p.x * 0.46 + 0.13 * sin(p.x * 3.6 - t * 0.45) + (warpA * 0.09);
  float d1 = abs(p.y - y1);
  float w1 = 0.055 + 0.045 * warpB;
  float s1Body = exp(-pow(d1 / max(0.015, w1), 1.65));
  float s1Silk = pow(clamp(1.0 - abs(sin((p.y - y1) * 44.0 + warpB * 4.5 - t * 1.6)), 0.0, 1.0), 3.2) * s1Body;

  // Stream 2: Secondary accent ribbon weaving gracefully across mid-screen
  float y2 = 0.34 + p.x * 0.26 + 0.11 * cos(p.x * 4.2 + t * 0.38) - (warpA * 0.08);
  float d2 = abs(p.y - y2);
  float w2 = 0.044 + 0.036 * (1.0 - warpB);
  float s2Body = exp(-pow(d2 / max(0.015, w2), 1.75));
  float s2Silk = pow(clamp(1.0 - abs(sin((p.y - y2) * 52.0 - warpB * 3.8 + t * 1.9)), 0.0, 1.0), 3.5) * s2Body;

  // Stream 3: Lower sweeping luminous counter-ribbon near bottom cards
  float y3 = 0.88 - p.x * 0.20 + 0.08 * sin(p.x * 5.0 - t * 0.52 + 1.4) + (warpB - 0.5) * 0.09;
  float d3 = abs(p.y - y3);
  float w3 = 0.038 + 0.028 * warpB;
  float s3Body = exp(-pow(d3 / max(0.014, w3), 1.8));
  float s3Silk = pow(clamp(1.0 - abs(sin((p.y - y3) * 58.0 + warpA * 4.2 - t * 2.1)), 0.0, 1.0), 3.6) * s3Body;

  // Rich elemental silk color ramp (never flat noise, pure luminous silk)
  vec3 c1 = mix(deep, pri, smoothstep(0.10, 0.72, s1Body)) + sec * (s1Silk * 0.72) + uElHot * (s1Silk * s1Silk * 0.85);
  vec3 c2 = mix(pri, sec, smoothstep(0.15, 0.80, s2Body)) + uElHot * (s2Silk * 0.92);
  vec3 c3 = mix(sec, pri, 0.55) * (0.75 + 0.45 * warpB) + uElHot * (s3Silk * 0.80);

  vec3 col = c1 * (s1Body * 0.62 + s1Silk * 0.55)
           + c2 * (s2Body * 0.48 + s2Silk * 0.52)
           + c3 * (s3Body * 0.36 + s3Silk * 0.42);
  float density = clamp(s1Body * 0.62 + s2Body * 0.46 + s3Body * 0.34 + (s1Silk + s2Silk + s3Silk) * 0.45, 0.0, 1.0);
  return vec4(col, density);
}

void main() {
  vec2 px = vec2(vUv.x * uRes.x, (1.0 - vUv.y) * uRes.y);
  vec2 uv = vec2(vUv.x, 1.0 - vUv.y);
  float t = uTime;

  float soloAtten = mix(1.0, 0.45, uSolo);

  // Diagonal Elemental Shockwave Transition Curtain (0..1 sweep across viewport)
  bool waveActive = (uWaveU >= 0.0 && uWaveU <= 1.0);
  float diag = uv.x * 0.78 + uv.y * 0.42;
  float waveFront = -10.0;
  float waveDelta = -10.0;
  float waveEnv = 0.0;
  vec3 curPri = uElPri;
  vec3 curSec = uElSec;
  vec3 curDeep = uElDeep;

  if (waveActive) {
    float ripple = snoise(vec2(uv.y * 5.6 - uWaveU * 3.8, uv.x * 3.4 + t * 1.4)) * 0.032;
    waveFront = mix(-0.18, 1.38, uWaveU) + ripple;
    waveDelta = diag - waveFront; // < 0: behind slash (NEW element), > 0: ahead (PREV element)
    waveEnv = sin(clamp(uWaveU, 0.0, 1.0) * 3.14159265);
    float side = smoothstep(-0.025, 0.025, waveDelta);
    curPri = mix(uElPri, uPrevPri, side);
    curSec = mix(uElSec, uPrevSec, side);
    curDeep = mix(uElDeep, uPrevDeep, side);
  }

  vec4 stream = evalKiStreams(uv, t, curPri, curSec, curDeep);

  // Balanced ambient energy visibility (silky luminous currents on Midnight Dojo that never wash out captions;
  // ultra-clean pure pastel tinted ribbons on Warm Paper with ZERO grey muddiness!)
  float baseStrength = mix(0.18, 0.34, uDark) * soloAtten;
  vec3 paperTint = mix(curPri, curSec, 0.45);
  vec3 scRgb = uDark > 0.5 ? (stream.rgb * baseStrength) : (paperTint * 0.92);
  float scA = uDark > 0.5
    ? clamp(stream.a * 0.48 * soloAtten, 0.0, 0.72)
    : clamp(smoothstep(0.28, 0.92, stream.a) * 0.13 * soloAtten, 0.0, 0.15);
  vec3 bloomRgb = stream.rgb * max(0.0, stream.a - 0.42) * mix(0.08, 0.58, uDark) * soloAtten;

  // Blazing 3-Band Sakuga Diagonal Energy Shockwave Slash + Turbulent Elemental Plasma Wake!
  if (waveActive && waveEnv > 0.01) {
    float wakeN = fbm2(vec2(uv.x * 11.5 - uWaveU * 9.0, uv.y * 11.5 + t * 2.8));
    // Razor-thin hot blade core + vivid colored elemental plasma edge + silky trailing wake (never foggy white!)
    float leadCore = exp(-pow(waveDelta / 0.0042, 2.0)) * waveEnv;
    float midBlade = exp(-pow((waveDelta + 0.011) / 0.016, 2.0)) * waveEnv;
    float backDist = max(0.0, -waveDelta);
    float wakeBand = (1.0 - smoothstep(0.0, 0.13, backDist)) * (1.0 - smoothstep(-0.006, 0.010, waveDelta)) * (0.35 + 0.65 * wakeN) * waveEnv;
    float streakLine = pow(clamp(1.0 - abs(sin((uv.y - uv.x * 0.48) * 72.0 + wakeN * 4.5 - uWaveU * 20.0)), 0.0, 1.0), 4.5) * wakeBand;

    vec3 slashCol = mix(uElSec, uElHot, 0.72) * (leadCore * mix(1.05, 1.55, uDark))
                  + mix(uElPri, uElSec, 0.55) * (midBlade * mix(0.85, 1.45, uDark))
                  + mix(uElDeep, uElPri, wakeN) * ((wakeBand * 0.62 + streakLine * 0.95) * mix(0.55, 1.15, uDark));
    float slashA = clamp(leadCore * 0.94 + midBlade * 0.76 + wakeBand * 0.44 + streakLine * 0.48, 0.0, 0.92);

    scRgb = mix(scRgb, slashCol, clamp(slashA * mix(0.52, 0.88, uDark), 0.0, 0.90)) + uElHot * (leadCore * mix(0.20, 0.45, uDark));
    scA = max(scA, slashA * mix(0.42, 0.90, uDark));
    bloomRgb += (mix(uElSec, uElHot, 0.45) * (leadCore * 1.05) + mix(uElPri, uElSec, 0.45) * (midBlade * 1.15 + wakeBand * 0.48 + streakLine * 0.72)) * mix(0.28, 0.95, uDark);
  }

  // --- DOM-SYNCED PRISMATIC OBSIDIAN GLASS BEVEL REFRACTION ---
  // For every visible Obsidian Glass pill, compute smooth rounded-box SDF bevel normal
  // and refract the underlying WebGL2 ki stream prismatically (R/G/B dispersion!) along the bevel!
  for (int i = 0; i < 16; i++) {
    if (i >= uPillCount) break;
    vec4 box = uPills[i];
    vec4 meta = uPillMeta[i];
    vec2 rel = px - box.xy;
    float d = sdRR(rel, box.zw, meta.x);

    // Quick reject far outside pill influence halo
    if (d > 38.0) continue;

    // Bevel band right along the glass perimeter (-7px inside to +4px outside)
    float bevelMask = exp(-pow((d + 1.2) / 4.2, 2.0));
    // Soft exterior Fresnel spill aura hugging the pill
    float outerAura = (1.0 - smoothstep(0.0, 32.0, max(0.0, d))) * smoothstep(-2.0, 2.0, d);

    if (bevelMask > 0.015 || outerAura > 0.015) {
      // Analytic rounded-box outward normal for prismatic refraction
      vec2 q = abs(rel) - box.zw + meta.x;
      vec2 g = (q.x > 0.0 || q.y > 0.0)
        ? normalize(max(q, 0.0) + 1e-5) * sign(rel)
        : (q.x > q.y ? vec2(sign(rel.x), 0.0) : vec2(0.0, sign(rel.y)));

      // Prismatic RGB chromatic dispersion sampling the live ki streams through the glass bevel!
      vec2 offR = g * (0.012);
      vec2 offG = g * (0.004);
      vec2 offB = g * (-0.010);
      float sR = evalKiStreams(uv + offR, t, curPri, curSec, curDeep).r;
      float sG = evalKiStreams(uv + offG, t, curPri, curSec, curDeep).g;
      float sB = evalKiStreams(uv + offB, t, curPri, curSec, curDeep).b;
      vec3 refrCol = vec3(sR, sG, sB) * 1.45;

      // Extra incandescent bezel ignition right as the diagonal elemental wave hits this pill!
      float waveHit = waveActive ? exp(-pow(waveDelta / 0.065, 2.0)) * waveEnv : 0.0;

      // Top-edge specular glass glint + chromatic Fresnel corner highlight
      float topSpec = (1.0 - smoothstep(-0.85, 0.35, g.y)) * (0.55 + 0.45 * meta.y);
      vec3 fresCol = mix(curPri, curSec, 0.5 + 0.5 * g.x) * (0.65 + 0.55 * meta.y + waveHit * 1.1)
                   + refrCol * (0.75 + 0.5 * uDark)
                   + uElHot * (topSpec * 0.42 + waveHit * 0.95);

      float bAmt = bevelMask * mix(0.24, 0.92, uDark) * (0.65 + 0.55 * meta.y + waveHit * 0.85);
      float aAmt = outerAura * (0.14 + 0.34 * stream.a + 0.24 * meta.y + waveHit * 0.65) * mix(0.18, 0.65, uDark);

      scRgb += fresCol * bAmt + mix(curPri, curSec, 0.35) * aAmt;
      scA = clamp(scA + bAmt * 0.72 + aAmt * 0.55, 0.0, 0.96);

      // Selective HDR Bloom feeds ONLY the luminous glass rim refraction & active corner highlights!
      bloomRgb += fresCol * (bAmt * mix(0.18, 1.15, uDark)) + mix(curPri, curSec, 0.4) * (aAmt * mix(0.10, 0.68, uDark));
    }
  }

  // On Warm Paper, keep strictly non-muddy tinted color without dark premultiply halos
  outColor = vec4(scRgb, scA);
  outBloom = vec4(bloomRgb, clamp(max(bloomRgb.r, max(bloomRgb.g, bloomRgb.b)), 0.0, 1.0));
}`;

const KAWASE_FS = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uTex;
uniform vec2 uTexel;
uniform float uOff;
out vec4 fragColor;
void main() {
  vec2 d = uTexel * uOff;
  vec4 c = texture(uTex, vUv) * 0.25;
  c += texture(uTex, vUv + vec2( d.x,  d.y)) * 0.1875;
  c += texture(uTex, vUv + vec2(-d.x,  d.y)) * 0.1875;
  c += texture(uTex, vUv + vec2( d.x, -d.y)) * 0.1875;
  c += texture(uTex, vUv + vec2(-d.x, -d.y)) * 0.1875;
  fragColor = c;
}`;

const COMP_FS = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uScene;
uniform sampler2D uB1;
uniform sampler2D uB2;
uniform sampler2D uB3;
uniform float uDark;
out vec4 fragColor;

vec3 aces(vec3 x) {
  const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
  vec4 sc = texture(uScene, vUv);
  vec3 b1 = texture(uB1, vUv).rgb;
  vec3 b2 = texture(uB2, vUv).rgb;
  vec3 b3 = texture(uB3, vUv).rgb;
  vec3 bloom = b1 * 0.42 + b2 * 0.55 + b3 * 0.65;

  if (uDark > 0.5) {
    vec3 hdr = sc.rgb + bloom * 0.85;
    vec3 col = aces(hdr);
    float bLum = max(bloom.r, max(bloom.g, bloom.b));
    float a = clamp(max(sc.a, bLum * 0.78), 0.0, 1.0);
    fragColor = vec4(col * a, a);
  } else {
    // Warm Paper: ultra-clean tinted editorial silk (zero grey muddiness!)
    vec3 rgb = clamp(sc.rgb, 0.0, 1.0);
    float a = clamp(sc.a, 0.0, 0.22);
    fragColor = vec4(rgb * a, a);
  }
}`;

class GlassFieldGL {
  constructor() {
    this.cv = document.createElement('canvas');
    this.cv.id = 'glass-field-gl';
    this.cv.setAttribute('aria-hidden', 'true');
    Object.assign(this.cv.style, {
      position: 'fixed',
      inset: '0',
      width: '100vw',
      height: '100vh',
      pointerEvents: 'none',
      zIndex: '0',
    });
    document.body.prepend(this.cv);

    this.gl = this.cv.getContext('webgl2', {
      alpha: true,
      premultipliedAlpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'high-performance',
    });
    this.ok = false;
    if (!this.gl) return;

    const gl = this.gl;
    let rendererStr = '';
    try {
      const dbg = gl.getExtension('WEBGL_debug_renderer_info');
      rendererStr = String(dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER) || '');
    } catch {}
    this.isSoftware = /SwiftShader|llvmpipe|Software|Basic Render Driver|Mesa OffScreen/i.test(rendererStr);
    this._lastFrame = 0;
    this._lastRenderMs = 0;
    this.halfFloat = !!gl.getExtension('EXT_color_buffer_float');
    this.internalFmt = this.halfFloat ? gl.RGBA16F : gl.RGBA8;
    this.texType = this.halfFloat ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE;

    const compile = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
        throw new Error('GlassFieldGL shader error: ' + gl.getShaderInfoLog(s));
      }
      return s;
    };
    const link = (vsSrc, fsSrc) => {
      const pr = gl.createProgram();
      gl.attachShader(pr, compile(gl.VERTEX_SHADER, vsSrc));
      gl.attachShader(pr, compile(gl.FRAGMENT_SHADER, fsSrc));
      gl.linkProgram(pr);
      if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) {
        throw new Error('GlassFieldGL link error: ' + gl.getProgramInfoLog(pr));
      }
      return pr;
    };

    this.prScene = link(FULL_VS, SCENE_FS);
    this.prKawase = link(FULL_VS, KAWASE_FS);
    this.prComp = link(FULL_VS, COMP_FS);

    this.vao = gl.createVertexArray();
    gl.bindVertexArray(this.vao);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);

    const getU = (pr, names) => {
      const m = {};
      for (const n of names) m[n] = gl.getUniformLocation(pr, n);
      return m;
    };
    this.uScene = getU(this.prScene, [
      'uRes', 'uTime', 'uDark', 'uSolo',
      'uElPri', 'uElSec', 'uElDeep', 'uElHot',
      'uWaveU', 'uPrevPri', 'uPrevSec', 'uPrevDeep',
      'uPillCount',
    ]);
    this.uScene.uPills = gl.getUniformLocation(this.prScene, 'uPills[0]');
    this.uScene.uPillMeta = gl.getUniformLocation(this.prScene, 'uPillMeta[0]');
    this.uKawase = getU(this.prKawase, ['uTex', 'uTexel', 'uOff']);
    this.uComp = getU(this.prComp, ['uScene', 'uB1', 'uB2', 'uB3', 'uDark']);

    this.dark = false;
    this.solo = false;
    this.stepped = false;
    this.el = {
      id: 'arcane',
      pri: [0.64, 0.22, 1.0],
      sec: [0.95, 0.34, 1.0],
      deep: [0.30, 0.06, 0.64],
      hot: [1.0, 0.94, 1.0],
    };
    this.prevEl = {
      pri: [...this.el.pri],
      sec: [...this.el.sec],
      deep: [...this.el.deep],
    };
    this.waveStart = -1;
    this.waveDur = 580;
    this.waveFreeze = null;

    this.pillData = new Float32Array(16 * 4);
    this.pillMeta = new Float32Array(16 * 4);
    this.pillCount = 0;
    this.pillNodes = [];
    this.rectsDirty = true;
    this._lastPillCheck = 0;
    this.w = 0;
    this.h = 0;
    this.cssW = 1;
    this.cssH = 1;
    this.targets = null;
    this.t0 = performance.now();

    this.ok = true;
    this._bindEvents();
    this._resize();
    this._start();
  }

  _bindEvents() {
    const markDirty = () => { this.rectsDirty = true; };
    window.addEventListener('scroll', markDirty, { passive: true });
    window.addEventListener('resize', () => {
      this._resize();
      this.rectsDirty = true;
    }, { passive: true });
  }

  trackPills(nodes) {
    this.pillNodes = [...nodes].filter(Boolean);
    this.rectsDirty = true;
  }

  setElement(spec, { wave = false } = {}) {
    if (!spec) return;
    if (wave && this.el && spec.id !== this.el.id) {
      this.prevEl = {
        pri: [...this.el.pri],
        sec: [...this.el.sec],
        deep: [...this.el.deep],
      };
      this.waveStart = performance.now();
      this.waveFreeze = null;
      this.rectsDirty = true;
    }
    this.el = spec;
  }

  triggerWave(prevSpec = null, freezeU = null) {
    if (prevSpec) {
      this.prevEl = {
        pri: [...prevSpec.pri],
        sec: [...prevSpec.sec],
        deep: [...prevSpec.deep],
      };
    }
    this.waveFreeze = typeof freezeU === 'number' ? freezeU : null;
    this.waveStart = performance.now();
    this.rectsDirty = true;
  }

  setTheme(dark) {
    this.dark = !!dark;
  }

  setSolo(solo) {
    this.solo = !!solo;
  }

  _makeTex(w, h) {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, this.internalFmt, w, h, 0, gl.RGBA, this.texType, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tex;
  }

  _makeFbo(texs) {
    const gl = this.gl;
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    const bufs = [];
    texs.forEach((tex, i) => {
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, tex, 0);
      bufs.push(gl.COLOR_ATTACHMENT0 + i);
    });
    gl.drawBuffers(bufs);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return fbo;
  }

  _destroyTargets() {
    if (!this.targets) return;
    const gl = this.gl;
    for (const k of Object.keys(this.targets)) {
      const t = this.targets[k];
      if (t.fbo) gl.deleteFramebuffer(t.fbo);
      if (t.tex) gl.deleteTexture(t.tex);
      if (t.tex2) gl.deleteTexture(t.tex2);
    }
    this.targets = null;
  }

  _resize() {
    if (!this.ok) return;
    this.cssW = Math.max(1, window.innerWidth);
    this.cssH = Math.max(1, window.innerHeight);
    // Smart capped resolution (max 1.0x CSS px) keeps Dual-Kawase smooth at 60fps even on 4x CPU throttle!
    const dpr = this.isSoftware ? 0.25 : Math.min(1.0, window.devicePixelRatio || 1);
    const W = Math.max(64, Math.round(this.cssW * dpr));
    const H = Math.max(64, Math.round(this.cssH * dpr));
    if (W === this.w && H === this.h && this.targets) return;
    this.w = W;
    this.h = H;
    this.cv.width = W;
    this.cv.height = H;

    this._destroyTargets();
    const scTex = this._makeTex(W, H);
    const blTex = this._makeTex(W, H);
    const w1 = Math.max(16, W >> 1), h1 = Math.max(16, H >> 1);
    const w2 = Math.max(8, W >> 2),  h2 = Math.max(8, H >> 2);
    const w3 = Math.max(4, W >> 3),  h3 = Math.max(4, H >> 3);
    const b1Tex = this._makeTex(w1, h1);
    const b2Tex = this._makeTex(w2, h2);
    const b3Tex = this._makeTex(w3, h3);

    this.targets = {
      scene: { fbo: this._makeFbo([scTex, blTex]), tex: scTex, tex2: blTex, w: W, h: H },
      b1: { fbo: this._makeFbo([b1Tex]), tex: b1Tex, w: w1, h: h1 },
      b2: { fbo: this._makeFbo([b2Tex]), tex: b2Tex, w: w2, h: h2 },
      b3: { fbo: this._makeFbo([b3Tex]), tex: b3Tex, w: w3, h: h3 },
    };
  }

  markDirty() {
    this.rectsDirty = true;
  }

  _isPillVisible(node) {
    if (!node || !node.isConnected) return false;
    if (node.classList.contains('toast') && !node.classList.contains('up')) return false;
    if (node.classList.contains('drop-verified') && !node.classList.contains('show') && !node.classList.contains('on')) return false;
    const cs = getComputedStyle(node);
    if (cs.display === 'none' || cs.visibility !== 'visible' || parseFloat(cs.opacity) < 0.08) return false;
    if (typeof node.checkVisibility === 'function' && !node.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false;
    let cur = node.getRootNode?.()?.host || node.parentElement;
    while (cur && cur.nodeType === 1) {
      if (cur.hidden || cur.getAttribute('aria-hidden') === 'true') return false;
      if (cur.tagName === 'DETAILS' && !cur.open) return false;
      if (typeof cur.checkVisibility === 'function' && !cur.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false;
      const hcs = getComputedStyle(cur);
      if (hcs.display === 'none' || hcs.visibility !== 'visible' || parseFloat(hcs.opacity) < 0.08) return false;
      cur = cur.parentElement || cur.getRootNode?.()?.host || null;
    }
    return true;
  }

  _syncPills() {
    if (!this.rectsDirty) return;
    this.rectsDirty = false;
    let count = 0;
    const vh = this.cssH;
    const vw = this.cssW;
    for (let i = 0; i < this.pillNodes.length && count < 16; i++) {
      const node = this.pillNodes[i];
      if (!this._isPillVisible(node)) continue;
      const r = node.getBoundingClientRect();
      if (r.width < 12 || r.height < 10) continue;
      if (r.bottom < -40 || r.top > vh + 40 || r.right < -40 || r.left > vw + 40) continue;
      const idx = count * 4;
      this.pillData[idx]     = r.left + r.width * 0.5;
      this.pillData[idx + 1] = r.top + r.height * 0.5;
      this.pillData[idx + 2] = r.width * 0.5;
      this.pillData[idx + 3] = r.height * 0.5;
      const rad = Math.min(r.height * 0.5, Number(node.dataset.glassRad) || 18);
      const hot = node.classList.contains('on') || node.classList.contains('lit') || node.classList.contains('checked') || node.classList.contains('charging') ? 1.0 : 0.45;
      this.pillMeta[idx]     = rad;
      this.pillMeta[idx + 1] = hot;
      this.pillMeta[idx + 2] = 1.0;
      this.pillMeta[idx + 3] = 0.0;
      count++;
    }
    this.pillCount = count;
  }

  _kawasePass(srcTex, dst, srcW, srcH, off) {
    const gl = this.gl;
    gl.bindFramebuffer(gl.FRAMEBUFFER, dst.fbo);
    gl.viewport(0, 0, dst.w, dst.h);
    gl.useProgram(this.prKawase);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, srcTex);
    gl.uniform1i(this.uKawase.uTex, 0);
    gl.uniform2f(this.uKawase.uTexel, 1 / srcW, 1 / srcH);
    gl.uniform1f(this.uKawase.uOff, off);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  _render(now) {
    if (!this.ok || !this.targets || document.hidden) return;
    if (now - this._lastPillCheck > 250) {
      this._lastPillCheck = now;
      this.rectsDirty = true;
    }
    this._syncPills();
    const gl = this.gl;
    const T = this.targets;
    let t = (now - this.t0) * 0.001;
    if (this.stepped) t = Math.floor(t * 12) / 12;

    gl.bindVertexArray(this.vao);
    gl.disable(gl.BLEND);

    // Pass 1: Scene + Selective HDR Bloom Mask
    gl.bindFramebuffer(gl.FRAMEBUFFER, T.scene.fbo);
    gl.viewport(0, 0, T.scene.w, T.scene.h);
    gl.useProgram(this.prScene);
    const u = this.uScene;
    gl.uniform2f(u.uRes, this.cssW, this.cssH);
    gl.uniform1f(u.uTime, t);
    gl.uniform1f(u.uDark, this.dark ? 1.0 : 0.0);
    gl.uniform1f(u.uSolo, this.solo ? 1.0 : 0.0);
    gl.uniform3fv(u.uElPri, this.el.pri);
    gl.uniform3fv(u.uElSec, this.el.sec);
    gl.uniform3fv(u.uElDeep, this.el.deep);
    gl.uniform3fv(u.uElHot, this.el.hot);
    let waveU = -1.0;
    if (typeof this.waveFreeze === 'number') {
      waveU = this.waveFreeze;
    } else if (this.waveStart >= 0) {
      const raw = (now - this.waveStart) / this.waveDur;
      if (raw >= 1.0) {
        this.waveStart = -1;
      } else if (raw >= 0) {
        // Fast explosive slash-in, smooth decelerating energy dissipation out
        waveU = 1.0 - Math.pow(1.0 - raw, 2.2);
      }
    }
    gl.uniform1f(u.uWaveU, waveU);
    gl.uniform3fv(u.uPrevPri, this.prevEl.pri);
    gl.uniform3fv(u.uPrevSec, this.prevEl.sec);
    gl.uniform3fv(u.uPrevDeep, this.prevEl.deep);
    gl.uniform1i(u.uPillCount, this.pillCount);
    gl.uniform4fv(u.uPills, this.pillData);
    gl.uniform4fv(u.uPillMeta, this.pillMeta);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    // Pass 2..4: 3-Level Dual-Kawase HDR Bloom Pyramid
    this._kawasePass(T.scene.tex2, T.b1, T.scene.w, T.scene.h, 1.25);
    this._kawasePass(T.b1.tex, T.b2, T.b1.w, T.b1.h, 1.75);
    this._kawasePass(T.b2.tex, T.b3, T.b2.w, T.b2.h, 2.25);

    // Pass 5: ACES Filmic Composite to Screen
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, this.w, this.h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(this.prComp);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, T.scene.tex);
    gl.uniform1i(this.uComp.uScene, 0);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, T.b1.tex);
    gl.uniform1i(this.uComp.uB1, 1);
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, T.b2.tex);
    gl.uniform1i(this.uComp.uB2, 2);
    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_2D, T.b3.tex);
    gl.uniform1i(this.uComp.uB3, 3);
    gl.uniform1f(this.uComp.uDark, this.dark ? 1.0 : 0.0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    gl.bindVertexArray(null);
  }

  _start() {
    let lastRectSync = 0;
    const loop = (now) => {
      if (!this.ok) return;
      const minGap = this.isSoftware
        ? Math.max(200, this._lastRenderMs * 4)
        : (this._lastRenderMs > 30 ? Math.min(160, this._lastRenderMs * 2) : 0);
      if (now - this._lastFrame >= minGap) {
        if (now - lastRectSync > 450) {
          this.rectsDirty = true;
          lastRectSync = now;
        }
        const t0 = performance.now();
        this._render(now);
        this._lastRenderMs = performance.now() - t0;
        this._lastFrame = now;
      }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  }
}

return { GlassFieldGL };
})();

// --- engine/elements.js ---
const { ELEMENTS, ELEMENT_KEYS, getElementKey, getElement, onElementChange, setGlobalElement } = (() => {
// Shared Global Element Registry for Aura Clash · Neon.
// Drives CSS custom properties, WebGL2 shaders (aura-gl, sakuga-gl, thunder-gl),
// Canvas2D Sakuga vectors (crystals, lightning, runes, Z-cleaves), and Japanese SFX bursts.

const ELEMENTS = {
  arcane: {
    id: 'arcane',
    label: 'Arcane',
    aura: 'arcane',
    sfx: 'arcane',
    // Normalized linear-ish RGB vectors for WebGL2 shaders
    pri:  [0.64, 0.22, 1.00], // electric royal violet
    sec:  [0.95, 0.34, 1.00], // neon orchid magenta
    deep: [0.30, 0.06, 0.64], // deep amethyst plum
    hot:  [1.00, 0.94, 1.00], // lavender white
    ink:  [0.16, 0.05, 0.28], // dark violet sumi ink
    // Hex & RGBA palette for Canvas2D / DOM / SVG
    hex: {
      pri: '#a84dff',
      sec: '#f056ff',
      light: '#f0c4ff',
      deep: '#4c129e',
      darkInk: '#18082e',
      sparks: ['#a84dff', '#f056ff', '#e4b6ff', '#ffffff'],
      ring: '#f0c4ff',
      ringOut: '#9c2eff',
      boltMid: '#e8b6ff',
      boltOut: '#7e22ff',
      boltDark: '#d874ff',
      slash: '#a83dff',
      slashMid: '#f486ff',
      cubeRim: '#d874ff',
      crest0: '#f2c4ff',
      crest1: '#a83dff',
      crest2: '#5812b8',
    },
    crystal: {
      f0D: '#df8cff', f0L: '#cc66ff',
      f1D: '#9a36f0', f1L: '#8020d8',
      f2D: '#4c1288', f2L: '#3a0c6e',
      f3D: '#2d0a56', f3L: '#240748',
      f4D: '#6e20c4', f4L: '#5814a8',
      f5D: '#f8dcff', f5L: '#efc6ff',
      t0D: '#fff2ff', t0L: '#f7d8ff',
      t1D: '#b850ff', t1L: '#9c34f2',
      t2D: '#4c1494', t2L: '#400e7e',
      glow: '#d45cff',
      glint: '#e69cff',
      runeD: 'rgba(238, 198, 255, 0.78)',
      runeL: 'rgba(138, 52, 214, 0.62)',
      lineD: 'rgba(212, 152, 255, 0.54)',
      lineL: 'rgba(148, 62, 224, 0.46)',
      innerD: 'rgba(196, 128, 255, 0.36)',
      innerL: 'rgba(156, 76, 228, 0.34)',
      nodeD: 'rgba(236, 196, 255, 0.70)',
      nodeL: 'rgba(154, 62, 232, 0.60)',
    },
    zCleave: {
      g0: '#9c28ff', g1: '#f062ff', g2: '#6a12d8',
      glow: '#d454ff', ink: '#1a062c', whipD: '#f8d2ff', whipL: '#a838ff',
    },
  },

  thunder: {
    id: 'thunder',
    label: 'Thunder',
    aura: 'volt',
    sfx: 'cyan',
    pri:  [0.08, 0.90, 0.96], // electric turquoise cyan
    sec:  [1.00, 0.76, 0.16], // solar gold
    deep: [0.05, 0.32, 0.56], // deep cobalt teal
    hot:  [1.00, 0.99, 0.88], // blinding electric cream
    ink:  [0.05, 0.18, 0.24], // dark teal sumi ink
    hex: {
      pri: '#24f0ff',
      sec: '#ffca2c',
      light: '#c2fcff',
      deep: '#0e4c86',
      darkInk: '#091826',
      sparks: ['#24f0ff', '#ffca2c', '#98f8ff', '#ffffff'],
      ring: '#b8fcff',
      ringOut: '#1698ff',
      boltMid: '#c4fbff',
      boltOut: '#1688ff',
      boltDark: '#38f2ff',
      slash: '#1698ff',
      slashMid: '#ffcf38',
      cubeRim: '#38f2ff',
      crest0: '#e2ffff',
      crest1: '#24dcff',
      crest2: '#0e58b8',
    },
    crystal: {
      f0D: '#9efcff', f0L: '#62e8ff',
      f1D: '#18a8f0', f1L: '#1084d8',
      f2D: '#0d4488', f2L: '#0a3670',
      f3D: '#07224d', f3L: '#051a3c',
      f4D: '#1c78c8', f4L: '#1462b0',
      f5D: '#fff6c4', f5L: '#ffe68c',
      t0D: '#ffffff', t0L: '#e6fcff',
      t1D: '#38dcff', t1L: '#18b4f0',
      t2D: '#0d4288', t2L: '#0a3674',
      glow: '#28f0ff',
      glint: '#9ef8ff',
      runeD: 'rgba(196, 250, 255, 0.82)',
      runeL: 'rgba(14, 124, 178, 0.68)',
      lineD: 'rgba(92, 236, 255, 0.56)',
      lineL: 'rgba(14, 148, 198, 0.48)',
      innerD: 'rgba(255, 212, 92, 0.40)',
      innerL: 'rgba(218, 148, 18, 0.38)',
      nodeD: 'rgba(255, 224, 120, 0.78)',
      nodeL: 'rgba(20, 148, 198, 0.65)',
    },
    zCleave: {
      g0: '#ff8c12', g1: '#ffd838', g2: '#ff5c10',
      glow: '#ffaa18', ink: '#1a0c04', whipD: '#fff6ba', whipL: '#ffae18',
    },
  },

  solar: {
    id: 'solar',
    label: 'Solar',
    aura: 'solar',
    sfx: 'solar',
    pri:  [1.00, 0.22, 0.30], // crimson scarlet
    sec:  [1.00, 0.72, 0.14], // molten solar gold
    deep: [0.48, 0.04, 0.14], // deep ember crimson
    hot:  [1.00, 0.96, 0.84], // incandescent white-gold
    ink:  [0.22, 0.04, 0.08], // dark crimson sumi ink
    hex: {
      pri: '#ff3454',
      sec: '#ffbe2e',
      light: '#ffe0a8',
      deep: '#7a0c26',
      darkInk: '#240810',
      sparks: ['#ff3454', '#ffbe2e', '#ff8c42', '#ffffff'],
      ring: '#ffe0a8',
      ringOut: '#e8194a',
      boltMid: '#ffe294',
      boltOut: '#e8194a',
      boltDark: '#ff6438',
      slash: '#e8194a',
      slashMid: '#ffbe2e',
      cubeRim: '#ff7040',
      crest0: '#fff0b8',
      crest1: '#ff5a30',
      crest2: '#a80c30',
    },
    crystal: {
      f0D: '#ffcf70', f0L: '#ffb048',
      f1D: '#ff3856', f1L: '#e62044',
      f2D: '#8a0e2c', f2L: '#6e0a22',
      f3D: '#4a0618', f3L: '#3a0412',
      f4D: '#c81c40', f4L: '#a61432',
      f5D: '#fff0c2', f5L: '#ffe09a',
      t0D: '#fff6dc', t0L: '#ffedd0',
      t1D: '#ff5a3c', t1L: '#e83828',
      t2D: '#7a0a24', t2L: '#62081c',
      glow: '#ff4258',
      glint: '#ffd888',
      runeD: 'rgba(255, 224, 174, 0.82)',
      runeL: 'rgba(196, 32, 64, 0.66)',
      lineD: 'rgba(255, 134, 112, 0.56)',
      lineL: 'rgba(214, 42, 74, 0.48)',
      innerD: 'rgba(255, 198, 78, 0.40)',
      innerL: 'rgba(222, 128, 22, 0.36)',
      nodeD: 'rgba(255, 218, 124, 0.78)',
      nodeL: 'rgba(214, 42, 74, 0.64)',
    },
    zCleave: {
      g0: '#e8194a', g1: '#ffbe2e', g2: '#ff4a18',
      glow: '#ff5432', ink: '#22060c', whipD: '#ffe8a2', whipL: '#e82848',
    },
  },

  sunny: {
    id: 'sunny',
    label: 'Sunny Gold',
    aura: 'sunny',
    sfx: 'sunny',
    pri:  [0.95, 0.77, 0.42],
    sec:  [0.09, 0.85, 0.63],
    deep: [0.42, 0.29, 0.06],
    hot:  [1.00, 0.97, 0.89],
    ink:  [0.12, 0.08, 0.02],
    hex: {
      pri: '#f0c46a',
      sec: '#18d8a0',
      light: '#fff2cc',
      deep: '#6b4a10',
      darkInk: '#1b1407',
      sparks: ['#f0c46a', '#18d8a0', '#ffe9a8', '#ffffff'],
      ring: '#fff2cc',
      ringOut: '#d89b28',
      boltMid: '#ffeeb8',
      boltOut: '#18d8a0',
      boltDark: '#f0c46a',
      slash: '#d89b28',
      slashMid: '#18d8a0',
      cubeRim: '#f0c46a',
      crest0: '#fff6d6',
      crest1: '#f0c46a',
      crest2: '#8a6016',
    },
    crystal: {
      f0D: '#ffe8a8', f0L: '#f0c46a',
      f1D: '#d89b28', f1L: '#b87c18',
      f2D: '#6b4a10', f2L: '#52380c',
      f3D: '#3b2808', f3L: '#2d1e06',
      f4D: '#18d8a0', f4L: '#12a87c',
      f5D: '#fff6dc', f5L: '#ffebc2',
      t0D: '#fffaf0', t0L: '#fff2d8',
      t1D: '#f0c46a', t1L: '#d89b28',
      t2D: '#6b4a10', t2L: '#52380c',
      glow: '#f0c46a',
      glint: '#9cf5dc',
      runeD: 'rgba(255, 238, 184, 0.82)',
      runeL: 'rgba(138, 96, 22, 0.68)',
      lineD: 'rgba(24, 216, 160, 0.54)',
      lineL: 'rgba(184, 131, 36, 0.48)',
      innerD: 'rgba(240, 196, 106, 0.40)',
      innerL: 'rgba(184, 131, 36, 0.36)',
      nodeD: 'rgba(255, 242, 204, 0.78)',
      nodeL: 'rgba(24, 184, 138, 0.64)',
    },
    zCleave: {
      g0: '#d89b28', g1: '#f0c46a', g2: '#18d8a0',
      glow: '#f0c46a', ink: '#1a1204', whipD: '#fff6d2', whipL: '#d89b28',
    },
  },
};

const ELEMENT_KEYS = ['arcane', 'thunder', 'solar', 'sunny'];

let currentElement = 'arcane';
const listeners = new Set();

function getElementKey() {
  return currentElement;
}

function getElement() {
  return ELEMENTS[currentElement] || ELEMENTS.arcane;
}

function onElementChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function setGlobalElement(key) {
  const next = ELEMENTS[key] ? key : 'arcane';
  currentElement = next;
  const spec = ELEMENTS[next];
  for (const fn of listeners) fn(spec, next);
  return spec;
}

return { ELEMENTS, ELEMENT_KEYS, getElementKey, getElement, onElementChange, setGlobalElement };
})();

// --- engine/sfx-text.js ---
const { spawnSfx, mountLiveSfx } = (() => {
// SfxText: Procedural hand-inked vector SVG anime katakana onomatopoeia.
// Renders skewed, staggered, double-stroked manga sound effects with crisp
// vertical gradients, chromatic drop shadows, and snappy spring pop-in motion.

const PALETTES = {
  solar:    { top: '#fffef2', mid: '#ffcf33', bot: '#ff2b55', stroke: '#171122', shadow: '#e5134d' },
  cyan:     { top: '#ffffff', mid: '#78f2ff', bot: '#1e78ff', stroke: '#0c1830', shadow: '#1b85f0' },
  thunder:  { top: '#ffffff', mid: '#ffdf5c', bot: '#18c8ff', stroke: '#0d162c', shadow: '#e89614' },
  spectral: { top: '#f4fffb', mid: '#3cf0b4', bot: '#7b4dff', stroke: '#151930', shadow: '#7b4dff' },
  arcane:   { top: '#ffffff', mid: '#f08cff', bot: '#7822e8', stroke: '#160a2a', shadow: '#c434ff' },
  impact:   { top: '#ffffff', mid: '#ffe478', bot: '#ff1f4a', stroke: '#110c1c', shadow: '#110c1c' },
  overdrive:{ top: '#ffffff', mid: '#fff08a', bot: '#ff2442', stroke: '#120b1c', shadow: '#ff9618' },
  sunny:    { top: '#fffef2', mid: '#f0c46a', bot: '#18d8a0', stroke: '#171104', shadow: '#b88324' },
};

let uid = 0;

function buildSfxElement(text, {
  x = '50%',
  y = '14%',
  palette = 'solar',
  size = 30,
  tilt = -11,
  zIndex = 20,
} = {}) {
  const pal = PALETTES[palette] || PALETTES.solar;
  const id = 'sfx-g-' + (++uid);
  const chars = [...text];
  const w = Math.max(130, chars.length * size * 1.12 + 56);
  const h = size * 2.2;

  const wrap = document.createElement('div');
  wrap.className = 'sfx-pop';
  Object.assign(wrap.style, {
    position: 'absolute',
    left: typeof x === 'number' ? x + 'px' : x,
    top: typeof y === 'number' ? y + 'px' : y,
    width: w + 'px',
    height: h + 'px',
    marginLeft: -w / 2 + 'px',
    marginTop: -h / 2 + 'px',
    pointerEvents: 'none',
    zIndex: String(zIndex),
    transformOrigin: '50% 60%',
  });

  const tspans = chars.map((ch, i) => {
    const isSmall = 'ァィゥェォッャュョ・'.includes(ch);
    const isBang = ch === '!' || ch === '！';
    const dy = (i % 2 === 0 ? -2.0 : 2.2) + (isSmall ? 3.2 : 0) - (isBang ? 2.5 : 0);
    const fs = isSmall ? size * 0.78 : isBang ? size * 1.16 : size * (1 + (i === 0 ? 0.14 : 0));
    const dx = i === 0 ? 0 : -size * 0.05;
    return `<tspan dx="${dx.toFixed(1)}" dy="${dy.toFixed(1)}" font-size="${fs.toFixed(1)}">${ch}</tspan>`;
  }).join('');

  const cx = w / 2;
  const cy = h * 0.62;
  const fontAttr = `font-family="'Noto Sans CJK JP Black', 'Noto Sans CJK JP', 'Noto Sans JP', 'Hiragino Kaku Gothic StdN', ui-sans-serif, system-ui, sans-serif" font-weight="900" font-style="italic" text-anchor="middle"`;

  wrap.innerHTML = `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" overflow="visible" aria-hidden="true">
    <defs>
      <linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${pal.top}"/>
        <stop offset="50%" stop-color="${pal.mid}"/>
        <stop offset="100%" stop-color="${pal.bot}"/>
      </linearGradient>
    </defs>
    <g transform="translate(${cx}, ${cy}) skewX(-12) rotate(${tilt})">
      <text x="5" y="6" ${fontAttr} fill="${pal.shadow}" stroke="${pal.stroke}" stroke-width="${(size * 0.26).toFixed(1)}" stroke-linejoin="round" paint-order="stroke fill" opacity="0.94">${tspans}</text>
      <text x="0" y="0" ${fontAttr} fill="url(#${id})" stroke="${pal.stroke}" stroke-width="${(size * 0.22).toFixed(1)}" stroke-linejoin="round" paint-order="stroke fill">${tspans}</text>
    </g>
  </svg>`;

  return wrap;
}

function spawnSfx(host, text, opts = {}) {
  const { dur = 780, scale = 1 } = opts;
  const wrap = buildSfxElement(text, opts);
  host.appendChild(wrap);

  const anim = wrap.animate([
    { opacity: 0, transform: `scale(${0.35 * scale}, ${1.55 * scale}) translateY(10px)` },
    { opacity: 1, transform: `scale(${1.18 * scale}, ${0.88 * scale}) translateY(-4px)`, offset: 0.14 },
    { opacity: 1, transform: `scale(${0.98 * scale}, ${1.03 * scale}) translate(-2px, -2px)`, offset: 0.28 },
    { opacity: 1, transform: `scale(${1.02 * scale}, ${0.99 * scale}) translate(2px, -4px)`, offset: 0.48 },
    { opacity: 1, transform: `scale(${1.0 * scale}) translateY(-6px)`, offset: 0.72 },
    { opacity: 0, transform: `scale(${1.12 * scale}, ${0.86 * scale}) translateY(-16px)` },
  ], {
    duration: dur,
    easing: 'cubic-bezier(0.16, 1, 0.3, 1)',
    fill: 'forwards',
  });

  anim.onfinish = () => wrap.remove();
  return wrap;
}

// Persistent trembling manga callout badge (stays alive & pulses during LV.2 / LV.3 Overdrive!)
function mountLiveSfx(host, text, opts = {}) {
  const { tremble = 2.2, scale = 1 } = opts;
  const wrap = buildSfxElement(text, { zIndex: 14, ...opts });
  host.appendChild(wrap);

  wrap.animate([
    { opacity: 0, transform: `scale(${0.4 * scale}, ${1.5 * scale}) translateY(12px)` },
    { opacity: 1, transform: `scale(${1.15 * scale}, ${0.92 * scale}) translateY(-3px)`, offset: 0.55 },
    { opacity: 1, transform: `scale(${scale}) translateY(0)` },
  ], { duration: 240, easing: 'cubic-bezier(0.16, 1, 0.3, 1)', fill: 'forwards' });

  const loop = wrap.animate([
    { transform: `scale(${scale}) translate(${-tremble}px, ${-tremble * 0.6}px)` },
    { transform: `scale(${scale * 1.04}) translate(${tremble}px, ${tremble * 0.5}px)` },
    { transform: `scale(${scale * 0.99}) translate(${-tremble * 0.6}px, ${tremble * 0.7}px)` },
    { transform: `scale(${scale * 1.03}) translate(${tremble * 0.8}px, ${-tremble * 0.5}px)` },
  ], { duration: 190, iterations: Infinity, delay: 230, easing: 'steps(2)' });

  return {
    el: wrap,
    remove() {
      loop.cancel();
      wrap.remove();
    },
  };
}

return { spawnSfx, mountLiveSfx };
})();

// --- engine/sound.js ---
const { sound } = (() => {
// SoundEngine: ElevenLabs v3 anime SFX samples backed by Web Audio API,
// with zero-latency procedural synthesis fallback.
// Unlocks cleanly on first user gesture; toggleable via muted flag.

const SAMPLE_FILES = {
  lv1: 'sounds/lv1-ignite.wav',
  lv2: 'sounds/lv2-overclock.wav',
  lv3: 'sounds/lv3-max.wav',
  lv3Alt: 'sounds/lv3-max-alt.wav',
  aura: 'sounds/aura-storm.wav',
  bolt1: 'sounds/bolt-1.wav',
  bolt2: 'sounds/bolt-2.wav',
  bolt3: 'sounds/bolt-3.wav',
  flash: 'sounds/flash-step.wav',
  beamDeadlock: 'sounds/beam-deadlock.wav',
  beamSweep: 'sounds/beam-sweep.wav',
  beamPush: 'sounds/beam-push.wav',
  beamBreak: 'sounds/beam-break.wav',
  beamBreakAlt: 'sounds/beam-break-alt.wav',
  sealAwake: 'sounds/seal-awake.wav',
  sealImplode: 'sounds/seal-implode.wav',
  sealDetonate: 'sounds/seal-detonate.wav',
  sealEmbers: 'sounds/seal-embers.wav',
  toggleFlashStep: 'sounds/toggle-flashstep.wav',
  toggleBoom: 'sounds/toggle-boom.wav',
  toggleLock: 'sounds/toggle-lock.wav',
  toggleOff: 'sounds/toggle-off.wav',
  parryClang: 'sounds/parry-clang.wav',
  parryCrush: 'sounds/parry-crush.wav',
  parryChain: 'sounds/parry-chain.wav',
  dropHover: 'sounds/drop-hover.wav',
  dropImpact: 'sounds/drop-impact.wav',
  dropVerify: 'sounds/drop-verify.wav',
};

class AnimeSound {
  constructor() {
    this.ctx = null;
    this.muted = false;
    this.noiseBuf = null;
    this.onEvent = null;
    this.buffers = new Map();
    this._loading = false;
    this._boltIdx = 0;
    this._unlocked = false;

    if (typeof window !== 'undefined') {
      const unlock = () => {
        this._unlocked = true;
        window.removeEventListener('pointerdown', unlock, true);
        window.removeEventListener('keydown', unlock, true);
        window.removeEventListener('touchstart', unlock, true);
        if (!this.muted) {
          this.ensure();
        }
      };
      window.addEventListener('pointerdown', unlock, { capture: true, passive: true });
      window.addEventListener('keydown', unlock, { capture: true, passive: true });
      window.addEventListener('touchstart', unlock, { capture: true, passive: true });
    }
  }

  _emit(name, ...args) {
    if (this.onEvent) this.onEvent(name, ...args);
  }

  _loadSamples(c) {
    if (this._loading || !c || typeof fetch !== 'function') return;
    this._loading = true;
    for (const [key, url] of Object.entries(SAMPLE_FILES)) {
      fetch(new URL(url.replace(/^sounds\//, ''), this.base || new URL('sounds/', document.baseURI)))
        .then((r) => (r.ok ? r.arrayBuffer() : null))
        .then((ab) => (ab ? c.decodeAudioData(ab) : null))
        .then((buf) => { if (buf) this.buffers.set(key, buf); })
        .catch(() => {});
    }
  }

  _playSample(key, { vol = 0.72, rate = 1 } = {}) {
    const c = this.ensure();
    if (!c) return false;
    const buf = this.buffers.get(key);
    if (!buf) return false;
    const src = c.createBufferSource();
    src.buffer = buf;
    src.playbackRate.value = rate;
    const g = c.createGain();
    g.gain.value = vol;
    src.connect(g).connect(c.destination);
    src.start(c.currentTime);
    return true;
  }

  ensure() {
    if (this.muted) return null;
    const active = this._unlocked || (typeof navigator !== 'undefined' && navigator.userActivation && navigator.userActivation.hasBeenActive);
    if (!active) return null;
    if (!this.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      this.ctx = new AC();
      this._loadSamples(this.ctx);
    }
    if (this.ctx.state === 'suspended') this.ctx.resume().catch(() => {});
    if (!this.noiseBuf && this.ctx) {
      const sr = this.ctx.sampleRate;
      const buf = this.ctx.createBuffer(1, sr * 1.2, sr);
      const d = buf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      this.noiseBuf = buf;
    }
    return this.ctx;
  }

  // Heavy finishing blow impact boom (Unleash)
  unleash() {
    this._emit('unleash');
    if (this._playSample('lv3Alt', { vol: 0.72, rate: 1.04 })) return;
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    // Sub bass impact drop
    const osc = c.createOscillator();
    const g = c.createGain();
    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(175, t);
    osc.frequency.exponentialRampToValueAtTime(34, t + 0.34);
    g.gain.setValueAtTime(0.28, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.38);
    const lp = c.createBiquadFilter();
    lp.type = 'lowpass'; lp.frequency.setValueAtTime(420, t);
    osc.connect(lp).connect(g).connect(c.destination);
    osc.start(t); osc.stop(t + 0.4);

    // Filtered noise burst crack
    const src = c.createBufferSource(); src.buffer = this.noiseBuf;
    const bp = c.createBiquadFilter(); bp.type = 'bandpass';
    bp.frequency.setValueAtTime(1800, t); bp.frequency.exponentialRampToValueAtTime(280, t + 0.25);
    const ng = c.createGain();
    ng.gain.setValueAtTime(0.24, t); ng.gain.exponentialRampToValueAtTime(0.001, t + 0.28);
    src.connect(bp).connect(ng).connect(c.destination);
    src.start(t); src.stop(t + 0.3);
  }

  // Beam clash / plasma lightning electric crackle snap
  crackle(pitch = 1) {
    this._emit('crackle', pitch);
    const keys = ['bolt1', 'bolt2', 'bolt3'];
    const k = keys[this._boltIdx++ % keys.length];
    if (this._playSample(k, { vol: 0.36, rate: 0.94 + Math.random() * 0.14 * pitch })) return;
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const src = c.createBufferSource(); src.buffer = this.noiseBuf;
    const hp = c.createBiquadFilter(); hp.type = 'bandpass';
    hp.frequency.setValueAtTime(2400 * pitch, t); hp.Q.value = 3.2;
    const g = c.createGain();
    g.gain.setValueAtTime(0.08, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.065);
    src.connect(hp).connect(g).connect(c.destination);
    src.start(t); src.stop(t + 0.07);
  }

  // Beam clash dedicated ElevenLabs anime SFX triggers
  beamSweep(pitch = 1) {
    this._emit('beamSweep', pitch);
    if (this._playSample('beamSweep', { vol: 0.44, rate: 0.92 + pitch * 0.16 })) return;
    this.crackle(pitch);
  }

  beamPush() {
    this._emit('beamPush');
    if (this._playSample('beamPush', { vol: 0.78 })) return;
    this.levelUp(2);
  }

  beamBreak() {
    this._emit('beamBreak');
    if (this._playSample('beamBreak', { vol: 0.92 })) return;
    this.levelUp(3);
  }

  sealAwake() {
    this._emit('sealAwake');
    if (this._playSample('sealAwake', { vol: 0.72 })) return;
    this.levelUp(1);
  }

  sealImplode() {
    this._emit('sealImplode');
    if (this._playSample('sealImplode', { vol: 0.78 })) return;
    this.sealPulse(0.75);
  }

  sealDetonate() {
    this._emit('sealDetonate');
    if (this._playSample('sealDetonate', { vol: 0.94 })) return;
    this.unleash();
  }

  toggleFlashStep() {
    this._emit('toggleFlashStep');
    if (this._playSample('toggleFlashStep', { vol: 0.78 })) return;
    this.flashStep(true);
  }

  toggleBoom() {
    this._emit('toggleBoom');
    if (this._playSample('toggleBoom', { vol: 0.88 })) return;
    this.levelUp(2);
  }

  toggleOff() {
    this._emit('toggleOff');
    if (this._playSample('toggleOff', { vol: 0.72 })) return;
    this.flashStep(false);
  }

  parryClang() {
    this._emit('parryClang');
    if (this._playSample('parryClang', { vol: 0.84 })) return;
    this.crackle(1.5);
  }

  parryCrush() {
    this._emit('parryCrush');
    if (this._playSample('parryCrush', { vol: 0.90 })) return;
    this.shatter();
  }

  parryChain() {
    this._emit('parryChain');
    if (this._playSample('parryChain', { vol: 0.94 })) return;
    this.levelUp(3);
  }

  dropHover() {
    this._emit('dropHover');
    if (this._playSample('dropHover', { vol: 0.78 })) return;
    this.sealImplode();
  }

  dropImpact() {
    this._emit('dropImpact');
    if (this._playSample('dropImpact', { vol: 0.95 })) return;
    this.unleash();
  }

  dropVerify() {
    this._emit('dropVerify');
    if (this._playSample('dropVerify', { vol: 0.86 })) return;
    this.parryClang();
  }

  // Super meter level-up chime & eruption (LV.1 / LV.2 / LV.3 Super Flash!)
  levelUp(lv) {
    this._emit('levelUp', lv);
    if (lv === 1 && this._playSample('lv1', { vol: 0.72 })) return;
    if (lv === 2 && this._playSample('lv2', { vol: 0.80 })) return;
    if (lv === 3 && this._playSample('lv3', { vol: 0.90 })) return;
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const notes = lv === 1 ? [523.25, 659.25] : lv === 2 ? [659.25, 880] : [587.33, 880, 1174.66, 1760];
    notes.forEach((f, i) => {
      const o = c.createOscillator();
      const g = c.createGain();
      o.type = lv === 3 ? 'triangle' : 'sine';
      o.frequency.setValueAtTime(f, t + i * 0.035);
      if (lv === 3) o.frequency.exponentialRampToValueAtTime(f * 1.015, t + 0.45);
      g.gain.setValueAtTime(lv === 3 ? 0.12 : 0.09, t + i * 0.035);
      g.gain.exponentialRampToValueAtTime(0.001, t + (lv === 3 ? 0.55 : 0.22) + i * 0.035);
      o.connect(g).connect(c.destination);
      o.start(t + i * 0.035); o.stop(t + 0.65);
    });
    if (lv === 3) this.unleash();
  }

  // Guard-crush barrier shatter + katana check slash
  shatter() {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    [1920, 2640, 3380, 4120].forEach((f, i) => {
      const o = c.createOscillator();
      const g = c.createGain();
      o.type = 'sine';
      o.frequency.setValueAtTime(f, t + i * 0.018);
      o.frequency.exponentialRampToValueAtTime(f * 0.72, t + 0.18 + i * 0.018);
      g.gain.setValueAtTime(0.07, t + i * 0.018);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.2 + i * 0.018);
      o.connect(g).connect(c.destination);
      o.start(t + i * 0.018); o.stop(t + 0.24);
    });
    this.slash(1.15);
  }

  // Soft anime smoke puff on uncheck
  puff() {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const src = c.createBufferSource(); src.buffer = this.noiseBuf;
    const lp = c.createBiquadFilter(); lp.type = 'lowpass';
    lp.frequency.setValueAtTime(900, t); lp.frequency.exponentialRampToValueAtTime(220, t + 0.22);
    const g = c.createGain();
    g.gain.setValueAtTime(0.11, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.24);
    src.connect(lp).connect(g).connect(c.destination);
    src.start(t); src.stop(t + 0.25);
  }

  // Flash-step instant teleport chirp
  flashStep(on) {
    this._emit('flashStep', on);
    if (this._playSample('flash', { vol: 0.72, rate: on ? 1.04 : 0.92 })) return;
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const o = c.createOscillator();
    const g = c.createGain();
    o.type = 'sine';
    o.frequency.setValueAtTime(on ? 540 : 1280, t);
    o.frequency.exponentialRampToValueAtTime(on ? 1960 : 420, t + 0.085);
    g.gain.setValueAtTime(0.13, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.11);
    o.connect(g).connect(c.destination);
    o.start(t); o.stop(t + 0.12);
    this.crackle(1.4);
  }

  // Energy blade slash (tabs, dismiss, check)
  slash(pitch = 1) {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const src = c.createBufferSource(); src.buffer = this.noiseBuf;
    const bp = c.createBiquadFilter(); bp.type = 'bandpass'; bp.Q.value = 2.4;
    bp.frequency.setValueAtTime(3600 * pitch, t);
    bp.frequency.exponentialRampToValueAtTime(620 * pitch, t + 0.14);
    const g = c.createGain();
    g.gain.setValueAtTime(0.16, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.16);
    src.connect(bp).connect(g).connect(c.destination);
    src.start(t); src.stop(t + 0.18);
  }

  // Homing ki whistle + impact pop
  homing() {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const o = c.createOscillator();
    const g = c.createGain();
    o.type = 'triangle';
    o.frequency.setValueAtTime(920, t);
    o.frequency.exponentialRampToValueAtTime(1640, t + 0.24);
    g.gain.setValueAtTime(0.08, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.27);
    o.connect(g).connect(c.destination);
    o.start(t); o.stop(t + 0.28);
  }

  // Light crisp jab tick (typing in Ki input)
  jab() {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const o = c.createOscillator();
    const g = c.createGain();
    o.type = 'triangle';
    o.frequency.setValueAtTime(480 + Math.random() * 240, t);
    o.frequency.exponentialRampToValueAtTime(160, t + 0.04);
    g.gain.setValueAtTime(0.06, t); g.gain.exponentialRampToValueAtTime(0.001, t + 0.045);
    o.connect(g).connect(c.destination);
    o.start(t); o.stop(t + 0.05);
  }

  // Seal charge pulse tick
  sealPulse(prog) {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const o = c.createOscillator();
    const g = c.createGain();
    o.type = 'sine';
    const f = 220 + prog * 540;
    o.frequency.setValueAtTime(f, t);
    o.frequency.exponentialRampToValueAtTime(f * 1.18, t + 0.09);
    g.gain.setValueAtTime(0.06 + prog * 0.05, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.11);
    o.connect(g).connect(c.destination);
    o.start(t); o.stop(t + 0.12);
  }

  // Super cut-in flash chord (Notification)
  cutIn() {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    [440, 659.25, 1108.73, 1760].forEach((f, i) => {
      const o = c.createOscillator();
      const g = c.createGain();
      o.type = 'sawtooth';
      const lp = c.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 2600;
      o.frequency.setValueAtTime(f, t + i * 0.015);
      g.gain.setValueAtTime(0.055, t + i * 0.015);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.34);
      o.connect(lp).connect(g).connect(c.destination);
      o.start(t + i * 0.015); o.stop(t + 0.36);
    });
  }

  // Distinct Elemental Shift Stance Signature (Arcane / Thunder / Solar)
  elementShift(elId = 'arcane') {
    this._emit('elementShift', elId);
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;

    if (elId === 'thunder') {
      // High-voltage flash-zip + dual electric snap crackle
      const o = c.createOscillator();
      const g = c.createGain();
      o.type = 'sawtooth';
      const bp = c.createBiquadFilter(); bp.type = 'bandpass'; bp.Q.value = 3.2;
      bp.frequency.setValueAtTime(2800, t);
      bp.frequency.exponentialRampToValueAtTime(720, t + 0.14);
      o.frequency.setValueAtTime(2180, t);
      o.frequency.exponentialRampToValueAtTime(340, t + 0.09);
      o.frequency.exponentialRampToValueAtTime(1640, t + 0.22);
      g.gain.setValueAtTime(0.14, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.26);
      o.connect(bp).connect(g).connect(c.destination);
      o.start(t); o.stop(t + 0.28);
      this.crackle(1.65);
      setTimeout(() => this.crackle(1.25), 70);
      return;
    }

    if (elId === 'solar') {
      // Roaring flame sweep + deep taiko sub-thump
      const src = c.createBufferSource(); src.buffer = this.noiseBuf;
      const bp = c.createBiquadFilter(); bp.type = 'bandpass'; bp.Q.value = 1.6;
      bp.frequency.setValueAtTime(340, t);
      bp.frequency.exponentialRampToValueAtTime(2150, t + 0.14);
      bp.frequency.exponentialRampToValueAtTime(520, t + 0.42);
      const ng = c.createGain();
      ng.gain.setValueAtTime(0.001, t);
      ng.gain.linearRampToValueAtTime(0.22, t + 0.07);
      ng.gain.exponentialRampToValueAtTime(0.001, t + 0.44);
      src.connect(bp).connect(ng).connect(c.destination);
      src.start(t); src.stop(t + 0.46);

      const sub = c.createOscillator();
      const sg = c.createGain();
      sub.type = 'sine';
      sub.frequency.setValueAtTime(132, t);
      sub.frequency.exponentialRampToValueAtTime(42, t + 0.30);
      sg.gain.setValueAtTime(0.26, t);
      sg.gain.exponentialRampToValueAtTime(0.001, t + 0.34);
      sub.connect(sg).connect(c.destination);
      sub.start(t); sub.stop(t + 0.36);
      return;
    }

    // Arcane: Shimmering crystal fifth chord + deep void sub-swell
    [587.33, 880.0, 1318.51, 1760.0].forEach((f, i) => {
      const o = c.createOscillator();
      const g = c.createGain();
      o.type = i % 2 === 0 ? 'sine' : 'triangle';
      o.frequency.setValueAtTime(f * 0.996, t + i * 0.022);
      o.frequency.exponentialRampToValueAtTime(f * 1.012, t + 0.36);
      g.gain.setValueAtTime(0.001, t + i * 0.022);
      g.gain.linearRampToValueAtTime(0.068 - i * 0.01, t + i * 0.022 + 0.035);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.44);
      o.connect(g).connect(c.destination);
      o.start(t + i * 0.022); o.stop(t + 0.46);
    });
    const voidSub = c.createOscillator();
    const vg = c.createGain();
    voidSub.type = 'sine';
    voidSub.frequency.setValueAtTime(155, t);
    voidSub.frequency.exponentialRampToValueAtTime(56, t + 0.32);
    vg.gain.setValueAtTime(0.18, t);
    vg.gain.exponentialRampToValueAtTime(0.001, t + 0.36);
    voidSub.connect(vg).connect(c.destination);
    voidSub.start(t); voidSub.stop(t + 0.38);
  }

  // Rising pentatonic arcade fighting-game combo hit chime (Control 07 Command Input)
  comboTick(count = 1) {
    const c = this.ensure(); if (!c) return;
    const t = c.currentTime;
    const scale = [0, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24];
    const semi = scale[Math.min(scale.length - 1, Math.max(0, (count - 1) % scale.length))];
    const oct = count > 11 ? 1.25 : 1.0;
    const freq = 440 * Math.pow(2, semi / 12) * oct;

    const o = c.createOscillator();
    const g = c.createGain();
    o.type = 'triangle';
    o.frequency.setValueAtTime(freq, t);
    o.frequency.exponentialRampToValueAtTime(freq * 1.12, t + 0.055);
    g.gain.setValueAtTime(0.075, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.085);
    o.connect(g).connect(c.destination);
    o.start(t); o.stop(t + 0.095);

    if (count > 0 && count % 5 === 0) {
      const hi = c.createOscillator();
      const hg = c.createGain();
      hi.type = 'sine';
      hi.frequency.setValueAtTime(freq * 2.0, t);
      hg.gain.setValueAtTime(0.055, t);
      hg.gain.exponentialRampToValueAtTime(0.001, t + 0.16);
      hi.connect(hg).connect(c.destination);
      hi.start(t); hi.stop(t + 0.18);
    }
  }
}

const sound = new AnimeSound();

return { sound };
})();

// --- engine/thunder-gl.js ---
const { ThunderCopyGL } = (() => {
// Dedicated WebGL2 MRT HDR Sakuga Compositor for Concept H · Thunderclap Copy Bar.
// Architecture matches sakuga-gl.js:
//   - RGBA16F MRT (scene + emissive glow)
//   - 4-mip Kawase bloom + thresholded horizontal anamorphic cyan/gold streak
//   - RGBA32F 96-segment GPU SDF 1/d lightning (Layer 0: cyan-turquoise ground-arc, Layer 1: fine gold forks)
//   - Stage 01: 3D perspective concentric cyan electric floor ring + volumetric floor bounce + two-tone grounding lightning
//   - Stage 02: horizontal cyan laser speed-smear + dual counter-curved golden-vermilion slash arcs + blazing HDR Z-lightning cleave + gold sparks
//   - Stage 03: Whisper-thin rising cooling heat-haze wisps + luminous backlit amber-gold optical bokeh embers & crisp diagonal spark streaks

const QUAD_VS = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  vec2 pos = vec2((gl_VertexID & 1) * 2 - 1, (gl_VertexID & 2) - 1);
  vUv = pos * 0.5 + 0.5;
  gl_Position = vec4(pos, 0.0, 1.0);
}`;

const SCENE_FS = `#version 300 es
precision highp float;
in vec2 vUv;
layout(location = 0) out vec4 oScene;
layout(location = 1) out vec4 oGlow;

uniform vec2 uRes;
uniform float uTime;
uniform float uDark;
uniform float uStanceA;
uniform float uCleaveU;
uniform float uCopiedA;

uniform int uBoltCount;
uniform int uFlareCount;
uniform sampler2D uBoltTex;
uniform sampler2D uFlareTex;
uniform vec3 uElPri;
uniform vec3 uElSec;
uniform vec3 uElDeep;
uniform vec3 uElHot;
uniform vec3 uElInk;
uniform vec3 uElArc;

// --- Fast 2D Simplex Noise + FBM ---
vec3 permute(vec3 x) { return mod(((x * 34.0) + 1.0) * x, 289.0); }
float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439, -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy));
  vec2 x0 = v - i + dot(i, C.xx);
  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod(i, 289.0);
  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
  vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
  m = m * m;
  m = m * m;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
  vec3 g;
  g.x  = a0.x  * x0.x  + h.x  * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}
float fbm2(vec2 p) {
  float v = 0.0, a = 0.55;
  mat2 r = mat2(0.80, 0.60, -0.60, 0.80);
  for (int i = 0; i < 2; i++) {
    v += a * (0.5 + 0.5 * snoise(p));
    p = r * p * 2.04 + vec2(9.2, 4.7);
    a *= 0.5;
  }
  return v;
}
float hash11(float p) {
  p = fract(p * 0.1031);
  p *= p + 33.33;
  p *= p + p;
  return fract(p);
}
vec2 rot2(vec2 p, float a) {
  float c = cos(a), s = sin(a);
  return vec2(c * p.x - s * p.y, s * p.x + c * p.y);
}
float sdSegment(vec2 p, vec2 a, vec2 b) {
  vec2 pa = p - a, ba = b - a;
  float h = clamp(dot(pa, ba) / max(0.0001, dot(ba, ba)), 0.0, 1.0);
  return length(pa - ba * h);
}
float sdRoundBox(vec2 p, vec2 b, float r) {
  vec2 q = abs(p) - b + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

// Porter-Duff safe blend onto sc (never darkens transparent Warm Paper toward black!)
void overMix(inout vec4 sc, vec3 col, float a) {
  if (a <= 0.001) return;
  float ac = clamp(a, 0.0, 1.0);
  sc.rgb = mix(sc.a > 0.001 ? sc.rgb : col, col, ac);
  sc.a = max(sc.a, ac);
}

// Evaluate GPU HDR SDF Lightning segments (layer 0: cyan ground-arc, layer 1: fine gold forks)
vec3 evalBolts(vec2 p, float layerFilter, float tStep, bool includeFlares) {
  if (uBoltCount <= 0 && (!includeFlares || uFlareCount <= 0)) return vec3(0.0);
  vec2 warp = vec2(
    snoise(p * 0.064 + vec2(tStep * 3.7, tStep * 1.9)),
    snoise(p * 0.064 + vec2(-tStep * 2.9 + 19.3, tStep * 4.1))
  );
  vec2 pw = p + warp * 1.5;

  float coreAcc = 0.0;
  float sheathAcc = 0.0;
  float auraAcc = 0.0;

  for (int i = 0; i < 96; i++) {
    if (i >= uBoltCount) break;
    vec4 ab = texelFetch(uBoltTex, ivec2(i, 0), 0);
    vec4 pr = texelFetch(uBoltTex, ivec2(i, 1), 0);
    if (abs(pr.w - layerFilter) > 0.25) continue;

    vec2 a = ab.xy;
    vec2 b = ab.zw;
    vec2 lo = min(a, b) - 96.0;
    vec2 hi = max(a, b) + 96.0;
    if (p.x < lo.x || p.x > hi.x || p.y < lo.y || p.y > hi.y) continue;

    vec2 ba = b - a;
    float ba2 = max(dot(ba, ba), 0.001);
    float hu = clamp(dot(p - a, ba) / ba2, 0.0, 1.0);
    float du = length((p - a) - ba * hu);
    float hw0 = clamp(dot(pw - a, ba) / ba2, 0.0, 1.0);
    float dw = length((pw - a) - ba * hw0);

    float w = mix(pr.x, pr.y, hu);
    float tipPin = smoothstep(0.0, 1.35, w);
    float df = mix(du, dw, tipPin * 0.65);
    float inten = pr.z;

    float hw = max(0.22, w * 0.5);
    float cVal = smoothstep(hw * 0.96 + 0.42, hw * 0.14, df) * inten * smoothstep(0.04, 0.55, w + 0.12);
    float sRad = hw * 1.24 + mix(2.2, 2.8, uDark);
    float sVal = smoothstep(sRad + 1.15, hw * 0.55, df) * inten;
    float radFade = smoothstep(88.0, 16.0, df);
    float aVal = (1.0 / (1.0 + pow(df / (hw * 1.4 + 3.6), 1.8))) * radFade * inten * smoothstep(0.04, 1.0, w + 0.35);

    coreAcc += cVal;
    sheathAcc = max(sheathAcc, sVal) + sVal * 0.14;
    auraAcc += aVal * 0.52;
  }

  if (includeFlares) {
    for (int j = 0; j < 16; j++) {
      if (j >= uFlareCount) break;
      vec4 fl = texelFetch(uFlareTex, ivec2(j, 0), 0);
      if (fl.w <= 0.01) continue;
      vec2 q = p - fl.xy;
      float r = max(2.0, fl.z);
      float dist = length(q);
      if (dist > r * 4.5) continue;
      float fFade = smoothstep(r * 4.2, r * 1.15, dist);
      float starH = exp(-abs(q.y) / (r * 0.09 + 0.35)) * exp(-abs(q.x) / (r * 0.88));
      float starV = exp(-abs(q.x) / (r * 0.09 + 0.35)) * exp(-abs(q.y) / (r * 0.88));
      float orb = exp(-(dist * dist) / (r * r * 0.25));
      coreAcc += (orb * 1.15 + (starH + starV) * 0.56) * fFade * fl.w;
      sheathAcc += (orb * 0.95 + (starH + starV) * 0.86) * fFade * fl.w;
      auraAcc += exp(-dist / (r * 0.72)) * fFade * fl.w * 0.74;
    }
  }

  return vec3(coreAcc, sheathAcc, auraAcc);
}

void compositeBoltLayer(vec3 lf, vec3 coreCol, vec3 outCol, vec3 glowCol, vec3 inkCol, float alphaMask, inout vec4 sc, inout vec3 glw) {
  if (alphaMask <= 0.005) return;
  float cE = lf.x * alphaMask;
  float sE = lf.y * alphaMask;
  float aE = lf.z * alphaMask;
  if (cE + sE + aE < 0.004) return;

  if (uDark > 0.5) {
    vec3 hdr = coreCol * (cE * 4.0) + outCol * (sE * 2.1) + glowCol * (aE * 0.95);
    float cov = clamp(max(cE * 1.35, sE * 0.96) + aE * 0.28, 0.0, 1.0);
    sc.rgb = mix(sc.rgb, hdr, cov) + hdr * 0.38 * alphaMask;
    sc.a = max(sc.a, cov);
    glw += coreCol * (cE * 1.8) + outCol * (sE * 1.35) + glowCol * (aE * 0.92);
  } else {
    float auraCov = clamp(aE * 0.32, 0.0, 0.44);
    float inkCov  = clamp(smoothstep(0.14, 0.42, sE), 0.0, 0.92);
    float outCov  = clamp(smoothstep(0.32, 0.76, sE) * 1.15, 0.0, 1.0);
    float coreCov = clamp(cE * 1.34, 0.0, 1.0);
    overMix(sc, glowCol * 1.06, auraCov * (1.0 - inkCov));
    overMix(sc, inkCol, inkCov * (1.0 - outCov));
    overMix(sc, outCol * 1.10, outCov);
    overMix(sc, coreCol * 1.32, coreCov);
    glw += outCol * (sE * 0.72 + aE * 0.44) + coreCol * (cE * 0.32);
  }
}

void main() {
  vec2 p = (vUv - 0.5) * uRes;
  p.y = -p.y;

  vec2 edgeD = (uRes * 0.5 - abs(p)) / 36.0;
  float edgeMask = smoothstep(0.0, 1.0, min(edgeD.x, edgeD.y));

  vec4 sc = vec4(0.0);
  vec3 glw = vec3(0.0);
  float t = uTime;
  float tStep = floor(t * 14.0);

  // =========================================================================
  // STAGE 01 · THUNDERCLAP STANCE (CONCENTRIC CYAN FLOOR RING + GROUND-ARC BOLTS!)
  // =========================================================================
  if (uStanceA > 0.01) {
    float st = uStanceA;
    vec2 fc = vec2(-22.0, 96.0);
    vec2 fq = p - fc;

    // 1. Soft upward volumetric element floor bounce tightly localized above the floor ring!
    float vUp = exp(-pow(fq.x / 88.0, 2.0)) * (1.0 - smoothstep(-8.0, 14.0, fq.y)) * smoothstep(-96.0, -10.0, fq.y) * st;
    if (vUp > 0.004) {
      vec3 bC = mix(uElPri, mix(uElPri, uElHot, 0.14), uDark);
      if (uDark > 0.5) {
        sc.rgb += bC * (vUp * 0.34);
        sc.a = max(sc.a, clamp(vUp * 0.38, 0.0, 1.0));
        glw += bC * (vUp * 0.65);
      } else {
        overMix(sc, bC, vUp * 0.14);
        glw += bC * (vUp * 0.18);
      }
    }

    // 2. Three nested 3D perspective electric floor rings (5:1 foreshortened, strictly bounded!)
    float pulse = 0.97 + 0.03 * sin(t * 12.0);
    vec2 rOuter = vec2(114.0, 22.5) * pulse;
    vec2 rMid   = vec2( 76.0, 15.0) * pulse;
    vec2 rInner = vec2( 36.0,  7.2) * (0.95 + 0.05 * cos(t * 15.0));

    float ellNorm = length(fq / rOuter);
    if (ellNorm < 1.65) {
      float ringBound = 1.0 - smoothstep(1.12, 1.60, ellNorm);
      float dR1 = abs(length(fq / rOuter) - 1.0) * (1.0 / max(0.0001, length(fq / (rOuter * rOuter))));
      float dR2 = abs(length(fq / rMid)   - 1.0) * (1.0 / max(0.0001, length(fq / (rMid * rMid))));
      float dR3 = abs(length(fq / rInner) - 1.0) * (1.0 / max(0.0001, length(fq / (rInner * rInner))));

      float r1 = (1.0 - smoothstep(1.0, 4.2, dR1)) * ringBound * st;
      float r2 = (1.0 - smoothstep(0.9, 3.4, dR2)) * ringBound * st;
      float r3 = (1.0 - smoothstep(0.7, 2.6, dR3)) * ringBound * st;
      float rCore = max(1.0 - smoothstep(0.3, 1.9, dR1), max(1.0 - smoothstep(0.25, 1.5, dR2), 1.0 - smoothstep(0.2, 1.3, dR3))) * ringBound * st;
      float rAll = max(r1, max(r2, r3));
      float dMin = min(dR1, min(dR2, dR3));
      float rHalo = exp(-dMin / 8.5) * (1.0 - smoothstep(6.0, 34.0, dMin)) * ringBound * st;

      if (rAll > 0.005 || rHalo > 0.005) {
        vec3 ringCol = mix(uElPri * 0.94, mix(uElPri, uElHot, 0.16), uDark);
        if (uDark > 0.5) {
          sc.rgb += ringCol * (rHalo * 0.65 + rAll * 1.85) + (uElHot * 3.2) * rCore;
          sc.a = max(sc.a, clamp(rAll * 0.96 + rHalo * 0.42, 0.0, 1.0));
          glw += ringCol * (rHalo * 1.15 + rAll * 1.75) + mix(uElPri, uElHot, 0.55) * (rCore * 2.1);
        } else {
          float inkRing = (1.0 - smoothstep(3.2, 5.2, dMin)) * ringBound * st * 0.62;
          overMix(sc, uElDeep * 1.1, inkRing);
          overMix(sc, ringCol * 1.08, clamp(rAll * 0.96, 0.0, 1.0));
          overMix(sc, uElHot * 1.32, clamp(rCore * 0.92, 0.0, 1.0));
          glw += ringCol * (rAll * 0.68 + rHalo * 0.32);
        }
      }
    }

    // 3. Layer 0: Hero primary lightning grounding from above into floor ring!
    vec3 lfCyan = evalBolts(p, 0.0, tStep, true);
    vec3 cCore = uElHot;
    vec3 cOut  = uDark > 0.5 ? mix(uElPri, uElHot, 0.12) : uElPri * 0.92;
    vec3 cGlow = uDark > 0.5 ? uElPri : mix(uElPri, uElHot, 0.14);
    vec3 cInk  = uElInk;
    compositeBoltLayer(lfCyan, cCore, cOut, cGlow, cInk, st, sc, glw);

    // 4. Layer 1: Secondary razor-thin accent lightning forks!
    vec3 lfGold = evalBolts(p, 1.0, tStep, false);
    vec3 gCore = uElHot;
    vec3 gOut  = uDark > 0.5 ? mix(uElSec, uElHot, 0.10) : uElSec * 0.92;
    vec3 gGlow = uElSec;
    vec3 gInk  = uElInk;
    compositeBoltLayer(lfGold, gCore, gOut, gGlow, gInk, st, sc, glw);
  }

  // =========================================================================
  // STAGE 02 · THUNDERCLAP FLASH-CLEAVE (HORIZONTAL LASER SMEAR + ORBITAL SLASH ARCS + Z-CLEAVE!)
  // =========================================================================
  if (uCleaveU >= 0.0 && uCleaveU < 1.0) {
    float u = uCleaveU;
    float env = (u < 0.06) ? (u / 0.06) : (1.0 - pow(max(0.0, (u - 0.52) / 0.48), 1.55));
    float sweepEase = 1.0 - pow(1.0 - min(1.0, u * 3.8), 3.0);

    // --- PASS 2A: BLINDING HORIZONTAL LASER SPEED-SMEAR ACROSS COPY BAR! ---
    float smEnv = (u < 0.045) ? (u / 0.045) : (1.0 - pow(max(0.0, (u - 0.36) / 0.64), 1.4));
    if (smEnv > 0.01 && abs(p.y) < 42.0) {
      float halfLen = mix(110.0, 295.0, sweepEase);
      float xNorm = abs(p.x + 12.0) / max(1.0, halfLen);
      float taper = pow(max(0.0, 1.0 - xNorm), 1.35);
      float f0 = exp(-pow(p.y / (5.2 * taper + 0.55), 2.0));
      float f1 = exp(-pow((p.y + 8.5) / (2.4 * taper + 0.35), 2.0)) * 0.72;
      float f2 = exp(-pow((p.y - 8.0) / (2.5 * taper + 0.35), 2.0)) * 0.76;
      float f3 = exp(-pow((p.y + 15.5) / (1.5 * taper + 0.28), 2.0)) * 0.46;
      float f4 = exp(-pow((p.y - 14.5) / (1.5 * taper + 0.28), 2.0)) * 0.46;
      float streak = clamp((f0 * 1.25 + f1 + f2 + f3 + f4) * taper * smEnv, 0.0, 1.4);
      float coreH = clamp(exp(-pow(p.y / (2.2 * taper + 0.3), 2.0)) * taper * smEnv, 0.0, 1.0);
      if (streak > 0.005) {
        vec3 sCol = uDark > 0.5 ? mix(uElPri, uElHot, 0.14) : uElPri * 0.94;
        if (uDark > 0.5) {
          sc.rgb += sCol * (streak * 1.95) + (uElHot * 3.8) * coreH;
          sc.a = max(sc.a, clamp(streak * 0.94, 0.0, 1.0));
          glw += sCol * (streak * 1.85) + mix(uElPri, uElHot, 0.55) * (coreH * 2.8);
        } else {
          overMix(sc, sCol * 1.08, clamp(streak * 0.90, 0.0, 0.96));
          overMix(sc, uElHot * 1.38, clamp(coreH * 0.95, 0.0, 1.0));
          glw += sCol * (streak * 0.72 + coreH * 0.45);
        }
      }
    }

    // --- PASS 2B: DUAL COUNTER-CURVED ANIME CEL-SHADED ORBITAL SLASH RIBBONS! ---
    if (env > 0.01) {
      float arcSpin = u * 0.85;
      vec2 ap = rot2(p - vec2(4.0, 2.0), 0.38 - arcSpin * 0.30);
      vec2 eR1 = vec2(196.0, 96.0) * (0.82 + 0.22 * sweepEase);
      vec2 eR2 = vec2(170.0, 74.0) * (0.84 + 0.20 * sweepEase);

      float eNorm1 = length(ap / eR1);
      float eNorm2 = length(ap / eR2);
      if (eNorm1 < 1.45 && eNorm2 > 0.55) {
        float eAng = atan(ap.y / eR1.y, ap.x / eR1.x);
        float sD1 = (eNorm1 - 1.0) / max(0.0001, length(ap / (eR1 * eR1)));
        float sD2 = (eNorm2 - 1.0) / max(0.0001, length(ap / (eR2 * eR2)));
        float flk = snoise(vec2(eAng * 5.0 + u * 6.0, 2.3)) * 2.2;

        float a1 = mod(eAng + 3.05 + 6.283185, 6.283185);
        float span1 = smoothstep(0.0, 0.55, a1) * (1.0 - smoothstep(1.95, 2.85, a1));
        float w1 = (11.0 * pow(span1, 0.72) + 0.15) * env;

        float a2 = mod(eAng - 0.12 + 6.283185, 6.283185);
        float span2 = smoothstep(0.0, 0.55, a2) * (1.0 - smoothstep(1.90, 2.80, a2));
        float w2 = (10.5 * pow(span2, 0.72) + 0.15) * env;

        float a3 = mod(eAng - 0.55 + 6.283185, 6.283185);
        float span3 = smoothstep(0.0, 0.40, a3) * (1.0 - smoothstep(1.30, 2.05, a3));
        float w3 = (4.2 * pow(span3, 0.75) + 0.15) * env;

        float d1 = abs(sD1 + flk * 0.35);
        float d2 = abs(sD2 - flk * 0.35);
        float d3 = abs(sD1 - 13.5);

        float m1 = (1.0 - smoothstep(max(0.2, w1 * 0.72), w1 + 1.2, d1)) * step(0.015, span1);
        float m2 = (1.0 - smoothstep(max(0.2, w2 * 0.72), w2 + 1.2, d2)) * step(0.015, span2);
        float m3 = (1.0 - smoothstep(max(0.2, w3 * 0.65), w3 + 1.1, d3)) * step(0.015, span3);

        float lead1 = smoothstep(w1 * 0.35, -w1 * 0.55, sD1) * m1;
        float lead2 = smoothstep(w2 * 0.35, -w2 * 0.55, sD2) * m2;
        float arcM = max(m1, max(m2, m3));
        float leadM = max(lead1, lead2);

        if (arcM > 0.005) {
          vec3 backC = uElArc;
          vec3 leadC = uElSec;
          vec3 hotC  = uElHot;
          if (uDark > 0.5) {
            vec3 aCol = mix(backC, leadC, clamp(leadM * 1.15, 0.0, 1.0));
            sc.rgb = mix(sc.rgb, aCol * 1.95, clamp(arcM * 0.92, 0.0, 1.0)) + hotC * (pow(leadM, 2.2) * 1.6);
            sc.a = max(sc.a, clamp(arcM * 0.96, 0.0, 1.0));
            glw += mix(backC, leadC, leadM) * (arcM * 1.35) + hotC * (pow(leadM, 2.0) * 0.95);
          } else {
            float backInk1 = smoothstep(w1 * 0.35, w1 * 0.75, sD1) * (1.0 - smoothstep(w1 + 0.5, w1 + 3.2, sD1)) * step(0.04, span1);
            float backInk2 = smoothstep(w2 * 0.35, w2 * 0.75, sD2) * (1.0 - smoothstep(w2 + 0.5, w2 + 3.2, sD2)) * step(0.04, span2);
            float thinIn1  = (1.0 - smoothstep(0.0, 1.5, abs(sD1 + w1 * 0.85))) * step(0.08, span1);
            float thinIn2  = (1.0 - smoothstep(0.0, 1.5, abs(sD2 + w2 * 0.85))) * step(0.08, span2);
            vec3 celFill = mix(backC, leadC, smoothstep(0.28, 0.55, leadM));
            celFill = mix(celFill, hotC * 1.18, smoothstep(0.72, 0.92, leadM));
            overMix(sc, celFill, clamp(arcM * 0.96, 0.0, 1.0));
            overMix(sc, uElInk * 0.65, clamp(max(max(backInk1, backInk2), max(thinIn1, thinIn2) * 0.75), 0.0, 0.96));
            glw += leadC * (arcM * 0.42 + leadM * 0.28);
          }
        }
      }
    }

    // --- PASS 2C: BLAZING HDR Z-LIGHTNING CLEAVE AURA & ANAMORPHIC FLARE! ---
    if (env > 0.01) {
      float zSc = 0.74 + 0.32 * sweepEase;
      vec2 z0 = vec2(-64.0, -48.0) * zSc;
      vec2 z1 = vec2( 78.0, -78.0) * zSc;
      vec2 z2 = vec2(-78.0,  78.0) * zSc;
      vec2 z3 = vec2( 62.0,  46.0) * zSc;

      float dZ1 = sdSegment(p, z0, z1);
      float dZ2 = sdSegment(p, z1, z2);
      float dZ3 = sdSegment(p, z2, z3);
      float dZ = min(dZ2 * 0.88, min(dZ1, dZ3));

      float zGlow = exp(-dZ / 15.0) * (1.0 - smoothstep(10.0, 74.0, dZ)) * env;
      float zHot  = (1.0 - smoothstep(1.5, 10.5, dZ)) * env;

      vec2 fp = p;
      float fH = exp(-abs(fp.y) / 3.0) * exp(-abs(fp.x) / (118.0 * env + 1.0)) * (1.0 - smoothstep(85.0, 260.0, abs(fp.x)));
      float fC = exp(-dot(fp, fp) / 620.0);
      float fl = (fH * 1.15 + fC * 1.30) * env;

      if (uDark > 0.5) {
        sc.rgb += uElSec * (zGlow * 1.35) + (uElHot * 3.8) * (zHot * 0.82 + fC * 0.90);
        sc.a = max(sc.a, clamp(zHot * 0.90 + zGlow * 0.50 + fl * 0.58, 0.0, 1.0));
        glw += uElSec * (zGlow * 1.70 + zHot * 2.0) + (uElHot * 2.5) * fl;
      } else {
        overMix(sc, uElSec, clamp(zGlow * 0.40, 0.0, 0.48));
        overMix(sc, uElHot * 1.32, clamp(zHot * 0.72, 0.0, 0.82));
        glw += uElSec * (zGlow * 0.58 + zHot * 0.78 + fl * 0.50);
      }
    }

    // --- PASS 2D: 16 FLYING SPARK NEEDLES BURSTING OFF THE CLEAVE! ---
    if (env > 0.02) {
      for (int k = 0; k < 16; k++) {
        float fk = float(k);
        float sa = hash11(fk * 13.7 + 1.2) * 6.283185;
        float dist0 = 32.0 + hash11(fk * 23.1) * 38.0;
        float dist1 = dist0 + (82.0 + hash11(fk * 31.7) * 76.0) * sweepEase;
        vec2 sp = vec2(cos(sa) * dist1 * 1.28, sin(sa) * dist1 * 0.58);
        vec2 dq = rot2(p - sp, -sa);
        float sLen = 8.0 + hash11(fk * 41.3) * 10.0;
        float sWid = 1.7 + hash11(fk * 19.9) * 1.1;
        if (abs(dq.x) > sLen * 1.8 || abs(dq.y) > sWid * 3.5) continue;
        float sm = exp(-pow(dq.x / sLen, 2.0)) * exp(-pow(dq.y / sWid, 2.0)) * env;
        if (sm > 0.01) {
          vec3 sCol = mix(uElArc, uElHot * 1.25, sm);
          if (uDark > 0.5) {
            sc.rgb += sCol * (sm * 2.2);
            sc.a = max(sc.a, clamp(sm * 0.95, 0.0, 1.0));
            glw += uElSec * (sm * 1.6);
          } else {
            overMix(sc, sCol, clamp(sm * 0.92, 0.0, 1.0));
            glw += uElSec * (sm * 0.55);
          }
        }
      }
    }
  }

  // =========================================================================
  // STAGE 03 · COPIED · EMBER AFTERGLOW (WHISPER-THIN HEAT-HAZE + BACKLIT ELEMENT BOKEH!)
  // =========================================================================
  if (uCopiedA > 0.01) {
    float ca = uCopiedA;

    if (p.y < -4.0 && p.y > -172.0 && abs(p.x - 24.0) < 190.0) {
      vec2 hp = vec2((p.x - 24.0) * 0.020, p.y * 0.018 + t * 0.46);
      float w1 = fbm2(hp + vec2(fbm2(hp * 1.55 + vec2(3.4, t * 0.28)), 0.0) * 1.05);
      float w2 = fbm2(hp * 1.40 - vec2(4.2, -t * 0.38));
      float hEnv = (1.0 - smoothstep(-28.0, -6.0, p.y)) * smoothstep(-168.0, -56.0, p.y) * (1.0 - smoothstep(52.0, 185.0, abs(p.x - 24.0)));
      float biasR = 0.45 + 0.55 * smoothstep(-75.0, 95.0, p.x);
      float haze = smoothstep(0.32, 0.74, w1 * 0.65 + w2 * 0.35) * hEnv * biasR * ca;
      if (haze > 0.004) {
        vec3 hCol = uDark > 0.5 ? mix(vec3(0.42, 0.46, 0.62), uElPri, 0.24) : mix(vec3(0.76, 0.66, 0.62), uElSec, 0.18);
        if (uDark > 0.5) {
          sc.rgb += hCol * (haze * 0.46);
          sc.a = max(sc.a, clamp(haze * 0.48, 0.0, 1.0));
        } else {
          overMix(sc, hCol, haze * 0.30);
        }
      }
    }

    for (int i = 0; i < 24; i++) {
      float fi = float(i);
      float x0 = (hash11(fi * 17.3 + 1.1) - 0.44) * 310.0;
      float spd = 0.12 + hash11(fi * 23.7 + 2.3) * 0.18;
      float lift = fract(hash11(fi * 31.1 + 3.7) + t * spd);
      float sway = sin(t * 2.1 + fi * 1.9) * (6.0 + hash11(fi * 11.3) * 12.0);
      vec2 bp = vec2(x0 + sway, -14.0 - lift * 150.0);
      float br = (3.4 + hash11(fi * 41.9) * 9.2) * (0.72 + 0.36 * sin(lift * 3.14159));
      float bd = length(p - bp);
      if (bd > br * 2.5) continue;
      float bFade = 1.0 - smoothstep(br * 0.55, br * 2.4, bd);
      float lifeF = sin(lift * 3.14159) * ca * bFade;
      float kind = mod(fi, 3.0);
      float softDisc = exp(-(bd * bd) / (br * br * 0.54));
      float hotCore  = exp(-(bd * bd) / (br * br * 0.14));
      float orb = (softDisc * 0.66 + hotCore * 0.62) * lifeF;
      vec3 bCol = kind < 1.0 ? uElSec : (kind < 2.0 ? uElArc : mix(uElSec, uElHot, 0.45));
      vec3 bHot = uElHot * 1.32;
      vec3 orbCol = mix(bCol, bHot, hotCore);
      if (uDark > 0.5) {
        sc.rgb += orbCol * (orb * 0.86);
        sc.a = max(sc.a, clamp(orb * 0.86, 0.0, 1.0));
        glw += bCol * (orb * 1.05);
      } else {
        overMix(sc, orbCol, clamp(orb * 0.68, 0.0, 0.84));
        glw += bCol * (orb * 0.36);
      }
    }

    for (int s = 0; s < 8; s++) {
      float fs = float(s);
      float lift = fract(hash11(fs * 29.3 + 4.1) + t * (0.28 + hash11(fs * 9.7) * 0.22));
      float sx = 64.0 + (hash11(fs * 13.1) - 0.35) * 138.0 + lift * 22.0;
      float sy = -18.0 - lift * 96.0;
      vec2 dq = rot2(p - vec2(sx, sy), -1.18);
      if (abs(dq.x) > 14.0 || abs(dq.y) > 4.0) continue;
      float sm = exp(-pow(dq.x / 7.5, 2.0)) * exp(-pow(dq.y / 1.15, 2.0)) * sin(lift * 3.14159) * ca;
      if (sm > 0.01) {
        vec3 sc2 = mix(uElSec, uElHot, 0.45) * 1.25;
        if (uDark > 0.5) {
          sc.rgb += sc2 * (sm * 1.9);
          sc.a = max(sc.a, clamp(sm * 0.92, 0.0, 1.0));
          glw += uElSec * (sm * 1.3);
        } else {
          overMix(sc, uElSec, clamp(sm * 0.85, 0.0, 0.94));
          glw += uElSec * (sm * 0.45);
        }
      }
    }
  }

  sc *= edgeMask;
  glw *= edgeMask;

  oScene = vec4(sc.rgb * sc.a, sc.a);
  oGlow = vec4(glw, 1.0);
}`;

const KAWASE_FS = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;
uniform sampler2D uTex;
uniform vec2 uTexel;
uniform float uOff;
void main() {
  vec2 o = uTexel * uOff;
  vec4 c = texture(uTex, vUv) * 0.36;
  c += texture(uTex, vUv + vec2( o.x,  o.y)) * 0.16;
  c += texture(uTex, vUv + vec2(-o.x,  o.y)) * 0.16;
  c += texture(uTex, vUv + vec2( o.x, -o.y)) * 0.16;
  c += texture(uTex, vUv + vec2(-o.x, -o.y)) * 0.16;
  fragColor = c;
}`;

const STREAK_FS = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;
uniform sampler2D uTex;
uniform vec2 uTexel;
vec3 hotSample(vec2 uv) {
  vec3 c = texture(uTex, uv).rgb;
  float peak = max(c.r, max(c.g, c.b));
  float keep = smoothstep(1.30, 2.50, peak);
  return c * keep;
}
void main() {
  vec3 acc = hotSample(vUv) * 0.22;
  float w[6] = float[6](0.17, 0.13, 0.09, 0.055, 0.03, 0.015);
  for (int i = 1; i <= 6; i++) {
    float dx = float(i) * 3.2 * uTexel.x;
    acc += (hotSample(vUv + vec2(dx, 0.0)) + hotSample(vUv - vec2(dx, 0.0))) * w[i - 1];
  }
  fragColor = vec4(acc, 1.0);
}`;

const COMP_FS = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uScene;
uniform sampler2D uBloom1;
uniform sampler2D uBloom2;
uniform sampler2D uBloom3;
uniform sampler2D uBloom4;
uniform sampler2D uStreak;
uniform vec2 uRes;
uniform float uDark;
uniform float uShockU;

vec3 aces(vec3 x) {
  const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

void main() {
  vec2 uv = vUv;
  vec2 dCenter = uv - 0.5;
  float r = length(dCenter);
  vec2 dir = r > 0.0001 ? dCenter / r : vec2(0.0);

  float ca = 0.0;
  if (uShockU > 0.001 && uShockU < 1.0) {
    float waveR = uShockU * 0.44;
    float band = exp(-pow((r - waveR) / 0.06, 2.0)) * (1.0 - uShockU);
    uv -= dir * band * 0.009;
    ca = band * 0.0055;
  }

  vec4 sc;
  if (ca > 0.0002) {
    vec4 scR = texture(uScene, uv + dir * ca);
    vec4 scG = texture(uScene, uv);
    vec4 scB = texture(uScene, uv - dir * ca);
    sc = vec4(scR.r, scG.g, scB.b, max(scG.a, max(scR.a, scB.a)));
  } else {
    sc = texture(uScene, uv);
  }

  vec3 b1 = texture(uBloom1, uv).rgb;
  vec3 b2 = texture(uBloom2, uv).rgb;
  vec3 b3 = texture(uBloom3, uv).rgb;
  vec3 b4 = texture(uBloom4, uv).rgb;
  vec3 st = texture(uStreak, uv).rgb;

  vec3 bloom = uDark > 0.5
    ? (b1 * 0.48 + b2 * 0.36 + b3 * 0.24 + b4 * 0.14 + st * 0.28)
    : (b1 * 0.42 + b2 * 0.24 + b3 * 0.12 + b4 * 0.05 + st * 0.18);

  vec2 eDist = (0.5 - abs(vUv - 0.5)) / 0.10;
  float eFade = smoothstep(0.0, 1.0, min(eDist.x, eDist.y));
  bloom *= eFade;

  if (uDark > 0.5) {
    vec3 hdr = sc.rgb + bloom * 0.90;
    float bLum = max(bloom.r, max(bloom.g, bloom.b));
    float outA = clamp(max(sc.a, 1.0 - exp(-bLum * 1.12)), 0.0, 1.0);
    vec3 col = aces(hdr);
    fragColor = vec4(col, outA);
  } else {
    vec3 unpre = sc.a > 0.001 ? sc.rgb / sc.a : vec3(0.0);
    vec3 scTone = clamp(unpre / (1.0 + max(vec3(0.0), unpre - 1.0) * 0.55), 0.0, 1.0);
    float bPeak = max(bloom.r, max(bloom.g, bloom.b));
    vec3 bNorm = bPeak > 0.001 ? bloom / bPeak : vec3(0.0);
    float bAlpha = clamp(1.0 - exp(-bPeak * 0.62), 0.0, 0.66) * (1.0 - sc.a * 0.80);
    vec3 bTone = clamp(bNorm * 1.06, 0.0, 1.0);
    vec3 premul = scTone * sc.a + bTone * bAlpha * (1.0 - sc.a);
    float outA = clamp(sc.a + bAlpha * (1.0 - sc.a), 0.0, 1.0);
    float hot = max(0.0, max(unpre.r, max(unpre.g, unpre.b)) - 1.12) * sc.a;
    premul = clamp(premul + vec3(hot * 0.42), 0.0, outA);
    fragColor = vec4(premul, outA);
  }
}`;

function compile(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    throw new Error('ThunderCopyGL shader error: ' + gl.getShaderInfoLog(s));
  }
  return s;
}

function link(gl, vsSrc, fsSrc) {
  const p = gl.createProgram();
  gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, vsSrc));
  gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, fsSrc));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
    throw new Error('ThunderCopyGL link error: ' + gl.getProgramInfoLog(p));
  }
  return p;
}

class ThunderCopyGL {
  constructor(host, { z = 9, bleedX = 240, bleedY = 200 } = {}) {
    this.host = host;
    this.bleedX = bleedX;
    this.bleedY = bleedY;
    this.cv = document.createElement('canvas');
    Object.assign(this.cv.style, {
      position: 'absolute',
      left: -bleedX + 'px',
      top: -bleedY + 'px',
      pointerEvents: 'none',
      zIndex: String(z),
    });
    host.appendChild(this.cv);

    const gl = this.cv.getContext('webgl2', {
      alpha: true,
      premultipliedAlpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'high-performance',
    });
    this.gl = gl;
    if (!gl) {
      this.ok = false;
      return;
    }

    this.hasFloatFBO = !!gl.getExtension('EXT_color_buffer_float');
    gl.getExtension('OES_texture_float_linear');
    this.ok = true;

    this.progScene  = link(gl, QUAD_VS, SCENE_FS);
    this.progKawase = link(gl, QUAD_VS, KAWASE_FS);
    this.progStreak = link(gl, QUAD_VS, STREAK_FS);
    this.progComp   = link(gl, QUAD_VS, COMP_FS);

    this.uS = this._uniforms(this.progScene, [
      'uRes', 'uTime', 'uDark', 'uStanceA', 'uCleaveU', 'uCopiedA',
      'uBoltCount', 'uFlareCount', 'uBoltTex', 'uFlareTex',
      'uElPri', 'uElSec', 'uElDeep', 'uElHot', 'uElInk', 'uElArc',
    ]);
    this.uK = this._uniforms(this.progKawase, ['uTex', 'uTexel', 'uOff']);
    this.uSt = this._uniforms(this.progStreak, ['uTex', 'uTexel']);
    this.uC = this._uniforms(this.progComp, [
      'uScene', 'uBloom1', 'uBloom2', 'uBloom3', 'uBloom4', 'uStreak',
      'uRes', 'uDark', 'uShockU',
    ]);

    this.vao = gl.createVertexArray();
    this.boltData = new Float32Array(96 * 2 * 4);
    this.flareData = new Float32Array(16 * 4);
    this.boltTex = this._createDataTex(96, 2);
    this.flareTex = this._createDataTex(16, 1);

    this.cssW = 0;
    this.cssH = 0;
    this.pw = 0;
    this.ph = 0;
    this.fbos = null;
    this.resize();
  }

  _uniforms(prog, names) {
    const out = {};
    for (const n of names) out[n] = this.gl.getUniformLocation(prog, n);
    return out;
  }

  _createDataTex(w, h) {
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, w, h, 0, gl.RGBA, gl.FLOAT, null);
    return tex;
  }

  _createRT(w, h, withSecondColor = false) {
    const gl = this.gl;
    const ifmt = this.hasFloatFBO ? gl.RGBA16F : gl.RGBA8;
    const type = this.hasFloatFBO ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE;
    const makeTex = () => {
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, ifmt, w, h, 0, gl.RGBA, type, null);
      return tex;
    };
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    const tex0 = makeTex();
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex0, 0);
    let tex1 = null;
    if (withSecondColor) {
      tex1 = makeTex();
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, tex1, 0);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    } else {
      gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { fbo, tex0, tex1, w, h };
  }

  _disposeRTs() {
    if (!this.fbos) return;
    const gl = this.gl;
    for (const rt of Object.values(this.fbos)) {
      if (!rt) continue;
      if (rt.tex0) gl.deleteTexture(rt.tex0);
      if (rt.tex1) gl.deleteTexture(rt.tex1);
      if (rt.fbo) gl.deleteFramebuffer(rt.fbo);
    }
    this.fbos = null;
  }

  resize() {
    if (!this.ok) return;
    const w = (this.host.clientWidth || 400) + this.bleedX * 2;
    const h = (this.host.clientHeight || 64) + this.bleedY * 2;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const pw = Math.max(2, Math.round(w * dpr));
    const ph = Math.max(2, Math.round(h * dpr));
    if (pw === this.pw && ph === this.ph && w === this.cssW && h === this.cssH) return;
    this.cssW = w;
    this.cssH = h;
    this.pw = pw;
    this.ph = ph;
    this.cv.width = pw;
    this.cv.height = ph;
    this.cv.style.width = w + 'px';
    this.cv.style.height = h + 'px';
    this._disposeRTs();
    const w2 = Math.max(2, pw >> 1), h2 = Math.max(2, ph >> 1);
    const w4 = Math.max(2, pw >> 2), h4 = Math.max(2, ph >> 2);
    const w8 = Math.max(2, pw >> 3), h8 = Math.max(2, ph >> 3);
    const w16 = Math.max(2, pw >> 4), h16 = Math.max(2, ph >> 4);
    this.fbos = {
      scene:   this._createRT(pw, ph, true),
      b1:      this._createRT(w2, h2),
      b2:      this._createRT(w4, h4),
      b3:      this._createRT(w8, h8),
      b4:      this._createRT(w16, h16),
      streakA: this._createRT(w4, h4),
      streakB: this._createRT(w4, h4),
    };
  }

  render({ timeSec, dark, stanceA, cleaveU, copiedA, segments, flares, el }) {
    if (!this.ok) return;
    this.resize();
    const gl = this.gl;
    const active = stanceA > 0.005 || (cleaveU >= 0 && cleaveU < 1) || copiedA > 0.005;
    if (!active) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, this.pw, this.ph);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      return;
    }

    const nB = Math.min(96, segments ? segments.length : 0);
    const bData = this.boltData;
    for (let i = 0; i < nB; i++) {
      const s = segments[i];
      const o0 = i * 4;
      bData[o0]     = s.ax;
      bData[o0 + 1] = s.ay;
      bData[o0 + 2] = s.bx;
      bData[o0 + 3] = s.by;
      const o1 = (96 + i) * 4;
      bData[o1]     = s.wA;
      bData[o1 + 1] = s.wB;
      bData[o1 + 2] = s.inten;
      bData[o1 + 3] = s.layer;
    }
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.boltTex);
    if (nB > 0) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 96, 2, gl.RGBA, gl.FLOAT, bData);

    const nF = Math.min(16, flares ? flares.length : 0);
    const fData = this.flareData;
    for (let i = 0; i < nF; i++) {
      const f = flares[i];
      const o = i * 4;
      fData[o]     = f.x;
      fData[o + 1] = f.y;
      fData[o + 2] = f.r;
      fData[o + 3] = f.inten;
    }
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.flareTex);
    if (nF > 0) gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 16, 1, gl.RGBA, gl.FLOAT, fData);

    gl.bindVertexArray(this.vao);
    gl.disable(gl.BLEND);

    // 1. Scene + Emissive MRT Pass
    const rtS = this.fbos.scene;
    gl.bindFramebuffer(gl.FRAMEBUFFER, rtS.fbo);
    gl.viewport(0, 0, rtS.w, rtS.h);
    gl.useProgram(this.progScene);
    gl.uniform2f(this.uS.uRes, this.cssW, this.cssH);
    gl.uniform1f(this.uS.uTime, timeSec);
    gl.uniform1f(this.uS.uDark, dark ? 1.0 : 0.0);
    gl.uniform1f(this.uS.uStanceA, stanceA);
    gl.uniform1f(this.uS.uCleaveU, cleaveU);
    gl.uniform1f(this.uS.uCopiedA, copiedA);
    gl.uniform1i(this.uS.uBoltCount, nB);
    gl.uniform1i(this.uS.uFlareCount, nF);
    gl.uniform1i(this.uS.uBoltTex, 0);
    gl.uniform1i(this.uS.uFlareTex, 1);
    const arcCol = el?.id === 'arcane' ? [0.58, 0.12, 1.0] : (el?.id === 'solar' ? [1.0, 0.16, 0.22] : [0.98, 0.24, 0.06]);
    gl.uniform3fv(this.uS.uElPri,  el?.pri  || [0.08, 0.90, 0.96]);
    gl.uniform3fv(this.uS.uElSec,  el?.sec  || [1.00, 0.76, 0.16]);
    gl.uniform3fv(this.uS.uElDeep, el?.deep || [0.05, 0.32, 0.56]);
    gl.uniform3fv(this.uS.uElHot,  el?.hot  || [1.00, 0.99, 0.88]);
    gl.uniform3fv(this.uS.uElInk,  el?.ink  || [0.05, 0.18, 0.24]);
    gl.uniform3fv(this.uS.uElArc,  arcCol);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // 2. 4-Mip Kawase Bloom Chain
    const kawase = (srcTex, srcW, srcH, dstRT, off) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, dstRT.fbo);
      gl.viewport(0, 0, dstRT.w, dstRT.h);
      gl.useProgram(this.progKawase);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.uniform1i(this.uK.uTex, 0);
      gl.uniform2f(this.uK.uTexel, 1.0 / srcW, 1.0 / srcH);
      gl.uniform1f(this.uK.uOff, off);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    };
    kawase(rtS.tex1, rtS.w, rtS.h, this.fbos.b1, 1.0);
    kawase(this.fbos.b1.tex0, this.fbos.b1.w, this.fbos.b1.h, this.fbos.b2, 1.5);
    kawase(this.fbos.b2.tex0, this.fbos.b2.w, this.fbos.b2.h, this.fbos.b3, 2.2);
    kawase(this.fbos.b3.tex0, this.fbos.b3.w, this.fbos.b3.h, this.fbos.b4, 2.8);

    // 3. Horizontal Anamorphic Streak Pass (2 iterations for blazing laser flare!)
    const streakPass = (srcTex, srcW, srcH, dstRT) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, dstRT.fbo);
      gl.viewport(0, 0, dstRT.w, dstRT.h);
      gl.useProgram(this.progStreak);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.uniform1i(this.uSt.uTex, 0);
      gl.uniform2f(this.uSt.uTexel, 1.0 / srcW, 1.0 / srcH);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    };
    streakPass(this.fbos.b2.tex0, this.fbos.b2.w, this.fbos.b2.h, this.fbos.streakA);
    streakPass(this.fbos.streakA.tex0, this.fbos.streakA.w, this.fbos.streakA.h, this.fbos.streakB);

    // 4. Final Composite + ACES / Warm Paper Color-Accurate Tone Map + Radial Shockwave Distortion
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, this.pw, this.ph);
    gl.useProgram(this.progComp);
    const bindT = (unit, tex, loc) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.uniform1i(loc, unit);
    };
    bindT(0, rtS.tex0, this.uC.uScene);
    bindT(1, this.fbos.b1.tex0, this.uC.uBloom1);
    bindT(2, this.fbos.b2.tex0, this.uC.uBloom2);
    bindT(3, this.fbos.b3.tex0, this.uC.uBloom3);
    bindT(4, this.fbos.b4.tex0, this.uC.uBloom4);
    bindT(5, this.fbos.streakB.tex0, this.uC.uStreak);
    gl.uniform2f(this.uC.uRes, this.cssW, this.cssH);
    gl.uniform1f(this.uC.uDark, dark ? 1.0 : 0.0);
    const shockU = (cleaveU >= 0 && cleaveU < 0.36) ? (cleaveU / 0.36) : 0.0;
    gl.uniform1f(this.uC.uShockU, shockU);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
}

return { ThunderCopyGL };
})();

// --- engine/sakuga-gl.js ---
const { SakugaDropGL } = (() => {
// SakugaGL: Dedicated WebGL2 HDR Anime Spell-Cast & VFX Compositor for Concept G · Meteor File Dropzone.
// Implements Anime studio style multi-pass GPU compositing:
//  - Pass 1 (MRT HDR Scene + Emissive):
//      * Stage 01 (Drag Over -> Pentagon Glyphs): 5-point pentagon arcane glyph HDR halos,
//        sculpted curl-noise jet-black/violet flames + GPU SDF 1/d HDR violet-white lightning
//      * Stage 02A (Release -> Purple Laser Lock & File Dissolve): Razor-straight 1/d HDR purple
//        laser beams connecting all 5 pentagon points + inner pentagram star (layer 2.0, zero warp)
//        while the dropped file dissolves into burning violet embers & arcane plasma!
//      * Stage 02B (Spell-Cast Blast & Flames): 2-frame B&W / violet I Am Atomic impact starburst ->
//        burning glowing pentagon spell circle + roaring curl-noise PURPLE-MAGENTA arcane spell flames +
//        internally violet-lit cel-smoke + blazing HDR purple-white vertical spell pillar +
//        continuous helical ribbons + dual seamless pure-white/lavender shock-rings!
//      * Stage 03 (Verified): GPU SDF 1/d HDR electric cyan-teal lightning + optical DOF bokeh embers
//  - Pass 2..5: 4-level Kawase HDR bloom pyramid + thresholded horizontal anamorphic star streak
//  - Pass 6: Radial shockwave distortion + RGB chromatic aberration + DOM-card-protected ACES composite

const QUAD_VS = `#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() {
  vUv = aPos * 0.5 + 0.5;
  gl_Position = vec4(aPos, 0.0, 1.0);
}`;

const SCENE_FS = `#version 300 es
precision highp float;

in vec2 vUv;
layout(location = 0) out vec4 oScene;
layout(location = 1) out vec4 oGlow;

uniform vec2 uRes;           // CSS pixels of GL canvas
uniform float uTime;         // seconds
uniform float uDark;         // 0.0 = Warm Paper, 1.0 = Midnight Dojo
uniform float uHoverA;       // 0..1 Stage 01 Drag-Over Glyph Activation
uniform float uLockU;        // -1 or 0..1 Stage 02A Purple Laser Lock & File Dissolve
uniform float uImpactU;      // -1 or 0..1 Stage 02B Purple Spell-Cast Blast & Flames
uniform float uVerifyA;      // 0..1 Stage 03 Uploaded & Verified
uniform vec4 uGlyphA;        // glyph 0..3 lit intensities (0..1)
uniform float uGlyph4;       // glyph 4 lit intensity (0..1)
uniform int uBoltCount;      // active lightning + laser segments in uBoltTex
uniform int uFlareCount;     // active electric/laser node flares in uFlareTex
uniform sampler2D uBoltTex;  // 96x2 RGBA32F: y=0 (ax,ay,bx,by), y=1 (wA,wB,inten,layer)
uniform sampler2D uFlareTex; // 16x1 RGBA32F: (x,y,r,inten)
uniform vec3 uBoltCore;
uniform vec3 uBoltOut;
uniform vec3 uBoltGlow;
uniform vec3 uElPri;
uniform vec3 uElSec;
uniform vec3 uElDeep;
uniform vec3 uElHot;
uniform vec3 uElInk;
uniform vec2 uMouse;

// --- Clean 2D Simplex Noise ---
vec3 mod289(vec3 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec2 mod289(vec2 x) { return x - floor(x * (1.0 / 289.0)) * 289.0; }
vec3 permute(vec3 x) { return mod289(((x * 34.0) + 1.0) * x); }

float snoise(vec2 v) {
  const vec4 C = vec4(0.211324865405187, 0.366025403784439,
                     -0.577350269189626, 0.024390243902439);
  vec2 i  = floor(v + dot(v, C.yy));
  vec2 x0 = v - i + dot(i, C.xx);
  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
  vec4 x12 = x0.xyxy + C.xxzz;
  x12.xy -= i1;
  i = mod289(i);
  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));
  vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);
  m = m * m;
  m = m * m;
  vec3 x = 2.0 * fract(p * C.www) - 1.0;
  vec3 h = abs(x) - 0.5;
  vec3 ox = floor(x + 0.5);
  vec3 a0 = x - ox;
  m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);
  vec3 g;
  g.x  = a0.x  * x0.x  + h.x  * x0.y;
  g.yz = a0.yz * x12.xz + h.yz * x12.yw;
  return 130.0 * dot(m, g);
}

const mat2 M2 = mat2(0.80, 0.60, -0.60, 0.80);

float fbm2(vec2 p) {
  float f = 0.62 * (snoise(p) * 0.5 + 0.5);
  p = M2 * p * 2.03 + vec2(13.1, 7.7);
  f += 0.38 * (snoise(p) * 0.5 + 0.5);
  return f;
}

float fbm3(vec2 p) {
  float f = 0.54 * (snoise(p) * 0.5 + 0.5);
  p = M2 * p * 2.04 + vec2(17.3, 9.2);
  f += 0.30 * (snoise(p) * 0.5 + 0.5);
  p = M2 * p * 2.08 + vec2(5.7, 13.4);
  f += 0.16 * (snoise(p) * 0.5 + 0.5);
  return f;
}

float sdRoundBox(vec2 p, vec2 b, float r) {
  vec2 q = abs(p) - b + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float sdSegment(vec2 p, vec2 a, vec2 b) {
  vec2 pa = p - a, ba = b - a;
  float h = clamp(dot(pa, ba) / max(dot(ba, ba), 0.0001), 0.0, 1.0);
  return length(pa - ba * h);
}

vec2 rot2(vec2 p, float a) {
  float c = cos(a), s = sin(a);
  return vec2(c * p.x - s * p.y, s * p.x + c * p.y);
}

float hash11(float p) {
  p = fract(p * 0.1031);
  p *= p + 33.33;
  p *= p + p;
  return fract(p);
}

vec2 hash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}

// Delaunay / Voronoi crystal facet generator returning vec3(f1, edgeDist, cellHash)
// Inspired by CJT-Jackton/URP-Anime-Crystal-Shader
vec3 voronoiCrystal(vec2 x) {
  vec2 n = floor(x);
  vec2 f = fract(x);
  vec2 mg = vec2(0.0), mr = vec2(0.0);
  float md = 8.0;
  float cid = 0.0;
  for (int j = -1; j <= 1; j++) {
    for (int i = -1; i <= 1; i++) {
      vec2 g = vec2(float(i), float(j));
      vec2 o = hash22(n + g);
      vec2 r = g + o - f;
      float d = dot(r, r);
      if (d < md) {
        md = d;
        mr = r;
        mg = g;
        cid = fract(o.x * 13.7 + o.y * 29.3);
      }
    }
  }
  float edge = 8.0;
  for (int j = -1; j <= 1; j++) {
    for (int i = -1; i <= 1; i++) {
      vec2 g = mg + vec2(float(i), float(j));
      vec2 o = hash22(n + g);
      vec2 r = g + o - f;
      if (dot(mr - r, mr - r) > 0.0001) {
        edge = min(edge, dot(0.5 * (mr + r), normalize(r - mr)));
      }
    }
  }
  return vec3(sqrt(md), edge, cid);
}

// Signed distance to a 6-vertex convex polygon (CCW or CW auto-handled via edge normals)
float sdCrystalPoly(vec2 p, vec2 v0, vec2 v1, vec2 v2, vec2 v3, vec2 v4, vec2 v5) {
  vec2 pts[6];
  pts[0] = v0; pts[1] = v1; pts[2] = v2; pts[3] = v3; pts[4] = v4; pts[5] = v5;
  float d = dot(p - pts[0], p - pts[0]);
  float s = 1.0;
  for (int i = 0; i < 6; i++) {
    vec2 a = pts[i];
    vec2 b = pts[(i + 1) % 6];
    vec2 e = b - a;
    vec2 w = p - a;
    vec2 q = w - e * clamp(dot(w, e) / max(dot(e, e), 1e-5), 0.0, 1.0);
    d = min(d, dot(q, q));
    bvec3 cond = bvec3(p.y >= a.y, p.y < b.y, e.x * w.y > e.y * w.x);
    if (all(cond) || all(not(cond))) s *= -1.0;
  }
  return s * sqrt(d);
}

float smin(float a, float b, float k) {
  float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
  return mix(b, a, h) - k * h * (1.0 - h);
}

// 5 exact pentagon glyph vertex coordinates around the dropbox (centered CSS px, Y-down!)
vec2 pentVertex(int k) {
  if (k == 0) return vec2(   0.0, -144.0);
  if (k == 1) return vec2( 166.0,  -46.0);
  if (k == 2) return vec2( 104.0,  122.0);
  if (k == 3) return vec2(-104.0,  122.0);
  return vec2(-166.0, -46.0);
}

float glyphVal(int k) {
  if (k == 0) return uGlyphA.x;
  if (k == 1) return uGlyphA.y;
  if (k == 2) return uGlyphA.z;
  if (k == 3) return uGlyphA.w;
  return uGlyph4;
}

// Sculpted pointed translucent lotus spellfire petal ring SDF (Concept 1 · Arcane Alchemy Transmutation!)
// Returns vec3(dPetal, contourRim, centerVein)
vec3 lotusPetalLayer(vec2 q, float nPetals, float rMax, float rMin, float swirlAmt, float twist) {
  float rad = length(q);
  float ang = atan(q.y, q.x) + twist + swirlAmt * pow(min(1.2, rad / max(1.0, rMax)), 1.35);
  float sector = 6.2831853 / nPetals;
  float a = mod(ang + sector * 0.5, sector) - sector * 0.5;
  float uA = abs(a) / (sector * 0.5); // 0 along petal ridge, 1 at crease between petals
  // Elegant pointed ogive lotus petal silhouette (crisp tip at uA=0, tucked valley at uA=1)
  float ogive = pow(max(0.0, 1.0 - pow(uA, 1.15)), 0.62);
  float belly = sin(clamp((rad - rMin * 0.6) / max(1.0, rMax - rMin * 0.6), 0.0, 1.0) * 3.14159);
  float petalR = mix(rMin, rMax, ogive) + belly * 7.5 * (1.0 - uA);
  float d = rad - petalR;
  float rim = smoothstep(2.6, 0.35, abs(d)) * smoothstep(rMin * 0.55, rMin * 0.95, rad);
  float vein = exp(-pow(uA * 8.0, 2.0)) * smoothstep(rMax, rMin * 0.65, rad) * smoothstep(rMin * 0.5, rMin * 0.9, rad);
  return vec3(d, rim, vein);
}

// Smooth crisp 4-point anime star sparkle SDF (zero bounding-box clipping!)
float starSparkle(vec2 q, float r) {
  float dist = length(q);
  if (dist > r * 3.6) return 0.0;
  float fade = 1.0 - smoothstep(r * 0.85, r * 3.4, dist);
  float h = exp(-abs(q.y) / (r * 0.12 + 0.35)) * exp(-abs(q.x) / (r * 0.92));
  float v = exp(-abs(q.x) / (r * 0.12 + 0.35)) * exp(-abs(q.y) / (r * 0.92));
  float c = exp(-(dist * dist) / (r * r * 0.18));
  return clamp((h + v) * 0.92 + c * 1.15, 0.0, 1.6) * fade;
}

// =========================================================================
// TRUE ANALYTICAL 3D RAYTRACED 18-FACET PRISMATIC ANIME CRYSTAL
// Exact convex hexagonal brilliant-cut double-bipyramid polyhedron:
//  - 6 upper crown spire planes + 6 staggered diamond waist planes + 6 lower pavilion planes
//  - Real Snell internal refraction tracing back-wall facets + refracted inner star core
//  - True Beer-Lambert jewel depth absorption + fiery RGB rainbow diamond dispersion
//  - Exact 3D facet bevel ridge detection + razor hand-inked outer anime silhouette
//  - 4 depth-sorted orbiting mini 3D crystal shards!
// =========================================================================
void crystalPlane(int i, out vec3 n, out float d) {
  if (i < 6) {
    float a = float(i) * 1.04719755;
    n = vec3(cos(a) * 0.892, 0.452, sin(a) * 0.892);
    d = 0.56;
  } else if (i < 12) {
    float a = float(i - 6) * 1.04719755 + 0.52359878;
    n = vec3(cos(a) * 0.9968, 0.080, sin(a) * 0.9968);
    d = 0.525;
  } else {
    float a = float(i - 12) * 1.04719755;
    n = vec3(cos(a) * 0.864, -0.503, sin(a) * 0.864);
    d = 0.54;
  }
}

void traceCrystal18(
  vec3 ro, vec3 rd,
  out float tNear, out float tFar,
  out vec3 nNear, out vec3 nFar,
  out int idNear, out int idFar
) {
  tNear = -1e5;
  tFar = 1e5;
  nNear = vec3(0.0, 0.0, 1.0);
  nFar = vec3(0.0, 0.0, -1.0);
  idNear = 0;
  idFar = 0;
  for (int i = 0; i < 18; i++) {
    vec3 pn;
    float pd;
    crystalPlane(i, pn, pd);
    float denom = dot(rd, pn);
    float dist = dot(ro, pn) - pd;
    if (abs(denom) < 1e-6) {
      if (dist > 0.0) { tNear = 1e5; tFar = -1e5; return; }
    } else {
      float th = -dist / denom;
      if (denom < 0.0) {
        if (th > tNear) { tNear = th; nNear = pn; idNear = i; }
      } else {
        if (th < tFar) { tFar = th; nFar = pn; idFar = i; }
      }
    }
  }
}

float crystalEdgeDist(vec3 p3, int skipId) {
  float maxSd = -1e5;
  for (int i = 0; i < 18; i++) {
    if (i == skipId) continue;
    vec3 pn;
    float pd;
    crystalPlane(i, pn, pd);
    maxSd = max(maxSd, dot(p3, pn) - pd);
  }
  return max(0.0, -maxSd);
}

mat3 crystalRot(float yaw, float pitch, float roll) {
  float cy = cos(yaw), sy = sin(yaw);
  float cp = cos(pitch), sp = sin(pitch);
  float cr = cos(roll), sr = sin(roll);
  mat3 my = mat3(cy, 0.0, sy, 0.0, 1.0, 0.0, -sy, 0.0, cy);
  mat3 mx = mat3(1.0, 0.0, 0.0, 0.0, cp, -sp, 0.0, sp, cp);
  mat3 mz = mat3(cr, -sr, 0.0, sr, cr, 0.0, 0.0, 0.0, 1.0);
  return mz * mx * my;
}

void drawMiniShard(vec2 q, vec2 pos, float sz, float rotA, float alpha, inout vec4 sc, inout vec3 glw) {
  vec2 d = rot2(q - pos, rotA);
  // Crisp faceted kite-diamond crystal shard SDF
  vec2 s = vec2(abs(d.x) / (sz * 0.56), (d.y < 0.0 ? -d.y / (sz * 1.15) : d.y / (sz * 0.85)));
  float dist = (s.x + s.y - 1.0) * sz * 0.48;
  float mask = (1.0 - smoothstep(-0.015, 0.015, dist)) * alpha;
  if (mask <= 0.005) return;
  float leftFacet = smoothstep(-0.01, 0.01, d.x);
  float topFacet = 1.0 - smoothstep(-0.01, 0.01, d.y);
  vec3 col = mix(uElDeep * 0.72, uElPri * 1.12, leftFacet);
  col = mix(col, mix(uElSec, uElHot, 0.65), topFacet * (0.45 + 0.55 * (1.0 - leftFacet)));
  float ridge = 1.0 - smoothstep(0.005, 0.025, abs(d.x));
  col = mix(col, vec3(1.0), ridge * 0.65);
  float rim = 1.0 - smoothstep(0.012, 0.036, abs(dist));
  col = mix(col, mix(uElInk * 0.35, vec3(0.05, 0.02, 0.10), uDark), rim * 0.90);
  sc.rgb = mix(sc.a > 0.001 ? sc.rgb : col, col, mask);
  sc.a = max(sc.a, mask);
  glw += mix(uElSec, uElHot, 0.5) * (mask * (0.35 + 0.65 * topFacet) * mix(0.28, 0.85, uDark));
}

void renderPrismaticCrystal3D(vec2 qPx, float scalePx, float alpha, float t, float darkBackdrop, inout vec4 sc, inout vec3 glw) {
  if (alpha <= 0.01 || scalePx < 4.0) return;
  vec2 q = qPx / scalePx;
  float qLen = length(q);
  if (qLen > 2.35) return;

  // 1. Deep velvet jewel-box contrast pool behind crystal so shadow facets & rainbow fire POP
  if (darkBackdrop > 0.01 && uDark > 0.5) {
    float vig = exp(-dot(q * vec2(0.95, 0.72), q * vec2(0.95, 0.72)) * 1.15) * alpha * darkBackdrop;
    sc.rgb = mix(sc.rgb, uElInk * 0.14, vig * 0.86);
    sc.a = max(sc.a, vig * 0.65);
    glw *= (1.0 - vig * 0.92);
  }

  // 2. Orbiting mini 3D crystal shards — REAR PASS (behind main crystal)
  for (int k = 0; k < 4; k++) {
    float fk = float(k);
    float oa = fk * 1.5708 + 0.45 + t * (0.85 + 0.14 * fk);
    float zOrb = sin(oa);
    if (zOrb < 0.0) {
      vec2 sp = vec2(cos(oa) * (0.94 + 0.16 * mod(fk, 2.0)), sin(oa) * 0.28 + (fk - 1.5) * 0.30);
      drawMiniShard(q, sp, 0.15 + 0.04 * mod(fk, 2.0), sin(t * 2.2 + fk) * 0.35, alpha * 0.90, sc, glw);
    }
  }

  // 3. Exact 18-Plane Analytical Raytracing of Hero Brilliant-Cut Anime Crystal!
  if (qLen < 1.62) {
    float yaw   = t * 0.58 + uMouse.x * 0.85 + 0.36;
    float pitch = 0.15 + uMouse.y * 0.42 + sin(t * 1.4) * 0.05;
    float roll  = -0.05 + cos(t * 1.1) * 0.04;
    mat3 R = crystalRot(yaw, pitch, roll);

    // Camera ray (CSS Y-down -> 3D +Y up so tall crown spire points UP!)
    vec3 roW = vec3(q.x * 0.96, -q.y * 0.96, 3.65);
    vec3 rdW = normalize(vec3(q.x * 0.20, -q.y * 0.20, -1.0));
    vec3 ro = R * roW;
    vec3 rd = R * rdW;

    float tNear, tFar;
    vec3 nNear, nFar;
    int idNear, idFar;
    traceCrystal18(ro, rd, tNear, tFar, nNear, nFar, idNear, idFar);

    if (tNear < tFar && tFar > 0.0) {
      vec3 P = ro + rd * tNear;
      vec3 N = nNear;
      float thickness = max(0.0, tFar - tNear);

      // Exact 3D front bevel ridge edge distance
      float fEdge = crystalEdgeDist(P, idNear);
      float ridgeLine = 1.0 - smoothstep(0.006, 0.026, fEdge);

      // Real Snell Internal Refraction -> exact 3D back-wall exit facet & refracted internal ridges!
      vec3 rdIn = refract(rd, N, 1.0 / 1.62);
      if (length(rdIn) < 0.01) rdIn = rd;
      float tIn0, tExit;
      vec3 nIn0, nBack;
      int idIn0, idBack;
      traceCrystal18(P + rdIn * 0.004, rdIn, tIn0, tExit, nIn0, nBack, idIn0, idBack);
      vec3 Pback = P + rdIn * max(0.01, tExit);
      float bEdge = crystalEdgeDist(Pback, idBack);
      float backRidge = (1.0 - smoothstep(0.007, 0.032, bEdge)) * 0.58;

      // Internal Delaunay crystalline micro-facets refracted across back facets!
      vec2 vorUv1 = Pback.xy * 3.1 + Pback.zy * 2.0 + uMouse * 0.35 + vec2(t * 0.06, -t * 0.05);
      vec2 vorUv2 = rot2(Pback.xy * 4.6 - Pback.xz * 2.5, 0.55) + vec2(-t * 0.04, t * 0.06);
      vec3 vor1 = voronoiCrystal(vorUv1);
      vec3 vor2 = voronoiCrystal(vorUv2);
      float facetStep = floor(vor1.z * 5.0) / 4.0;
      float subStep   = floor(vor2.z * 4.0) / 3.0;
      float causticNet = (1.0 - smoothstep(0.015, 0.080, vor1.y)) * 0.45
                       + (1.0 - smoothstep(0.012, 0.068, vor2.y)) * 0.30;

      // Per-facet distinct jewel identity so adjacent flat planes SNAP with dramatic anime contrast!
      float fIdRand = hash11(float(idNear) * 17.3 + 2.1);
      float bIdRand = hash11(float(idBack) * 23.7 + 4.3);

      // World key & rim lights transformed into crystal local space (tracking uMouse live!)
      vec3 L1 = R * normalize(vec3(-0.56 + uMouse.x * 0.32, 0.72 - uMouse.y * 0.25, 0.56));
      vec3 L2 = R * normalize(vec3( 0.72, -0.45, 0.38));
      float ndl = dot(N, L1) * 0.5 + 0.5;
      float ndl2 = dot(N, L2) * 0.5 + 0.5;
      float celBand = smoothstep(0.38, 0.43, ndl) * 0.46 + smoothstep(0.70, 0.75, ndl) * 0.54;
      float backLit = clamp(dot(-nBack, L1) * 0.5 + 0.5, 0.0, 1.0);
      float fres = pow(1.0 - clamp(dot(-rd, N), 0.0, 1.0), 2.35);
      float absorb = exp(-max(0.0, tExit) * 0.78);

      // RICH DEEP-JEWEL HIGH-CONTRAST ANIME PALETTE (deep saturated amethyst/sapphire/ruby facets vs diamond fire!)
      vec3 abyssal   = mix(uElInk * 0.16, uElDeep * 0.34, 0.52);
      vec3 richGem   = mix(uElDeep * 0.96, uElPri * 1.18, 0.35 + 0.65 * fIdRand);
      vec3 vividGem  = mix(uElPri * 1.12, uElSec * 1.05, 0.30 + 0.70 * bIdRand);
      vec3 gem = mix(abyssal, richGem, clamp(celBand * 0.58 + facetStep * 0.28 + backLit * 0.16 * absorb, 0.0, 1.0));
      gem = mix(gem, vividGem, smoothstep(0.54, 0.88, celBand * 0.52 + subStep * 0.34 + bIdRand * 0.28) * 0.68);
      // Translucent jewel sparkle toward upper spire & lower point
      gem += uElPri * (smoothstep(0.58, 1.24, abs(P.y)) * 0.36 * absorb);

      // Fiery Saturated Prismatic RGB Spectral Dispersion (iconic rainbow cyan/emerald/magenta/gold fire!)
      float dispPhase = dot(rdIn, nBack) * 7.2 + Pback.x * 5.6 - Pback.y * 4.8 + vor1.z * 4.2 + uMouse.x * 1.6;
      vec3 rainbow = vec3(
        0.50 + 0.50 * sin(dispPhase),
        0.50 + 0.50 * sin(dispPhase + 2.094),
        0.50 + 0.50 * sin(dispPhase + 4.188)
      );
      rainbow = pow(clamp(rainbow, 0.0, 1.0), vec3(1.85)) * 1.55;
      float dispZone = clamp(
        smoothstep(-0.18, 0.62, -P.y * 0.82 + P.x * 0.50 + fres * 0.70) * (0.45 + 0.55 * fres),
        0.0, 1.0
      );
      gem = mix(gem, rainbow, clamp(dispZone * mix(0.48, 0.78, uDark), 0.0, 0.82));

      // Tight, Piercing 3D Refracted Inner Star Heart (pinpoint diamond heart — preserves vivid jewel facet colors!)
      vec3 toHeart = vec3(0.0, 0.05, 0.0) - P;
      float hProj = dot(toHeart, rdIn);
      float heartD = length(toHeart - rdIn * hProj);
      float coreTight = exp(-heartD * heartD * 96.0);
      float coreMid   = exp(-heartD * heartD * 24.0);
      gem += mix(uElPri, uElSec, 0.62) * (coreMid * 0.55) + vec3(1.0, 0.98, 1.0) * (coreTight * mix(0.90, 1.45, uDark));

      // Razor Diamond Mirror Specular ONLY on tightly angled facing planes + subtle rim catchlight
      float spec1 = pow(max(0.0, dot(reflect(rd, N), L1)), 54.0);
      float spec2 = pow(max(0.0, dot(reflect(rd, N), L2)), 24.0);
      gem += vec3(1.0, 0.99, 1.0) * (spec1 * 1.15) + mix(uElSec, vec3(1.0), 0.35) * (spec2 * 0.42);

      // Crisp 3D Front Facet Ridges + Refracted Back-Wall Wireframe + Subtle Caustic Net!
      vec3 ridgeCol = mix(uElHot, vec3(1.0), 0.72);
      gem = mix(gem, ridgeCol, clamp(ridgeLine * 0.78 + backRidge * 0.42 + causticNet * 0.20, 0.0, 0.86));

      // Crisp Inner White Rim Highlight on lit silhouette edge + Bold Dark-Ink Anime Silhouette!
      float innerRim = (1.0 - smoothstep(0.06, 0.18, thickness)) * smoothstep(0.36, 0.80, ndl + ndl2 * 0.35);
      gem = mix(gem, vec3(1.0), innerRim * 0.70);
      float outerEdge = 1.0 - smoothstep(0.0, 0.12, thickness);
      vec3 inkCol = mix(uElInk * 0.32, vec3(0.03, 0.01, 0.08), uDark);
      gem = mix(gem, inkCol, outerEdge * 0.96);

      sc.rgb = mix(sc.a > 0.001 ? sc.rgb : gem, gem, alpha);
      sc.a = max(sc.a, alpha);
      // Completely clear background bloom under the crystal + emit selective HDR sparkle ONLY on heart, speculars & rainbow!
      glw *= (1.0 - alpha * 0.98);
      glw += (mix(uElPri, uElSec, 0.55) * (coreMid * 0.36 + ridgeLine * 0.18 + fres * 0.22)
           + rainbow * (dispZone * 0.34)
           + uElHot * (coreTight * 0.92 + spec1 * 0.72)) * alpha * mix(0.24, 0.65, uDark);
    } else {
      // Bold Hand-Inked Outer Anime Silhouette Contour + Subtle Elemental Rim Aura right outside the crystal!
      float missGap = tNear - tFar;
      float inkMask = (1.0 - smoothstep(0.0, 0.105, missGap)) * alpha;
      float auraRim = (1.0 - smoothstep(0.02, 0.34, missGap)) * alpha;
      if (auraRim > 0.005) {
        vec3 rimC = mix(uElPri, uElSec, 0.55);
        sc.rgb += rimC * (auraRim * mix(0.16, 0.36, uDark));
        sc.a = max(sc.a, auraRim * mix(0.18, 0.40, uDark));
        glw += rimC * (auraRim * mix(0.22, 0.65, uDark));
      }
      if (inkMask > 0.005) {
        vec3 inkCol = mix(uElInk * 0.38, vec3(0.04, 0.015, 0.09), uDark);
        sc.rgb = mix(sc.a > 0.001 ? sc.rgb : inkCol, inkCol, inkMask * 0.95);
        sc.a = max(sc.a, inkMask * 0.96);
      }
    }
  }

  // 4. Orbiting mini 3D crystal shards — FRONT PASS (in front of main crystal!)
  for (int k = 0; k < 4; k++) {
    float fk = float(k);
    float oa = fk * 1.5708 + 0.45 + t * (0.85 + 0.14 * fk);
    float zOrb = sin(oa);
    if (zOrb >= 0.0) {
      vec2 sp = vec2(cos(oa) * (0.94 + 0.16 * mod(fk, 2.0)), sin(oa) * 0.28 + (fk - 1.5) * 0.30);
      drawMiniShard(q, sp, 0.16 + 0.04 * mod(fk, 2.0), sin(t * 2.2 + fk) * 0.35, alpha * 0.96, sc, glw);
    }
  }

  // 5. Crisp 4-Point Gem Sparkles on Crown Shoulder & Lower Pavilion Facet!
  float twA = 0.72 + 0.28 * sin(t * 7.8);
  float twB = 0.65 + 0.35 * cos(t * 6.5 + 1.4);
  float glA = starSparkle(qPx - vec2(-0.34, -0.64) * scalePx, scalePx * 0.18 * twA) * alpha;
  float glB = starSparkle(qPx - vec2( 0.34,  0.46) * scalePx, scalePx * 0.14 * twB) * alpha;
  float glTot = clamp(glA + glB, 0.0, 1.0);
  if (glTot > 0.01) {
    vec3 gCol = uDark > 0.5 ? (vec3(1.0) * 1.9) : vec3(1.0);
    sc.rgb = mix(sc.rgb, gCol, glTot);
    sc.a = max(sc.a, glTot);
    glw += mix(uElSec, uElHot, 0.6) * (glTot * mix(0.35, 0.92, uDark));
  }
}

// Evaluate GPU HDR SDF Lightning (layer 0, 1: turbulent electric plasma) OR Laser Beams (layer 2: razor-straight!)
vec3 evalEnergySegments(vec2 p, float layerFilter, float tStep, bool includeFlares) {
  if (uBoltCount <= 0 && (!includeFlares || uFlareCount <= 0)) return vec3(0.0);
  vec2 warp = vec2(
    snoise(p * 0.068 + vec2(tStep * 3.7, tStep * 1.9)),
    snoise(p * 0.068 + vec2(-tStep * 2.9 + 19.3, tStep * 4.1))
  );
  vec2 pw = p + warp * 1.45;

  float coreAcc = 0.0;
  float sheathAcc = 0.0;
  float auraAcc = 0.0;

  for (int i = 0; i < 96; i++) {
    if (i >= uBoltCount) break;
    vec4 ab = texelFetch(uBoltTex, ivec2(i, 0), 0);
    vec4 pr = texelFetch(uBoltTex, ivec2(i, 1), 0);
    if (layerFilter >= 0.0 && abs(pr.w - layerFilter) > 0.25) continue;

    vec2 a = ab.xy;
    vec2 b = ab.zw;
    vec2 lo = min(a, b) - 96.0;
    vec2 hi = max(a, b) + 96.0;
    if (p.x < lo.x || p.x > hi.x || p.y < lo.y || p.y > hi.y) continue;

    bool isLaser = (pr.w > 1.5);
    vec2 ba = b - a;
    float ba2 = max(dot(ba, ba), 0.001);
    float hu = clamp(dot(p - a, ba) / ba2, 0.0, 1.0);
    float du = length((p - a) - ba * hu);

    float w = mix(pr.x, pr.y, hu);
    float df = du;
    if (!isLaser) {
      float hw0 = clamp(dot(pw - a, ba) / ba2, 0.0, 1.0);
      float dw = length((pw - a) - ba * hw0);
      float tipPin = smoothstep(0.0, 1.3, w);
      df = mix(du, dw, tipPin * 0.68);
    }
    float inten = pr.z;

    float hw = max(0.20, w * 0.5);
    float cVal = smoothstep(hw * 0.98 + 0.42, hw * 0.14, df) * inten * smoothstep(0.04, 0.55, w + 0.12);
    float sRad = hw * (isLaser ? 1.35 : 1.12) + mix(isLaser ? 2.4 : 2.05, isLaser ? 3.2 : 2.55, uDark);
    float sVal = smoothstep(sRad + 1.15, hw * 0.55, df) * inten;
    float radFade = smoothstep(88.0, 16.0, df);
    float aVal = (1.0 / (1.0 + pow(df / (hw * 1.35 + (isLaser ? 4.4 : 3.2)), 1.8))) * radFade * inten * smoothstep(0.04, 1.0, w + 0.35);

    coreAcc += cVal * (isLaser ? 1.25 : 1.0);
    sheathAcc = max(sheathAcc, sVal) + sVal * (isLaser ? 0.20 : 0.14);
    auraAcc += aVal * (isLaser ? 0.62 : 0.48);
  }

  if (includeFlares) {
    for (int j = 0; j < 16; j++) {
      if (j >= uFlareCount) break;
      vec4 fl = texelFetch(uFlareTex, ivec2(j, 0), 0);
      if (fl.w <= 0.01) continue;
      vec2 q = p - fl.xy;
      float r = max(2.0, fl.z);
      float dist = length(q);
      if (dist > r * 4.5) continue;
      float fFade = smoothstep(r * 4.2, r * 1.15, dist);
      float starH = exp(-abs(q.y) / (r * 0.085 + 0.35)) * exp(-abs(q.x) / (r * 0.88));
      float starV = exp(-abs(q.x) / (r * 0.085 + 0.35)) * exp(-abs(q.y) / (r * 0.88));
      float orb = exp(-(dist * dist) / (r * r * 0.25));
      coreAcc += (orb * 1.15 + (starH + starV) * 0.56) * fFade * fl.w;
      sheathAcc += (orb * 0.95 + (starH + starV) * 0.88) * fFade * fl.w;
      auraAcc += exp(-dist / (r * 0.72)) * fFade * fl.w * 0.74;
    }
  }

  return vec3(coreAcc, sheathAcc, auraAcc);
}

void addEnergyToOut(vec3 lf, vec3 coreCol, vec3 outCol, vec3 glowCol, float alphaMask, inout vec4 sc, inout vec3 glw) {
  if (alphaMask <= 0.005) return;
  float cE = lf.x * alphaMask;
  float sE = lf.y * alphaMask;
  float aE = lf.z * alphaMask;
  if (cE + sE + aE < 0.004) return;

  if (uDark > 0.5) {
    vec3 hdr = coreCol * (cE * 4.1) + outCol * (sE * 2.15) + glowCol * (aE * 0.98);
    float cov = clamp(max(cE * 1.35, sE * 0.96) + aE * 0.28, 0.0, 1.0);
    sc.rgb = mix(sc.rgb, hdr, clamp(cov, 0.0, 1.0)) + hdr * 0.42 * alphaMask;
    sc.a = max(sc.a, cov);
    glw += coreCol * (cE * 1.9) + outCol * (sE * 1.4) + glowCol * (aE * 0.96);
  } else {
    float outCov = clamp(sE * 1.14, 0.0, 1.0);
    float coreCov = clamp(cE * 1.32, 0.0, 1.0);
    float auraCov = clamp(aE * 0.38, 0.0, 0.56);
    sc.rgb = mix(sc.rgb, glowCol * 1.12, auraCov * (1.0 - outCov));
    sc.a = max(sc.a, auraCov * 0.68);
    sc.rgb = mix(sc.rgb, outCol * 1.16, outCov);
    sc.a = max(sc.a, outCov);
    sc.rgb = mix(sc.rgb, vec3(1.48), coreCov);
    sc.a = max(sc.a, coreCov);
    glw += outCol * (sE * 0.88 + aE * 0.52) + coreCol * (cE * 0.40);
  }
}

void main() {
  vec2 p = (vUv - 0.5) * uRes;
  p.y = -p.y;

  vec2 edgeD = (uRes * 0.5 - abs(p)) / 38.0;
  float edgeMask = smoothstep(0.0, 1.0, min(edgeD.x, edgeD.y));

  vec4 sc = vec4(0.0);
  vec3 glw = vec3(0.0);
  float t = uTime;
  float tStep = floor(t * 14.0);

  // =========================================================================
  // PENTAGON GLYPH HDR AURA HALOS (Active whenever ANY of the 5 glyphs are lit!)
  // =========================================================================
  float maxGlyph = max(max(uGlyphA.x, uGlyphA.y), max(max(uGlyphA.z, uGlyphA.w), uGlyph4));
  if (maxGlyph > 0.01) {
    for (int k = 0; k < 5; k++) {
      float gv = glyphVal(k);
      if (gv <= 0.01) continue;
      vec2 vp = p - pentVertex(k);
      float d = length(vp);
      if (d > 82.0) continue;
      // Glowing outer arcane aura + crisp HDR magic ring behind each glyph medallion!
      float hFade = smoothstep(78.0, 22.0, d);
      float halo = exp(-d / 22.0) * hFade * gv;
      float ring = smoothstep(2.4, 0.4, abs(d - 23.0)) * gv;
      float inner = exp(-(d * d) / 280.0) * gv;
      vec3 gCol = mix(uElPri, mix(uElPri, uElSec, 0.50), uDark);
      vec3 cCol = uElHot;
      if (uDark > 0.5) {
        sc.rgb += gCol * (halo * 0.65 + ring * 2.2) + cCol * (ring * 1.4 + inner * 0.75);
        sc.a = max(sc.a, clamp(ring * 0.95 + halo * 0.52, 0.0, 1.0));
        glw += gCol * (halo * 1.15 + ring * 2.1 + inner * 0.95);
      } else {
        sc.rgb = mix(sc.a > 0.001 ? sc.rgb : gCol * 1.08, gCol * 1.08, clamp(halo * 0.42 + ring * 0.92, 0.0, 0.95));
        sc.a = max(sc.a, clamp(halo * 0.42 + ring * 0.92, 0.0, 0.95));
        glw += gCol * (halo * 0.55 + ring * 0.95);
      }
    }
  }

  // =========================================================================
  // STAGE 01 & 02A · INK FLAME / SPELL CHARGE FLAMES + PENTAGON LASER LOCK & DISSOLVE!
  // =========================================================================
  float chargeA = max(uHoverA, uLockU >= 0.0 ? 1.0 : 0.0);
  if (chargeA > 0.01) {
    float tiltRad = uLockU >= 0.0 ? 0.0 : 0.087; // slight -5deg hover tilt, straightens on laser lock!
    vec2 pDrop = rot2(p, tiltRad);
    float dBox = sdRoundBox(pDrop, vec2(121.0, 76.0), 18.0);
    float behindMask = smoothstep(-1.5, 2.0, dBox);

    // Sculpted Voronoi-eroded 3-band stepped cel flames hugging the dropbox fire language!)
    float lockBoost = uLockU >= 0.0 ? (1.0 + uLockU * 0.55) : 1.0;
    float rise = clamp((-p.y + 72.0) / 185.0, 0.0, 1.0);
    vec2 curlUv = vec2(p.x * 0.020, p.y * 0.016 + t * (1.85 * lockBoost));
    vec2 cWarp = vec2(
      snoise(curlUv + vec2(3.1, 0.0)),
      snoise(curlUv * 1.25 + vec2(17.4, -t * 1.0))
    );
    float fNoise = fbm3(vec2(p.x * 0.029, p.y * 0.019 + t * 2.45) + cWarp * 0.72);
    float fVor = voronoiCrystal(vec2(p.x * 0.028 + cWarp.x * 0.5, (p.y + t * 88.0 * lockBoost) * 0.022)).x;
    float tongueLick = 0.5 + 0.5 * sin(p.x * 0.072 + cWarp.x * 2.4);

    float reach = mix(16.0, 46.0 * lockBoost, 1.0 - smoothstep(-90.0, 52.0, p.y)) * (0.65 + 0.55 * tongueLick);
    float topCap = smoothstep(-190.0, -125.0, p.y);
    float flameField = (((reach * (0.44 + 0.56 * fNoise + 0.34 * (1.0 - fVor)) - dBox) / max(16.0, reach)) - 0.05) * topCap;

    // Bold dark-ink outer cel silhouette + 3-band stepped element fire interior!
    float outerM = smoothstep(0.03, 0.09, flameField) * behindMask * chargeA;
    float bodyM  = smoothstep(0.13, 0.19, flameField) * behindMask * chargeA;
    float midM   = smoothstep(0.36, 0.42, flameField + (1.0 - rise) * 0.24) * bodyM;
    float hotM   = smoothstep(0.66, 0.72, flameField + exp(-max(0.0, dBox) / 10.0) * 0.42) * bodyM;

    vec3 inkCol  = mix(uElInk * 0.48, uElInk * 0.24, uDark);
    vec3 fCol    = mix(uElPri, uElSec, midM);
    fCol         = mix(fCol, mix(uElHot, vec3(1.0), 0.75), hotM);
    vec3 finalF  = mix(inkCol, fCol * mix(1.06, 1.38, uDark), bodyM);

    sc.rgb = mix(sc.a > 0.001 ? sc.rgb : finalF, finalF, outerM);
    sc.a = max(sc.a, outerM);
    float edgeFire = max(0.0, midM * 0.85 + hotM * 1.15);
    glw += fCol * (edgeFire * mix(0.62, 1.25, uDark) * lockBoost);

    // Stage 02A · File Dissolve Arcane Vortex & Burning Element Flame Wisps right at the center of the dropbox!
    if (uLockU >= 0.0) {
      float lu = uLockU;
      float dCent = length(p);
      float vortAng = atan(p.y, p.x) + dCent * 0.028 - lu * 7.5;
      float vNoise = fbm2(vec2(vortAng * 2.2, dCent * 0.04 - lu * 4.0));
      float vortR = mix(72.0, 26.0, lu * lu);
      float vMask = smoothstep(vortR + 28.0, vortR * 0.2, dCent) * (0.45 + 0.65 * vNoise) * smoothstep(0.0, 0.22, lu);
      float coreSing = exp(-(dCent * dCent) / (mix(900.0, 260.0, lu))) * pow(lu, 1.4);

      vec3 vCol = mix(uElPri, uElSec, vNoise);
      if (uDark > 0.5) {
        sc.rgb += vCol * (vMask * 1.45) + (uElHot * 4.4) * coreSing;
        sc.a = max(sc.a, clamp(vMask * 0.85 + coreSing, 0.0, 1.0));
        glw += vCol * (vMask * 1.85) + (uElSec * 3.4) * coreSing;
      } else {
        sc.rgb = mix(sc.rgb, vCol * 1.15, clamp(vMask * 0.72, 0.0, 0.82));
        sc.rgb = mix(sc.rgb, uElHot * 1.38, clamp(coreSing * 1.1, 0.0, 1.0));
        sc.a = max(sc.a, clamp(vMask * 0.75 + coreSing, 0.0, 1.0));
        glw += vCol * (vMask * 0.85 + coreSing * 1.5);
      }

      // 26 dissolving element ember sparks tearing upward off the dissolving file card!
      for (int e = 0; e < 26; e++) {
        float fe = float(e);
        float ex0 = (hash11(fe * 13.7 + 1.2) - 0.5) * 82.0;
        float ey0 = (hash11(fe * 19.3 + 2.4) - 0.5) * 90.0;
        float eLag = hash11(fe * 29.1) * 0.35;
        float eu = clamp((lu - eLag) / max(0.25, 1.0 - eLag), 0.0, 1.0);
        if (eu <= 0.01) continue;
        vec2 ep = vec2(
          mix(ex0, ex0 * 0.35 + sin(fe * 4.1 + eu * 8.0) * 18.0, eu),
          ey0 - eu * (58.0 + hash11(fe * 7.7) * 52.0)
        );
        float er = (3.8 + hash11(fe * 37.3) * 4.5) * (1.0 - eu * 0.65);
        float ed = length(p - ep);
        if (ed > er * 2.2) continue;
        float em = exp(-(ed * ed) / (er * er * 0.35)) * sin(eu * 3.14159);
        vec3 ec = mix(uElSec, uElHot * 1.4, exp(-(ed * ed) / (er * er * 0.12)));
        sc.rgb = mix(sc.rgb, ec * mix(1.1, 2.6, uDark), clamp(em, 0.0, 1.0));
        sc.a = max(sc.a, clamp(em * 0.95, 0.0, 1.0));
        glw += uElPri * (em * mix(0.85, 2.0, uDark));
      }
    }

    // Layer 0: Turbulent element ink lightning crackling around dropbox & glyphs
    vec3 lfInk = evalEnergySegments(p, 0.0, tStep, uLockU < 0.0);
    addEnergyToOut(lfInk, uBoltCore, uBoltOut, uBoltGlow, chargeA, sc, glw);

    // Layer 2: RAZOR-STRAIGHT HDR ELEMENT LASER BEAMS connecting the 5 pentagon points + pentagram star!
    if (uLockU >= 0.0) {
      vec3 lfLaser = evalEnergySegments(p, 2.0, tStep, true);
      vec3 lCore = uElHot;
      vec3 lOut  = uDark > 0.5 ? mix(uElPri, uElSec, 0.55) : uElPri * 0.92;
      vec3 lGlow = uDark > 0.5 ? uElPri : mix(uElPri, uElSec, 0.35);
      addEnergyToOut(lfLaser, lCore, lOut, lGlow, 1.0, sc, glw);
    }
  }

  // =========================================================================
  // STAGE 02B · CONCEPT 1 · ARCANE ALCHEMY FORGE (LOTUS SPELLFIRE MANDALA + INWARD VORTEX!)
  // (Zero crater smoke cloud! Layered 10-petal translucent violet-magenta lotus spellfire,
  //  swirling inward logarithmic alchemy ribbons, spinning concentric HDR magic circles,
  //  drifting luminous petals & 4-point star sparkles forging the central amethyst crystal!)
  // =========================================================================
  if (uImpactU >= 0.0 && uImpactU < 1.0) {
    float u = uImpactU;
    float rad = length(p);
    float ang = atan(p.y, p.x);

    // Snappy elastic lotus bloom open (0.0 -> 0.24), luminous forge hold, then graceful fold inward (0.76 -> 1.0)!
    float openE  = 1.0 - pow(1.0 - min(1.0, u / 0.24), 3.0);
    float closeE = smoothstep(1.0, 0.72, u);
    float fScale = mix(0.42, 1.03, openE) * mix(0.62, 1.0, closeE);
    float fAlpha = smoothstep(0.0, 0.055, u) * smoothstep(1.0, 0.80, u);
    vec2 qp = p / max(0.05, fScale);
    float qRad = length(qp);

    // --- PASS 0: OPENING TRANSMUTATION 8-POINT RADIANT FLASH & EXPANDING ALCHEMY PULSE RING ---
    if (u < 0.14) {
      float fu = 1.0 - u / 0.14;
      float spk = pow(abs(cos(ang * 4.0)), 6.0);
      float burstR = mix(42.0, 178.0, spk) * (0.65 + 0.55 * (u / 0.14));
      float bM = smoothstep(burstR + 8.0, burstR * 0.25, rad) * fu * fu;
      vec3 fCol = uDark > 0.5 ? (uElHot * 3.8) : mix(uElPri, uElSec, 0.65);
      sc.rgb = mix(sc.rgb, fCol, clamp(bM * 0.85, 0.0, 0.95));
      sc.a = max(sc.a, clamp(bM * 0.85, 0.0, 0.95));
      glw += mix(uElPri, uElSec, 0.5) * bM * mix(0.75, 1.95, uDark);
    }
    if (u < 0.36) {
      float ru = u / 0.36;
      float ringR = mix(36.0, 178.0, 1.0 - pow(1.0 - ru, 2.5));
      float dR = abs(rad - ringR);
      float rFade = (1.0 - ru) * (1.0 - ru);
      float rLine = smoothstep(3.2, 0.5, dR) * rFade;
      if (rLine > 0.005) {
        vec3 rCol = uDark > 0.5 ? mix(uElPri, uElHot, 0.45) * 2.1 : mix(uElPri, uElSec, 0.4);
        float aR = clamp(rLine * 0.85, 0.0, 0.92);
        sc.rgb = mix(sc.a > 0.001 ? sc.rgb : rCol, rCol, aR);
        sc.a = max(sc.a, aR);
        glw += uElPri * (rLine * mix(0.65, 1.45, uDark));
      }
    }

    // --- PASS 1: LAYERED 10-PETAL TRANSLUCENT ELEMENT LOTUS SPELLFIRE MANDALA! ---
    if (fAlpha > 0.01 && qRad < 196.0) {
      float auraW = exp(-max(0.0, qRad - 110.0) / 28.0) * smoothstep(192.0, 118.0, qRad) * fAlpha;
      vec3 auraCol = mix(mix(uElPri, uElHot, 0.28), uElPri, uDark);
      if (uDark > 0.5) {
        sc.rgb += auraCol * (auraW * 0.24);
        sc.a = max(sc.a, clamp(auraW * 0.30, 0.0, 1.0));
        glw += auraCol * (auraW * 0.58);
      } else {
        float aA = clamp(auraW * 0.22, 0.0, 0.26);
        sc.rgb = mix(sc.a > 0.001 ? sc.rgb : auraCol, auraCol, aA);
        sc.a = max(sc.a, aA);
        glw += auraCol * (auraW * 0.24);
      }

      // Layer 1A: Outer 10-petal pointed lotus flower
      float outerSwirl = mix(0.14, 0.44, uDark) + 0.06 * sin(t * 2.8);
      vec3 lpOut = lotusPetalLayer(qp, 10.0, 146.0, 90.0, outerSwirl, t * 0.34);
      float mOut = smoothstep(2.0, -1.5, lpOut.x) * fAlpha;
      if (mOut > 0.005 || lpOut.y > 0.01) {
        float tipGrad = smoothstep(72.0, 144.0, qRad);
        vec3 baseC = mix(uElPri, uElDeep, uDark * 0.72);
        vec3 tipC  = mix(mix(uElPri, uElSec, 0.68), uElSec, uDark);
        vec3 pCol = mix(baseC, tipC, tipGrad) + uElHot * (0.18 * lpOut.z);
        if (uDark > 0.5) {
          sc.rgb = mix(sc.rgb, pCol * 0.96, mOut * 0.68);
          sc.rgb += mix(uElSec, uElHot, 0.30) * (lpOut.y * fAlpha * 0.88);
          sc.a = max(sc.a, clamp(mOut * 0.76 + lpOut.y * fAlpha * 0.72, 0.0, 1.0));
          glw += mix(baseC, tipC, tipGrad) * (mOut * 0.52 + lpOut.y * fAlpha * 0.88);
        } else {
          sc.rgb = mix(sc.a > 0.001 ? sc.rgb : pCol, pCol, mOut * 0.76);
          sc.a = max(sc.a, mOut * 0.78);
          float edgeM = lpOut.y * fAlpha;
          sc.rgb = mix(sc.rgb, uElDeep * 1.15, edgeM * 0.88);
          sc.a = max(sc.a, edgeM * 0.88);
          glw += tipC * (mOut * 0.20 + edgeM * 0.32);
        }
      }

      // Layer 1B: Offset inner 10-petal lotus flower
      float innerSwirl = mix(-0.12, -0.54, uDark) - 0.05 * cos(t * 3.1);
      vec3 lpIn = lotusPetalLayer(qp, 10.0, 120.0, 70.0, innerSwirl, 0.31416 - t * 0.46);
      float mIn = smoothstep(2.0, -1.5, lpIn.x) * fAlpha;
      if (mIn > 0.005 || lpIn.y > 0.01) {
        float tipGrad2 = smoothstep(56.0, 118.0, qRad);
        vec3 inBase = mix(uElPri, uElDeep * 1.25, uDark * 0.45);
        vec3 inTip  = mix(mix(uElSec, uElHot, 0.22), uElSec * 1.08, uDark);
        vec3 pCol2 = mix(inBase, inTip, tipGrad2) + uElHot * (0.22 * lpIn.z);
        if (uDark > 0.5) {
          sc.rgb = mix(sc.rgb, pCol2 * 1.04, mIn * 0.68);
          sc.rgb += mix(uElSec, uElHot, 0.42) * (lpIn.y * fAlpha * 0.92);
          sc.a = max(sc.a, clamp(mIn * 0.80 + lpIn.y * fAlpha * 0.76, 0.0, 1.0));
          glw += inTip * (mIn * 0.56 + lpIn.y * fAlpha * 0.92);
        } else {
          sc.rgb = mix(sc.a > 0.001 ? sc.rgb : pCol2, pCol2, mIn * 0.70);
          sc.a = max(sc.a, mIn * 0.80);
          float edgeM2 = lpIn.y * fAlpha;
          sc.rgb = mix(sc.rgb, uElDeep * 1.35, edgeM2 * 0.82);
          sc.a = max(sc.a, edgeM2 * 0.82);
          glw += inTip * (mIn * 0.24 + edgeM2 * 0.34);
        }
      }
    }

    // --- PASS 2: SWIRLING INWARD LOGARITHMIC ALCHEMY SPELLFIRE VORTEX RIBBONS (r < 112) ---
    if (fAlpha > 0.01 && qRad < 118.0) {
      float vEnv = smoothstep(112.0, 76.0, qRad) * smoothstep(10.0, 32.0, qRad);
      float discM = smoothstep(104.0, 88.0, qRad) * fAlpha;
      vec3 crucCol = uDark > 0.5 ? (uElDeep * 0.24) : (uElDeep * 1.10);
      sc.rgb = mix(sc.rgb, crucCol, discM * mix(0.56, 0.88, uDark));
      sc.a = max(sc.a, discM * mix(0.64, 0.92, uDark));
      if (uDark > 0.5) glw *= (1.0 - discM * 0.55);

      float logR = log(max(12.0, qRad));
      float nW = fbm2(vec2(ang * 2.2 + t * 1.4, qRad * 0.038 - t * 2.6));
      float s1 = pow(0.5 + 0.5 * sin(ang * 5.0 + logR * 5.6 - t * 5.4 + nW * 1.5), 2.5);
      float s2 = pow(0.5 + 0.5 * sin(ang * 3.0 + logR * 4.2 - t * 4.1 - nW * 1.2 + 1.8), 2.9);
      float swirl = clamp((s1 * 0.78 + s2 * 0.56) * vEnv, 0.0, 1.0) * fAlpha;
      vec3 swCol = mix(uElPri, uElSec, clamp(s1 * 0.8 + nW * 0.25, 0.0, 1.0));
      if (uDark > 0.5) {
        sc.rgb += swCol * (swirl * 0.72);
        sc.a = max(sc.a, clamp(swirl * 0.80, 0.0, 1.0));
        glw += swCol * (swirl * 0.42);
      } else {
        sc.rgb = mix(sc.rgb, mix(swCol, uElHot, s2 * 0.5), clamp(swirl * 0.78, 0.0, 0.85));
        sc.a = max(sc.a, clamp(swirl * 0.82, 0.0, 0.92));
        glw += swCol * (swirl * 0.35);
      }
    }

    // --- PASS 3: GLOWING CONCENTRIC HDR ALCHEMY CIRCLES BEHIND CRYSTAL (zero center washout!) ---
    if (fAlpha > 0.01) {
      float cRing1 = smoothstep(2.3, 0.45, abs(qRad - 106.0));
      float cRing2 = smoothstep(1.9, 0.45, abs(qRad - 88.0));
      float ringsM = clamp(max(cRing1, cRing2 * 0.85), 0.0, 1.0) * fAlpha;
      if (ringsM > 0.01) {
        vec3 rCore = uDark > 0.5 ? mix(uElPri, uElHot, 0.55) * 1.45 : uElHot * 1.15;
        sc.rgb = mix(sc.rgb, rCore, clamp(ringsM * 0.86, 0.0, 1.0));
        sc.a = max(sc.a, clamp(ringsM * 0.92, 0.0, 1.0));
        glw += mix(uElPri, uElSec, 0.45) * (ringsM * mix(0.45, 0.72, uDark));
      }
    }

    // --- PASS 4: 12 ORBITING LUMINOUS PETALS + 10 CRISP 4-POINT STAR SPARKLES! ---
    if (fAlpha > 0.01) {
      for (int k = 0; k < 12; k++) {
        float fk = float(k);
        float pAng = fk * 0.5236 + t * (0.62 + hash11(fk * 11.3) * 0.35) * (mod(fk, 2.0) < 0.5 ? 1.0 : -1.0);
        float pDist = (114.0 + hash11(fk * 19.7) * 56.0) * fScale;
        vec2 pp = vec2(cos(pAng), sin(pAng)) * pDist;
        vec2 dq = rot2(p - pp, -pAng - 0.55);
        float pLen = 10.0 + hash11(fk * 29.3) * 7.0;
        float pWid = 4.2 + hash11(fk * 37.1) * 2.4;
        if (abs(dq.x) > pLen * 1.6 || abs(dq.y) > pWid * 2.4) continue;
        float lx = dq.x / pLen;
        float ly = dq.y / (pWid * max(0.08, 1.0 - lx * lx));
        float pm = smoothstep(1.15, 0.45, length(vec2(lx, ly))) * step(abs(lx), 1.0) * fAlpha;
        if (pm > 0.01) {
          vec3 pc = mix(uElSec, uElHot * 1.15, clamp(0.5 - lx * 0.5, 0.0, 1.0));
          sc.rgb = mix(sc.a > 0.001 ? sc.rgb : pc, pc * mix(1.06, 1.75, uDark), pm * 0.90);
          sc.a = max(sc.a, pm * 0.92);
          glw += uElSec * (pm * mix(0.42, 1.35, uDark));
        }
      }

      for (int s = 0; s < 10; s++) {
        float fs = float(s);
        float sAng = fs * 0.6283 + 0.3 + t * 0.25;
        float sDist = (s < 4 ? (34.0 + fs * 7.5) : (102.0 + hash11(fs * 23.1) * 62.0)) * fScale;
        vec2 sp = vec2(cos(sAng), sin(sAng)) * sDist;
        float tw = 0.55 + 0.45 * sin(t * 6.5 + fs * 2.3);
        float sr = (s < 4 ? 11.0 : 8.5) * (0.75 + 0.35 * tw);
        float sm = starSparkle(p - sp, sr) * tw * fAlpha;
        if (sm > 0.01) {
          vec3 sCol = uDark > 0.5 ? (uElHot * 2.8) : mix(uElSec, uElHot, 0.55) * 1.18;
          sc.rgb = mix(sc.a > 0.001 ? sc.rgb : sCol, sCol, clamp(sm, 0.0, 1.0));
          sc.a = max(sc.a, clamp(sm, 0.0, 1.0));
          glw += mix(uElPri, uElSec, 0.5) * (sm * mix(0.48, 1.45, uDark));
        }
      }
    }

    // --- PASS 5: TRUE ANALYTICAL 3D RAYTRACED 18-FACET PRISMATIC ANIME CRYSTAL! ---
    {
      float crysPop = clamp((u - 0.04) / 0.22, 0.0, 1.0);
      float crysEase = crysPop < 1.0
        ? (1.0 - pow(1.0 - crysPop, 3.0) + sin(crysPop * 3.14159265) * 0.14)
        : 1.0;
      float crysFold = u > 0.78 ? max(0.28, 1.0 - (u - 0.78) / 0.22) : 1.0;
      float cSc = crysEase * crysFold * fScale;
      float hoverY = sin(t * 4.4) * 3.8 * fScale;
      renderPrismaticCrystal3D(p - vec2(0.0, hoverY), 108.0 * cSc, fAlpha, t, 1.0, sc, glw);
    }
  }

  // =========================================================================
  // STAGE 03 · VERIFIED RELIC (COHESIVE GLOBAL ELEMENT AURA!)
  // =========================================================================
  if (uVerifyA > 0.01) {
    float vRad = length(p);

    float ringAura = exp(-abs(vRad - 96.0) / 16.0) * smoothstep(168.0, 108.0, vRad) * uVerifyA;
    float centerGlow = exp(-(vRad * vRad) / 9200.0) * smoothstep(165.0, 75.0, vRad) * uVerifyA;
    vec3 rGlowC = mix(mix(uElPri, uElHot, 0.25), uElPri, uDark);
    if (uDark > 0.5) {
      sc.rgb += rGlowC * (ringAura * 0.24 + centerGlow * 0.26);
      sc.a = max(sc.a, clamp((ringAura * 0.28 + centerGlow * 0.26), 0.0, 1.0));
      glw += rGlowC * (ringAura * 0.65 + centerGlow * 0.55);
    } else {
      float aRg = clamp((ringAura * 0.16 + centerGlow * 0.14), 0.0, 0.24);
      if (aRg > 0.002) {
        sc.rgb = mix(sc.a > 0.001 ? sc.rgb : rGlowC, rGlowC, aRg);
        sc.a = max(sc.a, aRg);
        glw += rGlowC * (ringAura * 0.22);
      }
    }

    if (vRad < 182.0) {
      vec2 wp = vec2(p.x * 0.012 - t * 0.28, p.y * 0.022);
      float wn = fbm2(wp + vec2(fbm2(wp * 1.4 + vec2(0.0, t * 0.22)), 0.0) * 0.85);
      float ribbon1 = exp(-pow((p.y + sin(p.x * 0.019 + t * 1.1) * 26.0 - 6.0) / 22.0, 2.0));
      float ribbon2 = exp(-pow((p.y - cos(p.x * 0.016 - t * 0.9) * 28.0 + 10.0) / 24.0, 2.0));
      float xFade = smoothstep(178.0, 86.0, abs(p.x)) * smoothstep(115.0, 42.0, abs(p.y));
      float wisp = max(ribbon1, ribbon2 * 0.85) * smoothstep(0.34, 0.74, wn) * xFade * uVerifyA;
      if (wisp > 0.005) {
        vec3 wCol = mix(mix(uElPri, uElHot, 0.22), mix(uElSec, uElHot, 0.32), wn);
        if (uDark > 0.5) {
          sc.rgb += wCol * (wisp * 0.52);
          sc.a = max(sc.a, clamp(wisp * 0.54, 0.0, 1.0));
          glw += wCol * (wisp * 0.72);
        } else {
          float aW = clamp(wisp * 0.26, 0.0, 0.30);
          sc.rgb = mix(sc.a > 0.001 ? sc.rgb : wCol, wCol, aW);
          sc.a = max(sc.a, aW);
          glw += wCol * (wisp * 0.20);
        }
      }
    }

    for (int i = 0; i < 24; i++) {
      float fi = float(i);
      float a0 = hash11(fi * 17.3 + 1.1) * 6.283185 + t * (0.08 + hash11(fi * 7.1) * 0.09) * (mod(fi, 2.0) < 0.5 ? 1.0 : -1.0);
      float rBase = 62.0 + hash11(fi * 29.7 + 2.3) * 86.0;
      float lift = fract(hash11(fi * 31.1 + 3.7) + t * (0.08 + hash11(fi * 13.7) * 0.10));
      vec2 bp = vec2(cos(a0) * rBase * 1.18, sin(a0) * rBase * 0.84 - (lift - 0.5) * 34.0);
      float br = (4.0 + hash11(fi * 41.9) * 10.5) * (0.72 + 0.36 * sin(lift * 3.14159));
      float bd = length(p - bp);
      if (bd > br * 2.4) continue;
      float bFade = smoothstep(br * 2.3, br * 0.6, bd);
      float lifeF = sin(lift * 3.14159) * uVerifyA * bFade;
      float kind = mod(fi, 3.0);
      float softDisc = exp(-(bd * bd) / (br * br * 0.55));
      float hotCore  = exp(-(bd * bd) / (br * br * 0.14));
      float orb = (softDisc * 0.68 + hotCore * 0.54) * lifeF;
      vec3 bCol = kind < 1.0 ? uElPri : (kind < 2.0 ? uElSec : mix(uElPri, uElHot, 0.52));
      vec3 bHot = uElHot * 1.32;
      vec3 orbCol = mix(bCol, bHot, hotCore);
      if (uDark > 0.5) {
        sc.rgb += orbCol * (orb * 0.72);
        sc.a = max(sc.a, clamp(orb * 0.74, 0.0, 1.0));
        glw += bCol * (orb * 0.88);
      } else {
        float aO = clamp(orb * 0.58, 0.0, 0.76);
        if (aO > 0.002) {
          sc.rgb = mix(sc.a > 0.001 ? sc.rgb : orbCol, orbCol, aO);
          sc.a = max(sc.a, aO);
          glw += bCol * (orb * 0.28);
        }
      }
    }

    for (int s = 0; s < 10; s++) {
      float fs = float(s);
      float sa = fs * 0.6283 + 0.45 + t * 0.12;
      float sr0 = 84.0 + hash11(fs * 19.3) * 58.0;
      vec2 sp = vec2(cos(sa) * sr0 * 1.15, sin(sa) * sr0 * 0.88);
      float tw = 0.40 + 0.60 * pow(0.5 + 0.5 * sin(t * 3.6 + fs * 2.1), 1.8);
      float sz = (6.5 + hash11(fs * 43.7) * 5.0) * (0.75 + 0.35 * tw);
      float sm = starSparkle(p - sp, sz) * tw * uVerifyA;
      if (sm > 0.01) {
        vec3 sCol = uDark > 0.5 ? (uElHot * 2.4) : mix(uElPri, uElSec, 0.55);
        float aS = clamp(sm * 0.92, 0.0, 1.0);
        sc.rgb = mix(sc.a > 0.001 ? sc.rgb : sCol, sCol, aS);
        sc.a = max(sc.a, aS);
        glw += mix(uElPri, uElSec, 0.5) * (sm * mix(0.42, 1.25, uDark));
      }
    }

    // Living Floating 3D Raytraced Transmuted Relic Crystal hovering cleanly above the Verified Pill!
    if (uImpactU < 0.0 || uImpactU >= 1.0) {
      float relY = -98.0 + sin(t * 2.9) * 4.2;
      renderPrismaticCrystal3D(p - vec2(0.0, relY), 54.0, uVerifyA, t, 0.70, sc, glw);
    }
  }

  sc *= edgeMask;
  glw *= edgeMask;

  oScene = vec4(sc.rgb * sc.a, sc.a);
  oGlow = vec4(glw, 1.0);
}`;

const KAWASE_FS = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;
uniform sampler2D uTex;
uniform vec2 uTexel;
uniform float uOff;
void main() {
  vec2 o = uTexel * uOff;
  vec4 c = texture(uTex, vUv) * 0.36;
  c += texture(uTex, vUv + vec2( o.x,  o.y)) * 0.16;
  c += texture(uTex, vUv + vec2(-o.x,  o.y)) * 0.16;
  c += texture(uTex, vUv + vec2( o.x, -o.y)) * 0.16;
  c += texture(uTex, vUv + vec2(-o.x, -o.y)) * 0.16;
  fragColor = c;
}`;

const STREAK_FS = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;
uniform sampler2D uTex;
uniform vec2 uTexel;
vec3 hotSample(vec2 uv) {
  vec3 c = texture(uTex, uv).rgb;
  float peak = max(c.r, max(c.g, c.b));
  float keep = smoothstep(1.35, 2.6, peak);
  return c * keep;
}
void main() {
  vec3 acc = hotSample(vUv) * 0.22;
  float w[6] = float[6](0.17, 0.13, 0.09, 0.055, 0.03, 0.015);
  for (int i = 1; i <= 6; i++) {
    float dx = float(i) * 3.0 * uTexel.x;
    acc += (hotSample(vUv + vec2(dx, 0.0)) + hotSample(vUv - vec2(dx, 0.0))) * w[i - 1];
  }
  fragColor = vec4(acc, 1.0);
}`;

const COMP_FS = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform sampler2D uScene;
uniform sampler2D uBloom1;
uniform sampler2D uBloom2;
uniform sampler2D uBloom3;
uniform sampler2D uBloom4;
uniform sampler2D uStreak;
uniform vec2 uRes;
uniform float uDark;
uniform float uHoverA;
uniform float uLockA;
uniform float uVerifyA;
uniform float uShockU;

vec3 aces(vec3 x) {
  const float a = 2.51, b = 0.03, c = 2.43, d = 0.59, e = 0.14;
  return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

float sdRoundBox(vec2 p, vec2 b, float r) {
  vec2 q = abs(p) - b + r;
  return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

vec2 rot2(vec2 p, float a) {
  float c = cos(a), s = sin(a);
  return vec2(c * p.x - s * p.y, s * p.x + c * p.y);
}

void main() {
  vec2 uv = vUv;
  vec2 dCenter = uv - 0.5;
  float r = length(dCenter);
  vec2 dir = r > 0.0001 ? dCenter / r : vec2(0.0);

  float ca = 0.0;
  if (uShockU > 0.001 && uShockU < 1.0) {
    float waveR = uShockU * 0.46;
    float band = exp(-pow((r - waveR) / 0.065, 2.0)) * (1.0 - uShockU);
    uv -= dir * band * 0.011;
    ca = band * 0.0065;
  }

  vec4 sc;
  if (ca > 0.0002) {
    vec4 scR = texture(uScene, uv + dir * ca);
    vec4 scG = texture(uScene, uv);
    vec4 scB = texture(uScene, uv - dir * ca);
    sc = vec4(scR.r, scG.g, scB.b, max(scG.a, max(scR.a, scB.a)));
  } else {
    sc = texture(uScene, uv);
  }

  vec3 b1 = texture(uBloom1, uv).rgb;
  vec3 b2 = texture(uBloom2, uv).rgb;
  vec3 b3 = texture(uBloom3, uv).rgb;
  vec3 b4 = texture(uBloom4, uv).rgb;
  vec3 st = texture(uStreak, uv).rgb;

  vec3 bloom = uDark > 0.5
    ? (b1 * 0.50 + b2 * 0.38 + b3 * 0.26 + b4 * 0.16 + st * 0.26)
    : (b1 * 0.44 + b2 * 0.26 + b3 * 0.14 + b4 * 0.06 + st * 0.16);

  // Protect DOM card interiors from bloom washout during hover & verified (allow full bloom during laser-lock!)
  vec2 p = (vUv - 0.5) * uRes;
  p.y = -p.y;
  float bloomKeep = 1.0;
  if (uHoverA > 0.02 && uLockA < 0.02) {
    float dBox = sdRoundBox(rot2(p, 0.087), vec2(118.0, 73.0), 16.0);
    float insideCard = smoothstep(8.0, -14.0, dBox);
    bloomKeep *= mix(1.0, 0.12, insideCard * uHoverA);
  }
  if (uVerifyA > 0.02) {
    float dPill = sdRoundBox(p, vec2(106.0, 22.0), 22.0);
    float insidePill = smoothstep(6.0, -10.0, dPill);
    bloomKeep *= mix(1.0, 0.14, insidePill * uVerifyA);
  }
  bloom *= bloomKeep;

  vec2 eDist = (0.5 - abs(vUv - 0.5)) / 0.11;
  float eFade = smoothstep(0.0, 1.0, min(eDist.x, eDist.y));
  bloom *= eFade;

  if (uDark > 0.5) {
    vec3 hdr = sc.rgb + bloom * 0.90;
    float bLum = max(bloom.r, max(bloom.g, bloom.b));
    float outA = clamp(max(sc.a, 1.0 - exp(-bLum * 1.12)), 0.0, 1.0);
    vec3 col = aces(hdr);
    fragColor = vec4(col, outA);
  } else {
    vec3 unpre = sc.a > 0.001 ? sc.rgb / sc.a : vec3(0.0);
    vec3 scTone = clamp(unpre / (1.0 + max(vec3(0.0), unpre - 1.0) * 0.55), 0.0, 1.0);
    float bPeak = max(bloom.r, max(bloom.g, bloom.b));
    vec3 bNorm = bPeak > 0.001 ? bloom / bPeak : vec3(0.0);
    float bAlpha = clamp(1.0 - exp(-bPeak * 0.62), 0.0, 0.66) * (1.0 - sc.a * 0.80);
    vec3 bTone = clamp(bNorm * 1.06, 0.0, 1.0);
    vec3 premul = scTone * sc.a + bTone * bAlpha * (1.0 - sc.a);
    float outA = clamp(sc.a + bAlpha * (1.0 - sc.a), 0.0, 1.0);
    float hot = max(0.0, max(unpre.r, max(unpre.g, unpre.b)) - 1.12) * sc.a;
    premul = mix(premul, vec3(outA), clamp(hot * 0.50, 0.0, 0.72));
    fragColor = vec4(clamp(premul, 0.0, 1.0), outA);
  }
}`;

function compile(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
    throw new Error('SakugaGL shader error: ' + gl.getShaderInfoLog(s));
  }
  return s;
}

function link(gl, vsSrc, fsSrc) {
  const p = gl.createProgram();
  gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, vsSrc));
  gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, fsSrc));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
    throw new Error('SakugaGL link error: ' + gl.getProgramInfoLog(p));
  }
  return p;
}

class SakugaDropGL {
  constructor(host, { z = 9, bleed = 220 } = {}) {
    this.host = host;
    this.bleed = bleed;
    this.cv = document.createElement('canvas');
    Object.assign(this.cv.style, {
      position: 'absolute',
      left: -bleed + 'px',
      top: -bleed + 'px',
      pointerEvents: 'none',
      zIndex: String(z),
    });
    host.appendChild(this.cv);

    const gl = this.cv.getContext('webgl2', {
      alpha: true,
      premultipliedAlpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      powerPreference: 'high-performance',
    });
    this.gl = gl;
    if (!gl) {
      this.ok = false;
      return;
    }

    this.hasFloatFBO = !!gl.getExtension('EXT_color_buffer_float');
    gl.getExtension('OES_texture_float_linear');
    this.ok = true;

    this.progScene  = link(gl, QUAD_VS, SCENE_FS);
    this.progKawase = link(gl, QUAD_VS, KAWASE_FS);
    this.progStreak = link(gl, QUAD_VS, STREAK_FS);
    this.progComp   = link(gl, QUAD_VS, COMP_FS);

    this.uS = this._uniforms(this.progScene, [
      'uRes', 'uTime', 'uDark', 'uHoverA', 'uLockU', 'uImpactU', 'uVerifyA',
      'uGlyphA', 'uGlyph4',
      'uBoltCount', 'uFlareCount', 'uBoltTex', 'uFlareTex',
      'uBoltCore', 'uBoltOut', 'uBoltGlow',
      'uElPri', 'uElSec', 'uElDeep', 'uElHot', 'uElInk', 'uMouse',
    ]);
    this.uK = this._uniforms(this.progKawase, ['uTex', 'uTexel', 'uOff']);
    this.uSt = this._uniforms(this.progStreak, ['uTex', 'uTexel']);
    this.uC = this._uniforms(this.progComp, [
      'uScene', 'uBloom1', 'uBloom2', 'uBloom3', 'uBloom4', 'uStreak',
      'uRes', 'uDark', 'uHoverA', 'uLockA', 'uVerifyA', 'uShockU',
    ]);

    this.vao = gl.createVertexArray();
    gl.bindVertexArray(this.vao);
    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(this.progScene, 'aPos');
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);

    this.boltData = new Float32Array(96 * 2 * 4);
    this.flareData = new Float32Array(16 * 4);
    this.boltTex = this._makeDataTex(96, 2);
    this.flareTex = this._makeDataTex(16, 1);

    this.fbos = null;
    this.cssW = 0;
    this.cssH = 0;
    this.pixW = 0;
    this.pixH = 0;
  }

  _uniforms(prog, names) {
    const map = {};
    for (const n of names) map[n] = this.gl.getUniformLocation(prog, n);
    return map;
  }

  _makeDataTex(w, h) {
    const gl = this.gl;
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, w, h, 0, gl.RGBA, gl.FLOAT, null);
    return t;
  }

  _makeColorTex(w, h) {
    const gl = this.gl;
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (this.hasFloatFBO) {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA16F, w, h, 0, gl.RGBA, gl.HALF_FLOAT, null);
    } else {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    }
    return t;
  }

  _makeFBO(w, h, mrt = false) {
    const gl = this.gl;
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    const tex0 = this._makeColorTex(w, h);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex0, 0);
    let tex1 = null;
    if (mrt) {
      tex1 = this._makeColorTex(w, h);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT1, gl.TEXTURE_2D, tex1, 0);
      gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]);
    } else {
      gl.drawBuffers([gl.COLOR_ATTACHMENT0]);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { fbo, tex0, tex1, w, h };
  }

  _destroyFBOs() {
    if (!this.fbos) return;
    const gl = this.gl;
    for (const k of Object.keys(this.fbos)) {
      const o = this.fbos[k];
      if (o.tex0) gl.deleteTexture(o.tex0);
      if (o.tex1) gl.deleteTexture(o.tex1);
      if (o.fbo) gl.deleteFramebuffer(o.fbo);
    }
    this.fbos = null;
  }

  resize() {
    if (!this.ok) return;
    const cw = Math.max(64, (this.host.clientWidth || 260) + this.bleed * 2);
    const ch = Math.max(64, (this.host.clientHeight || 172) + this.bleed * 2);
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const pw = Math.round(cw * dpr);
    const ph = Math.round(ch * dpr);
    if (pw === this.pixW && ph === this.pixH) return;

    this.cssW = cw;
    this.cssH = ch;
    this.pixW = pw;
    this.pixH = ph;
    this.cv.width = pw;
    this.cv.height = ph;
    this.cv.style.width = cw + 'px';
    this.cv.style.height = ch + 'px';

    this._destroyFBOs();
    this.fbos = {
      scene:  this._makeFBO(pw, ph, true),
      b1:     this._makeFBO(Math.max(16, pw >> 1), Math.max(16, ph >> 1)),
      b2:     this._makeFBO(Math.max(16, pw >> 2), Math.max(16, ph >> 2)),
      b3:     this._makeFBO(Math.max(8,  pw >> 3), Math.max(8,  ph >> 3)),
      b4:     this._makeFBO(Math.max(8,  pw >> 4), Math.max(8,  ph >> 4)),
      streak: this._makeFBO(Math.max(16, pw >> 2), Math.max(8,  ph >> 3)),
    };
  }

  render({
    timeSec,
    dark,
    hoverA,
    lockU,
    impactU,
    verifyA,
    glyphs,
    segments,
    flares,
    boltColors,
    el,
    mouse,
  }) {
    if (!this.ok) return;
    this.resize();
    const gl = this.gl;
    if (!this.fbos) return;

    const g0 = glyphs?.[0] || 0, g1 = glyphs?.[1] || 0, g2 = glyphs?.[2] || 0, g3 = glyphs?.[3] || 0, g4 = glyphs?.[4] || 0;
    const anyGlyph = Math.max(g0, g1, g2, g3, g4) > 0.005;

    if (hoverA < 0.005 && verifyA < 0.005 && lockU < 0 && (impactU < 0 || impactU >= 1) && !anyGlyph) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, this.pixW, this.pixH);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      return;
    }

    const bCount = Math.min(96, segments ? segments.length : 0);
    for (let i = 0; i < bCount; i++) {
      const s = segments[i];
      const o0 = i * 4;
      const o1 = (96 + i) * 4;
      this.boltData[o0]     = s.ax;
      this.boltData[o0 + 1] = s.ay;
      this.boltData[o0 + 2] = s.bx;
      this.boltData[o0 + 3] = s.by;
      this.boltData[o1]     = s.wA;
      this.boltData[o1 + 1] = s.wB;
      this.boltData[o1 + 2] = s.inten;
      this.boltData[o1 + 3] = s.layer || 0;
    }
    gl.bindTexture(gl.TEXTURE_2D, this.boltTex);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 96, 2, gl.RGBA, gl.FLOAT, this.boltData);

    const fCount = Math.min(16, flares ? flares.length : 0);
    for (let j = 0; j < fCount; j++) {
      const f = flares[j];
      const o = j * 4;
      this.flareData[o]     = f.x;
      this.flareData[o + 1] = f.y;
      this.flareData[o + 2] = f.r;
      this.flareData[o + 3] = f.inten;
    }
    gl.bindTexture(gl.TEXTURE_2D, this.flareTex);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 16, 1, gl.RGBA, gl.FLOAT, this.flareData);

    gl.bindVertexArray(this.vao);
    gl.disable(gl.BLEND);

    // --- PASS 1: MRT HDR Scene + Emissive ---
    const F = this.fbos;
    gl.bindFramebuffer(gl.FRAMEBUFFER, F.scene.fbo);
    gl.viewport(0, 0, F.scene.w, F.scene.h);
    gl.useProgram(this.progScene);
    gl.uniform2f(this.uS.uRes, this.cssW, this.cssH);
    gl.uniform1f(this.uS.uTime, timeSec);
    gl.uniform1f(this.uS.uDark, dark ? 1.0 : 0.0);
    gl.uniform1f(this.uS.uHoverA, hoverA);
    gl.uniform1f(this.uS.uLockU, lockU);
    gl.uniform1f(this.uS.uImpactU, impactU);
    gl.uniform1f(this.uS.uVerifyA, verifyA);
    gl.uniform4f(this.uS.uGlyphA, g0, g1, g2, g3);
    gl.uniform1f(this.uS.uGlyph4, g4);
    gl.uniform1i(this.uS.uBoltCount, bCount);
    gl.uniform1i(this.uS.uFlareCount, fCount);
    gl.uniform3fv(this.uS.uBoltCore, boltColors.core);
    gl.uniform3fv(this.uS.uBoltOut,  boltColors.out);
    gl.uniform3fv(this.uS.uBoltGlow, boltColors.glow);
    gl.uniform3fv(this.uS.uElPri,  el?.pri  || [0.64, 0.22, 1.00]);
    gl.uniform3fv(this.uS.uElSec,  el?.sec  || [0.95, 0.34, 1.00]);
    gl.uniform3fv(this.uS.uElDeep, el?.deep || [0.30, 0.06, 0.64]);
    gl.uniform3fv(this.uS.uElHot,  el?.hot  || [1.00, 0.94, 1.00]);
    gl.uniform3fv(this.uS.uElInk,  el?.ink  || [0.16, 0.05, 0.28]);
    gl.uniform2f(this.uS.uMouse, mouse ? mouse[0] : 0.0, mouse ? mouse[1] : 0.0);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.boltTex);
    gl.uniform1i(this.uS.uBoltTex, 0);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.flareTex);
    gl.uniform1i(this.uS.uFlareTex, 1);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // --- PASS 2..5: 4-Mip Kawase HDR Bloom Pyramid ---
    gl.useProgram(this.progKawase);
    const blurPass = (srcTex, srcW, srcH, dst, off) => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, dst.fbo);
      gl.viewport(0, 0, dst.w, dst.h);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, srcTex);
      gl.uniform1i(this.uK.uTex, 0);
      gl.uniform2f(this.uK.uTexel, 1 / srcW, 1 / srcH);
      gl.uniform1f(this.uK.uOff, off);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    };
    blurPass(F.scene.tex1, F.scene.w, F.scene.h, F.b1, 1.25);
    blurPass(F.b1.tex0,    F.b1.w,    F.b1.h,    F.b2, 1.85);
    blurPass(F.b2.tex0,    F.b2.w,    F.b2.h,    F.b3, 2.35);
    blurPass(F.b3.tex0,    F.b3.w,    F.b3.h,    F.b4, 2.85);

    // --- PASS 5B: Thresholded Horizontal Anamorphic Streak ---
    gl.bindFramebuffer(gl.FRAMEBUFFER, F.streak.fbo);
    gl.viewport(0, 0, F.streak.w, F.streak.h);
    gl.useProgram(this.progStreak);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, F.b2.tex0);
    gl.uniform1i(this.uSt.uTex, 0);
    gl.uniform2f(this.uSt.uTexel, 1 / F.b2.w, 1 / F.b2.h);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    // --- PASS 6: Final DOM-Mask-Aware Filmic ACES Composite + Shockwave Refraction ---
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, this.pixW, this.pixH);
    gl.useProgram(this.progComp);
    const bindT = (unit, tex, loc) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.uniform1i(loc, unit);
    };
    bindT(0, F.scene.tex0,  this.uC.uScene);
    bindT(1, F.b1.tex0,     this.uC.uBloom1);
    bindT(2, F.b2.tex0,     this.uC.uBloom2);
    bindT(3, F.b3.tex0,     this.uC.uBloom3);
    bindT(4, F.b4.tex0,     this.uC.uBloom4);
    bindT(5, F.streak.tex0, this.uC.uStreak);
    gl.uniform2f(this.uC.uRes, this.cssW, this.cssH);
    gl.uniform1f(this.uC.uDark, dark ? 1.0 : 0.0);
    gl.uniform1f(this.uC.uHoverA, hoverA);
    gl.uniform1f(this.uC.uLockA, lockU >= 0 ? 1.0 : 0.0);
    gl.uniform1f(this.uC.uVerifyA, verifyA);
    const shockU = (impactU >= 0 && impactU < 0.28) ? (impactU / 0.28) : 0.0;
    gl.uniform1f(this.uC.uShockU, shockU);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

    gl.bindVertexArray(null);
  }
}

return { SakugaDropGL };
})();

// --- runtime.js ---
const { R, AuraElement, define } = (() => {
// Aura Clash runtime: the one shared piece behind every control.
// It owns the page-wide settings (theme, motion, element, sound), hands each control its effect layers,
// and gives each control a shadow root with the shared stylesheet in it.
//
// Every control file carries a copy of this module. The first copy to run puts itself on window.AuraClash and
// the others use that one, so two controls loaded from two files still share one theme, one element and one sound.









// Where the sound files are, relative to this script. tools/build.mjs sets it per bundle.
/* global __SOUNDS__ */
const SOUNDS = typeof __SOUNDS__ === 'string' ? __SOUNDS__ : '../sounds/';

function createRuntime() {
  const html = document.documentElement;
  const state = {
    dark: html.dataset.auraTheme === 'dark',
    stepped: html.dataset.auraMotion === 'twos',
    el: ELEMENTS[html.dataset.auraElement] ? html.dataset.auraElement : 'arcane',
  };
  const instances = new Set();
  const listeners = new Set();
  let field = null;

  sound.base = new URL(SOUNDS, import.meta.url);
  setGlobalElement(state.el);

  // The effects reach well past each control. So they never make the page scroll sideways, clip the page's x overflow.
  // :where() keeps it at no specificity: a page's own html { overflow-x: ... } wins.
  document.head.append(Object.assign(document.createElement('style'), { textContent: ':where(html, body){overflow-x:clip}' }));

  let sheet = null;
  const adopt = (root) => {
    if (root.adoptedStyleSheets !== undefined && typeof CSSStyleSheet === 'function' && 'replaceSync' in CSSStyleSheet.prototype) {
      if (!sheet) { sheet = new CSSStyleSheet(); sheet.replaceSync(css); }
      root.adoptedStyleSheets = [sheet];
    } else {
      root.prepend(Object.assign(document.createElement('style'), { textContent: css }));
    }
  };

  const elStyleIdx = (id) => (id === 'thunder' ? 1 : id === 'solar' ? 2 : 0);
  const emit = () => { for (const fn of listeners) fn({ ...state }); };

  function setTheme(mode) {
    state.dark = mode === 'dark' || mode === true;
    for (const i of instances) i._applyTheme();
    field?.setTheme(state.dark);
    emit();
  }
  function setMotion(mode) {
    state.stepped = mode === 'twos' || mode === true;
    for (const i of instances) i._applyMotion();
    if (field) field.stepped = state.stepped;
    emit();
  }
  function setElement(key, { wave = false } = {}) {
    const prev = ELEMENTS[state.el];
    const spec = setGlobalElement(key);
    state.el = spec.id;
    for (const i of instances) i._applyElement(spec);
    field?.setElement(spec, { wave: wave && prev.id !== spec.id });
    if (prev.id !== spec.id) sound.elementShift?.(spec.id);
    emit();
    return spec.id;
  }

  // The glass field: an optional WebGL backdrop behind the whole page that the controls' glass refracts.
  // Off by default because it paints the page background. Turn it on with AuraClash.field(true).
  const PILLS = '.unleash, .meter .pill, .tp, .tabs, .ki input, .seal-btn, .toast, .drop-zone, .drop-verified, .copy-bar';
  function trackPills() {
    if (!field) return;
    field.trackPills([...instances].flatMap((i) => [...i.shadowRoot.querySelectorAll(PILLS)]));
  }
  function setField(on = true) {
    if (on && !field) {
      field = new GlassFieldGL();
      field.setSolo(false);
      field.setTheme(state.dark);
      field.stepped = state.stepped;
      field.setElement(ELEMENTS[state.el]);
      trackPills();
    } else if (!on && field) {
      field.cv?.remove(); field.ok = false; field = null;
    }
    return !!field;
  }

  addEventListener('resize', () => { for (const i of instances) i._layout(); if (field) field.rectsDirty = true; });

  return {
    version: '1.0.0',
    ELEMENTS, ELEMENT_KEYS, state, sound, instances, adopt, elStyleIdx, trackPills,
    setTheme, setMotion, setElement,
    get theme() { return state.dark ? 'dark' : 'paper'; },
    get motion() { return state.stepped ? 'twos' : 'smooth'; },
    get element() { return state.el; },
    get muted() { return sound.muted; },
    set muted(v) { sound.muted = !!v; emit(); },
    field: setField,
    get fieldOn() { return !!field; },
    get glass() { return field; },
    // AuraClash.sounds('https://cdn.example/sounds/') points every control at your copy of the sound files
    sounds(url) { sound.base = new URL(url, document.baseURI); sound._loading = false; sound.buffers?.clear?.(); if (sound.ctx) sound._loadSamples(sound.ctx); },
    on(fn) { listeners.add(fn); return () => listeners.delete(fn); },
    AuraLayer, registerAura, VfxCanvas, ThunderCopyGL, spawnSfx, mountLiveSfx, getElement,
  };
}

const R = (window.AuraClash ||= createRuntime());

// A stand-in for `document` that looks things up inside one control's shadow root.
// The control code was written for a page; with this it finds its own parts and nothing else.
function scopedDocument(root) {
  return new Proxy(document, {
    get(t, k) {
      if (k === 'getElementById') return (id) => root.getElementById(id);
      if (k === 'querySelector') return (s) => root.querySelector(s);
      if (k === 'querySelectorAll') return (s) => root.querySelectorAll(s);
      const v = Reflect.get(t, k);
      return typeof v === 'function' ? v.bind(t) : v;
    },
  });
}

let hotSeq = 0;

class AuraElement extends HTMLElement {
  // set by each control: static key, static markup (the stage HTML), setup(ctx)
  connectedCallback() {
    if (this._built) { R.instances.add(this); R.trackPills(); return; }
    this._built = true;
    const C = this.constructor;
    const root = this.attachShadow({ mode: 'open' });
    R.adopt(root);
    const body = this._body = document.createElement('div');
    body.className = 'ac-body';
    body.innerHTML = `<section class="cell" data-k="${C.key}">${C.markup}</section><p class="sr" aria-live="polite"></p>`;
    root.append(body);
    this._cell = body.firstElementChild;
    this._live = body.lastElementChild;
    this._auras = []; this._fxs = []; this._layouts = [];
    R.instances.add(this);
    this._applyTheme(); this._applyMotion(); body.dataset.el = R.state.el;

    const api = {};
    const el = this;
    const ctx = {
      root, body, cell: this._cell, host: this,
      document: scopedDocument(root),
      soloKey: this.hasAttribute('featured') ? C.key : null,
      state: R.state, ELEMENTS: R.ELEMENTS, getElement: R.getElement, elStyleIdx: R.elStyleIdx,
      sound: R.sound, spawnSfx: R.spawnSfx, mountLiveSfx: R.mountLiveSfx,
      layoutCallbacks: this._layouts,
      api: new Proxy(api, {
        // the control's methods and getters become the element's own, unless the element already has that name
        set(t, k, v) {
          t[k] = v;
          for (const [name, d] of Object.entries(Object.getOwnPropertyDescriptors(v))) {
            const own = name in C.prototype && !(name in HTMLElement.prototype);
            if (own || (name in HTMLElement.prototype && name !== 'focus' && name !== 'blur')) continue;
            Object.defineProperty(el, name, { ...d, configurable: true });
          }
          return true;
        },
      }),
      makeAura: (parent, opts) => {
        const layer = R.registerAura(new R.AuraLayer(parent, opts));
        layer.dark = R.state.dark; layer.stepped = R.state.stepped;
        layer._followEl = opts?.followElement !== false;
        if (layer._followEl && R.ELEMENTS[R.state.el]) layer.setPalette(R.ELEMENTS[R.state.el].aura);
        if (opts?.mode === 'brushRibbon') layer.p2 = R.elStyleIdx(R.state.el);
        this._auras.push(layer);
        return layer;
      },
      makeFx: (host, opts) => {
        const fx = new R.VfxCanvas(host, opts);
        fx.dark = R.state.dark; fx.stepped = R.state.stepped;
        this._fxs.push(fx);
        return fx;
      },
      shake(target, px = 6, dur = 260) {
        target?.animate([
          { transform: `translate(${px}px, ${-px * 0.7}px)` }, { transform: `translate(${-px * 0.9}px, ${px * 0.6}px)` },
          { transform: `translate(${px * 0.65}px, ${px * 0.4}px)` }, { transform: `translate(${-px * 0.4}px, ${-px * 0.3}px)` },
          { transform: 'translate(0, 0)' },
        ], { duration: dur, easing: 'linear' });
      },
      // lifts the control above its neighbours while an effect spills out of it
      flashHot: (cell, ms = 900) => {
        hotSeq = (hotSeq % 200) + 1;
        cell?.classList.add('hot'); this.classList.add('aura-hot'); this.style.zIndex = String(20 + hotSeq);
        clearTimeout(this._hotTimer);
        this._hotTimer = setTimeout(() => { cell?.classList.remove('hot'); this.classList.remove('aura-hot'); this.style.zIndex = ''; }, ms);
      },
      rgbRecoil(target) {
        if (!target) return;
        target.classList.remove('rgb-hit'); void target.offsetWidth; target.classList.add('rgb-hit');
        clearTimeout(target._rgbTimer); target._rgbTimer = setTimeout(() => target.classList.remove('rgb-hit'), 155);
      },
      emit: (type, detail) => this.dispatchEvent(new CustomEvent(type, { detail, bubbles: true, composed: true })),
      announce: (msg) => { this._live.textContent = ''; requestAnimationFrame(() => { this._live.textContent = msg; }); },
    };
    this._ctx = ctx;

    // the status line under each control becomes an event, and shows when the control has a status attribute
    const line = this._cell.querySelector('.line');
    if (line) new MutationObserver(() => this.dispatchEvent(new CustomEvent('aura-status', { detail: line.textContent, bubbles: true, composed: true })))
      .observe(line, { childList: true, characterData: true, subtree: true });

    this.setup(ctx);
    this.bridge?.(ctx);
    new ResizeObserver(() => this._layout()).observe(this);
    R.trackPills();
  }
  disconnectedCallback() { R.instances.delete(this); R.trackPills(); }

  _layout() {
    cancelAnimationFrame(this._lr);
    this._lr = requestAnimationFrame(() => { for (const fn of this._layouts) fn(); if (R.glass) R.glass.rectsDirty = true; });
  }
  _applyTheme() {
    this._body?.classList.toggle('dark', R.state.dark);
    for (const a of this._auras || []) a.dark = R.state.dark;
    for (const f of this._fxs || []) f.dark = R.state.dark;
  }
  _applyMotion() {
    for (const a of this._auras || []) a.stepped = R.state.stepped;
    for (const f of this._fxs || []) f.stepped = R.state.stepped;
  }
  _applyElement(spec) {
    if (!this._body) return;
    this._body.dataset.el = spec.id;
    for (const a of this._auras) {
      if (a._followEl !== false) a.setPalette(spec.aura);
      if (a.mode === 8) a.p2 = R.elStyleIdx(spec.id);
    }
    const stops = ['dv-cr-0', 'dv-cr-1', 'dv-cr-2'].map((id) => this.shadowRoot.getElementById(id));
    [spec.hex.crest0, spec.hex.crest1, spec.hex.crest2].forEach((c, n) => stops[n]?.setAttribute('stop-color', c));
    this.onElement?.(spec);
  }
}

function define(tag, cls) {
  if (!customElements.get(tag)) customElements.define(tag, cls);
  return cls;
}


return { R, AuraElement, define };
})();

// --- controls/button.js ---
const AuraButton = (() => {
// <aura-button>: generated from the Aura Clash showcase, then edited by hand. See button/README.md.

const markup = `
<div class="stage" id="s-button">
  <button class="unleash" type="button">Unleash</button>
</div>
<p class="line" id="l-button">Hold to build pressure, release for a 2-frame impact burst.</p>
`;

class AuraButton extends AuraElement {
  static key = 'button';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-button');
      const cell = stage.closest('.cell');
      const btn = stage.querySelector('.unleash');
      const line = document.getElementById('l-button');
      const isCompact = ctx.host.hasAttribute('compact');
      const fx = makeFx(stage, { z: 8, bleed: isCompact ? 160 : 190 });
      const kiFlame = makeAura(stage, { mode: 'celKiFlame', palette: 'arcane', height: isCompact ? 36 : 92, speed: 1.35, z: 1 });
      const aura = makeAura(stage, { mode: 'burstFlare', palette: 'solar', speed: 1.5, z: 2 });

      let burstT0 = -1;
      let burstDur = 480;
      let holdTimer = null;
      let holding = false;
      let hovering = false;
      let chargePower = 0;
      let flameLevel = isCompact ? 0.34 : 0.78;

      function placeBurst() {
        const w = stage.clientWidth, h = stage.clientHeight;
        const size = Math.max(isCompact ? 200 : 320, Math.min(isCompact ? 260 : 380, Math.max(w, h) * 1.45));
        aura.place((w - size) / 2, (h - size) / 2, size, size, {
          cx: size / 2, cy: size / 2, hw: 70, hh: 26, r: 14,
        });
        const bw = btn.offsetWidth || (isCompact ? 152 : 168);
        const bh = btn.offsetHeight || (isCompact ? 38 : 52);
        const fw = isCompact ? Math.max(180, bw + 64) : Math.max(300, bw + 140);
        const fh = isCompact ? 102 : 228;
        const cyOffset = isCompact ? 14 : 24;
        const fx0 = (w - fw) / 2;
        const fy0 = (h / 2) - fh + bh / 2 + cyOffset;
        kiFlame.place(fx0, fy0, fw, fh, {
          cx: fw / 2,
          cy: fh - bh / 2 - cyOffset,
          hw: bw / 2 - 2,
          hh: bh / 2 - 2,
          r: bh / 2,
        });
      }
      layoutCallbacks.push(placeBurst);
      placeBurst();
      kiFlame.level = flameLevel;
      kiFlame.snap(1);

      // Drive celKiFlame breathing + burstFlare p1 uniform smoothly (calm gallery breathing -> blazing overdrive!)
      (function burstLoop(now) {
        if (!ctx.host.isConnected) return;
        requestAnimationFrame(burstLoop);
        const idleLvl = isCompact ? 0.34 : (soloKey ? 0.78 : 0.56);
        const wantLvl = holding ? (1.12 + chargePower * 0.36) : hovering ? (isCompact ? 0.96 : 1.14) : idleLvl;
        flameLevel += (wantLvl - flameLevel) * 0.14;
        kiFlame.level = flameLevel;
        kiFlame.speed = holding ? 2.10 : hovering ? 1.62 : (isCompact ? 0.95 : (soloKey ? 1.28 : 1.12));
        if (burstT0 >= 0) {
          const k = (now - burstT0) / burstDur;
          if (k >= 1) {
            burstT0 = -1;
            aura.snap(0);
          } else {
            aura.p1 = k;
            aura.snap(1);
          }
        }
      })(performance.now());

      btn.addEventListener('pointerenter', () => { hovering = true; });
      btn.addEventListener('pointerleave', () => { hovering = false; });

      function fire(power = 1) {
        flashHot(cell, 950);
        placeBurst();
        const cx = stage.clientWidth / 2;
        const cy = stage.clientHeight / 2;
        const scale = 0.92 + power * 0.24;

        btn.classList.remove('down');
        btn.classList.remove('sheen');
        void btn.offsetWidth;

        // 45ms anime hit-stop freeze before spring rebound!
        const el = getElement();
        sound.unleash();
        fx.impactFrame(cx, cy, {
          rMax: 126 * scale,
          spikes: 28,
          dur: 370,
          colors: el.hex.sparks,
        });
        burstT0 = performance.now();
        burstDur = 460 + power * 100;
        aura.p1 = 0.01;
        aura.snap(1);

        setTimeout(() => {
          btn.classList.add('rebound', 'sheen');
          shake(stage, 7 * scale, 260);
          rgbRecoil(btn);
          fx.ring(cx, cy, { r0: 26, r1: 125 * scale, dur: 400, color: el.hex.sec, outerColor: el.hex.pri, width: 9 });
          fx.ring(cx, cy, { r0: 22, r1: 112 * scale, dur: 360, color: el.hex.ring, outerColor: el.hex.ringOut, width: 6, aspect: 0.44, tilt: -0.26 });
          fx.sparks(cx, cy, { n: Math.round(24 * scale), speed: 300 * scale, dur: 580, debris: true, size: 4.8, colors: el.hex.sparks });
          for (let i = 0; i < 2; i++) {
            const a = (i === 0 ? -0.45 : 2.65) + (Math.random() - 0.5) * 0.4;
            fx.bolt(
              cx + Math.cos(a) * 32, cy + Math.sin(a) * 18,
              cx + Math.cos(a) * 116 * scale, cy + Math.sin(a) * 86 * scale,
              { dur: 240, width: 2.4, jag: 0.26, midColor: el.hex.boltMid, outerColor: el.hex.boltOut, outerColorDark: el.hex.boltDark }
            );
          }
          spawnSfx(stage, 'ドゴォン!', { x: cx + 26, y: cy - 66, palette: el.sfx, size: 30, tilt: -12, dur: 760 });
          setTimeout(() => btn.classList.remove('rebound'), 160);
        }, 45);

        line.textContent = power > 1.2
          ? 'OVERCHARGED FINISHER! Full impact frame + debris scatter.'
          : 'FINISHING BLOW! 2-frame B&W impact burst + ki flare.';
        announce('Unleash finishing blow triggered');
      }

      function startHold() {
        if (holding) return;
        holding = true;
        chargePower = 0.7;
        btn.classList.add('down');
        line.textContent = 'Building pressure… release to detonate!';
        const cx0 = stage.clientWidth / 2, cy0 = stage.clientHeight / 2;
        const el0 = getElement();
        fx.compressRings(cx0, cy0, { hw: (btn.offsetWidth || 168) / 2, hh: (btn.offsetHeight || 52) / 2, dur: 380, pri: el0.hex.pri, sec: el0.hex.sec });
        holdTimer = setInterval(() => {
          chargePower = Math.min(1.55, chargePower + 0.16);
          const cx = stage.clientWidth / 2, cy = stage.clientHeight / 2;
          const el = getElement();
          fx.compressRings(cx, cy, { hw: (btn.offsetWidth || 168) / 2, hh: (btn.offsetHeight || 52) / 2, dur: 320, pri: el.hex.pri, sec: el.hex.sec });
          fx.sparks(cx, cy, { n: 5, speed: 95, dur: 240, colors: el.hex.sparks, gravity: -20, size: 3 });
          sound.crackle(1.2 + chargePower * 0.4);
        }, 150);
      }

      function releaseHold() {
        if (!holding) return;
        holding = false;
        clearInterval(holdTimer);
        fire(chargePower);
      }

      btn.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        btn.setPointerCapture?.(e.pointerId);
        startHold();
      });
      btn.addEventListener('pointerup', releaseHold);
      btn.addEventListener('pointercancel', () => {
        holding = false;
        clearInterval(holdTimer);
        btn.classList.remove('down');
      });
      btn.addEventListener('keydown', (e) => {
        if ((e.key === 'Enter' || e.key === ' ') && !e.repeat) {
          e.preventDefault();
          btn.classList.add('down');
          setTimeout(() => fire(1.0), 90);
        }
      });

      api.button = { fire };
    })();
  }

  // <aura-button label="Deploy" disabled>  ·  click events reach the page as usual
  bridge({ root }) {
    const b = this._btn = root.querySelector('.unleash');
    const label = this.getAttribute('label') || this.textContent.trim();
    if (label) b.textContent = label;
    b.disabled = this.hasAttribute('disabled');
  }
  get disabled() { return this.hasAttribute('disabled'); }
  set disabled(v) { this.toggleAttribute('disabled', !!v); if (this._btn) this._btn.disabled = !!v; }
}

define('aura-button', AuraButton);

return AuraButton;
})();

// --- controls/slider.js ---
const AuraSlider = (() => {
// <aura-slider>: generated from the Aura Clash showcase, then edited by hand. See slider/README.md.

const markup = `
<div class="stage" id="s-slider">
  <div class="clash-wrap">
    <div class="clash" id="clash-box">
      <div class="rail"></div>
      <div class="thumb" id="clash-thumb"></div>
      <div class="val" id="clash-val">50%</div>
      <input type="range" min="0" max="100" value="50" aria-label="Beam clash power balance">
    </div>
    <div class="clash-chips" aria-label="Jump to beam clash stage">
      <button class="chip" type="button" data-cs="demo">Demo Clash</button>
      <button class="chip" type="button" data-cs="50">50% Deadlock</button>
      <button class="chip" type="button" data-cs="82">82% Overpower</button>
      <button class="chip" type="button" data-cs="100">100% Break</button>
    </div>
  </div>
</div>
<p class="line" id="l-slider">Deadlock. Drag right or left to overpower and break the opposing beam.</p>
`;

class AuraSlider extends AuraElement {
  static key = 'slider';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-slider');
      const cell = stage.closest('.cell');
      const box = document.getElementById('clash-box');
      const thumb = document.getElementById('clash-thumb');
      const input = box.querySelector('input');
      const badge = document.getElementById('clash-val');
      const line = document.getElementById('l-slider');

      const isCompact = ctx.host.hasAttribute('compact');
      const RAIL_CY = isCompact ? 29 : 112;
      const RAIL_PAD = isCompact ? 8 : 16;
      const padX = isCompact ? 140 : 165;
      const padY = isCompact ? 110 : 120;

      const aura = makeAura(box, { mode: 'beamClash', palette: 'solar', speed: 1.1, z: 4 });
      const clashRibbon = makeAura(box, { mode: 'brushRibbon', palette: 'arcane', speed: 1.45, z: 8 });
      const fxBack = makeFx(box, { z: 2, bleed: 175 }); // stone fractures, rear 3D helical ribbons, speedlines, rocks
      const fx = makeFx(box, { z: 7, bleed: 195 });     // front 3D helical ribbons, tilted shockwave rings, lightning, impacts

      let target = 50;
      let disp = 50;
      let vel = 0;
      let surge = 0;
      let dragging = false;
      let hovering = false;
      const compactActive = () => !isCompact || dragging || hovering || demoStart >= 0;
      let clashStage = 0; // 0 = deadlock, 1 = overpowering, 2 = beam break finish
      let winSide = 1;    // +1 = Cyan (left->right), -1 = Crimson-Gold (right->left)
      let stageBlend = 0;
      let crackAlpha = 0;
      let lastSfxPop = 0;
      let lastBolt = 0;
      let lastSpark = 0;
      let lastWaveRing = 0;
      let lastAmbientSfx = 0;
      let ambientIdx = 0;
      let liveStamp = null;
      let demoStart = -1;

      function setLiveStamp(text, opts) {
        if (liveStamp) { liveStamp.remove(); liveStamp = null; }
        if (text) liveStamp = mountLiveSfx(box, text, opts);
      }

      // Deterministic tapered stone fracture cracks radiating from the clash/break zone
      const cracks = [
        { a: -2.55, len: 68, w: 4.4, kinks: [0.14, -0.18, 0.12] },
        { a: -1.90, len: 56, w: 3.8, kinks: [-0.12, 0.16, -0.10] },
        { a: -0.95, len: 64, w: 4.2, kinks: [0.16, -0.14, 0.11] },
        { a: -0.35, len: 74, w: 4.8, kinks: [-0.11, 0.15, -0.09] },
        { a:  0.42, len: 76, w: 4.8, kinks: [0.12, -0.16, 0.10] },
        { a:  1.05, len: 62, w: 4.2, kinks: [-0.14, 0.12, -0.08] },
        { a:  1.95, len: 58, w: 4.0, kinks: [0.11, -0.13, 0.09] },
        { a:  2.55, len: 70, w: 4.6, kinks: [-0.15, 0.14, -0.10] },
      ];

      // 26 angular floating rock chunks & horizontal energy shards shearing off the beam
      const shards = [...Array(26)].map((_, i) => ({
        u: Math.random(),
        yOff: (Math.random() - 0.5) * 92,
        spd: 0.45 + Math.random() * 0.85,
        sz: 3.4 + Math.random() * 5.6,
        rot: Math.random() * 6.28,
        rv: (Math.random() - 0.5) * 9.5,
        isStreak: i % 3 === 0,
        alpha: 0,
      }));

      // 3D perspective-tilted shockwave rings racing along the blasting super-beam
      const beamRings = [];
      function spawnBeamRing(x, dir, { rx = 14, ry = 44, col = '#38e4ff', outer = '#1c56ff', dur = 420 } = {}) {
        beamRings.push({ x, dir, rx, ry, col, outer, dur, t0: performance.now() });
      }

      function drawClashHelix(c, xStart, xEnd, T, dark, pass, { phase, speed, color, core, ampY, width, alpha, dir }) {
        if (alpha <= 0.02 || Math.abs(xEnd - xStart) < 24) return;
        const steps = 44;
        const t = T * 0.001 * speed + phase;
        const turns = 2.1;

        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';

        let seg = [];
        const flush = () => {
          if (seg.length < 3) { seg = []; return; }
          const drawPoly = (maxW, fill, a) => {
            const top = [], bot = [];
            for (let j = 0; j < seg.length; j++) {
              const f = j / (seg.length - 1);
              const taper = Math.pow(Math.sin(f * Math.PI), 0.72);
              const hw = maxW * taper * 0.5;
              const p0 = seg[Math.max(0, j - 1)];
              const p1 = seg[Math.min(seg.length - 1, j + 1)];
              const tx = p1[0] - p0[0], ty = p1[1] - p0[1];
              const tl = Math.hypot(tx, ty) || 1;
              const nx = -ty / tl, ny = tx / tl;
              top.push([seg[j][0] + nx * hw, seg[j][1] + ny * hw]);
              bot.push([seg[j][0] - nx * hw, seg[j][1] - ny * hw]);
            }
            c.beginPath();
            c.moveTo(top[0][0], top[0][1]);
            for (let j = 1; j < top.length; j++) c.lineTo(top[j][0], top[j][1]);
            for (let j = bot.length - 1; j >= 0; j--) c.lineTo(bot[j][0], bot[j][1]);
            c.closePath();
            c.globalAlpha = a * alpha;
            c.fillStyle = fill;
            c.fill();
          };
          drawPoly(width * (dark ? 3.0 : 2.0), color, 0.24);
          drawPoly(width * 1.15, color, 0.88);
          drawPoly(width * 0.42, core, 0.98);
          seg = [];
        };

        for (let i = 0; i <= steps; i++) {
          const u = i / steps;
          const env = Math.sin(u * Math.PI);
          const ang = u * Math.PI * 2 * turns - t * 7.2 * dir;
          const z = Math.cos(ang);
          const want = pass === 'front' ? z >= -0.06 : z <= 0.06;
          if (want) {
            const px = xStart + (xEnd - xStart) * u;
            const whip = Math.sin(u * 15 - t * 13 * dir) * 4.2 * env;
            const py = RAIL_CY + Math.sin(ang) * ampY * (0.38 + 0.72 * env) + whip;
            seg.push([px, py]);
          } else {
            flush();
          }
        }
        flush();
        c.restore();
      }

      // Persistent BACK layer: stone cracks, localized horizontal speedlines, rear helical ribbons, floating rocks
      fxBack.addPersistent((c, T, dark) => {
        const w = box.clientWidth;
        const x0 = RAIL_PAD, x1 = w - RAIL_PAD;
        const cx = x0 + (x1 - x0) * (disp / 100);
        const ovp = Math.min(1, Math.max(0, stageBlend));
        const brk = Math.min(1, Math.max(0, stageBlend - 1));
        const isCyan = winSide >= 0;

        const wantCrack = brk > 0.1 ? 1.0 : ovp > 0.1 ? 0.78 * ovp : 0;
        crackAlpha += (wantCrack - crackAlpha) * 0.14;

        if (crackAlpha > 0.02) {
          const originX = brk > 0.2 ? (isCyan ? x1 - 4 : x0 + 4) : cx + (isCyan ? 18 : -18);
          const pulse = 0.74 + 0.26 * Math.sin(T * 0.015);
          c.save();

          // Scorched blast footprint on Beam Break
          if (brk > 0.05) {
            const g = c.createRadialGradient(originX, RAIL_CY, 6, originX, RAIL_CY, 76);
            g.addColorStop(0, dark ? `rgba(255, 190, 46, ${0.34 * brk * pulse})` : `rgba(26, 20, 38, ${0.28 * brk})`);
            g.addColorStop(0.55, isCyan ? `rgba(40, 210, 255, ${0.14 * brk})` : `rgba(232, 25, 74, ${0.14 * brk})`);
            g.addColorStop(1, 'rgba(0,0,0,0)');
            c.fillStyle = g;
            c.beginPath();
            c.ellipse(originX, RAIL_CY, 76, 56, 0, 0, Math.PI * 2);
            c.fill();
          }

          for (const cr of cracks) {
            const lenScale = 0.65 + 0.55 * brk;
            const spine = [[originX, RAIL_CY]];
            let ang = cr.a;
            for (let s = 0; s < cr.kinks.length; s++) {
              ang += cr.kinks[s];
              const r = (cr.len * lenScale * (s + 1)) / cr.kinks.length;
              spine.push([originX + Math.cos(ang) * r, RAIL_CY + Math.sin(ang) * r * 0.76]);
            }
            const left = [], right = [];
            for (let i = 0; i < spine.length; i++) {
              const u = i / (spine.length - 1);
              const hw = cr.w * (0.85 + 0.35 * brk) * Math.pow(1 - u, 1.3) * 0.5;
              const pCur = spine[i];
              const pRef = spine[Math.min(spine.length - 1, i + 1)];
              const pPrev = spine[Math.max(0, i - 1)];
              const tx = pRef[0] - pPrev[0], ty = pRef[1] - pPrev[1];
              const tl = Math.hypot(tx, ty) || 1;
              const nx = -ty / tl, ny = tx / tl;
              left.push([pCur[0] + nx * hw, pCur[1] + ny * hw]);
              right.push([pCur[0] - nx * hw, pCur[1] - ny * hw]);
            }
            c.globalAlpha = crackAlpha;
            c.fillStyle = dark ? '#181326' : '#21182c';
            c.beginPath();
            c.moveTo(left[0][0], left[0][1]);
            for (let i = 1; i < left.length; i++) c.lineTo(left[i][0], left[i][1]);
            for (let i = right.length - 1; i >= 0; i--) c.lineTo(right[i][0], right[i][1]);
            c.closePath();
            c.fill();

            c.strokeStyle = isCyan ? '#58ecff' : '#ffcb38';
            c.lineWidth = 1.2 + 0.7 * brk;
            c.globalAlpha = crackAlpha * pulse * (0.65 + 0.35 * brk);
            c.beginPath();
            c.moveTo(spine[0][0], spine[0][1]);
            for (let i = 1; i < spine.length - 1; i++) c.lineTo(spine[i][0], spine[i][1]);
            c.stroke();
          }
          c.restore();
        }

        // Localized horizontal Sakuga wind-speedlines along the blasting beam (100% self-contained!)
        if (ovp > 0.15) {
          const jitter = Math.floor(T / 65);
          const count = brk > 0.2 ? 22 : 12;
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          for (let i = 0; i < count; i++) {
            const seed = Math.sin(i * 19.13 + jitter * 71.7) * 43758.5453;
            const rnd = seed - Math.floor(seed);
            const yOff = ((i / (count - 1)) - 0.5) * (brk > 0.2 ? 128 : 82) + (rnd - 0.5) * 14;
            const len = (42 + rnd * 64) * (0.7 + 0.5 * brk);
            const maxReach = Math.min(w + 78, x1 + 92);
            const minReach = Math.max(-78, x0 - 92);
            const startX = isCyan
              ? Math.min(maxReach - len, x0 + 48 + rnd * (w - 95 + brk * 52))
              : Math.max(minReach + len, x1 - 48 - rnd * (w - 95 + brk * 52));
            const endX = startX + (isCyan ? len : -len);
            const g = c.createLinearGradient(startX, RAIL_CY + yOff, endX, RAIL_CY + yOff);
            const col = i % 3 === 0 ? (isCyan ? '#38e4ff' : '#ffbe2e') : (dark ? '#ffffff' : '#251a34');
            g.addColorStop(0, 'rgba(0,0,0,0)');
            g.addColorStop(0.5, col);
            g.addColorStop(1, 'rgba(0,0,0,0)');
            c.strokeStyle = g;
            c.globalAlpha = (ovp * 0.32 + brk * 0.34) * (0.4 + 0.6 * rnd);
            c.lineWidth = 1.1 + rnd * 1.8;
            c.beginPath();
            c.moveTo(startX, RAIL_CY + yOff);
            c.lineTo(endX, RAIL_CY + yOff);
            c.stroke();
          }
          c.restore();
        }

        // Rear pass of twin 3D helical plasma ribbons wrapping the winning beam
        if (ovp > 0.08) {
          const rStart = isCyan ? x0 + 6 : x1 - 6;
          const rEnd = isCyan ? (brk > 0.2 ? x1 + 118 * brk : cx) : (brk > 0.2 ? x0 - 118 * brk : cx);
          drawClashHelix(c, rStart, rEnd, T, dark, 'back', {
            phase: 0, speed: 1.35 + brk * 0.65,
            color: isCyan ? '#1472ff' : '#e8194a',
            core: isCyan ? '#d8fbff' : '#fff2a8',
            ampY: 26 + 18 * brk, width: 4.8 + 1.6 * brk,
            alpha: Math.min(0.92, ovp * 0.85 + brk * 0.2), dir: winSide,
          });
          if (brk > 0.1 || ovp > 0.55) {
            drawClashHelix(c, rStart, rEnd, T, dark, 'back', {
              phase: Math.PI, speed: 1.55 + brk * 0.7,
              color: isCyan ? '#38e4ff' : '#ffbe2e',
              core: '#ffffff',
              ampY: 32 + 22 * brk, width: 3.6 + 1.4 * brk,
              alpha: Math.min(0.88, ovp * 0.65 + brk * 0.35), dir: winSide,
            });
          }
        }

        // Floating angular dark stone rocks & energy streaks tearing off the clash zone
        const wantShard = brk > 0.1 ? 1.0 : ovp > 0.1 ? 0.82 * ovp : 0.16;
        const dt = 0.016;
        for (const s of shards) {
          s.alpha += (wantShard - s.alpha) * 0.12;
          if (s.alpha < 0.02) continue;
          s.u += s.spd * (0.55 + ovp * 0.9 + brk * 1.1) * dt;
          if (s.u > 1) { s.u = 0; s.yOff = (Math.random() - 0.5) * (66 + brk * 52); }
          s.rot += s.rv * dt;

          const travel = (110 + brk * 115) * s.u;
          const baseAnchor = brk > 0.2 ? (isCyan ? x1 - 36 : x0 + 36) : cx - winSide * 38;
          const px = baseAnchor + winSide * travel;
          const py = RAIL_CY + s.yOff * (0.65 + 0.55 * s.u) - Math.sin(s.u * Math.PI) * 18;
          const fade = Math.sin(s.u * Math.PI) * s.alpha;
          const sz = s.sz * (0.85 + 0.35 * brk);

          c.save();
          c.translate(px, py);
          c.globalAlpha = fade * 0.92;
          if (s.isStreak) {
            if (dark) c.globalCompositeOperation = 'lighter';
            const len = sz * (3.2 + 2.8 * brk);
            c.fillStyle = isCyan ? '#58ecff' : '#ffcf38';
            c.beginPath();
            c.moveTo(winSide * len, 0);
            c.lineTo(0, sz * 0.36);
            c.lineTo(-winSide * len * 0.45, 0);
            c.lineTo(0, -sz * 0.36);
            c.closePath();
            c.fill();
          } else {
            c.rotate(s.rot);
            c.fillStyle = dark ? '#3c3458' : '#2e263f';
            c.strokeStyle = isCyan ? '#66e4ff' : '#ffcf38';
            c.lineWidth = 1.4;
            c.beginPath();
            c.moveTo(-sz, sz * 0.3);
            c.lineTo(-sz * 0.28, -sz * 0.85);
            c.lineTo(sz * 0.92, -sz * 0.24);
            c.lineTo(sz * 0.44, sz * 0.78);
            c.closePath();
            c.fill();
            c.stroke();
          }
          c.restore();
        }
      });

      // Persistent FRONT layer: front 3D helical ribbons + vertical perspective shockwave rings along the beam!
      fx.addPersistent((c, T, dark) => {
        const w = box.clientWidth;
        const x0 = RAIL_PAD, x1 = w - RAIL_PAD;
        const cx = x0 + (x1 - x0) * (disp / 100);
        const ovp = Math.min(1, Math.max(0, stageBlend));
        const brk = Math.min(1, Math.max(0, stageBlend - 1));
        const isCyan = winSide >= 0;

        if (ovp > 0.08) {
          const rStart = isCyan ? x0 + 6 : x1 - 6;
          const rEnd = isCyan ? (brk > 0.2 ? x1 + 118 * brk : cx) : (brk > 0.2 ? x0 - 118 * brk : cx);
          drawClashHelix(c, rStart, rEnd, T, dark, 'front', {
            phase: 0, speed: 1.35 + brk * 0.65,
            color: isCyan ? '#1472ff' : '#e8194a',
            core: isCyan ? '#d8fbff' : '#fff2a8',
            ampY: 26 + 18 * brk, width: 4.8 + 1.6 * brk,
            alpha: Math.min(0.96, ovp * 0.90 + brk * 0.15), dir: winSide,
          });
          if (brk > 0.1 || ovp > 0.55) {
            drawClashHelix(c, rStart, rEnd, T, dark, 'front', {
              phase: Math.PI, speed: 1.55 + brk * 0.7,
              color: isCyan ? '#38e4ff' : '#ffbe2e',
              core: '#ffffff',
              ampY: 32 + 22 * brk, width: 3.6 + 1.4 * brk,
              alpha: Math.min(0.94, ovp * 0.72 + brk * 0.30), dir: winSide,
            });
          }
        }

        // Draw perspective-tilted vertical shockwave rings racing along the beam (matches Concept A Stage 3!)
        for (let i = beamRings.length - 1; i >= 0; i--) {
          const rg = beamRings[i];
          const u = (T - rg.t0) / rg.dur;
          if (u < 0) continue;
          if (u >= 1) { beamRings.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.4);
          const rx = rg.rx * (0.55 + ease * 1.15);
          const ry = rg.ry * (0.55 + ease * 1.15);
          const px = rg.x + rg.dir * ease * 68;
          const a = (1 - u) * 0.95;

          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          c.globalAlpha = a;
          c.strokeStyle = rg.outer;
          c.lineWidth = 6.5 * (1 - u * 0.65);
          c.beginPath();
          c.ellipse(px, RAIL_CY, rx, ry, 0, 0, Math.PI * 2);
          c.stroke();

          c.strokeStyle = rg.col;
          c.lineWidth = 2.8 * (1 - u * 0.55);
          c.beginPath();
          c.ellipse(px, RAIL_CY, rx, ry, 0, 0, Math.PI * 2);
          c.stroke();
          c.restore();
        }
      });

      function placeClash() {
        const w = box.clientWidth, h = box.clientHeight;
        aura.place(-padX, -padY, w + padX * 2, h + padY * 2, {
          cx: padX + w / 2,
          cy: padY + RAIL_CY,
          hw: w / 2 - RAIL_PAD,
          hh: 14,
          r: 14,
        });
      }
      layoutCallbacks.push(placeClash);
      placeClash();
      aura.snap(1);

      function spawnClashBolts(count, mode) {
        const w = box.clientWidth;
        const x0 = RAIL_PAD, x1 = w - RAIL_PAD;
        const cx = x0 + (x1 - x0) * (disp / 100);
        const isCyan = winSide >= 0;
        for (let i = 0; i < count; i++) {
          let bx1, by1, bx2, by2, width = 2.0, dur = 210, jag = 0.28;
          if (mode === 'break') {
            const capX = isCyan ? x1 : x0;
            const kind = Math.random();
            if (kind < 0.45) {
              bx1 = isCyan ? x0 + Math.random() * (w * 0.55) : x1 - Math.random() * (w * 0.55);
              bx2 = capX + winSide * (30 + Math.random() * 115);
              by1 = RAIL_CY + (Math.random() - 0.5) * 44;
              by2 = RAIL_CY + (Math.random() - 0.5) * 96;
              width = 2.8 + Math.random() * 0.9; dur = 250;
            } else {
              const ang = (Math.random() - 0.5) * 2.4 + (isCyan ? 0 : Math.PI);
              const len = 72 + Math.random() * 110;
              bx1 = capX; by1 = RAIL_CY;
              bx2 = capX + Math.cos(ang) * len;
              by2 = RAIL_CY + Math.sin(ang) * len * 0.78;
              width = 2.5; dur = 240; jag = 0.31;
            }
          } else if (mode === 'ovp') {
            bx1 = cx - winSide * (18 + Math.random() * 90);
            bx2 = cx + winSide * (28 + Math.random() * 95);
            by1 = RAIL_CY + (Math.random() - 0.5) * 52;
            by2 = RAIL_CY + (Math.random() - 0.5) * 68;
            width = 2.3; dur = 220;
          } else {
            const sx = 26 + surge * 24;
            const sy = 24 + surge * 18;
            bx1 = cx - sx * (0.4 + Math.random() * 0.7);
            bx2 = cx + sx * (0.4 + Math.random() * 0.7);
            by1 = RAIL_CY + (Math.random() - 0.5) * sy * 1.4;
            by2 = RAIL_CY + (Math.random() - 0.5) * sy * 1.4;
          }
          const goldRoll = (mode === 'break' || mode === 'ovp') && Math.random() < 0.36;
          fx.bolt(bx1, by1, bx2, by2, {
            dur, width, jag,
            midColor: goldRoll ? '#ffe878' : isCyan ? '#78f2ff' : '#ffd86b',
            outerColor: goldRoll ? '#e8194a' : isCyan ? '#1c4eff' : '#d9224a',
            outerColorDark: goldRoll ? '#ff9824' : isCyan ? '#38b6ff' : '#ff6a2b',
          });
        }
      }

      function enterStage(newSt, newSide, quiet = false) {
        clashStage = newSt;
        winSide = newSide;
        const isCyan = winSide >= 0;

        box.classList.toggle('ovp-cyan', compactActive() && clashStage === 1 && isCyan);
        box.classList.toggle('ovp-red',  compactActive() && clashStage === 1 && !isCyan);
        box.classList.toggle('brk-cyan', compactActive() && clashStage === 2 && isCyan);
        box.classList.toggle('brk-red',  compactActive() && clashStage === 2 && !isCyan);

        if (soloKey === 'slider') {
          const xSteps = document.getElementById('x-steps');
          if (xSteps) {
            xSteps.querySelectorAll('span[data-st]').forEach((sp) => {
              sp.classList.toggle('on', Number(sp.dataset.st) === clashStage);
            });
          }
        }

        const w = box.clientWidth;
        const x0 = RAIL_PAD, x1 = w - RAIL_PAD;
        const cx = x0 + (x1 - x0) * (target / 100);

        if (isCompact && !compactActive()) {
          setLiveStamp(null);
          return;
        }

        if (clashStage === 0) {
          setLiveStamp('ギギギッ!', { x: w * 0.5 + 78, y: RAIL_CY - 62, palette: 'cyan', size: 20, tilt: -10, tremble: 1.5 });
          line.textContent = 'Deadlock. Drag right or left to overpower and break the opposing beam.';
          return;
        }

        if (clashStage === 1) {
          setLiveStamp('押せッ!!', {
            x: isCyan ? w * 0.36 : w * 0.64,
            y: RAIL_CY - 66,
            palette: isCyan ? 'cyan' : 'solar',
            size: 25,
            tilt: isCyan ? -10 : 10,
            tremble: 2.0,
          });
          if (!quiet) {
            sound.beamPush();
            shake(stage, 8, 260);
            flashHot(cell, 1100);
            spawnClashBolts(4, 'ovp');
            spawnBeamRing(cx, winSide, {
              rx: 14, ry: 48,
              col: isCyan ? '#78f2ff' : '#ffe478',
              outer: isCyan ? '#1458ff' : '#e8194a',
              dur: 420,
            });
            fx.sparks(cx, RAIL_CY, {
              n: 26, speed: 290, dur: 480, debris: true, size: 4.4,
              colors: isCyan ? ['#38e4ff', '#1c64ff', '#ffffff', '#ffbe2e'] : ['#ffbe2e', '#e8194a', '#ffffff'],
            });
            spawnSfx(box, 'バチバチッ!!', {
              x: Math.max(92, Math.min(w - 92, cx)),
              y: RAIL_CY + 66,
              palette: isCyan ? 'cyan' : 'solar',
              size: 27,
              tilt: isCyan ? -11 : 11,
              dur: 780,
            });
          }
          line.textContent = isCyan
            ? 'OVERPOWERING — Cyan beam surging with helical ribbons & rail fractures!'
            : 'OVERPOWERING — Solar Crimson beam crushing the opposing beam!';
        } else if (clashStage === 2) {
          const capX = isCyan ? x1 : x0;
          setLiveStamp('完全撃破!!', {
            x: isCyan ? w * 0.36 : w * 0.64,
            y: RAIL_CY - 74,
            palette: isCyan ? 'cyan' : 'overdrive',
            size: 28,
            tilt: isCyan ? -10 : 10,
            tremble: 2.7,
          });
          lastAmbientSfx = performance.now() - 450;
          if (!quiet) {
            sound.beamBreak();
            shake(stage, 16, 440);
            rgbRecoil(box);
            flashHot(cell, 1600);
            fx.impactFrame(capX, RAIL_CY, {
              rMax: 185, spikes: 34, dur: 430,
              colors: isCyan ? ['#38e4ff', '#ffbe2e', '#ffffff', '#1c56ff'] : ['#ffbe2e', '#ff244e', '#ffffff', '#38e4ff'],
            });
            // Concentric tilted golden & cyan shockwave rings bursting down the beam!
            spawnBeamRing(capX - winSide * 62, winSide, { rx: 14, ry: 44, col: '#ffe878', outer: '#ff8a18', dur: 520 });
            spawnBeamRing(capX - winSide * 26, winSide, { rx: 18, ry: 60, col: '#78f2ff', outer: '#1462ff', dur: 560 });
            spawnBeamRing(capX + winSide * 2,  winSide, { rx: 20, ry: 68, col: '#ffffff', outer: isCyan ? '#24dcff' : '#e8194a', dur: 600 });
            fx.ring(capX, RAIL_CY, { r0: 20, r1: 172, dur: 480, color: '#ffe478', outerColor: isCyan ? '#1c64ff' : '#e8194a', width: 10 });
            spawnClashBolts(9, 'break');
            fx.sparks(capX, RAIL_CY, {
              n: 52, speed: 370, dur: 660, debris: true, size: 5.2,
              colors: isCyan ? ['#38e4ff', '#ffbe2e', '#ffffff', '#1c56ff'] : ['#ffbe2e', '#ff2450', '#ffffff', '#38e4ff'],
            });
            spawnSfx(box, 'ドォォォン!!', {
              x: isCyan ? w * 0.80 : w * 0.20,
              y: RAIL_CY + 72,
              palette: 'impact',
              size: 36,
              tilt: isCyan ? -11 : 11,
              dur: 1080,
            });
          }
          line.textContent = isCyan
            ? '100% MAX — BEAM BREAK FINISH! Right endcap obliterated!'
            : '0% BREAK — SOLAR BEAM FINISH! Left endcap obliterated!';
          announce(isCyan ? 'Beam Clash 100 percent Beam Break Finish' : 'Beam Clash 0 percent Solar Finish');
        }
      }

      function updateUI(val) {
        const w = box.clientWidth;
        const x0 = RAIL_PAD, x1 = w - RAIL_PAD;
        const cx = x0 + (x1 - x0) * (val / 100);
        if (thumb) thumb.style.left = cx + 'px';

        const clampedBadgeX = Math.max(66, Math.min(w - 72, cx));
        badge.style.left = clampedBadgeX + 'px';
        if (clashStage === 2) {
          badge.textContent = winSide >= 0 ? '100% MAX!' : '0% BREAK!';
        } else {
          badge.textContent = Math.round(val) + '%';
        }
        badge.classList.toggle('red-lead', val < 48);
        const tilt = Math.max(-18, Math.min(18, -10 - vel * 0.42));
        badge.style.transform = `translateX(-50%) skewX(${tilt.toFixed(1)}deg) scale(${(1 + surge * 0.08).toFixed(3)})`;
        return cx;
      }

      function applyValue(next, fromUser = true, quiet = false) {
        const clamped = Math.max(0, Math.min(100, next));
        const delta = clamped - target;
        target = clamped;
        input.value = String(Math.round(clamped));
        vel = vel * 0.42 + delta * 0.85;
        surge = Math.min(1.5, surge + Math.abs(delta) * 0.08 + 0.35);
        if (!quiet && compactActive()) flashHot(cell, 750);

        const w = box.clientWidth;
        const cx = RAIL_PAD + (w - RAIL_PAD * 2) * (target / 100);
        const now = performance.now();

        const dist = Math.abs(target - 50);
        const side = target >= 50 ? 1 : -1;
        const wantSt = dist >= 46 ? 2 : dist >= 18 ? 1 : 0;

        if (wantSt !== clashStage || (wantSt > 0 && side !== winSide)) {
          enterStage(wantSt, side, quiet || (isCompact && !compactActive()));
        }

        if (!quiet && compactActive() && fromUser && Math.abs(delta) >= 2 && now - lastSpark > 45) {
          lastSpark = now;
          const pushDir = delta > 0 ? 0 : Math.PI;
          fx.sparks(cx, RAIL_CY, {
            n: 8,
            speed: 205 + Math.abs(delta) * 9,
            dur: 360,
            dir: pushDir + (Math.random() < 0.5 ? -1.15 : 1.15),
            spread: 1.4,
            colors: delta > 0 ? ['#38e4ff', '#1c64ff', '#ffffff'] : ['#ffbe2e', '#ff2450', '#ffffff'],
            gravity: 85,
            size: 3.6,
          });
          if (Math.abs(delta) >= 5 && now - lastSfxPop > 380) {
            lastSfxPop = now;
            sound.beamSweep(target / 100);
          }
        }
      }

      // Dramatic scripted Beam Clash struggle curve (50% Deadlock -> back-and-forth -> 82% Overpower -> 100% Beam Break!)
      function startDemo() {
        demoStart = performance.now();
        clashStage = -1;
        stageBlend = 0;
        crackAlpha = 0;
        applyValue(50, false, true);
        disp = 50;
        enterStage(0, 1, true);
      }

      function evalDemoCurve(elapsedSec) {
        // Keyframes [tSec, value]
        const kf = [
          [0.00, 50],
          [0.45, 46],
          [0.85, 55],
          [1.20, 49],
          [1.55, 63],
          [1.95, 76],
          [2.45, 84],
          [2.95, 79],
          [3.35, 92],
          [3.65, 100],
          [6.30, 100],
        ];
        for (let i = 0; i < kf.length - 1; i++) {
          const [t0, v0] = kf[i];
          const [t1, v1] = kf[i + 1];
          if (elapsedSec <= t1) {
            const u = Math.max(0, Math.min(1, (elapsedSec - t0) / Math.max(0.001, t1 - t0)));
            const ease = u * u * (3 - 2 * u);
            return v0 + (v1 - v0) * ease;
          }
        }
        return 100;
      }

      box.addEventListener('pointerenter', () => {
        hovering = true;
        if (isCompact) {
          placeClash();
          enterStage(clashStage, winSide, true);
        }
      });
      box.addEventListener('pointerleave', () => {
        hovering = false;
        if (isCompact && !dragging && demoStart < 0) {
          setLiveStamp(null);
          surge = 0;
          box.classList.remove('ovp-cyan', 'ovp-red', 'brk-cyan', 'brk-red');
        }
      });
      input.addEventListener('pointerdown', () => { demoStart = -1; dragging = true; surge = Math.max(surge, 0.75); });
      window.addEventListener('pointerup', () => {
        dragging = false;
        if (isCompact && !hovering && demoStart < 0) {
          setLiveStamp(null);
          surge = 0;
          box.classList.remove('ovp-cyan', 'ovp-red', 'brk-cyan', 'brk-red');
        }
      });
      input.addEventListener('input', () => { demoStart = -1; applyValue(+input.value, true, false); });

      stage.querySelectorAll('.clash-chips .chip[data-cs]').forEach((ch) => {
        ch.addEventListener('click', () => {
          const mode = ch.dataset.cs;
          if (mode === 'demo') startDemo();
          else {
            demoStart = -1;
            applyValue(+mode, true, false);
          }
        });
      });

      const AMBIENT_CLASH_JP = [
        { txt: 'バリバリッ!', pal: 'cyan' },
        { txt: 'ゴゴゴゴ!!', pal: 'solar' },
        { txt: 'バチッ!', pal: 'cyan' },
      ];

      // Start cleanly in Deadlock (or calm sleek rail in compact mode until hovered/dragged)
      enterStage(0, 1, true);

      (function clashTick(now) {
        if (!ctx.host.isConnected) return;
        requestAnimationFrame(clashTick);

        if (demoStart >= 0) {
          const elSec = (now - demoStart) / 1000;
          const v = evalDemoCurve(elSec);
          applyValue(v, false, false);
          if (elSec > 6.35) demoStart = -1;
        }

        const isActive = compactActive();
        disp += (target - disp) * (state.stepped ? 0.36 : 0.24);
        vel *= 0.86;
        const dist = Math.abs(disp - 50);
        const wantBlend = !isActive ? 0 : clashStage === 2 ? 2.0 : clashStage === 1 ? Math.min(1.0, (dist - 14) / 26) : 0;
        stageBlend += (wantBlend - stageBlend) * 0.16;

        const baseSurge = !isActive ? 0 : clashStage === 2 ? 1.35 : clashStage === 1 ? 0.85 : dragging ? 0.60 : 0.18;
        surge = Math.max(baseSurge, surge * 0.92);

        const cx = updateUI(disp);
        if (!isActive) {
          aura.on = false;
          clashRibbon.on = false;
          aura.level = 0;
          aura.p3 = 0.05;
          return;
        }

        aura.on = true;
        aura.p1 = padX + cx;
        aura.p2 = Math.max(-1, Math.min(1, vel * 0.08 + (disp - 50) / 42));
        aura.p3 = surge;
        aura.level = stageBlend;
        aura.speed = 1.15 + stageBlend * 0.55;

        // Plate 03 · Tapered Calligraphic Elemental Brush Ribbon wrapping the clash rail core!
        const rw = isCompact ? 164 : 260, rh = isCompact ? 96 : 160;
        clashRibbon.place(cx - rw * 0.5, RAIL_CY - rh * 0.5, rw, rh, {
          cx: rw * 0.5,
          cy: rh * 0.5,
          hw: isCompact ? 44 : 66,
          hh: isCompact ? 10 : 14,
          r: isCompact ? 10 : 14,
        });
        const baseRib = soloKey ? 0.84 : ((clashStage > 0 || dragging) ? 0.88 : 0.58);
        clashRibbon.level = baseRib + Math.min(0.58, stageBlend * 0.28 + surge * 0.18);
        clashRibbon.p1 = Math.min(1, surge * 0.65);
        clashRibbon.p2 = elStyleIdx(state.el);
        clashRibbon.snap(1);

        // Keep Deadlock stamp anchored cleanly right of the 50% badge (zero overlap!)
        if (clashStage === 0 && liveStamp?.el) {
          const w = box.clientWidth;
          liveStamp.el.style.left = Math.min(w - 52, cx + 82) + 'px';
        }

        if (aura.visible) {
          const boltGap = clashStage === 2 ? 115 : clashStage === 1 ? 210 : dragging ? 160 : 760;
          if (now - lastBolt > boltGap + Math.random() * (clashStage === 2 ? 85 : 180)) {
            lastBolt = now;
            if (clashStage === 2) spawnClashBolts(Math.random() < 0.5 ? 3 : 4, 'break');
            else if (clashStage === 1) spawnClashBolts(2, 'ovp');
            else spawnClashBolts(1, 'deadlock');
          }

          // Continuous vertical tilted shockwave rings pulsing along the blasting beam!
          if (clashStage >= 1) {
            const ringGap = clashStage === 2 ? 320 : 680;
            if (now - lastWaveRing > ringGap) {
              lastWaveRing = now;
              const w = box.clientWidth;
              const isCyan = winSide >= 0;
              const x0 = RAIL_PAD, x1 = w - RAIL_PAD;
              const spawnX = clashStage === 2
                ? (isCyan ? x1 - 44 : x0 + 44)
                : (cx - winSide * 34);
              const gold = Math.random() < 0.45;
              spawnBeamRing(spawnX, winSide, {
                rx: clashStage === 2 ? 16 : 11,
                ry: clashStage === 2 ? 56 : 36,
                col: gold ? '#ffe878' : '#78f2ff',
                outer: gold ? '#ff8a18' : '#1462ff',
                dur: clashStage === 2 ? 480 : 420,
              });
            }
          }

          // Ambient Japanese manga bursts during Beam Break Overdrive!
          if (clashStage === 2 && now - lastAmbientSfx > 1250) {
            lastAmbientSfx = now;
            const w = box.clientWidth;
            const pick = AMBIENT_CLASH_JP[ambientIdx++ % AMBIENT_CLASH_JP.length];
            const topSide = ambientIdx % 2 === 0;
            spawnSfx(box, pick.txt, {
              x: winSide >= 0 ? (topSide ? w * 0.24 : w * 0.84) : (topSide ? w * 0.76 : w * 0.16),
              y: topSide ? RAIL_CY - 74 : RAIL_CY + 58,
              palette: pick.pal,
              size: 21,
              tilt: winSide >= 0 ? -12 : 12,
              dur: 740,
            });
          }
        }
      })(performance.now());

      api.slider = {
        get value() { return target; },
        get stage() { return clashStage; },
        demo: startDemo,
        set(v) {
          const clampedVal = Math.max(0, Math.min(100, +v));
          target = clampedVal;
          disp = clampedVal;
          demoStart = -1;
          applyValue(clampedVal, false, true);
        },
      };
    })();
  }

  // <aura-slider value="50" label="Balance">  ·  .value 0–100  ·  change event when the user lets go
  bridge({ root, emit }) {
    const input = this._input = root.querySelector('input[type=range]');
    input.addEventListener('change', () => emit('change', this.value));
    if (this.getAttribute('label')) input.setAttribute('aria-label', this.getAttribute('label'));
    if (this.hasAttribute('value')) this.set(+this.getAttribute('value'));
  }
  get value() { return +this._input.value; }
  set value(v) { this.set(Math.max(0, Math.min(100, +v))); }
}

define('aura-slider', AuraSlider);

return AuraSlider;
})();

// --- controls/meter.js ---
const AuraMeter = (() => {
// <aura-meter>: generated from the Aura Clash showcase, then edited by hand. See meter/README.md.

const markup = `
<div class="stage" id="s-meter">
  <div class="meter-wrap">
    <div class="meter" role="progressbar" aria-label="Super meter" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0" tabindex="0">
      <div class="lv">LV.0</div>
      <div class="pill">
        <div class="fill"></div>
        <i class="seg" style="left:33.33%"></i>
        <i class="seg" style="left:66.66%"></i>
        <b class="num" style="left:16.66%">1</b>
        <b class="num" style="left:50%">2</b>
        <b class="num" style="left:83.33%">3</b>
      </div>
    </div>
    <div class="meter-chips" aria-label="Jump to meter level">
      <button class="chip" type="button" data-lv="replay">Replay</button>
      <button class="chip" type="button" data-lv="1">LV.1</button>
      <button class="chip" type="button" data-lv="2">LV.2</button>
      <button class="chip" type="button" data-lv="3">LV.3 Max</button>
    </div>
  </div>
</div>
<p class="line" id="l-meter">Charging super gauge. Click bar or pick a stage.</p>
`;

class AuraMeter extends AuraElement {
  static key = 'meter';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-meter');
      const cell = stage.closest('.cell');
      const meter = stage.querySelector('.meter');
      const pill = meter.querySelector('.pill');
      const fill = meter.querySelector('.fill');
      const lvEl = meter.querySelector('.lv');
      const line = document.getElementById('l-meter');

      const isCompact = ctx.host.hasAttribute('compact');
      const isProgressMode = ctx.host.getAttribute('mode') === 'progress';
      const PILL_TOP = isCompact ? 30 : 140;
      const PILL_H = isCompact ? 24 : 36;
      const PILL_CY = PILL_TOP + PILL_H / 2;
      const padX = isCompact ? 110 : 136;
      const padTop = isCompact ? 96 : 104;
      const padBot = isCompact ? 76 : 92;

      const aura = makeAura(meter, { mode: 'flameBar', palette: 'solar', height: isCompact ? 12 : 20, speed: 1.3, z: 4 });
      const fxBack = makeFx(meter, { z: 2, bleed: 140 }); // cracked molten ground, rear tapered ribbons, speedlines, levitating rocks
      const fx = makeFx(meter, { z: 7, bleed: 160 });     // front tapered ribbons, stepped-leader plasma storm, impacts

      let progress = 0;
      let targetProg = isProgressMode ? 0 : 100;
      let level = 0;
      let customStatus = ctx.host.getAttribute('status-text') || '';
      let autoCharging = !isProgressMode && ctx.host.hasAttribute('demo') && (!soloKey || soloKey === 'meter');
      let crackAlpha = 0;
      let speedAlpha = 0;
      let lastBoltAt = 0;
      let lastEmberAt = 0;
      let lastPulseAt = 0;
      let lastTensionAt = 0;
      let lastAmbientSfxAt = 0;
      let liveStamp = null;

      if (isProgressMode) {
        meter.classList.add('is-progress-mode');
        meter.removeAttribute('tabindex');
      }

      function applyStagesAttr() {
        const raw = ctx.host.getAttribute('stages');
        if (!raw) return;
        const parts = raw.split('|').map((s) => s.trim());
        const nums = pill.querySelectorAll('.num');
        nums.forEach((el, idx) => {
          if (parts[idx]) el.textContent = parts[idx];
        });
      }
      applyStagesAttr();

      function renderLvLabel() {
        if (isProgressMode) {
          lvEl.textContent = customStatus || `${Math.round(progress)}%`;
          return;
        }
        const labels = ['LV.0', 'LV.1', 'LV.2', 'LV.3 MAX!'];
        lvEl.textContent = labels[level] || 'LV.3 MAX!';
      }

      const getPillW = () => Math.max(120, pill.offsetWidth || meter.clientWidth);

      function setLiveStamp(text, opts) {
        if (liveStamp) { liveStamp.remove(); liveStamp = null; }
        if (text) liveStamp = mountLiveSfx(meter, text, opts);
      }

      // Deterministic tapered ground fissures radiating under & around the bar from LV.2 onward!
      const fissures = [
        { ox: 0.14, a: 2.32, len: 84,  w: 5.0, minLv: 2, kinks: [0.10, -0.14, 0.08] },
        { ox: 0.34, a: 1.92, len: 74,  w: 4.5, minLv: 2, kinks: [-0.09, 0.12, -0.07] },
        { ox: 0.52, a: 1.54, len: 92,  w: 5.6, minLv: 2, kinks: [0.08, -0.11, 0.10] },
        { ox: 0.68, a: 1.18, len: 78,  w: 4.8, minLv: 2, kinks: [-0.11, 0.09, -0.08] },
        { ox: 0.86, a: 0.78, len: 88,  w: 5.2, minLv: 2, kinks: [0.09, 0.12, -0.10] },
        { ox: 0.04, a: 2.75, len: 105, w: 6.0, minLv: 3, kinks: [-0.08, 0.14, -0.10] },
        { ox: 0.96, a: 0.38, len: 108, w: 6.0, minLv: 3, kinks: [0.08, -0.14, 0.10] },
        { ox: 0.24, a: 2.08, len: 66,  w: 4.2, minLv: 3, kinks: [0.12, -0.08, 0.06] },
        { ox: 0.78, a: 0.96, len: 72,  w: 4.4, minLv: 3, kinks: [-0.12, 0.08, -0.06] },
        { ox: 0.44, a: 1.72, len: 64,  w: 4.0, minLv: 3, kinks: [-0.07, -0.11, 0.09] },
        { ox: 0.60, a: 1.34, len: 68,  w: 4.2, minLv: 3, kinks: [0.07, 0.11, -0.09] },
      ];

      // 30 jagged levitating boulders + supersonic vertical ki-spears tearing upward from LV.2 -> LV.3!
      const rocks = [...Array(30)].map((_, i) => ({
        x: -0.12 + (i / 29) * 1.24 + (Math.random() - 0.5) * 0.04,
        y: Math.random(),
        vy: 0.38 + Math.random() * 0.65,
        sz: 3.8 + Math.random() * 6.2,
        rot: Math.random() * 6.28,
        rv: (Math.random() - 0.5) * 8.5,
        isShard: i % 3 === 0,
        col: i % 3 === 0 ? '#ffdf58' : i % 2 === 0 ? '#ff3358' : '#38e4ff',
        alpha: 0,
      }));

      // Razor-tapered calligraphic 3D helical energy ribbons with organic whip turbulence
      function drawHelixRibbon(c, w, T, dark, pass, { phase, speed, color, core, ampY, width, alpha }) {
        if (alpha <= 0.01) return;
        const steps = 48;
        const t = T * 0.001 * speed + phase;
        const xPad = 42;
        const span = w + xPad * 2;
        const turns = 2.4;

        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';

        let seg = [];
        const flush = () => {
          if (seg.length < 3) { seg = []; return; }
          const drawTaperPoly = (maxW, fill, a) => {
            const top = [], bot = [];
            for (let j = 0; j < seg.length; j++) {
              const f = j / (seg.length - 1);
              const taper = Math.pow(Math.sin(f * Math.PI), 0.78);
              const hw = maxW * taper * 0.5;
              const p0 = seg[Math.max(0, j - 1)];
              const p1 = seg[Math.min(seg.length - 1, j + 1)];
              const tx = p1[0] - p0[0], ty = p1[1] - p0[1];
              const tl = Math.hypot(tx, ty) || 1;
              const nx = -ty / tl, ny = tx / tl;
              top.push([seg[j][0] + nx * hw, seg[j][1] + ny * hw]);
              bot.push([seg[j][0] - nx * hw, seg[j][1] - ny * hw]);
            }
            c.beginPath();
            c.moveTo(top[0][0], top[0][1]);
            for (let j = 1; j < top.length; j++) c.lineTo(top[j][0], top[j][1]);
            for (let j = bot.length - 1; j >= 0; j--) c.lineTo(bot[j][0], bot[j][1]);
            c.closePath();
            c.globalAlpha = a * alpha;
            c.fillStyle = fill;
            c.fill();
          };
          drawTaperPoly(width * (dark ? 3.2 : 2.1), color, dark ? 0.24 : 0.22);
          drawTaperPoly(width * 1.15, color, 0.86);
          drawTaperPoly(width * 0.42, core, 0.98);
          seg = [];
        };

        for (let i = 0; i <= steps; i++) {
          const u = i / steps;
          const env = Math.sin(u * Math.PI);
          const ang = u * Math.PI * 2 * turns - t * 6.5;
          const z = Math.cos(ang);
          const want = pass === 'front' ? z >= -0.06 : z <= 0.06;
          if (want) {
            const px = -xPad + u * span;
            const whip = Math.sin(u * 17 - t * 14) * 5.2 * env;
            const py = PILL_CY + Math.sin(ang) * ampY * (0.42 + 0.68 * env) - env * 12 + whip;
            seg.push([px, py]);
          } else {
            flush();
          }
        }
        flush();
        c.restore();
      }

      // Persistent BACK layer: molten ground cracks, radial manga speedlines, rear tapered ribbons, levitating rocks
      fxBack.addPersistent((c, T, dark) => {
        const w = getPillW();
        const wantCrack = level >= 3 ? 1.0 : level === 2 ? 0.72 : 0;
        crackAlpha += (wantCrack - crackAlpha) * 0.1;

        if (crackAlpha > 0.02) {
          const pulse = 0.72 + 0.28 * Math.sin(T * 0.012);
          c.save();
          const scorch = c.createRadialGradient(w * 0.5, PILL_CY + 14, 16, w * 0.5, PILL_CY + 24, w * 0.64);
          scorch.addColorStop(0, dark ? `rgba(255, 110, 24, ${0.28 * crackAlpha * pulse})` : `rgba(38, 22, 48, ${0.24 * crackAlpha})`);
          scorch.addColorStop(0.55, dark ? `rgba(232, 25, 74, ${0.12 * crackAlpha})` : `rgba(232, 60, 24, ${0.08 * crackAlpha})`);
          scorch.addColorStop(1, 'rgba(0,0,0,0)');
          c.fillStyle = scorch;
          c.beginPath();
          c.ellipse(w * 0.5, PILL_CY + 24, w * 0.66, 56, 0, 0, Math.PI * 2);
          c.fill();

          for (const f of fissures) {
            if (level < f.minLv) continue;
            const x0 = f.ox * w;
            const y0 = PILL_TOP + PILL_H - 2;
            const lenScale = level >= 3 ? 1.12 : 0.76;
            const spine = [[x0, y0]];
            let ang = f.a;
            for (let s = 0; s < f.kinks.length; s++) {
              ang += f.kinks[s];
              const r = (f.len * lenScale * (s + 1)) / f.kinks.length;
              spine.push([x0 + Math.cos(ang) * r, y0 + Math.sin(ang) * r * 0.72]);
            }

            const left = [], right = [];
            for (let i = 0; i < spine.length; i++) {
              const u = i / (spine.length - 1);
              const hw = f.w * (level >= 3 ? 1.18 : 0.9) * Math.pow(1 - u, 1.3) * 0.5;
              const pCur = spine[i];
              const pRef = spine[Math.min(spine.length - 1, i + 1)];
              const pPrev = spine[Math.max(0, i - 1)];
              const tx = pRef[0] - pPrev[0], ty = pRef[1] - pPrev[1];
              const tl = Math.hypot(tx, ty) || 1;
              const nx = -ty / tl, ny = tx / tl;
              left.push([pCur[0] + nx * hw, pCur[1] + ny * hw]);
              right.push([pCur[0] - nx * hw, pCur[1] - ny * hw]);
            }
            c.globalAlpha = crackAlpha;
            c.fillStyle = dark ? '#1a1226' : '#21182c';
            c.beginPath();
            c.moveTo(left[0][0], left[0][1]);
            for (let i = 1; i < left.length; i++) c.lineTo(left[i][0], left[i][1]);
            for (let i = right.length - 1; i >= 0; i--) c.lineTo(right[i][0], right[i][1]);
            c.closePath();
            c.fill();

            c.strokeStyle = level >= 3 ? '#ffcb38' : '#ff6a22';
            c.lineWidth = level >= 3 ? 1.8 : 1.1;
            c.globalAlpha = crackAlpha * pulse * (level >= 3 ? 0.95 : 0.65);
            c.beginPath();
            c.moveTo(spine[0][0], spine[0][1]);
            for (let i = 1; i < spine.length - 1; i++) c.lineTo(spine[i][0], spine[i][1]);
            c.stroke();
          }
          c.restore();
        }

        const wantSpeed = level >= 3 ? 1.0 : level === 2 ? 0.45 : 0;
        speedAlpha += (wantSpeed - speedAlpha) * 0.1;
        if (speedAlpha > 0.02) {
          const cx = w * 0.5, cy = PILL_CY - 12;
          const lineCount = level >= 3 ? 28 : 16;
          const jitterStep = Math.floor(T / 70);
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          for (let i = 0; i < lineCount; i++) {
            const seed = Math.sin(i * 12.9898 + jitterStep * 78.233) * 43758.5453;
            const rand = seed - Math.floor(seed);
            const a = (i / lineCount) * Math.PI * 2 + (rand - 0.5) * 0.14;
            const rIn = (148 + rand * 48) * (Math.abs(Math.cos(a)) * 0.76 + 0.54);
            const rOut = rIn + (44 + rand * 54) * (level >= 3 ? 1.15 : 0.75);
            const isCyan = i % 4 === 0;
            const col = isCyan ? '#38e4ff' : (i % 2 === 0 ? '#ffbe2e' : (dark ? '#ff2a55' : '#261b34'));
            c.strokeStyle = col;
            c.globalAlpha = speedAlpha * (0.28 + 0.40 * rand) * (dark ? 0.85 : 0.58);
            c.lineWidth = 1.2 + rand * 2.0;
            c.beginPath();
            c.moveTo(cx + Math.cos(a) * rIn, cy + Math.sin(a) * rIn * 0.54);
            c.lineTo(cx + Math.cos(a) * rOut, cy + Math.sin(a) * rOut * 0.54);
            c.stroke();
          }
          c.restore();
        }

        const elMb = getElement();
        if (level >= 2) {
          drawHelixRibbon(c, w, T, dark, 'back', {
            phase: 0, speed: level >= 3 ? 1.45 : 0.9,
            color: elMb.hex.pri, core: elMb.hex.light,
            ampY: level >= 3 ? 52 : 34, width: level >= 3 ? 6.2 : 4.2,
            alpha: level >= 3 ? 0.90 : 0.65,
          });
        }
        if (level >= 3) {
          drawHelixRibbon(c, w, T, dark, 'back', {
            phase: Math.PI, speed: -1.65,
            color: elMb.hex.sec, core: '#ffffff',
            ampY: 58, width: 5.2, alpha: 0.88,
          });
        }

        const wantRock = level >= 3 ? 1.0 : level === 2 ? 0.85 : level === 1 ? 0.35 : 0;
        const dt = 0.016;
        const spdM = level >= 3 ? 2.35 : level === 2 ? 1.45 : 0.75;

        for (const r of rocks) {
          r.alpha += (wantRock - r.alpha) * 0.1;
          if (r.alpha < 0.02) continue;
          r.y += r.vy * spdM * dt;
          if (r.y > 1.0) {
            r.y = 0;
            r.x = -0.14 + Math.random() * 1.28;
          }
          r.rot += r.rv * spdM * dt;

          const px = r.x * w + Math.sin(T * 0.007 + r.rot) * (level >= 3 ? 11 : 6);
          const py = PILL_CY + 58 - r.y * (level >= 3 ? 240 : level === 2 ? 175 : 100);
          const fade = Math.sin(r.y * Math.PI) * r.alpha;
          const s = r.sz * (level >= 3 ? 1.25 : level === 2 ? 1.05 : 0.75);

          c.save();
          c.translate(px, py);
          c.globalAlpha = fade * (r.isShard ? 0.96 : 0.92);
          if (r.isShard) {
            if (dark) c.globalCompositeOperation = 'lighter';
            const hLen = s * (level >= 3 ? 6.2 : 4.0);
            const g = c.createLinearGradient(0, -hLen, 0, hLen * 0.4);
            g.addColorStop(0, '#ffffff');
            g.addColorStop(0.45, r.col);
            g.addColorStop(1, 'rgba(255,200,50,0)');
            c.fillStyle = g;
            c.beginPath();
            c.moveTo(0, -hLen);
            c.lineTo(s * 0.42, 0);
            c.lineTo(0, hLen * 0.45);
            c.lineTo(-s * 0.42, 0);
            c.closePath();
            c.fill();
          } else {
            c.rotate(r.rot);
            c.fillStyle = dark ? '#3c3458' : '#352c48';
            c.strokeStyle = level >= 3 ? '#ffda48' : level === 2 ? '#ff8828' : '#17121f';
            c.lineWidth = level >= 3 ? 1.8 : 1.35;
            c.beginPath();
            c.moveTo(-s, s * 0.35);
            c.lineTo(-s * 0.3, -s * 0.85);
            c.lineTo(s * 0.9, -s * 0.3);
            c.lineTo(s * 0.48, s * 0.75);
            c.closePath();
            c.fill();
            c.stroke();
          }
          c.restore();
        }
      });

      // Persistent FRONT layer: sleek tapered 3D helix plasma ribbons crossing cleanly OVER the pill!
      fx.addPersistent((c, T, dark) => {
        const w = getPillW();
        const el = getElement();
        if (level >= 2) {
          drawHelixRibbon(c, w, T, dark, 'front', {
            phase: 0, speed: level >= 3 ? 1.45 : 0.9,
            color: el.hex.pri, core: el.hex.light,
            ampY: level >= 3 ? 52 : 34, width: level >= 3 ? 6.2 : 4.2,
            alpha: level >= 3 ? 0.94 : 0.72,
          });
        }
        if (level >= 3) {
          drawHelixRibbon(c, w, T, dark, 'front', {
            phase: Math.PI, speed: -1.65,
            color: el.hex.sec, core: '#ffffff',
            ampY: 58, width: 5.2, alpha: 0.92,
          });
        }
      });

      function placeMeterAura() {
        const w = getPillW();
        aura.place(-padX, -padTop, w + padX * 2, PILL_TOP + PILL_H + padTop + padBot, {
          cx: padX + w / 2,
          cy: padTop + PILL_CY,
          hw: w / 2,
          hh: PILL_H / 2,
          r: PILL_H / 2,
        });
        aura.p1 = padX + (progress / 100) * w;
      }
      layoutCallbacks.push(placeMeterAura);
      placeMeterAura();
      if (typeof ResizeObserver === 'function') {
        let lastPillW = pill.offsetWidth || 0;
        new ResizeObserver(() => {
          const nw = pill.offsetWidth || 0;
          if (nw > 0 && nw !== lastPillW) {
            lastPillW = nw;
            placeMeterAura();
          }
        }).observe(pill);
      }

      function spawnMeterBolt(count = 1, mode = 'normal') {
        const w = getPillW();
        const fillX = Math.max(40, (progress / 100) * w);
        for (let i = 0; i < count; i++) {
          let x1, y1, x2, y2, width = 2.2, dur = 230, jag = 0.26;
          if (mode === 'ultra' || mode === 'wild') {
            const isUltra = mode === 'ultra';
            const kind = Math.random();
            if (kind < 0.34) {
              x1 = -34 + Math.random() * (w * 0.36);
              x2 = w * 0.60 + Math.random() * (w * 0.54);
              y1 = PILL_CY + (Math.random() - 0.5) * (isUltra ? 88 : 60);
              y2 = PILL_CY + (Math.random() - 0.5) * (isUltra ? 96 : 66);
              width = isUltra ? 2.9 + Math.random() * 1.0 : 2.4;
              dur = 270; jag = 0.28;
            } else if (kind < 0.62) {
              x1 = 12 + Math.random() * (w - 24);
              x2 = x1 + (Math.random() - 0.5) * 145;
              y1 = PILL_CY + (Math.random() - 0.5) * 24;
              y2 = PILL_TOP - (isUltra ? 76 + Math.random() * 88 : 54 + Math.random() * 54);
              width = isUltra ? 2.6 : 2.1;
              dur = 230; jag = 0.31;
            } else if (kind < 0.84) {
              const rightSide = Math.random() < 0.5;
              x1 = rightSide ? w - 6 : 6;
              x2 = rightSide ? w + (isUltra ? 82 + Math.random() * 56 : 48 + Math.random() * 38)
                             : -(isUltra ? 82 + Math.random() * 56 : 48 + Math.random() * 38);
              y1 = PILL_CY + (Math.random() - 0.5) * 20;
              y2 = PILL_CY + (Math.random() - 0.5) * (isUltra ? 105 : 70);
              width = isUltra ? 2.8 : 2.2;
              dur = 240; jag = 0.29;
            } else {
              x1 = 24 + Math.random() * (w - 48);
              x2 = x1 + (Math.random() - 0.5) * 95;
              y1 = PILL_TOP + PILL_H;
              y2 = PILL_TOP + PILL_H + (isUltra ? 54 + Math.random() * 44 : 38 + Math.random() * 28);
              width = 2.4; dur = 220; jag = 0.30;
            }
          } else {
            const span = 65 + Math.random() * 145;
            x1 = Math.max(8, Math.random() * Math.max(20, fillX - span * 0.45));
            x2 = Math.min(fillX + 24, x1 + span);
            y1 = PILL_CY - 6 + (Math.random() - 0.5) * 44;
            y2 = PILL_CY + (Math.random() - 0.5) * 52;
          }

          const elM = getElement();
          const alt = Math.random() < 0.45;
          fx.bolt(x1, y1, x2, y2, {
            dur, width, jag,
            midColor: alt ? elM.hex.light : elM.hex.boltMid,
            outerColor: alt ? elM.hex.sec : elM.hex.boltOut,
            outerColorDark: alt ? elM.hex.sec : elM.hex.boltDark,
          });
        }
      }

      function enterLevel(newLv, quiet = false) {
        level = newLv;
        renderLvLabel();
        meter.classList.toggle('l1', level === 1);
        meter.classList.toggle('l2', level === 2);
        meter.classList.toggle('l3', level === 3);
        if (!isProgressMode && (!soloKey || soloKey === 'meter')) {
          const xSteps = document.getElementById('x-steps');
          if (xSteps) {
            xSteps.querySelectorAll('span[data-st]').forEach((sp) => {
              sp.classList.toggle('on', Number(sp.dataset.st) === level);
            });
          }
        }

        lvEl.classList.remove('pop');
        void lvEl.offsetWidth;
        if (level > 0) {
          lvEl.classList.add('pop');
          setTimeout(() => lvEl.classList.remove('pop'), 320);
        }

        const w = getPillW();
        const edgeX = (progress / 100) * w;
        const elL = getElement();
        const canFx = !quiet && pill.offsetWidth > 0;

        if (level === 0) {
          aura.setPalette(elL.aura);
          aura.height = isProgressMode && progress > 1 ? 24 : 18;
          aura.level = isProgressMode && progress > 1 ? 0.75 : 0.35;
          aura.speed = isProgressMode && progress > 1 ? 1.35 : 1.2;
          aura.on = isProgressMode && progress > 1;
          setLiveStamp(null);
          if (!isProgressMode) line.textContent = 'Charging super gauge. Click bar or pick a stage.';
          return;
        }

        if (level === 1) {
          aura.setPalette(elL.aura);
          aura.height = 36;
          aura.level = 1.15;
          aura.speed = 1.55;
          aura.on = true;
          setLiveStamp(null);
          if (canFx) {
            sound.levelUp(1);
            shake(meter, 3.5, 160);
            fx.ring(edgeX, PILL_CY, { r0: 10, r1: 66, dur: 320, color: elL.hex.sec, outerColor: elL.hex.pri, width: 6.5 });
            fx.glint(edgeX, PILL_CY, { r: 26, dur: 240, color: elL.hex.light });
            spawnMeterBolt(1, 'normal');
            fx.sparks(edgeX, PILL_CY, { n: 14, speed: 210, dur: 400, dir: -Math.PI * 0.72, spread: 1.5, colors: elL.hex.sparks });
            spawnSfx(meter, 'ゴッ!', { x: edgeX + 18, y: PILL_TOP - 42, palette: elL.sfx, size: 22, tilt: -10, dur: 580 });
          }
          line.textContent = `LV.1 — ${elL.label} ki ignited.`;
        } else if (level === 2) {
          // 2ND NOTCH: ALL HELL BREAKS LOOSE WITH BOLD JAPANESE MANGA BURSTS!
          aura.setPalette(elL.aura);
          aura.height = 74;
          aura.level = 2.28;
          aura.speed = 2.3;
          aura.on = true;
          setLiveStamp('ゴゴゴッ!', { x: w * 0.78, y: PILL_TOP - 68, palette: elL.sfx, size: 26, tilt: -9, tremble: 1.8 });
          if (canFx) {
            flashHot(cell, 1200);
            sound.levelUp(2);
            sound.unleash();
            shake(stage, 10, 300);
            fx.impactFrame(edgeX, PILL_CY, { rMax: 165, spikes: 28, dur: 420, colors: [elL.hex.pri, elL.hex.sec, elL.hex.light, '#ffffff'] });
            fx.ring(edgeX, PILL_CY, { r0: 16, r1: 156, dur: 400, color: elL.hex.sec, outerColor: elL.hex.pri, width: 9.5 });
            fx.ring(edgeX, PILL_CY, { r0: 20, r1: 148, dur: 350, color: elL.hex.light, outerColor: elL.hex.pri, width: 6, aspect: 0.36, tilt: -0.18 });
            spawnMeterBolt(5, 'wild');
            fx.sparks(edgeX, PILL_CY, { n: 34, speed: 320, dur: 560, debris: true, size: 4.8, colors: elL.hex.sparks });
            spawnSfx(meter, 'バチバチッ!!', { x: Math.min(w - 50, edgeX), y: PILL_TOP - 92, palette: elL.sfx, size: 29, tilt: -11, dur: 820 });
          }
          line.textContent = 'LV.2 — Ground cracking, plasma ribbons & lightning storm!';
        } else if (level === 3) {
          // LV.3 MAX: COLOSSAL JAPANESE MANGA BURSTS & LIVING OVERDRIVE!
          aura.setPalette(elL.aura);
          aura.height = 98;
          aura.level = 3.0;
          aura.speed = 3.0;
          aura.on = true;
          setLiveStamp('極・限界突破!!', { x: w * 0.74, y: PILL_TOP - 74, palette: elL.id === 'solar' ? 'overdrive' : elL.sfx, size: 29, tilt: -10, tremble: 2.8 });
          lastAmbientSfxAt = performance.now() - 480;
          if (canFx) {
            flashHot(cell, 1600);
            sound.levelUp(3);
            shake(stage, 16, 440);
            rgbRecoil(meter);
            fx.impactFrame(w * 0.50, PILL_CY, { rMax: 250, spikes: 36, dur: 500, colors: [elL.hex.pri, elL.hex.sec, elL.hex.light, '#ffffff'] });
            fx.ring(w * 0.50, PILL_CY, { r0: 24, r1: 238, dur: 520, color: elL.hex.sec, outerColor: elL.hex.pri, width: 13 });
            fx.ring(w * 0.50, PILL_CY, { r0: 28, r1: 228, dur: 470, color: elL.hex.light, outerColor: elL.hex.pri, width: 8.5, aspect: 0.30, tilt: -0.16 });
            fx.ring(w * 0.50, PILL_CY, { r0: 22, r1: 205, dur: 420, color: '#ffffff', outerColor: '#ff9618', width: 6.5, aspect: 0.32, tilt: 0.20 });
            fx.ring(w * 0.50, PILL_CY, { r0: 14, r1: 165, dur: 340, color: '#d09eff', outerColor: '#622ae8', width: 5, aspect: 0.45, tilt: 0 });
            spawnMeterBolt(10, 'ultra');
            fx.sparks(w * 0.50, PILL_CY, { n: 58, speed: 425, dur: 720, debris: true, size: 5.6 });
            spawnSfx(meter, 'キィィィン!!', { x: w * 0.52, y: 18, palette: 'impact', size: 38, tilt: -12, dur: 1050 });
          }
          line.textContent = 'LV.3 MAX — Full overdrive aura, plasma storm & shockwaves!';
          announce('Super meter reached Level 3 Maximum Overdrive');
        }
      }

      function applyProgress(p, quiet = false) {
        progress = Math.max(0, Math.min(100, p));
        fill.style.width = progress.toFixed(2) + '%';
        meter.setAttribute('aria-valuenow', String(Math.round(progress)));
        if (isProgressMode) renderLvLabel();

        const wantLv = progress >= 99.8 ? 3 : progress >= 66.6 ? 2 : progress >= 33.3 ? 1 : 0;
        if (wantLv !== level) enterLevel(wantLv, quiet);

        const w = getPillW();
        const isChargingNow = isProgressMode ? (progress < targetProg - 0.1) : (autoCharging && progress < 99.5);
        aura.p1 = padX + (progress / 100) * w;
        aura.p2 = isChargingNow && progress < 99.5 ? 0.65 : (level >= 2 ? 0.05 : 0.14);
        aura.p3 = isChargingNow && progress < 99.5 ? 1.25 : (level >= 3 ? 1.5 : level === 2 ? 1.05 : 0.35);
        if (progress <= 0.5 && isProgressMode) {
          aura.on = false;
        } else if (progress > 1 && !aura.target) {
          aura.setPalette(getElement().aura);
          aura.on = true;
        }

        if (progress >= 99.8) {
          aura.height = 98;
          aura.level = 3.0;
          aura.speed = 3.0;
        } else if (progress >= 66.6) {
          const f = (progress - 66.6) / 33.2;
          aura.height = 74 + f * 24;
          aura.level = 2.28 + f * 0.70;
          aura.speed = 2.3 + f * 0.68;
        } else if (progress >= 33.3) {
          const f = (progress - 33.3) / 33.3;
          aura.height = 36 + f * 28;
          aura.level = 1.15 + f * 0.85;
          aura.speed = 1.55 + f * 0.55;
        } else if (isProgressMode && progress > 1) {
          const f = progress / 33.3;
          aura.height = 20 + f * 14;
          aura.level = 0.65 + f * 0.40;
          aura.speed = 1.3 + f * 0.25;
        }
      }

      function startReplay() {
        autoCharging = true;
        targetProg = 100;
        level = -1;
        crackAlpha = 0;
        speedAlpha = 0;
        setLiveStamp(null);
        applyProgress(0, true);
        enterLevel(0, true);
        aura.snap(0);
      }

      function jumpLevel(lv) {
        autoCharging = false;
        const map = { 1: 42, 2: 78, 3: 100 };
        const p = map[lv] ?? 100;
        targetProg = p;
        level = lv - 1;
        applyProgress(p, false);
      }

      if (!isProgressMode) {
        meter.addEventListener('click', startReplay);
        meter.addEventListener('keydown', (e) => {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); startReplay(); }
        });
      }
      stage.querySelectorAll('.meter-chips .chip[data-lv]').forEach((ch) => {
        ch.addEventListener('click', () => {
          const lv = ch.dataset.lv;
          if (lv === 'replay') startReplay();
          else jumpLevel(+lv);
        });
      });

      const AMBIENT_JP = [
        { txt: 'バリバリッ!', pal: 'cyan' },
        { txt: 'ゴゴゴゴ!!', pal: 'solar' },
        { txt: 'バチッ!', pal: 'cyan' },
        { txt: 'ドドドッ!', pal: 'overdrive' },
      ];
      let ambientIdx = 0;

      let prev = performance.now();
      (function meterLoop(now) {
        if (!ctx.host.isConnected) return;
        requestAnimationFrame(meterLoop);
        const dt = Math.min(0.05, (now - prev) / 1000);
        prev = now;

        const curW = getPillW();
        const isChargingUp = isProgressMode
          ? (pill.offsetWidth > 0 && progress < targetProg)
          : (autoCharging && progress < targetProg);
        if (isChargingUp) {
          const gap = targetProg - progress;
          const speed = isProgressMode
            ? (gap > 55 ? 44 : gap > 25 ? 34 : 28)
            : (progress < 33 ? 28 : progress < 66 ? 28 : 26);
          applyProgress(Math.min(targetProg, progress + speed * dt), false);
          if (!isProgressMode && progress >= 100) autoCharging = false;

          if (progress > 58 && progress < 99.5 && now - lastTensionAt > 140) {
            lastTensionAt = now;
            const ex = (progress / 100) * curW;
            fx.ring(ex, PILL_CY, { r0: 82, r1: 14, dur: 200, color: '#ffdf6b', outerColor: '#e8194a', width: 4 });
            spawnMeterBolt(progress > 72 ? 2 : 1, progress > 72 ? 'wild' : 'normal');
          }
        }

        const activeAura = level >= 1 || (isProgressMode && progress > 1);
        if (aura.visible && pill.offsetWidth > 0 && activeAura) {
          const effLv = Math.max(level, isProgressMode && progress > 1 ? 1 : 0);
          const gap = effLv >= 3 ? 115 : effLv === 2 ? 230 : 950;
          if (now - lastBoltAt > gap + Math.random() * (effLv >= 3 ? 95 : effLv === 2 ? 190 : 450)) {
            lastBoltAt = now;
            if (effLv >= 3) spawnMeterBolt(Math.random() < 0.5 ? 3 : 4, 'ultra');
            else if (effLv === 2) spawnMeterBolt(2, 'wild');
            else spawnMeterBolt(1, 'normal');
          }

          if (effLv >= 1 && now - lastEmberAt > (effLv >= 3 ? 75 : effLv === 2 ? 150 : 280)) {
            lastEmberAt = now;
            const fillW = (progress / 100) * curW;
            fx.sparks(8 + Math.random() * Math.max(40, fillW - 16), PILL_TOP + 6, {
              n: effLv >= 3 ? 6 : effLv === 2 ? 3 : 2,
              speed: effLv >= 3 ? 250 : 175,
              dur: 520,
              dir: -Math.PI / 2,
              spread: 1.55,
              colors: ['#ffffff', '#ffdf6b', '#ff2855', '#38e4ff'],
              gravity: -95,
              size: effLv >= 3 ? 3.5 : 2.8,
            });
          }

          // Rhythmic living Japanese manga onomatopoeia pops bursting off the storm at LV.3!
          if (level >= 3 && now - lastAmbientSfxAt > 1350) {
            lastAmbientSfxAt = now;
            const pick = AMBIENT_JP[ambientIdx++ % AMBIENT_JP.length];
            const leftSide = ambientIdx % 2 === 0;
            spawnSfx(meter, pick.txt, {
              x: leftSide ? curW * 0.14 : curW * 0.90,
              y: leftSide ? PILL_TOP - 94 : PILL_TOP - 32,
              palette: pick.pal,
              size: 21,
              tilt: leftSide ? -13 : 9,
              dur: 760,
            });
          }

          const pulseGap = effLv >= 3 ? 660 : 1150;
          if (effLv >= 2 && now - lastPulseAt > pulseGap) {
            lastPulseAt = now;
            const rx = curW * (0.2 + Math.random() * 0.6);
            fx.ring(rx, PILL_CY, {
              r0: 26, r1: effLv >= 3 ? 190 : 122, dur: 440,
              color: effLv >= 3 && Math.random() < 0.4 ? '#66e4ff' : '#ffdf6b',
              outerColor: effLv >= 3 ? '#e8194a' : '#ff8c18',
              width: effLv >= 3 ? 6.0 : 4.2,
              aspect: 0.34,
              tilt: (Math.random() - 0.5) * 0.24,
            });
            fx.glint(rx, PILL_TOP, { r: effLv >= 3 ? 34 : 24, dur: 240, color: '#66e4ff' });
          }
        }
      })(performance.now());

      api.meter = {
        get progress() { return progress; },
        get level() { return level; },
        get status() { return customStatus; },
        set status(txt) {
          customStatus = String(txt || '');
          renderLvLabel();
        },
        setStatus(txt) {
          customStatus = String(txt || '');
          renderLvLabel();
        },
        replay: startReplay,
        setLevel: jumpLevel,
        set(frac) {
          autoCharging = false;
          const clamped = Math.max(0, Math.min(1, Number(frac) || 0)) * 100;
          fill.dataset.target = String(Math.round(clamped));
          if (!isProgressMode) {
            targetProg = clamped;
            applyProgress(clamped, false);
            return;
          }
          if (clamped < progress) {
            targetProg = clamped;
            level = -1;
            crackAlpha = 0;
            speedAlpha = 0;
            setLiveStamp(null);
            applyProgress(clamped, true);
            if (clamped === 0) {
              enterLevel(0, true);
              aura.snap(0);
            }
          } else {
            targetProg = clamped;
          }
        },
      };
      api.sound = sound;
    })();
  }

  // <aura-meter value="40" label="Upload">  ·  .value 0–100 eases there and climbs the power levels
  bridge({ root }) {
    const bar = root.querySelector('.meter');
    if (this.getAttribute('label')) bar.setAttribute('aria-label', this.getAttribute('label'));
    if (this._pendingStatus !== undefined) this.setStatus?.(this._pendingStatus);
    if (this.hasAttribute('value')) this.set(+this.getAttribute('value') / 100);
  }
  get value() { return this.progress ?? 0; }
  set value(v) { this.set(Math.max(0, Math.min(100, +v)) / 100); }
  get status() { return this._pendingStatus ?? ''; }
  set status(v) {
    this._pendingStatus = String(v ?? '');
    if (typeof this.setStatus === 'function') this.setStatus(this._pendingStatus);
  }
}

define('aura-meter', AuraMeter);

return AuraMeter;
})();

// --- controls/checkbox.js ---
const AuraCheckbox = (() => {
// <aura-checkbox>: generated from the Aura Clash showcase, then edited by hand. See checkbox/README.md.

const markup = `
<div class="stage" id="s-guard">
  <div class="parry-wrap">
    <span class="all-clear-pill" aria-hidden="true">ALL CLEAR · 3× CHAIN</span>
    <div class="parry-list">
      <label class="parry-row guard" data-role="parry">
        <input type="checkbox">
        <span class="box">
          <svg viewBox="0 0 54 54" aria-hidden="true">
            <path class="ink"  d="M11 29 L22 41 L47 6"/>
            <path class="hot"  d="M11 29 L22 41 L47 6"/>
            <path class="core" d="M11 29 L22 41 L47 6"/>
          </svg>
        </span>
        <span class="word">Deploy to production</span>
        <span class="parry-tag t-parry">PARRY!</span>
      </label>
      <label class="parry-row crushed" data-role="crush">
        <input type="checkbox">
        <span class="box">
          <svg viewBox="0 0 54 54" aria-hidden="true">
            <path class="ink"  d="M11 29 L22 41 L47 6"/>
            <path class="hot"  d="M11 29 L22 41 L47 6"/>
            <path class="core" d="M11 29 L22 41 L47 6"/>
          </svg>
        </span>
        <span class="word">Ship v2 release</span>
        <span class="parry-tag t-crush">GUARD CRUSH!</span>
      </label>
      <label class="parry-row" data-role="chain">
        <input type="checkbox">
        <span class="box">
          <svg viewBox="0 0 54 54" aria-hidden="true">
            <path class="ink"  d="M11 29 L22 41 L47 6"/>
            <path class="hot"  d="M11 29 L22 41 L47 6"/>
            <path class="core" d="M11 29 L22 41 L47 6"/>
          </svg>
        </span>
        <span class="word">Shipped live</span>
        <span class="parry-tag t-chain">3× CHAIN</span>
      </label>
    </div>
    <div class="parry-chips" aria-label="Jump to parry checkbox stage">
      <button class="chip" type="button" data-pr="demo">Demo 3× Chain</button>
      <button class="chip" type="button" data-pr="parry">01 Parry</button>
      <button class="chip" type="button" data-pr="crush">02 Guard Crush</button>
      <button class="chip" type="button" data-pr="chain">03 All-Clear</button>
      <button class="chip" type="button" data-pr="reset">Reset</button>
    </div>
  </div>
</div>
<p class="line" id="l-guard">Click any row: Perfect Parry → Hex Guard Crush → 3× Chain All-Clear.</p>
`;

class AuraCheckbox extends AuraElement {
  static key = 'guard';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-guard');
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.parry-wrap');
      const listEl = wrap.querySelector('.parry-list');
      const rows = [...wrap.querySelectorAll('.parry-row')];
      const allClearPill = wrap.querySelector('.all-clear-pill');
      const line = document.getElementById('l-guard');

      const aura = makeAura(wrap, { mode: 'spectralRing', palette: 'parryGold', height: 40, speed: 1.55, z: 2 });
      const fxBack = makeFx(wrap, { z: 3, bleed: 130 });
      const fxFront = makeFx(wrap, { z: 11, bleed: 130 });

      const rowData = rows.map((el, idx) => ({
        idx,
        el,
        role: el.dataset.role || 'parry',
        input: el.querySelector('input'),
        box: el.querySelector('.box'),
        paths: [...el.querySelectorAll('.box path')],
        tag: el.querySelector('.parry-tag'),
        seq: 0,
      }));

      let parryStars = [];
      let crystalShards = [];
      let chainRibbons = [];
      let crownFlares = [];
      let demoTimers = [];
      let allClearActive = false;
      let lastChainSpark = 0;

      // Drifting golden-cyan embers rising peacefully off completed 3x chain stack
      const chainEmbers = [...Array(16)].map((_, i) => ({
        x: (Math.random() - 0.5) * 320,
        y: Math.random(),
        vy: 0.25 + Math.random() * 0.4,
        sway: 6 + Math.random() * 12,
        phase: Math.random() * 6.28,
        sz: 2.0 + Math.random() * 2.5,
        cyan: i % 2 === 0,
      }));

      function setStageHud(st) {
        if (soloKey === 'guard') {
          const xSteps = document.getElementById('x-steps');
          if (xSteps) {
            xSteps.querySelectorAll('span[data-st]').forEach((sp) => {
              sp.classList.toggle('on', Number(sp.dataset.st) === st);
            });
          }
        }
      }

      function boxCenterOf(rd) {
        const wr = wrap.getBoundingClientRect();
        const br = rd.box.getBoundingClientRect();
        if (!wr.width || !br.width) {
          return [rd.el.offsetLeft + 27, listEl.offsetTop + rd.el.offsetTop + rd.el.offsetHeight / 2];
        }
        const sc = wr.width / (wrap.offsetWidth || wr.width);
        return [
          (br.left - wr.left + br.width / 2) / sc,
          (br.top - wr.top + br.height / 2) / sc,
        ];
      }

      function placeGuardAura() {
        const padX = 28, padTop = 58, padBot = 24;
        const lw = listEl.offsetWidth || 336;
        const lh = listEl.offsetHeight || 180;
        aura.place(
          listEl.offsetLeft - padX,
          listEl.offsetTop - padTop,
          lw + padX * 2,
          lh + padTop + padBot,
          {
            cx: padX + lw / 2,
            cy: padTop + lh / 2,
            hw: lw / 2,
            hh: lh / 2,
            r: 16,
          }
        );
      }
      layoutCallbacks.push(placeGuardAura);
      placeGuardAura();

      function setCheckStroke(rd, drawn, animate = true) {
        rd.paths.forEach((p, idx) => {
          p.getAnimations().forEach((a) => a.cancel());
          if (!animate) {
            p.style.strokeDashoffset = drawn ? '0' : '76';
            return;
          }
          if (drawn) {
            p.animate([
              { strokeDashoffset: 76 },
              { strokeDashoffset: 0 },
            ], {
              duration: 185,
              delay: idx * 14,
              easing: 'cubic-bezier(0.18, 0.9, 0.25, 1)',
              fill: 'forwards',
            });
          } else {
            p.style.strokeDashoffset = '76';
          }
        });
      }

      // Helper: draw the shimmering crystalline hexagonal guard hovering over Row 2 before it's shattered!
      function drawHexCrystalBarrier(c, bx, by, T, dark) {
        const t = T * 0.001;
        const r = 24 + Math.sin(t * 3.8) * 1.1;
        const pulse = 0.78 + 0.22 * Math.sin(t * 5.2);
        c.save();
        c.translate(bx, by);

        // Outer crystalline hex glow
        const g = c.createRadialGradient(0, 0, 2, 0, 0, r * 1.45);
        g.addColorStop(0, 'rgba(72, 238, 255, 0.42)');
        g.addColorStop(0.65, 'rgba(38, 128, 255, 0.22)');
        g.addColorStop(1, 'rgba(38, 128, 255, 0)');
        c.fillStyle = g;
        c.beginPath(); c.arc(0, 0, r * 1.45, 0, Math.PI * 2); c.fill();

        // Faceted translucent hexagon shield body
        const pts = [];
        for (let i = 0; i < 6; i++) {
          const a = -Math.PI / 2 + (i / 6) * Math.PI * 2;
          pts.push([Math.cos(a) * r, Math.sin(a) * r]);
        }
        c.beginPath();
        pts.forEach(([x, y], i) => (i === 0 ? c.moveTo(x, y) : c.lineTo(x, y)));
        c.closePath();
        const bodyGrad = c.createLinearGradient(-r, -r, r, r);
        bodyGrad.addColorStop(0, 'rgba(186, 250, 255, 0.56)');
        bodyGrad.addColorStop(0.45, 'rgba(42, 206, 255, 0.34)');
        bodyGrad.addColorStop(1, 'rgba(66, 78, 232, 0.46)');
        c.fillStyle = bodyGrad;
        c.fill();
        c.strokeStyle = dark ? '#8cf8ff' : '#161224';
        c.lineWidth = dark ? 2.2 : 2.6;
        c.stroke();

        // Crisp inner cyan rim highlight + crystal facet ribs
        c.strokeStyle = `rgba(218, 252, 255, ${0.55 + 0.35 * pulse})`;
        c.lineWidth = 1.4;
        c.beginPath();
        for (let i = 0; i < 6; i++) {
          c.moveTo(0, 0);
          c.lineTo(pts[i][0] * 0.88, pts[i][1] * 0.88);
        }
        c.stroke();

        // Inner bright nested hexagon ring
        c.beginPath();
        for (let i = 0; i < 6; i++) {
          const x = pts[i][0] * 0.56, y = pts[i][1] * 0.56;
          if (i === 0) c.moveTo(x, y); else c.lineTo(x, y);
        }
        c.closePath();
        c.strokeStyle = '#ffffff';
        c.globalAlpha = 0.72 * pulse;
        c.stroke();
        c.restore();
      }

      // Helper: spawn 14 cel-shaded translucent cyan/indigo glass shards when Guard Crush shatters!
      function spawnCrystalShards(bx, by) {
        const now = performance.now();
        for (let i = 0; i < 14; i++) {
          const a = (i / 14) * Math.PI * 2 + (Math.random() - 0.5) * 0.35;
          const dist = 42 + Math.random() * 68;
          crystalShards.push({
            t0: now,
            dur: 620 + Math.random() * 180,
            cx: bx,
            cy: by,
            a,
            dist,
            sz: 9 + Math.random() * 11,
            rot0: Math.random() * 6.28,
            rv: (Math.random() - 0.5) * 10,
            tone: i % 3, // 0=bright cyan, 1=deep cobalt-indigo, 2=icy white-cyan
          });
        }
      }

      // Persistent BACK layer: subtle golden-cyan sheen behind completed 3x chain stack
      fxBack.addPersistent((c, T, dark) => {
        if (!allClearActive) return;
        const tSec = T * 0.001;
        const cx = listEl.offsetLeft + listEl.offsetWidth / 2;
        const cy = listEl.offsetTop + listEl.offsetHeight / 2;
        const pulse = 0.78 + 0.22 * Math.sin(tSec * 6.5);
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        const g = c.createRadialGradient(cx, cy, 18, cx, cy, 210);
        g.addColorStop(0, dark ? `rgba(56, 228, 255, ${0.22 * pulse})` : `rgba(255, 206, 56, ${0.20 * pulse})`);
        g.addColorStop(0.58, dark ? `rgba(128, 72, 255, ${0.12 * pulse})` : `rgba(42, 212, 255, ${0.10 * pulse})`);
        g.addColorStop(1, 'rgba(0, 0, 0, 0)');
        c.fillStyle = g;
        c.beginPath(); c.arc(cx, cy, 210, 0, Math.PI * 2); c.fill();
        c.restore();
      });

      // Persistent FRONT layer: hex shield on Row 2, Sekiro Parry diamond starbursts, cel crystal shards, 3x chain ribbons & crown!
      fxFront.addPersistent((c, T, dark) => {
        const dt = 0.016;
        const tSec = T * 0.001;

        // 1. Living translucent cyan hex barrier hovering over Row 2 while unchecked
        const r2 = rowData[1];
        if (r2 && !r2.input.checked) {
          const [bx, by] = boxCenterOf(r2);
          drawHexCrystalBarrier(c, bx, by, T, dark);
        }

        // 2. Iconic SF3 / Sekiro PERFECT PARRY 4-point diamond glint starburst + golden radial spikes!
        for (let i = parryStars.length - 1; i >= 0; i--) {
          const ps = parryStars[i];
          const u = (T - ps.t0) / ps.dur;
          if (u >= 1) { parryStars.splice(i, 1); continue; }
          const pop = u < 0.16 ? (u / 0.16) : 1 - Math.pow((u - 0.16) / 0.84, 1.55);
          const scale = 0.55 + Math.sin(Math.min(1, u * 1.4) * Math.PI * 0.5) * 0.65;
          c.save();
          c.translate(ps.x, ps.y);
          if (dark) c.globalCompositeOperation = 'lighter';

          // Expanding crisp cyan double parry halo ring
          const rr = (18 + u * 48) * ps.scale;
          c.globalAlpha = (1 - u) * 0.94;
          c.strokeStyle = '#38ecff';
          c.lineWidth = 6.5 * (1 - u * 0.6);
          c.beginPath(); c.arc(0, 0, rr, 0, Math.PI * 2); c.stroke();
          c.strokeStyle = '#ffffff';
          c.lineWidth = 2.0;
          c.beginPath(); c.arc(0, 0, rr, 0, Math.PI * 2); c.stroke();

          // 14 golden metallic needle clang spikes radiating around the parry circle
          c.globalAlpha = pop * 0.95;
          for (let k = 0; k < 14; k++) {
            const a = (k / 14) * Math.PI * 2 + ps.rot;
            const rIn = (14 + u * 24) * ps.scale;
            const rOut = (44 + (k % 2) * 20 + u * 34) * ps.scale;
            const hw = (k % 2 === 0 ? 3.2 : 2.1) * (1 - u * 0.5);
            c.save();
            c.rotate(a);
            c.fillStyle = dark ? '#ffdf6b' : '#d68800';
            c.strokeStyle = '#17121f';
            c.lineWidth = 1.0;
            c.beginPath();
            c.moveTo(rIn, -hw * 0.45);
            c.lineTo(rOut, 0);
            c.lineTo(rIn, hw * 0.45);
            c.closePath();
            c.fill();
            if (!dark) c.stroke();
            c.restore();
          }

          // Blinding 4-point Sekiro diamond clang starburst right at the parry point!
          const draw4Pt = (len, wid, fill, a) => {
            c.globalAlpha = pop * a;
            c.fillStyle = fill;
            c.beginPath();
            for (let p = 0; p < 8; p++) {
              const ang = (p / 8) * Math.PI * 2;
              const rad = p % 2 === 0 ? len * scale : wid * scale;
              const px = Math.cos(ang) * rad, py = Math.sin(ang) * rad;
              if (p === 0) c.moveTo(px, py); else c.lineTo(px, py);
            }
            c.closePath();
            c.fill();
          };
          draw4Pt(52 * ps.scale, 10 * ps.scale, '#ffbe2e', 0.92);
          draw4Pt(38 * ps.scale, 6.5 * ps.scale, '#ffffff', 0.98);
          c.restore();
        }

        // 3. Shattered 3D cel-shaded translucent cyan & cobalt crystal shards (Guard Crush!)
        for (let i = crystalShards.length - 1; i >= 0; i--) {
          const sh = crystalShards[i];
          const u = (T - sh.t0) / sh.dur;
          if (u >= 1) { crystalShards.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.7);
          const px = sh.cx + Math.cos(sh.a) * sh.dist * ease;
          const py = sh.cy + Math.sin(sh.a) * sh.dist * ease + u * u * 26;
          const alpha = 1 - Math.pow(u, 2.1);
          const s = sh.sz * (1 - u * 0.22);

          c.save();
          c.translate(px, py);
          c.rotate(sh.rot0 + sh.rv * u);
          c.globalAlpha = alpha;
          c.fillStyle = sh.tone === 0 ? 'rgba(92, 240, 255, 0.88)' : (sh.tone === 1 ? 'rgba(84, 96, 240, 0.85)' : 'rgba(220, 252, 255, 0.92)');
          c.strokeStyle = dark ? '#e0fcff' : '#141022';
          c.lineWidth = 1.9;
          c.beginPath();
          c.moveTo(0, -s);
          c.lineTo(s * 0.78, s * 0.22);
          c.lineTo(-s * 0.25, s * 0.82);
          c.lineTo(-s * 0.72, -s * 0.10);
          c.closePath();
          c.fill();
          c.stroke();
          // Sharp glass specular catchlight stripe
          c.strokeStyle = '#ffffff';
          c.lineWidth = 1.3;
          c.beginPath(); c.moveTo(-s * 0.28, -s * 0.55); c.lineTo(s * 0.35, 0.0); c.stroke();
          c.restore();
        }

        // 4. Sweeping 3x Chain All-Clear golden-cyan energy ribbons linking all 3 boxes up to the crown!
        for (let i = chainRibbons.length - 1; i >= 0; i--) {
          const cr = chainRibbons[i];
          const u = (T - cr.t0) / cr.dur;
          if (u >= 1) { chainRibbons.splice(i, 1); continue; }
          const head = Math.min(1, u * 2.4);
          const tail = Math.max(0, (u - 0.35) / 0.65);
          const fade = (1 - Math.pow(u, 2.2));
          const pts = [];
          const segs = 26;
          for (let s = 0; s <= segs; s++) {
            const f = tail + (head - tail) * (s / segs);
            // Quadratic S-sweep from bottom-left checkbox up & across to the top-right ALL CLEAR crown!
            const x = (1 - f) * (1 - f) * cr.x0 + 2 * (1 - f) * f * cr.cx + f * f * cr.x1 + Math.sin(f * 8 + cr.phase) * 14;
            const y = (1 - f) * (1 - f) * cr.y0 + 2 * (1 - f) * f * cr.cy + f * f * cr.y1;
            pts.push([x, y]);
          }
          if (pts.length >= 3) {
            c.save();
            if (dark) c.globalCompositeOperation = 'lighter';
            const drawBand = (maxW, col, a) => {
              const top = [], bot = [];
              for (let j = 0; j < pts.length; j++) {
                const ff = j / (pts.length - 1);
                const hw = maxW * Math.sin(ff * Math.PI) * 0.5;
                const p0 = pts[Math.max(0, j - 1)], p1 = pts[Math.min(pts.length - 1, j + 1)];
                const tx = p1[0] - p0[0], ty = p1[1] - p0[1], tl = Math.hypot(tx, ty) || 1;
                const nx = -ty / tl, ny = tx / tl;
                top.push([pts[j][0] + nx * hw, pts[j][1] + ny * hw]);
                bot.push([pts[j][0] - nx * hw, pts[j][1] - ny * hw]);
              }
              c.beginPath();
              c.moveTo(top[0][0], top[0][1]);
              for (let j = 1; j < top.length; j++) c.lineTo(top[j][0], top[j][1]);
              for (let j = bot.length - 1; j >= 0; j--) c.lineTo(bot[j][0], bot[j][1]);
              c.closePath();
              c.globalAlpha = fade * a;
              c.fillStyle = col;
              c.fill();
            };
            if (!dark) drawBand(cr.w * 1.28, '#17121f', 0.8);
            drawBand(cr.w, cr.col, 0.94);
            drawBand(cr.w * 0.38, '#ffffff', 0.98);
            c.restore();
          }
        }

        // 5. Compact 8-point golden-white starburst crown behind the ALL CLEAR pill
        for (let i = crownFlares.length - 1; i >= 0; i--) {
          const cf = crownFlares[i];
          const u = (T - cf.t0) / cf.dur;
          if (u >= 1) { crownFlares.splice(i, 1); continue; }
          const alpha = Math.sin(Math.min(1, u * 1.15) * Math.PI) * (1 - u * 0.35);
          const sc = 0.6 + 0.55 * Math.sin(Math.min(1, u * 1.4) * Math.PI * 0.5);
          c.save();
          c.translate(cf.x, cf.y);
          c.rotate(u * 0.4);
          if (dark) c.globalCompositeOperation = 'lighter';
          for (let r = 0; r < 8; r++) {
            c.save();
            c.rotate((r / 8) * Math.PI * 2);
            const len = (r % 2 === 0 ? 58 : 38) * sc;
            const wid = (r % 2 === 0 ? 11 : 7) * sc;
            c.globalAlpha = alpha * 0.88;
            c.fillStyle = '#ffcf38';
            c.beginPath();
            c.moveTo(0, -len); c.lineTo(wid, 0); c.lineTo(0, len); c.lineTo(-wid, 0); c.closePath();
            c.fill();
            c.globalAlpha = alpha * 0.96;
            c.fillStyle = '#ffffff';
            c.beginPath();
            c.moveTo(0, -len * 0.72); c.lineTo(wid * 0.45, 0); c.lineTo(0, len * 0.72); c.lineTo(-wid * 0.45, 0); c.closePath();
            c.fill();
            c.restore();
          }
          c.restore();
        }

        // 6. Living rising gold & cyan diamond embers while 3x All-Clear is active
        if (allClearActive) {
          const cx = listEl.offsetLeft + listEl.offsetWidth / 2;
          const by = listEl.offsetTop + listEl.offsetHeight;
          for (const em of chainEmbers) {
            em.y = (em.y + em.vy * dt) % 1;
            const fade = Math.sin(em.y * Math.PI) * 0.92;
            const px = cx + em.x + Math.sin(tSec * 4 + em.phase) * em.sway;
            const py = by - em.y * (listEl.offsetHeight + 84);
            const r = em.sz * (1 - em.y * 0.4);
            c.save();
            if (dark) c.globalCompositeOperation = 'lighter';
            c.globalAlpha = fade;
            c.fillStyle = em.cyan ? '#48ecff' : '#ffcf38';
            c.beginPath();
            c.moveTo(px, py - r * 1.45); c.lineTo(px + r, py); c.lineTo(px, py + r * 1.45); c.lineTo(px - r, py);
            c.closePath();
            c.fill();
            c.restore();
          }
          if (fxFront.visible && T - lastChainSpark > 780) {
            lastChainSpark = T;
            const [x0, y0] = boxCenterOf(rowData[2]);
            const [x2, y2] = boxCenterOf(rowData[0]);
            fxFront.bolt(x0, y0, x2, y2, {
              dur: 170, width: 1.8, jag: 0.26, midColor: '#fff4b0', outerColor: '#18c8ff', outerColorDark: '#38ecff',
            });
          }
        }
      });

      function triggerAllClear() {
        allClearActive = true;
        setStageHud(3);
        placeGuardAura();
        aura.on = true;
        allClearPill.classList.add('show');
        rowData.forEach((r) => r.el.classList.add('chained'));
        flashHot(cell, 1300);
        shake(wrap, 6.5, 280);
        sound.parryChain();

        const [x3, y3] = boxCenterOf(rowData[2]);
        const [x2, y2] = boxCenterOf(rowData[1]);
        const [x1, y1] = boxCenterOf(rowData[0]);
        const crownX = listEl.offsetLeft + listEl.offsetWidth - 78;
        const crownY = listEl.offsetTop - 24;

        // Blazing vertical golden-cyan chain-lightning up the checkbox spine -> arcing cleanly above Row 1 to ALL CLEAR crown!
        fxFront.bolt(x3, y3, x2, y2, { dur: 340, width: 3.4, jag: 0.26, midColor: '#fff5b8', outerColor: '#18c8ff', outerColorDark: '#38ecff' });
        fxFront.bolt(x2, y2, x1, y1, { dur: 360, width: 3.6, jag: 0.26, midColor: '#fff5b8', outerColor: '#ff9618', outerColorDark: '#ffcf38' });
        fxFront.bolt(x1, y1, crownX, crownY, { dur: 390, width: 3.4, jag: 0.24, midColor: '#ffffff', outerColor: '#24dcff', outerColorDark: '#58f0ff' });

        const now = performance.now();
        chainRibbons.push(
          { t0: now, dur: 780, x0: x3, y0: y3, cx: x1 - 44, cy: y1 - 38, x1: crownX, y1: crownY, w: 12.5, col: '#18d4ff', phase: 0.0 },
          { t0: now + 35, dur: 800, x0: x3 + 4, y0: y3, cx: x1 - 24, cy: y1 - 54, x1: crownX, y1: crownY, w: 9.8, col: '#ffbe2e', phase: 1.9 },
        );
        crownFlares.push({ t0: now + 60, dur: 940, x: crownX, y: crownY });
        fxFront.sparks(crownX, crownY, { n: 28, speed: 240, dur: 580, colors: ['#ffcf38', '#38ecff', '#ffffff'], debris: true, size: 4.2 });
        spawnSfx(wrap, '完全制覇!!', { x: listEl.offsetLeft + 102, y: listEl.offsetTop - 52, palette: 'solar', size: 30, tilt: -7, dur: 1240 });
        line.textContent = 'ALL CLEAR · 3× CHAIN! Every task parried & guard-crushed.';
        announce('All three tasks completed — 3x chain clear');
      }

      function clearAllClear() {
        allClearActive = false;
        allClearPill.classList.remove('show');
        rowData.forEach((r) => r.el.classList.remove('chained'));
        aura.on = false;
      }

      function runRow(rd, checked) {
        const seq = ++rd.seq;
        const [bx, by] = boxCenterOf(rd);
        if (checked) {
          rd.el.classList.add('checked');
          rd.box.classList.add('on', 'punch');
          setTimeout(() => rd.box.classList.remove('punch'), 190);
          setCheckStroke(rd, true, true);
          rd.tag?.classList.add('show');
          flashHot(cell, 950);

          if (rd.role === 'crush') {
            // STAGE 2: GUARD CRUSH SHATTER!
            setStageHud(2);
            sound.parryCrush();
            shake(wrap, 5.5, 240);
            spawnCrystalShards(bx, by);
            fxFront.ring(bx, by, { r0: 10, r1: 68, dur: 340, color: '#ffcf38', outerColor: '#e8194a', width: 7 });
            fxFront.slash(bx - 30, by + 18, bx + 48, by - 34, {
              dur: 270, bend: -16, width: 15, color: '#ffbe2e', midColor: '#ffffff',
            });
            for (let k = 0; k < 4; k++) {
              const a = (k / 4) * Math.PI * 2 + 0.55;
              const dist = 58 + Math.random() * 24;
              const isRed = k % 2 === 0;
              fxFront.bolt(bx, by, bx + Math.cos(a) * dist, by + Math.sin(a) * dist, {
                dur: 250, width: 2.4, jag: 0.28,
                midColor: isRed ? '#ffdf80' : '#80f4ff',
                outerColor: isRed ? '#e8194a' : '#2458ff',
                outerColorDark: isRed ? '#ff3a6e' : '#38ecff',
              });
            }
            fxFront.sparks(bx, by, { n: 20, speed: 230, dur: 480, colors: ['#58ecff', '#ffbe2e', '#ff3a6e', '#ffffff'], size: 3.8 });
            spawnSfx(wrap, 'パリンッ!!', { x: listEl.offsetLeft + 102, y: listEl.offsetTop - 44, palette: 'solar', size: 28, tilt: -10, dur: 880 });
            line.textContent = '02 GUARD CRUSH! Hex crystal barrier shattered — golden check carved!';
            announce('Ship v2 release guard crushed and checked');
          } else {
            // STAGE 1: PERFECT PARRY CLANG! (also triggers on Row 3 right before 3x Chain!)
            if (rd.role === 'parry') setStageHud(1);
            sound.parryClang();
            shake(wrap, 3.8, 170);
            parryStars.push({ t0: performance.now(), dur: 520, x: bx, y: by, scale: 1.05, rot: Math.random() * 0.4 });
            fxFront.sparks(bx, by, { n: 18, speed: 215, dur: 420, colors: ['#ffcf38', '#38ecff', '#ffffff'], size: 3.4 });
            if (rd.role === 'parry') {
              spawnSfx(wrap, 'ガキンッ!!', { x: listEl.offsetLeft + 92, y: listEl.offsetTop - 44, palette: 'cyan', size: 28, tilt: -11, dur: 860 });
              line.textContent = '01 PERFECT PARRY! Metallic Sekiro/SF3 clang locked Deploy to production.';
              announce('Deploy to production parried and checked');
            }
          }

          // Check if ALL 3 rows are now checked -> ignite 03 · 3x CHAIN ALL-CLEAR FINISHER!
          if (rowData.every((r) => r.input.checked)) {
            setTimeout(() => {
              if (seq !== rd.seq) return;
              if (rowData.every((r) => r.input.checked)) triggerAllClear();
            }, 145);
          }
        } else {
          rd.el.classList.remove('checked');
          rd.box.classList.remove('on', 'punch');
          rd.tag?.classList.remove('show');
          setCheckStroke(rd, false, false);
          clearAllClear();
          sound.puff();
          fxFront.sparks(bx, by, { n: 8, speed: 95, dur: 360, colors: ['#38ecff', '#a855f7'], gravity: -35, size: 2.6 });
          if (rowData.every((r) => !r.input.checked)) setStageHud(0);
          line.textContent = 'Task unchecked — barrier re-armed.';
          announce('Task unchecked');
        }
      }

      function clearDemo() {
        demoTimers.forEach((id) => clearTimeout(id));
        demoTimers = [];
      }

      function resetAll() {
        clearDemo();
        clearAllClear();
        aura.snap(0);
        parryStars = [];
        crystalShards = [];
        chainRibbons = [];
        crownFlares = [];
        rowData.forEach((rd) => {
          rd.seq++;
          rd.input.checked = false;
          rd.el.classList.remove('checked', 'chained');
          rd.box.classList.remove('on', 'punch');
          rd.tag?.classList.remove('show');
          setCheckStroke(rd, false, false);
        });
        setStageHud(0);
        line.textContent = 'Click any row: Perfect Parry → Hex Guard Crush → 3× Chain All-Clear.';
      }

      function setRow(idx, v) {
        const rd = rowData[idx];
        if (!rd || rd.input.checked === !!v) return;
        rd.input.checked = !!v;
        runRow(rd, rd.input.checked);
      }

      function startDemo() {
        resetAll();
        // Choreographed 3-beat Sakuga showcase: Parry (0.55s) -> Guard Crush (2.05s) -> 3x Chain Clear (3.55s)
        demoTimers.push(setTimeout(() => setRow(0, true), 550));
        demoTimers.push(setTimeout(() => setRow(1, true), 2050));
        demoTimers.push(setTimeout(() => setRow(2, true), 3550));
      }

      rowData.forEach((rd) => {
        rd.input.addEventListener('change', () => {
          clearDemo();
          runRow(rd, rd.input.checked);
        });
      });

      stage.querySelectorAll('.parry-chips .chip[data-pr]').forEach((ch) => {
        ch.addEventListener('click', () => {
          const m = ch.dataset.pr;
          if (m === 'demo') startDemo();
          else if (m === 'reset') resetAll();
          else if (m === 'parry') { resetAll(); setRow(0, true); }
          else if (m === 'crush') { resetAll(); setRow(0, true); setTimeout(() => setRow(1, true), 120); }
          else if (m === 'chain') { resetAll(); setRow(0, true); setRow(1, true); setTimeout(() => setRow(2, true), 160); }
        });
      });

      api.guard = {
        set(v) { setRow(0, v); }, // preserves verify.mjs compatibility on .guard input!
        setRow,
        demo: startDemo,
        reset: resetAll,
      };
    })();
  }

  // <aura-checkbox items="Lint|Test|Ship">  ·  .checked is an array  ·  change event with { index, checked }
  bridge({ root, emit }) {
    const rows = this._rows = [...root.querySelectorAll('.parry-row')];
    const words = (this.getAttribute('items') || '').split('|').map((s) => s.trim()).filter(Boolean);
    rows.forEach((row, i) => {
      if (words[i]) row.querySelector('.word').textContent = words[i];
      const box = row.querySelector('input');
      box.addEventListener('change', () => emit('change', { index: i, checked: box.checked }));
    });
  }
  get checked() { return this._rows.map((r) => r.querySelector('input').checked); }
  set checked(list) { [].concat(list).forEach((v, i) => this.setRow(i, !!v)); }
}

define('aura-checkbox', AuraCheckbox);

return AuraCheckbox;
})();

// --- controls/toggle.js ---
const AuraToggle = (() => {
// <aura-toggle>: generated from the Aura Clash showcase, then edited by hand. See toggle/README.md.

const markup = `
<div class="stage" id="s-tp">
  <div class="tp-wrap">
    <div class="tp-row">
      <span class="tp-cap">TURBO</span>
      <button class="tp" role="switch" aria-checked="false" aria-label="Turbo flash step">
        <span class="tp-on-txt" aria-hidden="true">ON</span>
        <span class="ghost"></span>
        <span class="k"></span>
      </button>
    </div>
    <div class="tp-chips" aria-label="Jump to flash-step toggle stage">
      <button class="chip" type="button" data-tp="demo">Demo Flash-Step</button>
      <button class="chip" type="button" data-tp="on">Toggle ON</button>
      <button class="chip" type="button" data-tp="off">Toggle OFF</button>
    </div>
  </div>
</div>
<p class="line" id="l-tp">Standby. Flip to flash-step with afterimages and sonic boom.</p>
`;

class AuraToggle extends AuraElement {
  static key = 'tp';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-tp');
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.tp-wrap');
      const row = wrap.querySelector('.tp-row');
      const btn = row.querySelector('.tp');
      const thumb = btn.querySelector('.k');
      const line = document.getElementById('l-tp');

      const isCompact = ctx.host.hasAttribute('compact');
      const aura = makeAura(row, { mode: 'brushRibbon', palette: 'arcane', height: isCompact ? 11 : 66, speed: 1.85, z: 6 });
      const fxBack = makeFx(row, { z: 3, bleed: isCompact ? 160 : 195 });
      const fxFront = makeFx(row, { z: 9, bleed: isCompact ? 160 : 195 });

      let afterimages = [];
      let zSlashes = [];
      let sonicRings = [];
      let shockCrescents = [];
      let boomStars = [];
      let diamondShards = [];
      let impactCubes = [];
      let speedStreaks = [];
      let demoTimers = [];
      let stepTimers = [];
      let isLockedOn = false;
      let lockAlpha = 0;
      let lastOrbBolt = 0;
      let hovering = false;
      let compactSettleTimer = 0;

      row.addEventListener('pointerenter', () => {
        hovering = true;
        if (isCompact && btn.getAttribute('aria-checked') === 'true') {
          placeTpAura();
          aura.on = true;
        }
      });
      row.addEventListener('pointerleave', () => {
        hovering = false;
        if (isCompact && !isLockedOn) aura.on = false;
      });

      // 24 drifting cyan & hot-gold diamond embers rising off the roaring locked-ON plasma aura
      const tpEmbers = [...Array(24)].map((_, i) => ({
        x: (Math.random() - 0.5) * 168,
        y: Math.random(),
        vy: 0.36 + Math.random() * 0.48,
        sway: 6 + Math.random() * 11,
        phase: Math.random() * 6.28,
        sz: 1.8 + Math.random() * 2.5,
        cyan: i % 3 === 0,
        diamond: i % 2 === 0,
      }));

      function setStageHud(st) {
        if (soloKey === 'tp') {
          const xSteps = document.getElementById('x-steps');
          if (xSteps) {
            xSteps.querySelectorAll('span[data-st]').forEach((sp) => {
              sp.classList.toggle('on', Number(sp.dataset.st) === st);
            });
          }
        }
      }

      function placeTpAura() {
        const padX = isCompact ? 22 : 56, padTop = isCompact ? 18 : 98, padBot = isCompact ? 16 : 46;
        const bw = btn.offsetWidth || (isCompact ? 58 : 148);
        const bh = btn.offsetHeight || (isCompact ? 30 : 68);
        aura.place(
          btn.offsetLeft - padX,
          btn.offsetTop - padTop,
          bw + padX * 2,
          bh + padTop + padBot,
          {
            cx: padX + bw / 2,
            cy: padTop + bh / 2,
            hw: bw / 2 - 2,
            hh: bh / 2 - 2,
            r: bh / 2,
          }
        );
      }
      layoutCallbacks.push(placeTpAura);
      placeTpAura();

      function trackMetrics() {
        const bx = btn.offsetLeft, by = btn.offsetTop;
        const bw = btn.offsetWidth || (isCompact ? 58 : 148), bh = btn.offsetHeight || (isCompact ? 30 : 68);
        const cy = by + bh / 2;
        const r = Math.round(bh * 0.5);
        return {
          bx, by, bw, bh, cy,
          leftX: bx + r,
          rightX: bx + bw - r,
          midX: bx + bw / 2,
        };
      }

      // Helper: draw razor-tapered Sakuga cel ribbon polygon along polyline
      function drawTpRibbon(c, pts, maxW, col, coreCol, alpha, dark, inkOutline = true) {
        if (pts.length < 3 || alpha <= 0.02) return;
        const trace = (wMul) => {
          const top = [], bot = [];
          for (let j = 0; j < pts.length; j++) {
            const f = j / (pts.length - 1);
            const taper = Math.pow(Math.sin(f * Math.PI), 0.72) * (0.58 + 0.52 * Math.sin(f * Math.PI * 0.75));
            const hw = maxW * wMul * taper * 0.5;
            const p0 = pts[Math.max(0, j - 1)], p1 = pts[Math.min(pts.length - 1, j + 1)];
            const tx = p1[0] - p0[0], ty = p1[1] - p0[1], tl = Math.hypot(tx, ty) || 1;
            const nx = -ty / tl, ny = tx / tl;
            top.push([pts[j][0] + nx * hw, pts[j][1] + ny * hw]);
            bot.push([pts[j][0] - nx * hw, pts[j][1] - ny * hw]);
          }
          c.beginPath();
          c.moveTo(top[0][0], top[0][1]);
          for (let j = 1; j < top.length; j++) c.lineTo(top[j][0], top[j][1]);
          for (let j = bot.length - 1; j >= 0; j--) c.lineTo(bot[j][0], bot[j][1]);
          c.closePath();
        };
        if (dark) {
          trace(2.0);
          c.globalAlpha = alpha * 0.24;
          c.fillStyle = col;
          c.fill();
        } else if (inkOutline) {
          trace(1.26);
          c.globalAlpha = alpha * 0.86;
          c.fillStyle = '#151024';
          c.fill();
        }
        trace(1.0);
        c.globalAlpha = alpha * 0.96;
        c.fillStyle = col;
        c.fill();
        if (coreCol) {
          trace(0.38);
          c.globalAlpha = alpha;
          c.fillStyle = coreCol;
          c.fill();
        }
      }

      // Helper: 2 sleek orbiting 3D Sakuga plasma ribbons swirling seamlessly around the locked-ON switch!
      function drawOverdriveOrbit(c, m, T, dark, pass) {
        // Replaced cleanly by Upgrade 03 live WebGL2 tapered calligraphic brushRibbon (aura mode 8)
        return;
        if (lockAlpha <= 0.02) return;
        const t = T * 0.001;
        const ribbons = [
          { off: 0.0,     rx: 112, ry: 54, w: 8.8, col: '#18d8ff', core: '#f2ffff', tilt: -0.09, dir:  1, span: 2.45, ink: true  },
          { off: Math.PI, rx: 106, ry: 50, w: 7.6, col: '#9348ff', core: '#efe4ff', tilt:  0.11, dir: -1, span: 2.30, ink: true  },
        ];
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        for (const rb of ribbons) {
          const cosT = Math.cos(rb.tilt), sinT = Math.sin(rb.tilt);
          const a0 = rb.off + t * 2.8 * rb.dir;
          const midA = a0 + rb.span * 0.5 * rb.dir;
          // Render each entire sweeping crescent unbroken in front or back pass (zero mid-arc split pinch!)
          const isFront = Math.sin(midA) >= 0.0;
          if ((pass === 'front') !== isFront) continue;
          const steps = 28;
          const pts = [];
          for (let i = 0; i <= steps; i++) {
            const u = i / steps;
            const ang = a0 + u * rb.span * rb.dir;
            const lx = Math.cos(ang) * rb.rx;
            const ly = Math.sin(ang) * rb.ry;
            pts.push([m.midX + lx * cosT - ly * sinT, m.cy + lx * sinT + ly * cosT]);
          }
          drawTpRibbon(c, pts, rb.w, rb.col, rb.core, lockAlpha * 0.90, dark, rb.ink);
        }
        c.restore();
      }

      // Persistent BACK layer: 5-ghost flash-step afterimages, kinetic speed smear, tapered speed blades, rear overdrive orbit!
      fxBack.addPersistent((c, T, dark) => {
        const m = trackMetrics();
        lockAlpha += ((isLockedOn ? 1 : 0) - lockAlpha) * 0.12;

        // 1. Staggered 5-layer translucent cyan, violet & crimson-magenta flash-step ghost silhouettes
        for (let i = afterimages.length - 1; i >= 0; i--) {
          const g = afterimages[i];
          const u = (T - g.t0) / g.dur;
          if (u < 0) continue;
          if (u >= 1) { afterimages.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.2);
          const alpha = (1 - Math.pow(u, 1.45)) * g.maxA;
          const px = g.x + g.driftX * ease;
          const stretchX = 1.12 + (1 - u) * 0.22;
          const stretchY = 0.94 - (1 - u) * 0.08;
          c.save();
          c.translate(px, g.y);
          c.scale(stretchX, stretchY);
          if (dark) c.globalCompositeOperation = 'lighter';
          c.globalAlpha = alpha;
          c.fillStyle = g.fill;
          c.strokeStyle = g.stroke;
          c.lineWidth = 2.6;
          c.beginPath();
          c.arc(0, 0, g.r, 0, Math.PI * 2);
          c.fill();
          c.stroke();
          c.restore();
        }

        // 2. 14 bold tapered calligraphy horizontal flash-step speed blades!
        for (let i = speedStreaks.length - 1; i >= 0; i--) {
          const s = speedStreaks[i];
          const u = (T - s.t0) / s.dur;
          if (u < 0) continue;
          if (u >= 1) { speedStreaks.splice(i, 1); continue; }
          const fade = Math.sin(u * Math.PI);
          const shift = s.dir * u * 54;
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          c.globalAlpha = fade * (dark ? 0.90 : 0.92);
          c.fillStyle = dark ? s.colDark : s.colLight;
          const x0 = s.x0 + shift, x1 = s.x1 + shift;
          const hw = s.w * 0.5 * (1 - u * 0.35);
          c.beginPath();
          c.moveTo(x0, s.y);
          c.lineTo(x0 + (x1 - x0) * 0.64, s.y - hw);
          c.lineTo(x1, s.y);
          c.lineTo(x0 + (x1 - x0) * 0.64, s.y + hw);
          c.closePath();
          c.fill();
          c.restore();
        }

        // 3. Rear pass of 3D orbiting Overdrive Lock plasma ribbons
        drawOverdriveOrbit(c, m, T, dark, 'back');
      });

      // Persistent FRONT layer: double flash-step Z-cleave, 3 tilted 3D Mach sonic rings, sweeping plasma shock-crescents, 16-ray sunburst, diamond shards, debris cubes, front overdrive orbit & lightning!
      fxFront.addPersistent((c, T, dark) => {
        const dt = 0.016;
        const tSec = T * 0.001;
        const m = trackMetrics();

        // 1. Massive razor-tapered diagonal flash-step Z-lightning cleave across the track (Concept E Stage 01!)
        for (let i = zSlashes.length - 1; i >= 0; i--) {
          const z = zSlashes[i];
          const u = (T - z.t0) / z.dur;
          if (u < 0) continue;
          if (u >= 1) { zSlashes.splice(i, 1); continue; }
          const alpha = u < 0.12 ? (u / 0.12) : 1 - Math.pow((u - 0.12) / 0.88, 1.45);
          const pts = z.pts;
          const drawPoly = (wMul, fill, a) => {
            const top = [], bot = [];
            for (let j = 0; j < pts.length; j++) {
              const f = j / (pts.length - 1);
              const taper = Math.pow(Math.sin(f * Math.PI), 0.52);
              const hw = z.w * wMul * taper * 0.5;
              const p0 = pts[Math.max(0, j - 1)], p1 = pts[Math.min(pts.length - 1, j + 1)];
              const tx = p1[0] - p0[0], ty = p1[1] - p0[1], tl = Math.hypot(tx, ty) || 1;
              const nx = -ty / tl, ny = tx / tl;
              top.push([pts[j][0] + nx * hw, pts[j][1] + ny * hw]);
              bot.push([pts[j][0] - nx * hw, pts[j][1] - ny * hw]);
            }
            c.beginPath();
            c.moveTo(top[0][0], top[0][1]);
            for (let j = 1; j < top.length; j++) c.lineTo(top[j][0], top[j][1]);
            for (let j = bot.length - 1; j >= 0; j--) c.lineTo(bot[j][0], bot[j][1]);
            c.closePath();
            c.globalAlpha = alpha * a;
            c.fillStyle = fill;
            c.fill();
          };
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          if (dark) drawPoly(2.1, z.midCol, 0.25);
          else drawPoly(1.36, '#141022', 0.92);
          drawPoly(1.16, z.rimCol, 0.94);
          drawPoly(0.84, z.midCol, 0.98);
          drawPoly(0.36, '#ffffff', 1.0);
          c.restore();
        }

        // 2. Three staggered tilted 3D Mach Cone Sonic Boom shockwave rings (Concept E Stage 02!)
        for (let i = sonicRings.length - 1; i >= 0; i--) {
          const rg = sonicRings[i];
          const u = (T - rg.t0) / rg.dur;
          if (u < 0) continue;
          if (u >= 1) { sonicRings.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.7);
          const alpha = 1 - Math.pow(u, 1.5);
          const rx = Math.max(1, rg.rx0 + (rg.rx1 - rg.rx0) * ease);
          const ry = Math.max(1, rg.ry0 + (rg.ry1 - rg.ry0) * ease);
          const px = rg.x + rg.shiftX * ease;
          c.save();
          c.translate(px, rg.y);
          c.rotate(rg.tilt);
          if (dark) c.globalCompositeOperation = 'lighter';

          if (!dark) {
            c.globalAlpha = alpha * 0.72;
            c.strokeStyle = '#161124';
            c.lineWidth = (rg.w + 7.5) * (1 - u * 0.42);
            c.beginPath(); c.ellipse(0, 0, rx + 4, ry + 6, 0, 0, Math.PI * 2); c.stroke();
          }
          c.globalAlpha = alpha * 0.80;
          c.strokeStyle = rg.outerCol;
          c.lineWidth = (rg.w + 4.5) * (1 - u * 0.42);
          c.beginPath(); c.ellipse(0, 0, rx + 4, ry + 6, 0, 0, Math.PI * 2); c.stroke();

          c.globalAlpha = alpha * 0.96;
          c.strokeStyle = rg.midCol;
          c.lineWidth = rg.w * (1 - u * 0.42);
          c.beginPath(); c.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); c.stroke();

          c.globalAlpha = alpha;
          c.strokeStyle = '#ffffff';
          c.lineWidth = 2.2;
          c.beginPath(); c.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); c.stroke();
          c.restore();
        }

        // 3. Sweeping tapered Sakuga plasma shock-crescents whipping dramatically around the Mach impact!
        for (let i = shockCrescents.length - 1; i >= 0; i--) {
          const sc = shockCrescents[i];
          const u = (T - sc.t0) / sc.dur;
          if (u < 0) continue;
          if (u >= 1) { shockCrescents.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.5);
          const alpha = (1 - Math.pow(u, 1.65));
          const rx = sc.rx0 + (sc.rx1 - sc.rx0) * ease;
          const ry = sc.ry0 + (sc.ry1 - sc.ry0) * ease;
          const a0 = sc.a0 + sc.dir * u * 1.45;
          const pts = [];
          for (let s = 0; s <= 18; s++) {
            const ang = a0 + (s / 18) * sc.span * sc.dir;
            pts.push([sc.x + Math.cos(ang) * rx, sc.y + Math.sin(ang) * ry]);
          }
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          drawTpRibbon(c, pts, sc.w * (1 - u * 0.35), sc.col, sc.core, alpha, dark, true);
          c.restore();
        }

        // 4. Blinding 16-ray golden-white Mach Impact Starburst right at the landing thumb!
        for (let i = boomStars.length - 1; i >= 0; i--) {
          const bs = boomStars[i];
          const u = (T - bs.t0) / bs.dur;
          if (u < 0) continue;
          if (u >= 1) { boomStars.splice(i, 1); continue; }
          const pop = u < 0.12 ? (u / 0.12) : 1 - Math.pow((u - 0.12) / 0.88, 1.42);
          const sc = 0.6 + 0.72 * Math.sin(Math.min(1, u * 1.4) * Math.PI * 0.5);
          c.save();
          c.translate(bs.x, bs.y);
          c.rotate(u * 0.18);
          if (dark) c.globalCompositeOperation = 'lighter';

          // Outer razor crimson-gold 16-ray anime impact star
          c.beginPath();
          for (let k = 0; k < 32; k++) {
            const a = (k / 32) * Math.PI * 2 + bs.rot;
            const isTip = k % 2 === 0;
            const major = k % 4 === 0;
            const rad = (isTip ? (major ? 96 : 64) : 22) * sc;
            const px = Math.cos(a) * rad, py = Math.sin(a) * rad;
            if (k === 0) c.moveTo(px, py); else c.lineTo(px, py);
          }
          c.closePath();
          c.globalAlpha = pop * 0.94;
          c.fillStyle = '#ffcf38';
          c.fill();
          if (!dark) {
            c.strokeStyle = '#181024';
            c.lineWidth = 1.6;
            c.stroke();
          }

          // Incandescent white-cyan inner flare orb
          const g = c.createRadialGradient(0, 0, 5, 0, 0, 52 * sc);
          g.addColorStop(0, '#ffffff');
          g.addColorStop(0.54, '#fff8cc');
          g.addColorStop(0.82, 'rgba(56, 232, 255, 0.45)');
          g.addColorStop(1, 'rgba(255, 208, 56, 0)');
          c.globalAlpha = pop;
          c.fillStyle = g;
          c.beginPath(); c.arc(0, 0, 52 * sc, 0, Math.PI * 2); c.fill();
          c.restore();
        }

        // 5. Flying angular cyan & gold diamond shards blasting out of the sonic boom!
        for (let i = diamondShards.length - 1; i >= 0; i--) {
          const ds = diamondShards[i];
          const u = (T - ds.t0) / ds.dur;
          if (u >= 1) { diamondShards.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.5);
          const px = ds.x + Math.cos(ds.a) * ds.dist * ease;
          const py = ds.y + Math.sin(ds.a) * ds.dist * ease;
          const alpha = 1 - Math.pow(u, 2.0);
          const s = ds.sz * (1 - u * 0.25);
          c.save();
          c.translate(px, py);
          c.rotate(ds.a);
          c.globalAlpha = alpha;
          c.fillStyle = ds.col;
          c.strokeStyle = dark ? '#ffffff' : '#141022';
          c.lineWidth = 1.5;
          c.beginPath();
          c.moveTo(s * 1.55, 0); c.lineTo(0, -s * 0.56); c.lineTo(-s * 1.15, 0); c.lineTo(0, s * 0.56);
          c.closePath();
          c.fill();
          c.stroke();
          c.restore();
        }

        // 6. Flying 3D cobalt-gold debris cubes!
        for (let i = impactCubes.length - 1; i >= 0; i--) {
          const cb = impactCubes[i];
          const u = (T - cb.t0) / cb.dur;
          if (u >= 1) { impactCubes.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.9);
          const px = cb.x + Math.cos(cb.a) * cb.dist * ease;
          const py = cb.y + Math.sin(cb.a) * cb.dist * ease - Math.sin(u * Math.PI) * 14;
          const alpha = 1 - Math.pow(u, 2.1);
          const s = cb.sz * (1 - u * 0.22);
          c.save();
          c.translate(px, py);
          c.rotate(cb.rot0 + cb.rv * u);
          c.globalAlpha = alpha;
          c.fillStyle = cb.isBlue ? '#4ab4ff' : '#2c2544';
          c.strokeStyle = dark ? '#dffbff' : '#141022';
          c.lineWidth = 1.6;
          c.fillRect(-s / 2, -s / 2, s, s);
          c.strokeRect(-s / 2, -s / 2, s, s);
          c.fillStyle = cb.isBlue ? '#e4fbff' : '#ffcf38';
          c.fillRect(-s / 2 + 1, -s / 2 + 1, s * 0.45, s * 0.36);
          c.restore();
        }

        // 7. Front pass of 3D orbiting Overdrive Lock plasma ribbons + crackling arc lightning + rising diamond embers!
        drawOverdriveOrbit(c, m, T, dark, 'front');

        if (isLockedOn || (isCompact && hovering && btn.getAttribute('aria-checked') === 'true')) {
          const spreadScale = isCompact ? 0.28 : 1;
          const maxRise = isCompact ? 28 : 108;
          const baseOffset = isCompact ? 6 : 16;
          for (const em of tpEmbers) {
            em.y = (em.y + em.vy * dt) % 1;
            const fade = Math.sin(em.y * Math.PI) * 0.94;
            const px = m.midX + em.x * spreadScale + Math.sin(tSec * 4.5 + em.phase) * em.sway * spreadScale;
            const py = m.by + baseOffset - em.y * maxRise;
            const r = em.sz * (1 - em.y * 0.42);
            c.save();
            if (dark) c.globalCompositeOperation = 'lighter';
            c.globalAlpha = fade;
            c.fillStyle = em.cyan ? '#58ecff' : '#ffcf38';
            c.beginPath();
            if (em.diamond) {
              c.moveTo(px, py - r * 1.45); c.lineTo(px + r, py); c.lineTo(px, py + r * 1.45); c.lineTo(px - r, py);
              c.closePath();
            } else {
              c.arc(px, py, r, 0, Math.PI * 2);
            }
            c.fill();
            c.restore();
          }
          if (fxFront.visible && T - lastOrbBolt > 340) {
            lastOrbBolt = T;
            const topEdge = Math.random() < 0.55;
            const y0 = topEdge ? m.by + 2 : m.by + m.bh - 2;
            const y1 = topEdge ? m.by - (isCompact ? 8 : 22) : m.by + m.bh + (isCompact ? 6 : 18);
            const x0 = m.bx + 14 + Math.random() * Math.max(8, m.bw - 28);
            const x1 = m.bx + 14 + Math.random() * Math.max(8, m.bw - 28);
            fxFront.bolt(x0, y0, x1, y1, {
              dur: 210, width: 1.9, jag: 0.32,
              midColor: '#c4f8ff', outerColor: '#7b3aff', outerColorDark: '#38ecff',
            });
          }
        }
      });

      function clearStepTimers() {
        stepTimers.forEach((id) => clearTimeout(id));
        stepTimers = [];
      }

      function clearDemoTimers() {
        demoTimers.forEach((id) => clearTimeout(id));
        demoTimers = [];
      }

      function toggle(next, { cinematic = false, quiet = false } = {}) {
        const on = typeof next === 'boolean' ? next : btn.getAttribute('aria-checked') !== 'true';
        const wasOn = btn.getAttribute('aria-checked') === 'true';
        if (on === wasOn) return;

        clearStepTimers();
        clearTimeout(compactSettleTimer);
        if (quiet) {
          btn.setAttribute('aria-checked', String(on));
          btn.classList.remove('dashing');
          row.classList.toggle('on', on);
          row.classList.remove('dashing');
          isLockedOn = on && !isCompact;
          aura.on = on && (!isCompact || hovering);
          setStageHud(on ? 3 : 0);
          return;
        }
        placeTpAura();
        flashHot(cell, 1850);
        const m = trackMetrics();
        const fromX = wasOn ? m.rightX : m.leftX;
        const toX = on ? m.rightX : m.leftX;
        const now = performance.now();

        if (on) {
          // === STAGE 1: 01 FLASH-STEP AFTERIMAGE (5-layer ghost trail + massive Z-cleave + 3 bolts + 14 speed blades!) ===
          setStageHud(1);
          isLockedOn = false;
          aura.on = false;
          sound.toggleFlashStep();

          // 5 staggered overlapping cyan, electric-violet & crimson-magenta flash-step ghost silhouettes!
          afterimages.push(
            { t0: now,      dur: 620, x: fromX - 76, y: m.cy, r: 24, driftX: -14, fill: 'rgba(56, 232, 255, 0.24)', stroke: 'rgba(36, 216, 255, 0.72)', maxA: 0.86 },
            { t0: now + 14, dur: 600, x: fromX - 56, y: m.cy, r: 25, driftX: -10, fill: 'rgba(138, 68, 255, 0.32)', stroke: 'rgba(168, 96, 255, 0.84)', maxA: 0.90 },
            { t0: now + 28, dur: 580, x: fromX - 36, y: m.cy, r: 26, driftX: -6,  fill: 'rgba(232, 25, 86, 0.40)',  stroke: 'rgba(255, 58, 110, 0.90)', maxA: 0.95 },
            { t0: now + 42, dur: 550, x: fromX - 18, y: m.cy, r: 26, driftX: -2,  fill: 'rgba(56, 232, 255, 0.46)', stroke: 'rgba(140, 246, 255, 0.95)', maxA: 0.96 },
            { t0: now + 56, dur: 510, x: fromX - 2,  y: m.cy, r: 26, driftX: 8,   fill: 'rgba(255, 255, 255, 0.52)', stroke: 'rgba(255, 255, 255, 0.95)', maxA: 0.98 },
          );

          // Massive diagonal Z-lightning flash-step cleave + secondary razor counter-streak!
          zSlashes.push(
            {
              t0: now,
              dur: 520,
              w: 14.5,
              rimCol: '#e8195a',
              midCol: '#18d8ff',
              pts: [
                [m.bx - 48, m.by + m.bh + 56],
                [m.midX - 8, m.cy + 14],
                [m.midX - 28, m.cy - 2],
                [m.midX + 24, m.cy - 6],
                [m.midX + 4, m.cy - 22],
                [m.bx + m.bw + 54, m.by - 52],
              ],
            },
            {
              t0: now + 28,
              dur: 460,
              w: 7.5,
              rimCol: '#8b4dff',
              midCol: '#ffcf38',
              pts: [
                [m.bx - 64, m.cy + 18],
                [m.midX - 22, m.cy + 6],
                [m.midX + 12, m.cy - 12],
                [m.bx + m.bw + 66, m.cy - 24],
              ],
            },
          );

          // 3 jagged electric stepped-leader lightning arcs tearing across the track!
          fxFront.bolt(m.bx - 48, m.cy + 12, m.bx + m.bw + 38, m.cy - 14, { dur: 290, width: 2.6, jag: 0.28, midColor: '#d0faff', outerColor: '#18c8ff', outerColorDark: '#38ecff' });
          fxFront.bolt(m.bx - 30, m.cy - 24, m.bx + m.bw + 24, m.cy + 20, { dur: 270, width: 2.2, jag: 0.30, midColor: '#ffe0f0', outerColor: '#e8195a', outerColorDark: '#ff3a6e' });
          fxFront.bolt(m.bx - 16, m.by + m.bh + 18, m.bx + m.bw + 44, m.by - 20, { dur: 250, width: 2.0, jag: 0.28, midColor: '#e6d8ff', outerColor: '#7b3aff', outerColorDark: '#a855f7' });

          // 14 tapered calligraphy horizontal flash-step speed blades whipping past the pill!
          for (let k = 0; k < 14; k++) {
            const sy = m.by - 24 + (k / 13) * (m.bh + 48);
            const len = 130 + (k % 4) * 46;
            speedStreaks.push({
              t0: now + k * 10,
              dur: 380,
              x0: m.bx - 96 + (k % 3) * 24,
              x1: m.bx - 96 + (k % 3) * 24 + len,
              y: sy,
              w: k % 3 === 0 ? 5.2 : (k % 2 === 0 ? 3.4 : 2.2),
              dir: 1,
              colLight: k % 4 === 0 ? '#18c8ff' : (k % 5 === 0 ? '#e8194a' : '#161024'),
              colDark: k % 3 === 0 ? '#58ecff' : (k % 3 === 1 ? '#ff3a6e' : '#ffcf38'),
            });
          }

          spawnSfx(row, 'シュッ!', { x: m.bx + 8,  y: m.by - 58, palette: 'cyan', size: 28, tilt: -10, dur: 780 });
          spawnSfx(row, '瞬歩!',   { x: m.bx + m.bw + 10, y: m.by - 44, palette: 'cyan', size: 29, tilt: -7, dur: 800 });

          btn.setAttribute('aria-checked', 'true');
          btn.classList.add('dashing');
          row.classList.add('on', 'dashing');
          thumb.getAnimations().forEach((a) => a.cancel());

          const boomDelay = cinematic ? 740 : 125;
          if (cinematic) {
            thumb.animate([
              { transform: 'translateX(-77px) scaleX(0.80) scaleY(1.22)', offset: 0 },
              { transform: 'translateX(-68px) scaleX(1.48) scaleY(0.72)', offset: 0.72 },
              { transform: 'translateX(0px) scaleX(1.30) scaleY(0.80)', offset: 0.92 },
              { transform: 'translateX(0px) scale(1)', offset: 1 },
            ], { duration: boomDelay + 90, easing: 'cubic-bezier(0.2, 0.9, 0.25, 1)' });
          } else {
            thumb.animate([
              { transform: 'translateX(-77px) scaleX(1.48) scaleY(0.72)' },
              { transform: 'translateX(5px) scaleX(1.24) scaleY(0.82)', offset: 0.72 },
              { transform: 'translateX(0px) scale(1)' },
            ], { duration: 190, easing: 'cubic-bezier(0.18, 0.95, 0.25, 1)' });
          }

          // === STAGE 2: 02 MACH SONIC BOOM IMPACT (recoil lunge + 3 Mach cone rings + Sakuga shock crescents + 16-ray sunburst + 6 lightning bolts + debris cubes!) ===
          stepTimers.push(setTimeout(() => {
            setStageHud(2);
            btn.classList.remove('dashing');
            row.classList.remove('dashing');
            sound.toggleBoom();
            shake(row, 10.5, 340);

            // Physical Mach-impact recoil lunge on the whole pill switch!
            btn.animate([
              { transform: 'translateX(0px) scaleX(1) scaleY(1)' },
              { transform: 'translateX(12px) scaleX(1.07) scaleY(0.93)', offset: 0.18 },
              { transform: 'translateX(-4px) scaleX(0.98) scaleY(1.02)', offset: 0.54 },
              { transform: 'translateX(0px) scale(1)' },
            ], { duration: 310, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' });

            const tB = performance.now();
            // 3 staggered tilted 3D Mach Cone Sonic Boom rings!
            sonicRings.push(
              { t0: tB,       dur: 680, x: toX - 30, y: m.cy, shiftX: -14, rx0: 16, rx1: 48, ry0: 32, ry1: 118, w: 9.5, tilt: -0.11, midCol: '#24dcff', outerCol: '#ffcf38' },
              { t0: tB + 45,  dur: 620, x: toX - 10, y: m.cy, shiftX: -6,  rx0: 12, rx1: 36, ry0: 26, ry1: 92,  w: 6.5, tilt: -0.09, midCol: '#58f0ff', outerCol: '#e8195a' },
              { t0: tB + 95,  dur: 560, x: toX + 8,  y: m.cy, shiftX: 4,   rx0: 10, rx1: 28, ry0: 20, ry1: 68,  w: 4.5, tilt: -0.06, midCol: '#ffdf6b', outerCol: '#38ecff' },
            );

            // 2 massive sweeping tapered Sakuga plasma shock-crescents whipping around the impact!
            shockCrescents.push(
              { t0: tB,      dur: 560, x: toX - 6, y: m.cy, rx0: 46, rx1: 126, ry0: 42, ry1: 106, a0: -2.15, span: 2.35, dir:  1, w: 12.5, col: '#18d8ff', core: '#f2ffff' },
              { t0: tB + 28, dur: 540, x: toX - 6, y: m.cy, rx0: 42, rx1: 118, ry0: 38, ry1: 98,  a0:  1.05, span: 2.25, dir: -1, w: 11.0, col: '#e8195a', core: '#fff2a8' },
            );

            boomStars.push({ t0: tB, dur: 560, x: toX, y: m.cy, rot: 0.12 });

            // 6 jagged radial electric-gold & cyan impact lightning bolts firing cleanly into open space!
            for (let k = 0; k < 6; k++) {
              const a = (k / 6) * Math.PI * 2 + 0.25;
              const dist = 82 + Math.random() * 44;
              const gold = k % 2 === 0;
              fxFront.bolt(toX, m.cy, toX + Math.cos(a) * dist, m.cy + Math.sin(a) * dist * 0.85, {
                dur: 280, width: 2.4, jag: 0.28,
                midColor: gold ? '#fff4b0' : '#80f4ff',
                outerColor: gold ? '#e8194a' : '#2458ff',
                outerColorDark: gold ? '#ffae24' : '#38ecff',
              });
            }

            // 24 flying diamond shards + 8 cobalt-gold 3D debris cubes!
            for (let k = 0; k < 24; k++) {
              const a = (k / 24) * Math.PI * 2 + (Math.random() - 0.5) * 0.22;
              diamondShards.push({
                t0: tB,
                dur: 560 + Math.random() * 180,
                x: toX,
                y: m.cy,
                a,
                dist: 56 + Math.random() * 88,
                sz: 4.5 + Math.random() * 5.2,
                col: k % 4 === 0 ? '#ffcf38' : (k % 5 === 0 ? '#ff3a6e' : '#48ecff'),
              });
            }
            for (let k = 0; k < 8; k++) {
              const a = -1.2 + (k / 7) * 2.4 + (Math.random() - 0.5) * 0.25;
              impactCubes.push({
                t0: tB,
                dur: 640 + Math.random() * 180,
                x: toX,
                y: m.cy,
                a,
                dist: 66 + Math.random() * 76,
                sz: 7.5 + Math.random() * 5.5,
                rot0: Math.random() * 6.28,
                rv: (Math.random() - 0.5) * 9,
                isBlue: k % 2 === 0,
              });
            }

            fxFront.sparks(toX, m.cy, { n: 32, speed: 290, dur: 520, colors: ['#38ecff', '#ffcf38', '#ff3a6e', '#ffffff'], size: 4.0 });
            spawnSfx(row, 'ドンッ!!', { x: toX + 26, y: m.by - 58, palette: 'solar', size: 34, tilt: -8, dur: 940 });
            line.textContent = '02 MACH SONIC BOOM! Triple shock-cone + plasma crescents on impact!';
          }, boomDelay));

          // === STAGE 3: 03 OVERDRIVE LOCKED ON (roaring WebGL2 cyan-violet cel flames + orbiting 3D ribbons + lightning!) ===
          stepTimers.push(setTimeout(() => {
            setStageHud(3);
            isLockedOn = true;
            placeTpAura();
            aura.on = true;
            spawnSfx(row, 'メラメラッ!!', { x: m.midX + 6, y: m.by - 94, palette: 'arcane', size: 28, tilt: -5, dur: 1320 });
            line.textContent = '03 OVERDRIVE LOCKED ON — roaring cyan-violet plasma flames & orbiting ribbons.';
            if (isCompact) {
              compactSettleTimer = setTimeout(() => {
                if (!isCompact) return;
                isLockedOn = false;
                if (!hovering) aura.on = false;
              }, 1150);
            }
          }, boomDelay + (cinematic ? 980 : 320)));

          announce('Turbo flash step enabled');
        } else {
          // Crisp reverse Flash-Step OFF sheath!
          isLockedOn = false;
          aura.on = false;
          setStageHud(0);
          btn.setAttribute('aria-checked', 'false');
          btn.classList.remove('dashing');
          row.classList.remove('on', 'dashing');
          sound.toggleOff();

          afterimages.push(
            { t0: now,      dur: 460, x: fromX + 36, y: m.cy, r: 24, driftX: 12, fill: 'rgba(134, 68, 255, 0.30)', stroke: 'rgba(168, 96, 255, 0.78)', maxA: 0.85 },
            { t0: now + 18, dur: 430, x: fromX + 16, y: m.cy, r: 25, driftX: 6,  fill: 'rgba(56, 232, 255, 0.38)', stroke: 'rgba(88, 240, 255, 0.86)', maxA: 0.90 },
            { t0: now + 36, dur: 390, x: fromX - 2,  y: m.cy, r: 25, driftX: 0,  fill: 'rgba(255, 255, 255, 0.42)', stroke: 'rgba(180, 246, 255, 0.92)', maxA: 0.92 },
          );
          shockCrescents.push(
            { t0: now, dur: 420, x: toX + 8, y: m.cy, rx0: 36, rx1: 88, ry0: 32, ry1: 72, a0: 1.4, span: 2.1, dir: 1, w: 8.5, col: '#38ecff', core: '#ffffff' },
          );
          fxFront.bolt(fromX + 12, m.cy, toX - 10, m.cy, { dur: 210, width: 2.4, jag: 0.25, midColor: '#b8f4ff', outerColor: '#2660ff', outerColorDark: '#38ecff' });
          fxFront.ring(toX, m.cy, { r0: 8, r1: 48, dur: 300, color: '#58ecff', outerColor: '#6b38ff', width: 5.5 });
          spawnSfx(row, 'シュンッ!', { x: toX - 20, y: m.by - 48, palette: 'cyan', size: 24, tilt: 9, dur: 660 });
          line.textContent = 'Vanished back to standby stance.';
          announce('Turbo flash step disabled');
        }
      }

      function resetTp() {
        clearDemoTimers();
        clearStepTimers();
        isLockedOn = false;
        lockAlpha = 0;
        aura.snap(0);
        afterimages = [];
        zSlashes = [];
        sonicRings = [];
        shockCrescents = [];
        boomStars = [];
        diamondShards = [];
        impactCubes = [];
        speedStreaks = [];
        btn.setAttribute('aria-checked', 'false');
        btn.classList.remove('dashing');
        row.classList.remove('on', 'dashing');
        thumb.getAnimations().forEach((a) => a.cancel());
        btn.getAnimations().forEach((a) => a.cancel());
        setStageHud(0);
        line.textContent = 'Standby. Flip to flash-step with afterimages and sonic boom.';
      }

      function startDemo() {
        resetTp();
        demoTimers.push(setTimeout(() => toggle(true, { cinematic: true }), 550));
        demoTimers.push(setTimeout(() => toggle(false), 4650));
      }

      btn.addEventListener('click', () => { clearDemoTimers(); toggle(); });
      stage.querySelectorAll('.tp-chips .chip[data-tp]').forEach((ch) => {
        ch.addEventListener('click', () => {
          const m = ch.dataset.tp;
          if (m === 'demo') startDemo();
          else if (m === 'on') { clearDemoTimers(); toggle(true); }
          else if (m === 'off') { clearDemoTimers(); toggle(false); }
        });
      });

      api.tp = {
        set: (v, opts) => toggle(!!v, opts),
        demo: startDemo,
        reset: resetTp,
      };
    })();
  }

  // <aura-toggle label="Turbo" checked>  ·  .checked  ·  change event
  bridge({ root, emit }) {
    const sw = this._sw = root.querySelector('.tp');
    const label = this.getAttribute('label');
    if (label) { root.querySelector('.tp-cap').textContent = label; sw.setAttribute('aria-label', label); }
    new MutationObserver(() => emit('change', this.checked)).observe(sw, { attributes: true, attributeFilter: ['aria-checked'] });
    if (this.hasAttribute('checked')) this.set(true, { quiet: true });
  }
  get checked() { return this._sw.getAttribute('aria-checked') === 'true'; }
  set checked(v) { if (!!v !== this.checked) this.set(!!v); }
}

define('aura-toggle', AuraToggle);

return AuraToggle;
})();

// --- controls/tabs.js ---
const AuraTabs = (() => {
// <aura-tabs>: generated from the Aura Clash showcase, then edited by hand. See tabs/README.md.

const markup = `
<div class="stage" id="s-tabs">
  <div class="tabs-wrap">
    <div class="tabs" role="tablist" aria-label="Battle stance">
      <span class="tab-slider" aria-hidden="true"></span>
      <button role="tab" aria-selected="true" id="tab-1" data-stance="flame">Form 1</button>
      <button role="tab" aria-selected="false" tabindex="-1" id="tab-2" data-stance="volt">Form 2</button>
      <button role="tab" aria-selected="false" tabindex="-1" id="tab-3" data-stance="void">Form 3</button>
    </div>
    <div class="tabpanel" role="tabpanel" aria-labelledby="tab-1">Flame Stance — relentless solar pressure.</div>
  </div>
</div>
<p class="line" id="l-tabs">Switch forms to launch a tag-in crescent slash.</p>
`;

class AuraTabs extends AuraElement {
  static key = 'tabs';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-tabs');
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.tabs-wrap');
      const tabBar = wrap.querySelector('.tabs');
      const tabSlider = tabBar?.querySelector('.tab-slider');
      const tabs = [...wrap.querySelectorAll('[role="tab"]')];
      const panel = wrap.querySelector('[role="tabpanel"]');
      const line = document.getElementById('l-tabs');

      const aura = makeAura(wrap, { mode: 'kiAura', palette: 'solar', height: 34, speed: 1.4, z: 1 });
      const tabRibbon = makeAura(wrap, { mode: 'brushRibbon', palette: 'arcane', speed: 1.55, z: 2 });
      const fx = makeFx(wrap, { z: 8, bleed: 115 });
      let tabSurge = 0.2;

      const STANCES = {
        flame: { pal: 'solar',  col: '#e8194a', mid: '#ffbe2e', sfx: 'solar',  copy: 'Flame Stance — relentless solar pressure.' },
        volt:  { pal: 'volt',   col: '#2542e8', mid: '#38e4ff', sfx: 'cyan',   copy: 'Volt Stance — hyper-velocity counter frames.' },
        void:  { pal: 'arcane', col: '#5b2ae6', mid: '#c878ff', sfx: 'arcane', copy: 'Void Stance — phantom guard-break mixups.' },
      };

      let currentIdx = 0;

      function syncTabSlider(tabEl) {
        if (!tabSlider || !tabEl) return;
        tabSlider.style.left = `${tabEl.offsetLeft}px`;
        tabSlider.style.width = `${tabEl.offsetWidth}px`;
      }

      function spawnTabGhosts(fromTab, toTab, elSpec) {
        if (!tabBar || !fromTab || !toTab || fromTab === toTab) return;
        const x0 = fromTab.offsetLeft, w0 = fromTab.offsetWidth;
        const x1 = toTab.offsetLeft,   w1 = toTab.offsetWidth;
        const ghostCols = [elSpec.hex.pri, elSpec.hex.sec, '#38ecff'];
        for (let g = 0; g < 3; g++) {
          const f = (g + 1) / 4;
          const gx = x0 + (x1 - x0) * f;
          const gw = w0 + (w1 - w0) * f;
          const gh = document.createElement('span');
          gh.className = 'tab-ghost';
          gh.style.left = `${gx}px`;
          gh.style.width = `${gw}px`;
          gh.style.background = ghostCols[g % ghostCols.length];
          gh.style.boxShadow = `0 0 18px ${ghostCols[g % ghostCols.length]}`;
          tabBar.appendChild(gh);
          const anim = gh.animate([
            { opacity: 0.72 - g * 0.14, transform: `scaleX(1.08) translateX(${(x1 > x0 ? -6 : 6) * (3 - g)}px)` },
            { opacity: 0, transform: 'scaleX(0.92) translateX(0px)' },
          ], { duration: 280 + g * 55, delay: g * 24, easing: 'cubic-bezier(0.2, 0.85, 0.35, 1)', fill: 'forwards' });
          anim.onfinish = () => gh.remove();
        }
      }

      function tabCenter(el) {
        const wr = wrap.getBoundingClientRect();
        const tr = el.getBoundingClientRect();
        return {
          x: tr.left - wr.left + tr.width / 2,
          y: tr.top - wr.top + tr.height / 2,
          w: tr.width,
          h: tr.height,
          left: tr.left - wr.left,
          top: tr.top - wr.top,
        };
      }

      function placeTabAura() {
        const active = tabs[currentIdx];
        syncTabSlider(active);
        const m = tabCenter(active);
        const padX = 32, padTop = 68, padBot = 14;
        aura.place(m.left - padX, m.top - padTop, m.w + padX * 2, m.h + padTop + padBot, {
          cx: padX + m.w / 2,
          cy: padTop + m.h / 2,
          hw: m.w / 2 - 2,
          hh: m.h / 2 - 2,
          r: 10,
        });
        if (tabBar) {
          const bm = tabCenter(tabBar);
          const rPadX = 64, rPadY = 58;
          tabRibbon.place(bm.left - rPadX, bm.top - rPadY, bm.w + rPadX * 2, bm.h + rPadY * 2, {
            cx: rPadX + bm.w / 2,
            cy: rPadY + bm.h / 2,
            hw: bm.w / 2 - 2,
            hh: bm.h / 2 - 2,
            r: 16,
          });
        }
      }
      layoutCallbacks.push(placeTabAura);
      placeTabAura();
      aura.snap(1);
      tabRibbon.level = soloKey ? 0.80 : 0.56;
      tabRibbon.p2 = elStyleIdx(state.el);
      tabRibbon.snap(1);
      (function tabRibLoop() {
        requestAnimationFrame(tabRibLoop);
        tabSurge *= 0.92;
        tabRibbon.p1 = tabSurge;
        const baseT = soloKey ? 0.80 : 0.56;
        tabRibbon.level = baseT + tabSurge * 0.62;
      })();

      function selectTab(idx, animate = true) {
        if (idx === currentIdx && animate) return;
        const prevTab = tabs[currentIdx];
        const nextTab = tabs[idx];
        const st = STANCES[nextTab.dataset.stance] || STANCES.flame;

        tabs.forEach((t, i) => {
          t.setAttribute('aria-selected', String(i === idx));
          t.tabIndex = i === idx ? 0 : -1;
        });
        panel.textContent = ctx.host._panels?.[idx] ?? st.copy;
        panel.setAttribute('aria-labelledby', nextTab.id);

        const from = tabCenter(prevTab);
        const el = getElement();
        currentIdx = idx;
        aura.setPalette(el.aura);
        placeTabAura();
        const to = tabCenter(nextTab);

        if (animate) {
          tabSurge = 1.0;
          flashHot(cell, 750);
          rgbRecoil(tabBar);
          spawnTabGhosts(prevTab, nextTab, el);
          sound.slash(idx === 1 ? 1.2 : idx === 2 ? 0.9 : 1.05);
          const dirRight = to.x >= from.x;
          fx.slash(from.x, from.y + 4, to.x, to.y - 4, {
            dur: 290,
            bend: dirRight ? -34 : 34,
            width: 18,
            color: el.hex.slash,
            midColor: el.hex.slashMid,
          });
          fx.glint(to.x, to.y - 8, { r: 26, dur: 260, color: el.hex.sec, delay: 75 });
          fx.sparks(to.x, to.y - 4, {
            n: 16, speed: 215, dur: 420,
            colors: el.hex.sparks,
            delay: 70,
          });
          if (nextTab.dataset.stance === 'volt' || el.id === 'thunder') {
            fx.bolt(from.x, from.y, to.x, to.y, { dur: 220, width: 2.2, midColor: el.hex.boltMid, outerColor: el.hex.boltOut, outerColorDark: el.hex.boltDark });
          }
          spawnSfx(wrap, 'ザンッ!', { x: to.x, y: to.y - 46, palette: el.sfx, size: 23, tilt: dirRight ? -10 : 9, dur: 640 });
          line.textContent = `Tagged into ${nextTab.textContent} (${el.label.toUpperCase()} stance active).`;
          announce(`${nextTab.textContent} selected`);
        }
      }

      tabs.forEach((t, i) => {
        t.addEventListener('click', () => selectTab(i, true));
        t.addEventListener('keydown', (e) => {
          if (e.key === 'ArrowRight') { e.preventDefault(); const n = (i + 1) % tabs.length; tabs[n].focus(); selectTab(n, true); }
          if (e.key === 'ArrowLeft')  { e.preventDefault(); const n = (i + tabs.length - 1) % tabs.length; tabs[n].focus(); selectTab(n, true); }
        });
      });

      api.tabs = { select: (i) => selectTab(i, true) };
    })();
  }

  // <aura-tabs tabs="One|Two|Three" panels="First panel|Second|Third">  ·  .selected  ·  change event
  bridge({ root, emit }) {
    const tabs = this._tabs = [...root.querySelectorAll('[role=tab]')];
    const names = (this.getAttribute('tabs') || '').split('|').map((s) => s.trim());
    if (names.some(Boolean)) {
      tabs.forEach((t, i) => {
        if (names[i]) {
          t.hidden = false;
          t.textContent = names[i];
        } else {
          t.hidden = true;
        }
      });
    }
    const panels = this.getAttribute('panels');
    if (panels) { this._panels = panels.split('|').map((s) => s.trim()); root.querySelector('[role=tabpanel]').textContent = this._panels[0]; }
    for (const t of tabs) new MutationObserver(() => { if (t.getAttribute('aria-selected') === 'true') emit('change', this.selected); }).observe(t, { attributes: true, attributeFilter: ['aria-selected'] });
  }
  get selected() { return this._tabs.findIndex((t) => t.getAttribute('aria-selected') === 'true'); }
  set selected(i) { this.select(+i); }
}

define('aura-tabs', AuraTabs);

return AuraTabs;
})();

// --- controls/input.js ---
const AuraInput = (() => {
// <aura-input>: generated from the Aura Clash showcase, then edited by hand. See input/README.md.

const markup = `
<div class="stage" id="s-ki">
  <div class="ki">
    <div class="ki-combo" aria-hidden="true">
      <span class="kc-lbl">COMBO</span>
      <b class="kc-num">00</b>
      <span class="kc-hits">HITS!</span>
    </div>
    <input type="text" placeholder="Enter command (press Enter)" aria-label="Battle command" autocomplete="off" spellcheck="false">
  </div>
</div>
<p class="line" id="l-ki">Focus to ignite ki aura &amp; levitate debris; type for caret sparks.</p>
`;

class AuraInput extends AuraElement {
  static key = 'ki';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-ki');
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.ki');
      const input = wrap.querySelector('input');
      const comboEl = wrap.querySelector('.ki-combo');
      const comboNum = comboEl?.querySelector('.kc-num');
      const line = document.getElementById('l-ki');

      const aura = makeAura(wrap, { mode: 'kiAura', palette: 'solar', height: 54, speed: 1.5, z: 2 });
      const fxPebbles = makeFx(wrap, { z: 3, bleed: 96 }); // strictly behind the text input (z: 4)!
      const fx = makeFx(wrap, { z: 7, bleed: 115 });

      // Hidden measurer for exact caret X sparks
      const measureCtx = document.createElement('canvas').getContext('2d');
      let focused = false;
      let lastArc = 0;
      let comboCount = 0;
      let comboDecayTimer = null;

      function renderCombo(count, { pop = true, finisher = false } = {}) {
        comboCount = Math.max(0, Math.min(99, count));
        if (!comboEl || !comboNum) return;
        if (comboCount <= 0) {
          comboEl.classList.remove('show', 'pop', 'finisher');
          aura.level = focused ? 0.82 : 0.4;
          return;
        }
        comboNum.textContent = String(comboCount).padStart(2, '0');
        comboEl.classList.add('show');
        comboEl.classList.toggle('finisher', finisher);
        aura.level = Math.min(1.85, 0.85 + comboCount * 0.085);
        aura.speed = 1.45 + Math.min(1.1, comboCount * 0.08);
        if (pop) {
          comboEl.classList.remove('pop');
          void comboEl.offsetWidth;
          comboEl.classList.add('pop');
          clearTimeout(comboEl._popTimer);
          comboEl._popTimer = setTimeout(() => comboEl.classList.remove('pop'), 140);
        }
      }

      // Persistent levitating angular pebbles rising cleanly around the exterior of the field!
      const pebbles = [...Array(11)].map((_, i) => ({
        x: -0.04 + (i / 10) * 1.08 + (Math.random() - 0.5) * 0.05,
        y: Math.random(),
        vy: 0.24 + Math.random() * 0.28,
        sz: 3.5 + Math.random() * 4.2,
        rot: Math.random() * 6.28,
        rv: (Math.random() - 0.5) * 3.5,
        alpha: 0,
      }));

      fxPebbles.addPersistent((c, T, dark) => {
        const dt = 0.016;
        const iw = input.offsetWidth;
        const ix = input.offsetLeft;
        const iy = input.offsetTop;
        const ih = input.offsetHeight;

        let any = false;
        for (const p of pebbles) {
          p.alpha += ((focused ? 1 : 0) - p.alpha) * 0.1;
          if (p.alpha < 0.02) continue;
          any = true;
          p.y += p.vy * dt;
          if (p.y > 1.0) p.y = 0;
          p.rot += p.rv * dt;

          const px = ix + p.x * iw + Math.sin(T * 0.004 + p.rot) * 4;
          const py = iy + ih + 10 - p.y * (ih + 74);
          const fade = Math.sin(p.y * Math.PI) * p.alpha;
          const s = p.sz;

          c.save();
          c.translate(px, py);
          c.rotate(p.rot);
          c.globalAlpha = fade * 0.9;
          c.fillStyle = dark ? '#4c4668' : '#352e45';
          c.strokeStyle = dark ? '#ffbe2e' : '#17121f';
          c.lineWidth = 1.2;
          c.beginPath();
          c.moveTo(-s, s * 0.4);
          c.lineTo(-s * 0.3, -s * 0.75);
          c.lineTo(s * 0.85, -s * 0.35);
          c.lineTo(s * 0.5, s * 0.7);
          c.closePath();
          c.fill();
          c.stroke();
          c.restore();
        }

        if (focused && T - lastArc > 520 + Math.random() * 500) {
          lastArc = T;
          const side = Math.random() < 0.5 ? ix + 4 : ix + iw - 4;
          fx.bolt(side, iy + ih - 4, side + (side < ix + iw / 2 ? -18 : 18), iy - 28, {
            dur: 200, width: 1.7, jag: 0.28, anchorFlare: false,
          });
        }
        if (!any && !focused) return;
      });

      function placeKiAura() {
        const padX = 28, padTop = 82, padBot = 20;
        aura.place(input.offsetLeft - padX, input.offsetTop - padTop, input.offsetWidth + padX * 2, input.offsetHeight + padTop + padBot, {
          cx: padX + input.offsetWidth / 2,
          cy: padTop + input.offsetHeight / 2,
          hw: input.offsetWidth / 2,
          hh: input.offsetHeight / 2,
          r: 12,
        });
      }
      layoutCallbacks.push(placeKiAura);
      placeKiAura();

      function caretX() {
        const cs = getComputedStyle(input);
        measureCtx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
        const txt = input.value.slice(0, input.selectionStart ?? input.value.length);
        const w = measureCtx.measureText(txt).width;
        return input.offsetLeft + Math.min(input.offsetWidth - 18, 16 + w);
      }

      input.addEventListener('focus', () => {
        focused = true;
        placeKiAura();
        aura.level = Math.max(0.85, 0.85 + comboCount * 0.08);
        aura.on = true;
        flashHot(cell, 900);
        const cx = input.offsetLeft + input.offsetWidth / 2;
        const cy = input.offsetTop + input.offsetHeight / 2;
        const elF = getElement();
        fx.ring(cx, cy, { r0: 28, r1: 112, dur: 320, color: elF.hex.sec, outerColor: elF.hex.pri, width: 5.5, aspect: 0.34 });
        sound.crackle(0.95);
        line.textContent = 'KI CHARGING — type to build combo hits, press Enter for Finisher!';
      });

      input.addEventListener('blur', () => {
        focused = false;
        aura.on = false;
        line.textContent = 'Power lowered. Focus again to ignite ki.';
      });

      input.addEventListener('input', () => {
        const x = caretX();
        const y = input.offsetTop + input.offsetHeight / 2;
        const elK = getElement();
        const len = input.value.length;
        clearTimeout(comboDecayTimer);
        if (len === 0) {
          renderCombo(0, { pop: false });
        } else {
          const nextHits = Math.max(comboCount + 1, len);
          renderCombo(nextHits, { pop: true, finisher: false });
          sound.comboTick(nextHits);
          fx.glint(x, y, { r: 17, dur: 185, color: elK.hex.sec });
          fx.sparks(x, y, { n: 7, speed: 145, dur: 270, colors: elK.hex.sparks, gravity: 55, size: 2.8 });
          if (nextHits >= 5 && nextHits % 5 === 0) {
            fx.ring(x, y, { r0: 6, r1: 38, dur: 240, color: elK.hex.sec, outerColor: elK.hex.pri, width: 4.5 });
          }
          line.textContent = `${String(nextHits).padStart(2, '0')} HIT COMBO! Press Enter to detonate Finisher.`;
          comboDecayTimer = setTimeout(() => {
            if (!focused) renderCombo(0, { pop: false });
          }, 4500);
        }
      });

      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
          ctx.emit('aura-submit', input.value);
          const cmd = input.value.trim() || 'FINISHER';
          const cx = input.offsetLeft + input.offsetWidth / 2;
          const cy = input.offsetTop + input.offsetHeight / 2;
          const elK = getElement();
          const hits = Math.max(1, comboCount || cmd.length);
          renderCombo(hits, { pop: true, finisher: true });
          flashHot(cell, 1200);
          sound.unleash();
          shake(wrap, 8, 280);
          rgbRecoil(wrap);
          // Full Sakuga Combo Finisher: 2-frame B&W impact flash + refractive shockwave bubble + slash cleave!
          fx.impactFrame(cx, cy, {
            rMax: 118,
            spikes: 26,
            dur: 390,
            colors: elK.hex.sparks,
          });
          fx.ring(cx, cy, { r0: 24, r1: 152, dur: 400, color: elK.hex.sec, outerColor: elK.hex.pri, width: 8.5, aspect: 0.36 });
          fx.slash(input.offsetLeft - 14, cy + 8, input.offsetLeft + input.offsetWidth + 14, cy - 10, {
            dur: 280, bend: -16, width: 15, color: elK.hex.slash, midColor: elK.hex.slashMid,
          });
          fx.sparks(cx, cy, { n: 24, speed: 270, dur: 480, debris: true, colors: elK.hex.sparks });
          spawnSfx(wrap, hits >= 5 ? '極・発動!!' : 'ゴゴゴッ!', {
            x: cx - 32, y: input.offsetTop - 26, palette: elK.sfx, size: 25, tilt: -9, dur: 820,
          });
          line.textContent = `COMBO FINISHER (${hits} HITS) · "${cmd}"!`;
          announce(`Combo finisher executed ${cmd} with ${hits} hits`);
        }
      });

      api.ki = {
        focus: () => input.focus(),
        blur: () => input.blur(),
        type: (txt, { finish = false } = {}) => {
          input.focus();
          comboCount = 0;
          input.value = '';
          for (let i = 0; i < txt.length; i++) {
            input.value = txt.slice(0, i + 1);
            input.dispatchEvent(new Event('input'));
          }
          if (finish) input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        },
        execute: (txt) => {
          input.focus();
          comboCount = Math.max(0, (txt?.length || 1) - 1);
          input.value = txt;
          input.dispatchEvent(new Event('input'));
          input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
        },
      };
    })();
  }

  // <aura-input placeholder="Type a command" label="Command">  ·  .value  ·  aura-submit on Enter (input events reach the page as usual)
  bridge({ root }) {
    const input = this._input = root.querySelector('input');
    if (this.hasAttribute('placeholder')) input.placeholder = this.getAttribute('placeholder');
    if (this.getAttribute('label')) input.setAttribute('aria-label', this.getAttribute('label'));
    if (this.hasAttribute('value')) input.value = this.getAttribute('value');
  }
  get value() { return this._input.value; }
  set value(v) { this._input.value = String(v ?? ''); }
}

define('aura-input', AuraInput);

return AuraInput;
})();

// --- controls/radio.js ---
const AuraRadio = (() => {
// <aura-radio>: generated from the Aura Clash showcase, then edited by hand. See radio/README.md.

const markup = `
<div class="stage" id="s-radio">
  <div class="radio-wrap">
    <fieldset class="radio">
      <legend class="sr">Elemental affinity</legend>
      <label data-el="Flame"><input type="radio" name="el" value="Flame"><span class="dot"></span>Flame</label>
      <label data-el="Volt" class="lit"><input type="radio" name="el" value="Volt" checked><span class="dot"></span>Volt</label>
      <label data-el="Gale"><input type="radio" name="el" value="Gale"><span class="dot"></span>Gale</label>
    </fieldset>
  </div>
</div>
<p class="line" id="l-radio">Volt locked on. Pick another element to fire homing bolts.</p>
`;

class AuraRadio extends AuraElement {
  static key = 'radio';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-radio');
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.radio-wrap');
      const labels = [...wrap.querySelectorAll('label')];
      const line = document.getElementById('l-radio');
      const fx = makeFx(wrap, { z: 7, bleed: 115 });
      const radioRibbon = makeAura(wrap, { mode: 'brushRibbon', palette: 'arcane', speed: 1.45, z: 2 });
      let activeLabel = labels.find((l) => l.classList.contains('lit')) || labels[1] || labels[0];
      let radioSurge = 0.25;

      // Persistent Tactical HUD Lock-On Reticle ([◇] + snapping 4-corner target brackets)
      let retX = 0, retY = 0, retTx = 0, retTy = 0, retInit = false;
      let retSpread = 16;
      let retFlash = 0;

      function dotCenterOf(labelEl) {
        const dot = labelEl?.querySelector('.dot');
        if (!dot) return null;
        const wr = wrap.getBoundingClientRect();
        const dr = dot.getBoundingClientRect();
        if (dr.width < 4) return null;
        return [dr.left - wr.left + dr.width * 0.5, dr.top - wr.top + dr.height * 0.5];
      }

      function syncReticleTarget(snap = false) {
        const pt = dotCenterOf(activeLabel);
        if (!pt) return;
        retTx = pt[0];
        retTy = pt[1];
        if (snap || !retInit) {
          retX = retTx;
          retY = retTy;
          retInit = true;
        }
      }

      fx.addPersistent((c, T, dark) => {
        if (!retInit) syncReticleTarget(true);
        if (!retInit) return;
        retX += (retTx - retX) * 0.24;
        retY += (retTy - retY) * 0.24;
        retSpread += (16.5 - retSpread) * 0.16;
        retFlash *= 0.88;

        const tSec = T * 0.001;
        const elR = getElement();
        const pri = elR.hex.pri;
        const sec = elR.hex.sec;
        const hot = elR.hex.light || '#ffffff';

        c.save();
        c.translate(retX, retY);
        if (dark) c.globalCompositeOperation = 'lighter';

        // 1. Rotating outer dashed HUD telemetry circle
        c.save();
        c.rotate(tSec * 1.15);
        c.strokeStyle = dark ? sec : pri;
        c.globalAlpha = 0.58 + retFlash * 0.38;
        c.lineWidth = 1.5;
        c.setLineDash([7, 6]);
        c.beginPath();
        c.arc(0, 0, retSpread + 6.5, 0, Math.PI * 2);
        c.stroke();
        c.setLineDash([]);
        c.restore();

        // 2. Counter-rotating razor inner diamond reticle [◇]
        c.save();
        c.rotate(-tSec * 1.65 + Math.PI * 0.25);
        const dSz = 11.5 + retFlash * 4.5;
        c.strokeStyle = retFlash > 0.25 ? '#ffffff' : (dark ? hot : pri);
        c.globalAlpha = 0.78 + retFlash * 0.22;
        c.lineWidth = 1.8 + retFlash * 1.0;
        c.strokeRect(-dSz, -dSz, dSz * 2, dSz * 2);
        c.restore();

        // 3. 4 snapping tactical corner brackets (⌜ ⌝ ⌞ ⌟) + cardinal lock ticks
        const b = retSpread + 1.5;
        const arm = 7.5;
        c.strokeStyle = retFlash > 0.3 ? '#ffffff' : (dark ? sec : pri);
        c.lineWidth = 2.3 + retFlash * 1.1;
        c.lineCap = 'square';
        c.globalAlpha = 0.90 + retFlash * 0.10;
        const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]];
        for (const [sx, sy] of corners) {
          c.beginPath();
          c.moveTo(sx * b, sy * (b - arm));
          c.lineTo(sx * b, sy * b);
          c.lineTo(sx * (b - arm), sy * b);
          c.stroke();
        }
        // 4 tiny cardinal crosshair pips
        c.strokeStyle = '#ffffff';
        c.lineWidth = 1.6;
        c.globalAlpha = 0.72 + retFlash * 0.28;
        for (let k = 0; k < 4; k++) {
          const a = k * Math.PI * 0.5;
          c.beginPath();
          c.moveTo(Math.cos(a) * (b + 2), Math.sin(a) * (b + 2));
          c.lineTo(Math.cos(a) * (b + 7), Math.sin(a) * (b + 7));
          c.stroke();
        }
        c.restore();
      });

      function placeRadioRibbon() {
        if (!activeLabel) return;
        syncReticleTarget(false);
        const wr = wrap.getBoundingClientRect();
        const lr = activeLabel.getBoundingClientRect();
        if (lr.width < 10) return;
        const lx = lr.left - wr.left;
        const ly = lr.top - wr.top;
        const padX = 52, padY = 44;
        radioRibbon.place(lx - padX, ly - padY, lr.width + padX * 2, lr.height + padY * 2, {
          cx: padX + lr.width / 2,
          cy: padY + lr.height / 2,
          hw: lr.width / 2 - 2,
          hh: lr.height / 2 - 2,
          r: 14,
        });
      }
      layoutCallbacks.push(() => { syncReticleTarget(true); placeRadioRibbon(); });
      placeRadioRibbon();
      syncReticleTarget(true);
      radioRibbon.level = soloKey ? 0.78 : 0.56;
      radioRibbon.p2 = elStyleIdx(state.el);
      radioRibbon.snap(1);
      (function radioRibLoop() {
        requestAnimationFrame(radioRibLoop);
        radioSurge *= 0.91;
        radioRibbon.p1 = radioSurge;
        const baseR = soloKey ? 0.78 : 0.56;
        radioRibbon.level = baseR + radioSurge * 0.62;
      })();

      function lockElement(labelEl) {
        const val = labelEl.dataset.el || 'Volt';
        const elR = getElement();
        activeLabel = labelEl;
        radioSurge = 1.0;
        retSpread = 29;
        retFlash = 1.0;
        placeRadioRibbon();
        const dot = labelEl.querySelector('.dot');
        const wr = wrap.getBoundingClientRect();
        const dr = dot.getBoundingClientRect();
        const tx = dr.left - wr.left + dr.width / 2;
        const ty = dr.top - wr.top + dr.height / 2;
        retTx = tx;
        retTy = ty;

        flashHot(cell, 800);
        labels.forEach((l) => l.classList.remove('lit', 'hit'));
        sound.homing();

        // Launch twin sweeping Bézier homing ki missiles into the target circle!
        let impacted = false;
        const onHit = () => {
          if (impacted) return;
          impacted = true;
          retFlash = 1.0;
          retSpread = 12.5;
          labelEl.classList.add('lit', 'hit');
          rgbRecoil(labelEl);
          setTimeout(() => labelEl.classList.remove('hit'), 200);
          sound.crackle(1.3);
          fx.ring(tx, ty, { r0: 6, r1: 46, dur: 320, color: elR.hex.sec, outerColor: elR.hex.pri, width: 6.5 });
          fx.ring(tx, ty, { r0: 14, r1: 32, dur: 240, color: '#ffffff', outerColor: elR.hex.sec, width: 3 });
          fx.glint(tx, ty, { r: 24, dur: 240, color: elR.hex.sec });
          fx.sparks(tx, ty, { n: 16, speed: 205, dur: 420, colors: elR.hex.sparks, size: 3.4 });
          if (val === 'Volt' || elR.id === 'thunder') {
            fx.bolt(tx - 32, ty - 22, tx + 24, ty + 24, { dur: 220, width: 2.0, midColor: elR.hex.boltMid, outerColor: elR.hex.boltOut, outerColorDark: elR.hex.boltDark });
          }
          spawnSfx(wrap, 'ドシュッ!', { x: tx + 52, y: ty - 34, palette: elR.sfx, size: 21, tilt: -9, dur: 600 });
          line.textContent = `${val} locked on with Tactical Reticle + homing ki bolts!`;
          announce(`${val} selected`);
        };

        fx.homingBolt(8, ty - 42, tx, ty, { dur: 240, bend: -46, color: elR.hex.pri, midColor: elR.hex.sec, onHit });
        fx.homingBolt(10, ty + 44, tx, ty, { dur: 265, bend: 48, color: elR.hex.pri, midColor: elR.hex.sec });
      }

      labels.forEach((l) => {
        const inp = l.querySelector('input');
        inp.addEventListener('change', () => {
          if (inp.checked) lockElement(l);
        });
      });

      api.radio = {
        pick(val) {
          const l = labels.find((x) => !x.hidden && (x.dataset.el === val || x.querySelector('input')?.value === val));
          if (!l) return;
          const inp = l.querySelector('input');
          inp.checked = true;
          lockElement(l);
        },
      };
    })();
  }

  // <aura-radio value="Flame" options="A|B">  ·  change event
  bridge({ root, emit }) {
    const labels = [...root.querySelectorAll('label')];
    if (this.hasAttribute('options')) {
      const opts = (this.getAttribute('options') || '').split('|').map((s) => s.trim());
      labels.forEach((lbl, idx) => {
        const inp = lbl.querySelector('input');
        const dot = lbl.querySelector('.dot');
        if (!opts[idx]) {
          lbl.hidden = true;
          lbl.style.display = 'none';
          if (inp) inp.checked = false;
          return;
        }
        lbl.hidden = false;
        lbl.style.display = '';
        lbl.dataset.el = opts[idx];
        if (inp) inp.value = opts[idx];
        while (dot && dot.nextSibling) dot.nextSibling.remove();
        lbl.append(document.createTextNode(opts[idx]));
      });
    }
    const inputs = this._inputs = [...root.querySelectorAll('input[type=radio]')];
    for (const i of inputs) i.addEventListener('change', () => { if (i.checked) emit('change', i.value); });
    if (this.getAttribute('label')) root.querySelector('legend').textContent = this.getAttribute('label');
    if (this.hasAttribute('value')) this.pick(this.getAttribute('value'));
  }
  get value() { return this._inputs.find((i) => i.checked)?.value ?? null; }
  set value(v) { this.pick(v); }
}

define('aura-radio', AuraRadio);

return AuraRadio;
})();

// --- controls/hold.js ---
const AuraHold = (() => {
// <aura-hold>: generated from the Aura Clash showcase, then edited by hand. See hold/README.md.

const markup = `
<div class="stage" id="s-seal">
  <div class="seal-wrap">
    <div class="seal">
      <button class="seal-btn" type="button" aria-label="Hold to confirm singularity seal">
        <span class="seal-fill"></span>
        <span class="en">HOLD TO CONFIRM</span>
      </button>
    </div>
    <div class="seal-chips" aria-label="Jump to singularity hold stage">
      <button class="chip" type="button" data-sl="demo">Demo Hold</button>
      <button class="chip" type="button" data-sl="awake">01 Awake</button>
      <button class="chip" type="button" data-sl="implode">02 Implode</button>
      <button class="chip" type="button" data-sl="detonate">03 Detonate</button>
      <button class="chip" type="button" data-sl="reset">Reset</button>
    </div>
  </div>
</div>
<p class="line" id="l-seal">Press and hold to awaken the seal, implode gravity, and detonate.</p>
`;

class AuraHold extends AuraElement {
  static key = 'seal';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-seal');
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.seal');
      const btn = wrap.querySelector('.seal-btn');
      const fillEl = btn.querySelector('.seal-fill');
      const enEl = btn.querySelector('.en');
      const line = document.getElementById('l-seal');

      const isCompact = ctx.host.hasAttribute('compact');
      const aura = makeAura(wrap, { mode: 'sealVortex', palette: 'arcane', speed: 1.25, z: 3 });
      const fxBack = makeFx(wrap, { z: 2, bleed: 160 });  // golden rune ring, violet floor disc, fissures, crater, rear ribbons & starburst
      const fxFront = makeFx(wrap, { z: 7, bleed: 180 }); // tight pill needles, front ribbons, tilted shockwave rings, cubes, bolts, smoke

      let mode = 'rest'; // 'rest' | 'charge' | 'blast' | 'done'
      let prog = 0;
      let blastT = 0;
      let craterAlpha = 0;
      let starburstAlpha = 0;
      let holding = false;
      let demoMode = false;
      let demoStandby = 0;
      let stageIdx = 0; // 0 standby, 1 awake, 2 implode, 3 detonate
      let lastPulse = 0;
      let lastBolt = 0;
      let lastDoneSmoke = 0;
      let crackedPopDone = false;
      let liveStamp = null;

      const PILL_W = isCompact ? 156 : 230;
      const PILL_H = isCompact ? 36 : 56;
      const getCenter = () => [wrap.clientWidth / 2, wrap.clientHeight / 2 - (isCompact ? 0 : 8)];

      function setLiveStamp(text, opts) {
        if (liveStamp) { liveStamp.remove(); liveStamp = null; }
        if (text) liveStamp = mountLiveSfx(wrap, text, opts);
      }

      function setStageHud(st) {
        stageIdx = st;
        if (soloKey === 'seal') {
          const xSteps = document.getElementById('x-steps');
          if (xSteps) {
            xSteps.querySelectorAll('span[data-st]').forEach((sp) => {
              sp.classList.toggle('on', Number(sp.dataset.st) === st);
            });
          }
        }
      }

      // Deterministic short local molten fissures radiating strictly around the floor disc (zero edge cropping!)
      const floorFissures = [
        { a: -2.92, len: 54, w: 4.4, kinks: [0.08, -0.10] },
        { a: -2.42, len: 42, w: 3.6, kinks: [-0.09, 0.08] },
        { a: -1.80, len: 32, w: 3.0, kinks: [0.07, -0.06] },
        { a: -1.32, len: 32, w: 3.0, kinks: [-0.07, 0.06] },
        { a: -0.72, len: 44, w: 3.6, kinks: [0.09, -0.08] },
        { a: -0.22, len: 56, w: 4.4, kinks: [-0.08, 0.10] },
        { a:  0.26, len: 54, w: 4.4, kinks: [0.09, -0.10] },
        { a:  0.84, len: 48, w: 4.0, kinks: [-0.08, 0.09] },
        { a:  1.56, len: 42, w: 3.8, kinks: [0.07, -0.08] },
        { a:  2.28, len: 48, w: 4.0, kinks: [0.08, -0.09] },
        { a:  2.86, len: 54, w: 4.4, kinks: [-0.09, 0.10] },
      ];

      // 28 angular dark stone pebbles lifting from local floor & spiraling inward toward the pill!
      const pebbles = [...Array(28)].map((_, i) => ({
        ang: (i / 28) * Math.PI * 2 + (Math.random() - 0.5) * 0.25,
        rad: 0.35 + Math.random() * 0.65, // 0=pill rim, 1=outer orbit (~148px)
        vAng: (1.5 + Math.random() * 1.4) * (i % 2 === 0 ? 1 : -1),
        vIn: 0.42 + Math.random() * 0.45,
        sz: 3.4 + Math.random() * 5.2,
        rot: Math.random() * 6.28,
        rv: (Math.random() - 0.5) * 8.0,
        alpha: 0,
      }));

      // 3D tumbling cobalt-gold debris cubes flying cleanly outward on Domain Detonation
      const blastCubes = [];
      function spawnBlastCubes(cx, cy) {
        blastCubes.length = 0;
        for (let i = 0; i < 14; i++) {
          const a = (i / 14) * Math.PI * 2 + (Math.random() - 0.5) * 0.35;
          const dist = 68 + Math.random() * 68;
          blastCubes.push({
            cx, cy, a, dist,
            sz: 5.5 + Math.random() * 6.5,
            rot0: Math.random() * 6.28,
            rv: (Math.random() - 0.5) * 7.5,
            t0: performance.now(),
            dur: 760 + Math.random() * 280,
            isBlue: i % 2 === 0,
          });
        }
      }

      // Opposing +-36 deg perspective-tilted shockwave rings (exact Concept B v2 State 3!)
      const tiltRings = [];
      function spawnTiltRings(cx, cy) {
        tiltRings.push(
          { cx: cx - 74, cy: cy + 8,  tilt: -0.62, rx: 22, ry: 58, t0: performance.now(), dur: 760 },
          { cx: cx + 76, cy: cy - 10, tilt:  0.62, rx: 24, ry: 64, t0: performance.now(), dur: 820 },
          { cx,          cy,          tilt:  0.00, rx: 110, ry: 42, t0: performance.now(), dur: 640 },
        );
      }

      function placeSeal() {
        const [cx, cy] = getCenter();
        const size = 320;
        aura.place(cx - size / 2, cy - size / 2, size, size, {
          cx: size / 2,
          cy: size / 2,
          hw: 68,
          hh: 68,
          r: 68,
        });
      }
      layoutCallbacks.push(placeSeal);
      placeSeal();

      function drawGoldenRuneRing(c, cx, cy, alpha, T, dark) {
        if (alpha <= 0.01) return;
        const t = T * 0.001;
        const rOut = 74;
        const rIn = 57;
        c.save();
        c.translate(cx, cy);
        c.globalAlpha = alpha;

        // Soft warm golden glow behind the medallion ring
        const g = c.createRadialGradient(0, 0, rIn * 0.65, 0, 0, rOut + 24);
        g.addColorStop(0, 'rgba(255, 224, 96, 0.16)');
        g.addColorStop(0.65, dark ? 'rgba(255, 190, 46, 0.42)' : 'rgba(255, 196, 54, 0.34)');
        g.addColorStop(1, 'rgba(255, 170, 20, 0)');
        c.fillStyle = g;
        c.beginPath();
        c.arc(0, 0, rOut + 24, 0, Math.PI * 2);
        c.fill();

        // Concentric golden ring body
        c.rotate(t * 0.55);
        c.fillStyle = 'rgba(255, 232, 130, 0.24)';
        c.beginPath();
        c.arc(0, 0, rOut, 0, Math.PI * 2);
        c.arc(0, 0, rIn, 0, Math.PI * 2, true);
        c.fill();

        c.strokeStyle = dark ? '#ffe680' : '#f29f05';
        c.lineWidth = 2.6;
        c.beginPath(); c.arc(0, 0, rOut, 0, Math.PI * 2); c.stroke();
        c.lineWidth = 2.0;
        c.beginPath(); c.arc(0, 0, rIn, 0, Math.PI * 2); c.stroke();

        // Crisp sacred geometric rune ticks around the golden ring
        const nTicks = 24;
        c.strokeStyle = dark ? '#fff8cc' : '#d67e00';
        c.lineWidth = 1.6;
        for (let i = 0; i < nTicks; i++) {
          const a = (i / nTicks) * Math.PI * 2;
          const rMid = (rIn + rOut) * 0.5;
          c.save();
          c.rotate(a);
          c.beginPath();
          if (i % 3 === 0) {
            c.moveTo(rIn + 3, 0); c.lineTo(rOut - 3, 0);
            c.moveTo(rMid, -4.5); c.lineTo(rMid + 4, 0); c.lineTo(rMid, 4.5);
          } else if (i % 3 === 1) {
            c.moveTo(rIn + 4, -3.5); c.lineTo(rOut - 4, 3.5);
            c.moveTo(rMid - 2, 3.5); c.lineTo(rMid + 3, -3.5);
          } else {
            c.arc(rMid, 0, 3.2, 0, Math.PI * 2);
          }
          c.stroke();
          c.restore();
        }
        c.restore();
      }

      function drawVioletFloorDisc(c, cx, cy, alpha, T, dark) {
        if (alpha <= 0.01) return;
        const discY = cy + 78;
        const rx = 86, ry = 28;
        const t = T * 0.001;
        const pulse = 0.78 + 0.22 * Math.sin(T * 0.014);

        c.save();
        c.globalAlpha = alpha;

        // 1. Short tapered dark-ink & molten-gold floor fissures radiating locally off the disc
        for (const f of floorFissures) {
          const ox = cx + Math.cos(f.a) * (rx * 0.88);
          const oy = discY + Math.sin(f.a) * (ry * 0.88);
          const spine = [[ox, oy]];
          let ang = f.a;
          for (let s = 0; s < f.kinks.length; s++) {
            ang += f.kinks[s];
            const r = (f.len * (s + 1)) / f.kinks.length;
            spine.push([ox + Math.cos(ang) * r, oy + Math.sin(ang) * r * 0.45]);
          }
          const left = [], right = [];
          for (let i = 0; i < spine.length; i++) {
            const u = i / (spine.length - 1);
            const hw = f.w * Math.pow(1 - u, 1.35) * 0.5;
            const pCur = spine[i];
            const pRef = spine[Math.min(spine.length - 1, i + 1)];
            const pPrev = spine[Math.max(0, i - 1)];
            const tx = pRef[0] - pPrev[0], ty = pRef[1] - pPrev[1];
            const tl = Math.hypot(tx, ty) || 1;
            const nx = -ty / tl, ny = tx / tl;
            left.push([pCur[0] + nx * hw, pCur[1] + ny * hw]);
            right.push([pCur[0] - nx * hw, pCur[1] - ny * hw]);
          }
          c.fillStyle = dark ? '#1a1228' : '#2a1d35';
          c.beginPath();
          c.moveTo(left[0][0], left[0][1]);
          for (let i = 1; i < left.length; i++) c.lineTo(left[i][0], left[i][1]);
          for (let i = right.length - 1; i >= 0; i--) c.lineTo(right[i][0], right[i][1]);
          c.closePath();
          c.fill();

          c.strokeStyle = '#ffcf38';
          c.lineWidth = 1.6;
          c.globalAlpha = alpha * pulse;
          c.beginPath();
          c.moveTo(spine[0][0], spine[0][1]);
          for (let i = 1; i < spine.length; i++) c.lineTo(spine[i][0], spine[i][1]);
          c.stroke();
          c.globalAlpha = alpha;
        }

        // 2. Perspective-tilted violet-magenta arcane seal disc
        c.translate(cx, discY);
        c.scale(1, ry / rx);

        const discGrad = c.createRadialGradient(0, 0, 8, 0, 0, rx + 18);
        discGrad.addColorStop(0, 'rgba(182, 92, 255, 0.72)');
        discGrad.addColorStop(0.72, 'rgba(138, 48, 232, 0.55)');
        discGrad.addColorStop(0.92, 'rgba(120, 42, 224, 0.16)');
        discGrad.addColorStop(1, 'rgba(120, 42, 224, 0)');
        c.fillStyle = discGrad;
        c.beginPath();
        c.arc(0, 0, rx + 18, 0, Math.PI * 2);
        c.fill();

        c.rotate(t * 1.15);
        c.strokeStyle = '#ffe878';
        c.lineWidth = 3.2;
        c.beginPath(); c.arc(0, 0, rx * 0.94, 0, Math.PI * 2); c.stroke();
        c.lineWidth = 2.0;
        c.beginPath(); c.arc(0, 0, rx * 0.74, 0, Math.PI * 2); c.stroke();

        // Inner sacred hexagram (two counter-rotated equilateral triangles)
        const drawTri = (rot) => {
          c.beginPath();
          for (let i = 0; i < 3; i++) {
            const a = rot + (i / 3) * Math.PI * 2;
            const px = Math.cos(a) * rx * 0.72, py = Math.sin(a) * rx * 0.72;
            if (i === 0) c.moveTo(px, py); else c.lineTo(px, py);
          }
          c.closePath();
          c.stroke();
        };
        c.strokeStyle = '#fff3a8';
        c.lineWidth = 2.2;
        drawTri(0);
        drawTri(Math.PI / 3);

        // Inner center ring
        c.beginPath(); c.arc(0, 0, rx * 0.34, 0, Math.PI * 2); c.stroke();
        c.restore();
      }

      // Deterministic jagged shattered crater geometry + upturned broken rock slabs + forked fissure network!
      const craterRim = [...Array(36)].map((_, i) => {
        const a = (i / 36) * Math.PI * 2;
        const h1 = Math.sin(i * 3.7 + 0.4) * 0.09 + Math.cos(i * 7.3) * 0.06;
        const jag = 1 + h1 + (i % 3 === 0 ? 0.05 : -0.03);
        return { a, jag };
      });
      const craterSlabs = [
        { a: -2.85, w: 28, h: 11, tilt: -0.22, dist: 0.96 },
        { a: -2.25, w: 32, h: 12, tilt: -0.14, dist: 0.94 },
        { a: -1.60, w: 26, h: 10, tilt:  0.04, dist: 0.93 },
        { a: -0.95, w: 34, h: 12, tilt:  0.16, dist: 0.95 },
        { a: -0.32, w: 30, h: 11, tilt:  0.24, dist: 0.97 },
        { a:  0.30, w: 32, h: 13, tilt:  0.20, dist: 0.98 },
        { a:  0.90, w: 36, h: 14, tilt:  0.12, dist: 0.96 },
        { a:  1.52, w: 34, h: 13, tilt: -0.02, dist: 0.95 },
        { a:  2.14, w: 36, h: 14, tilt: -0.12, dist: 0.96 },
        { a:  2.76, w: 30, h: 12, tilt: -0.22, dist: 0.97 },
      ];
      const craterBranches = [
        { a: -2.95, len: 76, w: 5.4, kinks: [0.12, -0.16, 0.10], fork: { at: 1, da: -0.45, len: 34 } },
        { a: -2.42, len: 62, w: 4.6, kinks: [-0.11, 0.14, -0.08], fork: { at: 1, da: 0.42, len: 28 } },
        { a: -1.92, len: 48, w: 3.8, kinks: [0.09, -0.11] },
        { a: -1.24, len: 48, w: 3.8, kinks: [-0.09, 0.11] },
        { a: -0.68, len: 66, w: 4.8, kinks: [0.12, -0.14, 0.09], fork: { at: 1, da: -0.44, len: 30 } },
        { a: -0.18, len: 82, w: 5.6, kinks: [-0.10, 0.16, -0.11], fork: { at: 1, da: 0.38, len: 36 } },
        { a:  0.24, len: 78, w: 5.4, kinks: [0.11, -0.15, 0.09], fork: { at: 1, da: -0.42, len: 34 } },
        { a:  0.74, len: 68, w: 5.0, kinks: [-0.12, 0.13, -0.09], fork: { at: 1, da: 0.46, len: 32 } },
        { a:  1.26, len: 56, w: 4.4, kinks: [0.10, -0.12, 0.08] },
        { a:  1.86, len: 58, w: 4.4, kinks: [-0.10, 0.12, -0.08], fork: { at: 1, da: -0.40, len: 26 } },
        { a:  2.38, len: 68, w: 5.0, kinks: [0.11, -0.13, 0.10], fork: { at: 1, da: 0.44, len: 32 } },
        { a:  2.88, len: 78, w: 5.4, kinks: [-0.12, 0.15, -0.09], fork: { at: 1, da: -0.38, len: 34 } },
      ];
      // Scattered angular cel-shaded rubble chips around the shattered CONFIRMED crater
      const craterRubble = [
        { a: -2.92, d: 1.24, sz: 7.5, rot: 0.4 },
        { a: -2.48, d: 1.19, sz: 6.0, rot: -0.6 },
        { a: -1.96, d: 1.18, sz: 5.5, rot: 0.9 },
        { a: -1.16, d: 1.18, sz: 6.2, rot: -0.3 },
        { a: -0.58, d: 1.22, sz: 7.2, rot: 0.5 },
        { a: -0.14, d: 1.29, sz: 8.2, rot: -0.8 },
        { a:  0.22, d: 1.27, sz: 7.4, rot: 0.3 },
        { a:  0.64, d: 1.22, sz: 6.5, rot: 1.1 },
        { a:  1.14, d: 1.19, sz: 5.8, rot: -0.5 },
        { a:  1.68, d: 1.21, sz: 6.8, rot: 0.7 },
        { a:  2.22, d: 1.23, sz: 7.6, rot: -0.4 },
        { a:  2.72, d: 1.28, sz: 7.8, rot: 0.8 },
        { a:  3.04, d: 1.34, sz: 5.6, rot: -0.9 },
        { a: -0.02, d: 1.36, sz: 5.2, rot: 0.2 },
      ];
      // 14 bold curved Sakuga gravity-shear speed blades sweeping inward along spiral streamlines!
      const shearBlades = [...Array(14)].map((_, i) => ({
        a0: (i / 14) * Math.PI * 2 + (i % 2) * 0.14,
        phase: (i * 0.19) % 1,
        spd: 0.68 + (i % 4) * 0.16,
        span: 0.58 + (i % 3) * 0.24,
        rxMul: 1.02 + (i % 3) * 0.18,
        ryMul: 0.94 + (i % 4) * 0.14,
        w: 4.2 + (i % 3) * 1.6,
        dir: i % 5 === 0 ? -1 : 1,
        tilt: ((i % 3) - 1) * 0.11,
        kind: i % 4, // 0=cyan, 1=ink/white, 2=crimson, 3=violet/gold
      }));
      // 22 glowing embers + 6 crisp calligraphic tapered anime smoke curls rising off the shattered CONFIRMED crater
      const craterEmbers = [...Array(22)].map((_, i) => ({
        x: (Math.random() - 0.5) * 210,
        y: Math.random(),
        vy: 0.26 + Math.random() * 0.44,
        sway: 6 + Math.random() * 14,
        phase: Math.random() * 6.28,
        sz: 1.8 + Math.random() * 2.6,
        cyan: i % 3 === 0,
        diamond: i % 4 === 0,
      }));
      const craterWisps = [...Array(6)].map((_, i) => ({
        ox: -82 + i * 33 + ((i % 2) * 6 - 3),
        oy: (i % 2 === 0 ? -6 : 12),
        phase: i * 0.17,
        spd: 0.28 + (i % 3) * 0.07,
        amp: 10 + (i % 2) * 6,
        h: 58 + (i % 3) * 16,
        w: 5.5 + (i % 2) * 2.0,
      }));

      function drawConfirmedCrater(c, cx, cy, alpha, T, dark) {
        if (alpha <= 0.01) return;
        const discY = cy + 88;
        const rx = 122, ry = 43;
        const pulse = 0.70 + 0.30 * Math.sin(T * 0.006);

        c.save();
        c.globalAlpha = alpha;

        // 1. Deep scorched battleground blast stain (elliptically scaled -> zero hard clip!)
        c.save();
        c.translate(cx, discY);
        c.scale(1, ry / rx);
        const sc = c.createRadialGradient(0, 0, rx * 0.42, 0, 0, rx * 1.78);
        sc.addColorStop(0, dark ? 'rgba(4, 6, 16, 0.96)' : 'rgba(26, 18, 30, 0.82)');
        sc.addColorStop(0.50, dark ? 'rgba(56, 30, 110, 0.38)' : 'rgba(46, 30, 38, 0.34)');
        sc.addColorStop(0.76, dark ? 'rgba(20, 110, 185, 0.16)' : 'rgba(180, 72, 22, 0.10)');
        sc.addColorStop(1, 'rgba(0, 0, 0, 0)');
        c.fillStyle = sc;
        c.beginPath();
        c.arc(0, 0, rx * 1.78, 0, Math.PI * 2);
        c.fill();
        c.restore();

        // Helper: draw a razor-tapered jagged polygonal crack with glowing molten/arcane core
        const drawCrackPoly = (pts, baseW, glowCol) => {
          const left = [], right = [];
          for (let i = 0; i < pts.length; i++) {
            const u = i / (pts.length - 1);
            const hw = baseW * Math.pow(1 - u, 1.32) * 0.5;
            const pCur = pts[i];
            const pRef = pts[Math.min(pts.length - 1, i + 1)];
            const pPrev = pts[Math.max(0, i - 1)];
            const tx = pRef[0] - pPrev[0], ty = pRef[1] - pPrev[1];
            const tl = Math.hypot(tx, ty) || 1;
            const nx = -ty / tl, ny = tx / tl;
            left.push([pCur[0] + nx * hw, pCur[1] + ny * hw]);
            right.push([pCur[0] - nx * hw, pCur[1] - ny * hw]);
          }
          c.fillStyle = dark ? '#0b0e1c' : '#1b1420';
          c.beginPath();
          c.moveTo(left[0][0], left[0][1]);
          for (let i = 1; i < left.length; i++) c.lineTo(left[i][0], left[i][1]);
          for (let i = right.length - 1; i >= 0; i--) c.lineTo(right[i][0], right[i][1]);
          c.closePath();
          c.fill();

          c.strokeStyle = glowCol;
          c.lineWidth = Math.max(1.1, baseW * 0.30);
          c.globalAlpha = alpha * (0.58 + 0.42 * pulse);
          c.beginPath();
          c.moveTo(pts[0][0], pts[0][1]);
          for (let i = 1; i < pts.length - 1; i++) c.lineTo(pts[i][0], pts[i][1]);
          c.stroke();
          c.globalAlpha = alpha;
        };

        // 2. Forked branching tectonic floor fissures glowing with residual molten-gold & cyan spell energy
        for (let bi = 0; bi < craterBranches.length; bi++) {
          const f = craterBranches[bi];
          const ox = cx + Math.cos(f.a) * (rx * 0.86);
          const oy = discY + Math.sin(f.a) * (ry * 0.86);
          const spine = [[ox, oy]];
          let ang = f.a;
          for (let s = 0; s < f.kinks.length; s++) {
            ang += f.kinks[s];
            const r = (f.len * 1.08 * (s + 1)) / f.kinks.length;
            spine.push([ox + Math.cos(ang) * r, oy + Math.sin(ang) * r * 0.42]);
          }
          const glow = bi % 3 === 0 ? (dark ? '#58ecff' : '#18a8e8') : (dark ? '#ffcb38' : '#ff7a18');
          drawCrackPoly(spine, f.w * 1.06, glow);

          if (f.fork && spine[f.fork.at]) {
            const fp0 = spine[f.fork.at];
            const fa = f.a + f.fork.da;
            const fp1 = [fp0[0] + Math.cos(fa) * f.fork.len * 0.56, fp0[1] + Math.sin(fa) * f.fork.len * 0.26];
            const fp2 = [fp1[0] + Math.cos(fa + 0.14) * f.fork.len * 0.56, fp1[1] + Math.sin(fa + 0.14) * f.fork.len * 0.24];
            drawCrackPoly([fp0, fp1, fp2], f.w * 0.66, glow);
          }
        }

        // 3. Multi-tiered jagged shattered stone crater basin (NOT a clean oval!)
        const traceJagged = (scaleX, scaleY, yShift = 0) => {
          c.beginPath();
          for (let i = 0; i < craterRim.length; i++) {
            const pt = craterRim[i];
            const px = cx + Math.cos(pt.a) * rx * scaleX * pt.jag;
            const py = discY + yShift + Math.sin(pt.a) * ry * scaleY * pt.jag;
            if (i === 0) c.moveTo(px, py); else c.lineTo(px, py);
          }
          c.closePath();
        };

        // Outer fractured stone rim shelf (cel-shaded stone grey-violet)
        traceJagged(1.07, 1.09, 2);
        c.fillStyle = dark ? '#242b48' : '#4a4052';
        c.strokeStyle = dark ? '#080a14' : '#17121f';
        c.lineWidth = 2.8;
        c.fill();
        c.stroke();

        // Inner recessed abyssal pit (stepped cliff drop!)
        traceJagged(0.91, 0.89, 1);
        const pitGrad = c.createRadialGradient(cx, discY - 4, 8, cx, discY + 4, rx * 0.96);
        pitGrad.addColorStop(0, dark ? '#1f1d48' : '#2f2034');
        pitGrad.addColorStop(0.54, dark ? '#0d1024' : '#1a1220');
        pitGrad.addColorStop(1, dark ? '#05060e' : '#0c0912');
        c.fillStyle = pitGrad;
        c.fill();
        c.strokeStyle = dark ? 'rgba(92, 234, 255, 0.72)' : '#17121f';
        c.lineWidth = 2.5;
        c.stroke();

        // Inner cliff-wall rim highlight + glowing molten impact veins inside the pit!
        c.save();
        traceJagged(0.91, 0.89, 1);
        c.clip();
        traceJagged(0.91, 0.89, 7);
        c.strokeStyle = dark ? 'rgba(120, 232, 255, 0.30)' : 'rgba(255, 224, 168, 0.28)';
        c.lineWidth = 5.0;
        c.stroke();

        // Radial incandescent scorch veins radiating from the spell landing center out to the cliff wall
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        for (let vi = 0; vi < 8; vi++) {
          const va = (vi / 8) * Math.PI * 2 + 0.25;
          const vx1 = cx + Math.cos(va) * rx * 0.26;
          const vy1 = discY + Math.sin(va) * ry * 0.26;
          const vx2 = cx + Math.cos(va + 0.10) * rx * 0.58;
          const vy2 = discY + Math.sin(va + 0.10) * ry * 0.58;
          const vx3 = cx + Math.cos(va - 0.08) * rx * 0.90;
          const vy3 = discY + Math.sin(va - 0.08) * ry * 0.90;
          c.globalAlpha = alpha * (0.34 + 0.28 * pulse);
          c.strokeStyle = vi % 2 === 0 ? (dark ? '#48e6ff' : '#ff9f2e') : (dark ? '#b86cff' : '#e83858');
          c.lineWidth = 1.9;
          c.beginPath();
          c.moveTo(vx1, vy1); c.lineTo(vx2, vy2); c.lineTo(vx3, vy3);
          c.stroke();
        }
        c.restore();

        // 4. Residual smoldering broken arcane magic circle burned into the crater floor!
        c.save();
        c.translate(cx, discY + 2);
        c.scale(1, ry / rx);
        c.globalAlpha = alpha * (0.38 + 0.26 * pulse);
        c.strokeStyle = dark ? '#48e6ff' : '#ff9f2e';
        c.lineWidth = 2.4;
        c.setLineDash([28, 10, 16, 8]);
        c.beginPath(); c.arc(0, 0, rx * 0.78, 0, Math.PI * 2); c.stroke();
        c.setLineDash([18, 12]);
        c.strokeStyle = dark ? '#b86cff' : '#e83858';
        c.lineWidth = 1.8;
        c.beginPath(); c.arc(0, 0, rx * 0.58, 0, Math.PI * 2); c.stroke();
        c.setLineDash([]);
        // Residual etched hexagram star glowing in the scorched bedrock
        c.globalAlpha = alpha * (0.28 + 0.18 * pulse);
        c.strokeStyle = dark ? '#ffd86b' : '#ffbe2e';
        c.lineWidth = 1.8;
        for (const rot of [0, Math.PI / 3]) {
          c.beginPath();
          for (let i = 0; i < 3; i++) {
            const a = rot + (i / 3) * Math.PI * 2;
            const x = Math.cos(a) * rx * 0.72, y = Math.sin(a) * rx * 0.72;
            if (i === 0) c.moveTo(x, y); else c.lineTo(x, y);
          }
          c.closePath();
          c.stroke();
        }
        c.restore();
        c.restore();

        // 5. Upturned broken cel-shaded rock slabs jutting jaggedly around the crater rim!
        for (const sl of craterSlabs) {
          const px = cx + Math.cos(sl.a) * rx * sl.dist;
          const py = discY + Math.sin(sl.a) * ry * sl.dist;
          const isBack = Math.sin(sl.a) < 0;
          const sw = sl.w * 1.08, sh = sl.h * 1.12;
          c.save();
          c.translate(px, py);
          c.rotate(sl.tilt);
          // Dark underside cast shadow
          c.fillStyle = dark ? '#06070f' : '#16111c';
          c.beginPath();
          c.moveTo(-sw * 0.52, 4);
          c.lineTo(-sw * 0.34, -sh * 0.72);
          c.lineTo(sw * 0.22, -sh * 0.92);
          c.lineTo(sw * 0.54, 3);
          c.closePath();
          c.fill();
          // Lit beveled top stone slab facet
          c.fillStyle = dark ? (isBack ? '#2c365c' : '#3d4a7a') : (isBack ? '#574c62' : '#70637d');
          c.strokeStyle = dark ? '#0b0e1c' : '#17121f';
          c.lineWidth = 2.1;
          c.beginPath();
          c.moveTo(-sw * 0.48, 1);
          c.lineTo(-sw * 0.30, -sh * 0.85);
          c.lineTo(sw * 0.24, -sh * 0.98);
          c.lineTo(sw * 0.48, 0);
          c.lineTo(sw * 0.10, 3);
          c.closePath();
          c.fill();
          c.stroke();
          // Sharp cel rim catchlight on the uplifted rock edge
          c.strokeStyle = dark ? 'rgba(120, 232, 255, 0.72)' : 'rgba(255, 240, 200, 0.60)';
          c.lineWidth = 1.4;
          c.beginPath();
          c.moveTo(-sw * 0.28, -sh * 0.78);
          c.lineTo(sw * 0.22, -sh * 0.90);
          c.stroke();
          c.restore();
        }

        // 5b. Scattered cel-shaded broken rubble chips resting around the outer perimeter
        for (const rb of craterRubble) {
          const px = cx + Math.cos(rb.a) * rx * rb.d;
          const py = discY + Math.sin(rb.a) * ry * rb.d;
          const s = rb.sz;
          c.save();
          c.translate(px, py);
          c.rotate(rb.rot);
          c.fillStyle = dark ? '#343f6b' : '#5e526b';
          c.strokeStyle = dark ? '#080a14' : '#17121f';
          c.lineWidth = 1.6;
          c.beginPath();
          c.moveTo(-s, s * 0.28);
          c.lineTo(-s * 0.2, -s * 0.72);
          c.lineTo(s * 0.88, -s * 0.18);
          c.lineTo(s * 0.42, s * 0.56);
          c.closePath();
          c.fill();
          c.stroke();
          c.restore();
        }

        // 6. Heavy chiseled incandescent "CONFIRMED" seal burned into the crater floor!
        c.save();
        c.translate(cx, discY + 2);
        c.font = 'italic 900 21px "Noto Sans CJK JP Black", ui-sans-serif, system-ui, sans-serif';
        c.textAlign = 'center';
        c.textBaseline = 'middle';
        c.shadowColor = dark ? 'rgba(56, 228, 255, 0.95)' : 'rgba(255, 168, 36, 0.88)';
        c.shadowBlur = dark ? 18 : 11;
        c.lineWidth = 4.8;
        c.strokeStyle = '#0d0914';
        c.strokeText('CONFIRMED', 0, 0);
        const txtGrad = c.createLinearGradient(0, -10, 0, 10);
        txtGrad.addColorStop(0, '#ffffff');
        txtGrad.addColorStop(0.55, dark ? '#b8f6ff' : '#fff3b8');
        txtGrad.addColorStop(1, dark ? '#48d4ff' : '#ffb838');
        c.fillStyle = txtGrad;
        c.fillText('CONFIRMED', 0, 0);
        // Chiseled glowing underline rune bar + flanking diamond notches
        c.shadowBlur = 9;
        c.strokeStyle = dark ? '#58ecff' : '#ffbe2e';
        c.lineWidth = 2.1;
        c.beginPath();
        c.moveTo(-50, 14); c.lineTo(50, 14);
        c.stroke();
        c.fillStyle = '#ffffff';
        for (const sx of [-54, 54]) {
          c.beginPath();
          c.moveTo(sx, 11); c.lineTo(sx + 3, 14); c.lineTo(sx, 17); c.lineTo(sx - 3, 14);
          c.closePath(); c.fill();
        }
        c.restore();

        // 7. Crisp tapered calligraphic anime smoke ribbons + glowing rising embers (ZERO fuzzy blobs!)
        const dt = 0.016;
        const tSec = T * 0.001;
        for (const w of craterWisps) {
          const u = (tSec * w.spd + w.phase) % 1;
          const fade = Math.sin(u * Math.PI) * 0.56 * alpha;
          if (fade < 0.03) continue;
          const bx = cx + w.ox;
          const by = discY + w.oy - u * w.h;
          const steps = 10;
          const left = [], right = [];
          for (let i = 0; i <= steps; i++) {
            const f = i / steps;
            const px = bx + Math.sin(f * 4.4 + u * 5.2 + w.phase) * w.amp * (0.45 + f * 0.65);
            const py = by + 18 - f * 38;
            const hw = w.w * Math.sin(f * Math.PI) * (1 - u * 0.45) * 0.5;
            left.push([px - hw, py]);
            right.push([px + hw, py]);
          }
          c.save();
          c.globalAlpha = fade;
          c.fillStyle = dark ? 'rgba(136, 218, 255, 0.55)' : 'rgba(54, 44, 68, 0.46)';
          c.beginPath();
          c.moveTo(left[0][0], left[0][1]);
          for (let i = 1; i < left.length; i++) c.lineTo(left[i][0], left[i][1]);
          for (let i = right.length - 1; i >= 0; i--) c.lineTo(right[i][0], right[i][1]);
          c.closePath();
          c.fill();
          c.restore();
        }
        for (const em of craterEmbers) {
          em.y = (em.y + em.vy * dt) % 1;
          const fade = Math.sin(em.y * Math.PI) * alpha;
          if (fade < 0.03) continue;
          const px = cx + em.x * (1 - em.y * 0.25) + Math.sin(tSec * 4 + em.phase) * em.sway;
          const py = discY + 8 - em.y * 102;
          const r = em.sz * (1 - em.y * 0.42);
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          c.globalAlpha = fade * 0.94;
          c.fillStyle = em.cyan ? '#58ecff' : '#ffcf38';
          c.beginPath();
          if (em.diamond) {
            c.moveTo(px, py - r * 1.4); c.lineTo(px + r, py); c.lineTo(px, py + r * 1.4); c.lineTo(px - r, py);
            c.closePath();
          } else {
            c.arc(px, py, r, 0, Math.PI * 2);
          }
          c.fill();
          c.restore();
        }
        c.restore();
      }

      // Helper: draw a razor-tapered Sakuga cel ribbon polygon along a polyline
      function strokeSakugaRibbon(c, pts, maxW, col, coreCol, alpha, dark, inkOutline = true) {
        if (pts.length < 3) return;
        const buildPoly = (wMul) => {
          const top = [], bot = [];
          for (let j = 0; j < pts.length; j++) {
            const f = j / (pts.length - 1);
            // Asymmetric sharp spear taper: wider belly near leading head, needle tail!
            const taper = Math.pow(Math.sin(f * Math.PI), 0.72) * (0.55 + 0.55 * Math.sin(f * Math.PI * 0.75));
            const hw = maxW * wMul * taper * 0.5;
            const p0 = pts[Math.max(0, j - 1)];
            const p1 = pts[Math.min(pts.length - 1, j + 1)];
            const tx = p1[0] - p0[0], ty = p1[1] - p0[1];
            const tl = Math.hypot(tx, ty) || 1;
            const nx = -ty / tl, ny = tx / tl;
            top.push([pts[j][0] + nx * hw, pts[j][1] + ny * hw]);
            bot.push([pts[j][0] - nx * hw, pts[j][1] - ny * hw]);
          }
          c.beginPath();
          c.moveTo(top[0][0], top[0][1]);
          for (let j = 1; j < top.length; j++) c.lineTo(top[j][0], top[j][1]);
          for (let j = bot.length - 1; j >= 0; j--) c.lineTo(bot[j][0], bot[j][1]);
          c.closePath();
        };
        if (dark) {
          buildPoly(2.15);
          c.globalAlpha = alpha * 0.24;
          c.fillStyle = col;
          c.fill();
        } else if (inkOutline) {
          buildPoly(1.24);
          c.globalAlpha = alpha * 0.84;
          c.fillStyle = '#181124';
          c.fill();
        }
        buildPoly(1.0);
        c.globalAlpha = alpha * 0.94;
        c.fillStyle = col;
        c.fill();
        if (coreCol) {
          buildPoly(0.36);
          c.globalAlpha = alpha * 0.98;
          c.fillStyle = coreCol;
          c.fill();
        }
      }

      function drawInwardRibbons(c, cx, cy, imp, pinch, T, dark, pass) {
        if (imp <= 0.02) return;
        const t = T * 0.001;
        const scale = 1 - pinch * 0.34;
        const rx = (172 - imp * 16) * scale;
        const ry = (84 - imp * 8) * scale;

        // 5 bold, multi-axis asymmetric Sakuga cyclone blades spiraling tightly around the pill!
        const ribbons = [
          { off: 0.0,       col: '#18d4ff', core: '#f0ffff', w: 12.8, dir:  1, tilt: -0.07, span: 4.0, r0: 1.24, r1: 0.74, ink: true  },
          { off: Math.PI,   col: '#e8194a', core: '#ffefa8', w: 11.6, dir:  1, tilt:  0.08, span: 3.8, r0: 1.20, r1: 0.76, ink: true  },
          { off: 1.45,      col: '#8b4dff', core: '#e6d8ff', w:  9.4, dir:  1, tilt: -0.15, span: 3.4, r0: 1.16, r1: 0.78, ink: true  },
          { off: 2.30,      col: '#48ecff', core: '#ffffff', w:  5.8, dir: -1, tilt:  0.12, span: 3.0, r0: 1.12, r1: 0.76, ink: false },
          { off: 4.90,      col: '#ffcf38', core: '#ffffff', w:  4.8, dir:  1, tilt: -0.10, span: 2.7, r0: 1.06, r1: 0.74, ink: false },
        ];

        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        for (const rb of ribbons) {
          const steps = 42;
          const cosT = Math.cos(rb.tilt), sinT = Math.sin(rb.tilt);
          let seg = [];
          const flush = () => {
            if (seg.length >= 3) {
              strokeSakugaRibbon(c, seg, rb.w, rb.col, rb.core, imp, dark, rb.ink);
            }
            seg = [];
          };
          for (let i = 0; i <= steps; i++) {
            const u = i / steps;
            const spiralR = rb.r0 + (rb.r1 - rb.r0) * Math.pow(u, 0.88);
            const ang = rb.off + (u * rb.span + t * (2.6 + imp * 2.1)) * rb.dir;
            const z = Math.sin(ang);
            const want = pass === 'front' ? z >= -0.04 : z <= 0.04;
            if (want) {
              const lx = Math.cos(ang) * rx * spiralR;
              const ly = Math.sin(ang) * ry * spiralR;
              const px = cx + lx * cosT - ly * sinT;
              const py = cy + lx * sinT + ly * cosT;
              seg.push([px, py]);
            } else {
              flush();
            }
          }
          flush();
        }
        c.restore();
      }

      function drawStarburstFlare(c, cx, cy, alpha, T, dark) {
        if (alpha <= 0.01) return;
        c.save();
        c.translate(cx, cy);
        if (dark) c.globalCompositeOperation = 'lighter';
        c.globalAlpha = alpha;

        // 8-point golden-white sunburst spikes erupting behind the pill (State 3 of Concept B v2!)
        const drawRay = (ang, len, wid, col, a) => {
          c.save();
          c.rotate(ang);
          c.globalAlpha = alpha * a;
          c.fillStyle = col;
          c.beginPath();
          c.moveTo(0, -len);
          c.lineTo(wid, 0);
          c.lineTo(0, len);
          c.lineTo(-wid, 0);
          c.closePath();
          c.fill();
          c.restore();
        };
        const pulse = 1 + 0.06 * Math.sin(T * 0.025);
        drawRay(0,           102 * pulse, 22, '#ffcf38', 0.86);
        drawRay(Math.PI / 2, 118 * pulse, 18, '#ffcf38', 0.80);
        drawRay(0.72,         78 * pulse, 13, '#ffe478', 0.72);
        drawRay(-0.72,        78 * pulse, 13, '#ffe478', 0.72);
        drawRay(0,            84 * pulse, 10, '#ffffff', 0.96);
        drawRay(Math.PI / 2,  96 * pulse,  8, '#ffffff', 0.94);
        c.restore();
      }

      function drawCorkscrewTendrils(c, cx, cy, impA, pinch, T, dark, pass) {
        if (impA <= 0.04) return;
        const tSec = T * 0.001;
        const scale = 1 - pinch * 0.30;
        const discY = cy + 78;
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        for (let ti = 0; ti < 3; ti++) {
          const baseA = tSec * 2.7 + ti * ((Math.PI * 2) / 3);
          const col = ti === 0 ? '#a855f7' : (ti === 1 ? '#18d4ff' : '#ff3868');
          const core = ti === 2 ? '#ffeaa8' : '#f2ffff';
          const segs = 20;
          let seg = [];
          const flush = () => {
            if (seg.length >= 3) strokeSakugaRibbon(c, seg, 6.6, col, core, impA * 0.88, dark, false);
            seg = [];
          };
          for (let s = 0; s <= segs; s++) {
            const u = s / segs; // 0 at floor circle -> 1 swirling around pill flanks
            const a = baseA + u * 2.15;
            const rX = (86 + u * 78) * scale;
            const rY = (24 + u * 18) * scale;
            const py = discY * (1 - u) + (cy + 26) * u + Math.sin(a) * rY * (1 - u * 0.35);
            const px = cx + Math.cos(a) * rX;
            const isFront = Math.sin(a) >= 0 && py > cy + 20;
            const want = pass === 'front' ? isFront : !isFront;
            if (want) seg.push([px, py]);
            else flush();
          }
          flush();
        }
        c.restore();
      }

      function drawShearBlades(c, cx, cy, impA, pinch, T, dark, pass) {
        if (impA <= 0.04) return;
        const tSec = T * 0.001;
        const scale = 1 - pinch * 0.30;
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        for (const sb of shearBlades) {
          const uLife = (sb.phase + tSec * sb.spd * (0.9 + impA * 0.65)) % 1;
          const fade = Math.sin(uLife * Math.PI) * impA;
          if (fade < 0.05) continue;
          const rShrink = 1.28 - uLife * 0.40; // stays >= 0.88 so blades whip tightly AROUND pill without obscuring text!
          const radX = 158 * sb.rxMul * rShrink * scale;
          const radY = 76 * sb.ryMul * rShrink * scale;
          const aStart = sb.a0 + (tSec * 2.9 + uLife * 2.0) * sb.dir;
          const cosT = Math.cos(sb.tilt), sinT = Math.sin(sb.tilt);
          const midA = aStart + sb.span * 0.5 * sb.dir;
          const isFront = Math.sin(midA) >= 0.08;
          if ((pass === 'front') !== isFront) continue;
          const pts = [];
          const steps = 14;
          for (let s = 0; s <= steps; s++) {
            const f = s / steps;
            const ang = aStart + f * sb.span * sb.dir;
            const rTap = 1.0 - f * 0.14;
            const lx = Math.cos(ang) * radX * rTap;
            const ly = Math.sin(ang) * radY * rTap;
            pts.push([cx + lx * cosT - ly * sinT, cy + lx * sinT + ly * cosT]);
          }
          let col = '#18d4ff', core = '#efffff';
          if (sb.kind === 1) { col = dark ? '#d8f8ff' : '#181124'; core = dark ? '#ffffff' : null; }
          else if (sb.kind === 2) { col = dark ? '#ff3a6e' : '#e8194a'; core = '#ffefa8'; }
          else if (sb.kind === 3) { col = dark ? '#ffcf38' : '#7b3fe4'; core = '#ffffff'; }
          strokeSakugaRibbon(c, pts, sb.w, col, core, fade * 0.92, dark, false);
        }
        c.restore();
      }

      // Persistent BACK layer: golden rune ring, violet floor disc & cracks, rear inward ribbons, rear tendrils & shear blades, starburst, CONFIRMED crater
      fxBack.addPersistent((c, T, dark) => {
        const [cx, cy] = getCenter();
        const awakeA = mode === 'charge' ? Math.min(1, prog / 0.14) * Math.max(0, 1 - Math.max(0, prog - 0.34) / 0.20) : 0;
        const impA = mode === 'charge' ? Math.min(1, Math.max(0, (prog - 0.32) / 0.20)) : (mode === 'blast' ? Math.max(0, 1 - blastT * 3.5) : 0);
        const pinch = mode === 'charge' ? Math.min(1, Math.max(0, (prog - 0.88) / 0.12)) : 0;

        drawGoldenRuneRing(c, cx, cy, awakeA, T, dark);
        drawVioletFloorDisc(c, cx, cy, impA, T, dark);
        drawConfirmedCrater(c, cx, cy, craterAlpha, T, dark);
        drawCorkscrewTendrils(c, cx, cy, impA, pinch, T, dark, 'back');
        drawShearBlades(c, cx, cy, impA, pinch, T, dark, 'back');
        drawInwardRibbons(c, cx, cy, impA, pinch, T, dark, 'back');
        drawStarburstFlare(c, cx, cy, starburstAlpha, T, dark);
      });

      // Persistent FRONT layer: front corkscrew tendrils, front shear blades, pill outer-bevel compression flares, front cyclone blades, pebbles, tilted rings, cubes
      fxFront.addPersistent((c, T, dark) => {
        const [cx, cy] = getCenter();
        const impA = mode === 'charge' ? Math.min(1, Math.max(0, (prog - 0.32) / 0.20)) : (mode === 'blast' ? Math.max(0, 1 - blastT * 3.5) : 0);
        const pinch = mode === 'charge' ? Math.min(1, Math.max(0, (prog - 0.88) / 0.12)) : 0;

        drawCorkscrewTendrils(c, cx, cy, impA, pinch, T, dark, 'front');
        drawShearBlades(c, cx, cy, impA, pinch, T, dark, 'front');

        // Asymmetric crackling gravitational compression flares hugging the pill's outer bevel (never obscuring text!)
        if (impA > 0.04) {
          const tSec = T * 0.001;
          const scale = 1 - pinch * 0.30;
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          const flareCount = 6;
          for (let i = 0; i < flareCount; i++) {
            const phase = (tSec * 3.8 + i * 0.61) % 1;
            const fade = Math.sin(phase * Math.PI) * impA;
            if (fade < 0.08) continue;
            const side = i % 2 === 0 ? -1 : 1;
            const topBot = (i % 3) - 1; // -1, 0, +1
            const px0 = cx + side * (topBot === 0 ? PILL_W * 0.51 : PILL_W * 0.34 + (i % 3) * 14) * scale;
            const py0 = cy + topBot * (PILL_H * 0.56) * scale;
            const outA = Math.atan2(py0 - cy, px0 - cx) + Math.sin(tSec * 14 + i) * 0.24;
            const len = (24 + 26 * (1 - phase)) * (0.75 + 0.5 * impA);
            const tx = px0 + Math.cos(outA) * len;
            const ty = py0 + Math.sin(outA) * len * 0.72;
            const mx = (px0 + tx) * 0.5 + Math.cos(outA + 1.57) * 7 * side;
            const my = (py0 + ty) * 0.5 + Math.sin(outA + 1.57) * 7 * side;
            strokeSakugaRibbon(
              c,
              [[tx, ty], [mx, my], [px0, py0]],
              4.4,
              i % 2 === 0 ? '#38ecff' : '#ffcf38',
              '#ffffff',
              fade * 0.95,
              dark,
              false
            );
          }
          c.restore();
        }

        // 2. Front pass of twin orbital inward cyan & crimson plasma ribbons
        drawInwardRibbons(c, cx, cy, impA, pinch, T, dark, 'front');

        // 3. 28 jagged dark stone pebbles lifting & spiraling inward into the pill
        const dt = 0.016;
        const wantPeb = mode === 'charge' ? impA : 0;
        for (const p of pebbles) {
          p.alpha += (wantPeb - p.alpha) * 0.14;
          if (p.alpha < 0.02) continue;
          p.ang += p.vAng * (1 + impA * 1.4) * dt;
          p.rad -= p.vIn * (0.65 + impA * 0.85) * dt;
          if (p.rad < 0.06) { p.rad = 0.82 + Math.random() * 0.24; p.ang = Math.random() * Math.PI * 2; }
          p.rot += p.rv * dt;
          const scale = 1 - pinch * 0.34;
          const px = cx + Math.cos(p.ang) * (58 + p.rad * 102) * scale;
          const py = cy + Math.sin(p.ang) * (32 + p.rad * 56) * scale + 6;
          const fade = Math.sin(Math.min(1, p.rad) * Math.PI) * p.alpha;
          const s = p.sz * (0.7 + 0.4 * p.rad);

          c.save();
          c.translate(px, py);
          c.rotate(p.rot);
          c.globalAlpha = fade * 0.94;
          c.fillStyle = dark ? '#3e385c' : '#2a2438';
          c.strokeStyle = dark ? '#66e4ff' : '#17121f';
          c.lineWidth = 1.4;
          c.beginPath();
          c.moveTo(-s, s * 0.32);
          c.lineTo(-s * 0.25, -s * 0.85);
          c.lineTo(s * 0.9, -s * 0.2);
          c.lineTo(s * 0.45, s * 0.78);
          c.closePath();
          c.fill();
          c.stroke();
          c.restore();
        }

        // 4. Opposing +-36 deg tilted glowing cyan-gold 3D shockwave rings on Domain Detonation!
        for (let i = tiltRings.length - 1; i >= 0; i--) {
          const rg = tiltRings[i];
          const u = (T - rg.t0) / rg.dur;
          if (u >= 1) { tiltRings.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 2.6);
          const a = (1 - Math.pow(u, 1.5)) * 0.95;
          const rx = rg.rx * (0.52 + ease * 0.95);
          const ry = rg.ry * (0.52 + ease * 0.95);

          c.save();
          c.translate(rg.cx, rg.cy);
          c.rotate(rg.tilt);
          if (dark) c.globalCompositeOperation = 'lighter';
          c.globalAlpha = a;
          c.strokeStyle = '#38e4ff';
          c.lineWidth = 9 * (1 - u * 0.55);
          c.beginPath(); c.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); c.stroke();
          c.strokeStyle = '#ffcf38';
          c.lineWidth = 4.6 * (1 - u * 0.5);
          c.beginPath(); c.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); c.stroke();
          c.strokeStyle = '#ffffff';
          c.lineWidth = 1.8;
          c.beginPath(); c.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); c.stroke();
          c.restore();
        }

        // 5. Flying 3D cobalt-gold debris cubes on Domain Detonation
        for (let i = blastCubes.length - 1; i >= 0; i--) {
          const cb = blastCubes[i];
          const u = (T - cb.t0) / cb.dur;
          if (u >= 1) { blastCubes.splice(i, 1); continue; }
          const ease = 1 - Math.pow(1 - u, 3);
          const px = cb.cx + Math.cos(cb.a) * cb.dist * ease;
          const py = cb.cy + Math.sin(cb.a) * cb.dist * 0.72 * ease - Math.sin(u * Math.PI) * 16;
          const a = 1 - Math.pow(u, 2.2);
          const s = cb.sz * (1 - u * 0.25);

          c.save();
          c.translate(px, py);
          c.rotate(cb.rot0 + cb.rv * u);
          c.globalAlpha = a;
          c.fillStyle = cb.isBlue ? '#6ab8ff' : '#322b48';
          c.strokeStyle = dark ? '#d8fbff' : '#17121f';
          c.lineWidth = 1.6;
          c.fillRect(-s / 2, -s / 2, s, s);
          c.strokeRect(-s / 2, -s / 2, s, s);
          // Facet highlight
          c.fillStyle = cb.isBlue ? '#d4f3ff' : '#ffcf38';
          c.fillRect(-s / 2 + 1, -s / 2 + 1, s * 0.45, s * 0.35);
          c.restore();
        }
      });

      function detonate() {
        ctx.emit('aura-confirm');
        mode = 'blast';
        holding = false;
        demoMode = false;
        blastT = 0;
        starburstAlpha = 1;
        btn.classList.remove('charging', 'imploding');
        btn.style.transform = '';
        if (fillEl) fillEl.style.width = '100%';
        flashHot(cell, 1400);
        setLiveStamp(null);
        setStageHud(3);

        const [cx, cy] = getCenter();
        const el = getElement();
        sound.sealDetonate();
        shake(wrap, 13, 380);
        rgbRecoil(btn);

        fxFront.impactFrame(cx, cy, { rMax: 162, spikes: 32, dur: 520, colors: [el.hex.pri, el.hex.sec, el.hex.light, '#ffffff'] });
        spawnTiltRings(cx, cy);
        spawnBlastCubes(cx, cy);
        fxFront.sparks(cx, cy, { n: 38, speed: 300, dur: 640, colors: el.hex.sparks, debris: true, size: 4.8 });
        for (let i = 0; i < 6; i++) {
          const a = (i / 6) * Math.PI * 2 + 0.35;
          const r = 105 + Math.random() * 35;
          const gold = i % 2 === 0;
          fxFront.bolt(cx, cy, cx + Math.cos(a) * r, cy + Math.sin(a) * r * 0.72, {
            dur: 300, width: 2.5,
            midColor: gold ? '#ffe878' : '#78f2ff',
            outerColor: gold ? '#e8194a' : '#1854ff',
            outerColorDark: gold ? '#ff9824' : '#38c0ff',
          });
        }
        fxFront.smoke(cx, cy + 72, { n: 10, dur: 980, r: 20, spread: 64, rise: 44, tint: 'cool', delay: 110 });
        spawnSfx(wrap, '破ァァッ!!', { x: cx, y: cy - 98, palette: 'impact', size: 35, tilt: -9, dur: 1100 });

        btn.classList.add('done');
        enEl.textContent = 'HOLD TO CONFIRM';
        line.textContent = 'DOMAIN DETONATED! Scorched crater stamped CONFIRMED. Click to re-arm.';
        announce('Singularity seal confirmed and detonated');
      }

      function resetSeal() {
        mode = 'rest';
        prog = 0;
        blastT = 0;
        craterAlpha = 0;
        starburstAlpha = 0;
        holding = false;
        demoMode = false;
        demoStandby = 0;
        crackedPopDone = false;
        setLiveStamp(null);
        setStageHud(0);
        btn.classList.remove('charging', 'imploding', 'done');
        btn.style.transform = '';
        if (fillEl) fillEl.style.width = '0%';
        enEl.textContent = 'HOLD TO CONFIRM';
        aura.p1 = 0;
        aura.level = 0;
        aura.snap(0);
        line.textContent = 'Press and hold to awaken the seal, implode gravity, and detonate.';
      }

      function startHold(quiet = false) {
        if (mode === 'done') {
          resetSeal();
          return;
        }
        if (mode === 'blast') return;
        holding = true;
        mode = 'charge';
        crackedPopDone = false;
        btn.classList.add('charging');
        aura.on = true;
        setStageHud(1);
        flashHot(cell, 2800);
        const [cx, cy] = getCenter();
        if (!quiet) {
          sound.sealAwake();
          spawnSfx(wrap, 'ゴッ!', { x: cx + 98, y: cy - 66, palette: 'solar', size: 25, tilt: -10, dur: 1050 });
        }
        line.textContent = '01 AWAKENING — Golden arcane seal & flames ignited… keep holding!';
      }

      function startDemo() {
        resetSeal();
        demoMode = true;
        demoStandby = 0.25; // brief crisp 0.25s standby frame before Awakening begins
      }

      function stopHold() {
        if (!holding) return;
        holding = false;
        demoMode = false;
        btn.classList.remove('charging', 'imploding');
        btn.style.transform = '';
        setLiveStamp(null);
        if (mode === 'charge' && prog < 1) {
          const [cx, cy] = getCenter();
          fxFront.sparks(cx, cy, { n: 10, speed: 120, dur: 380, colors: ['#a855f7', '#38e4ff'], gravity: 70, size: 2.8 });
          line.textContent = 'Released early — singularity seal draining back to standby.';
        }
      }

      btn.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        demoMode = false;
        btn.setPointerCapture?.(e.pointerId);
        startHold();
      });
      btn.addEventListener('pointerup', stopHold);
      btn.addEventListener('pointercancel', stopHold);
      btn.addEventListener('keydown', (e) => {
        if ((e.key === ' ' || e.key === 'Enter') && !e.repeat) {
          e.preventDefault();
          demoMode = false;
          startHold();
        }
      });
      btn.addEventListener('keyup', (e) => {
        if (e.key === ' ' || e.key === 'Enter') stopHold();
      });

      stage.querySelectorAll('.seal-chips .chip[data-sl]').forEach((ch) => {
        ch.addEventListener('click', () => {
          const m = ch.dataset.sl;
          if (m === 'demo') startDemo();
          else if (m === 'reset') resetSeal();
          else if (m === 'awake') { resetSeal(); api.seal.setProgress(0.24); }
          else if (m === 'implode') { resetSeal(); api.seal.setProgress(0.76); }
          else if (m === 'detonate') { resetSeal(); api.seal.setProgress(0.98); detonate(); }
        });
      });

      let prev = performance.now();
      (function sealLoop(now) {
        requestAnimationFrame(sealLoop);
        const dt = Math.min(0.05, (now - prev) / 1000);
        prev = now;

        if (demoMode && mode === 'rest') {
          demoStandby -= dt;
          if (demoStandby <= 0) startHold(false);
        }

        if (mode === 'charge') {
          if (holding) {
            // 3.15s cinematic charge: 0.00->0.38 Awakening (~1.2s), 0.38->1.00 Gravity Implosion (~1.95s)
            prog = Math.min(1, prog + dt / 3.15);
            aura.level = prog;
            aura.p1 = 0;
            aura.on = true;
            if (fillEl) fillEl.style.width = (prog * 100).toFixed(1) + '%';

            const [cx, cy] = getCenter();

            // Transition into Stage 2: GRAVITY IMPLOSION!
            if (prog >= 0.38 && stageIdx < 2) {
              setStageHud(2);
              btn.classList.add('imploding');
              sound.sealImplode();
              shake(wrap, 6, 220);
              setLiveStamp('ゴゴゴゴ!!', { x: cx, y: cy - 96, palette: 'arcane', size: 28, tilt: -8, tremble: 2.3 });
              line.textContent = '02 GRAVITY IMPLOSION — Local floor fracturing, debris pulling inward!';
            }

            if (prog >= 0.68 && !crackedPopDone) {
              crackedPopDone = true;
              spawnSfx(wrap, 'メキメキッ!', { x: cx - 126, y: cy + 44, palette: 'solar', size: 22, tilt: 9, dur: 720 });
            }

            // Escalating intense pill vibration
            const j = prog < 0.38 ? prog * 2.2 : (prog - 0.3) * 5.2;
            btn.style.transform = `translate(${(Math.random() - 0.5) * j}px, ${(Math.random() - 0.5) * j}px) scale(${1 - prog * 0.035})`;

            if (now - lastPulse > Math.max(130, 320 - prog * 180)) {
              lastPulse = now;
              if (prog < 0.38) sound.sealPulse(prog);
            }
            if (prog > 0.42 && now - lastBolt > Math.max(125, 310 - prog * 170)) {
              lastBolt = now;
              const a1 = Math.random() * Math.PI * 2;
              const r1 = 108 + Math.random() * 26;
              fxFront.bolt(
                cx + Math.cos(a1) * r1, cy + Math.sin(a1) * r1 * 0.58,
                cx + (Math.random() - 0.5) * 90, cy + (Math.random() - 0.5) * 18,
                { dur: 175, width: 1.7 + prog * 0.9, jag: 0.27, midColor: '#78f2ff', outerColor: '#5b2ae6', outerColorDark: '#38c0ff' }
              );
            }
            if (prog >= 1) detonate();
          } else {
            prog = Math.max(0, prog - dt * 1.45);
            aura.level = prog;
            if (fillEl) fillEl.style.width = (prog * 100).toFixed(1) + '%';
            if (prog <= 0.005) {
              mode = 'rest';
              prog = 0;
              aura.on = false;
              setStageHud(0);
            }
          }
        } else if (mode === 'blast') {
          blastT += dt / 0.72;
          craterAlpha = Math.min(1, blastT * 2.0);
          starburstAlpha = Math.max(0, 1 - Math.pow(blastT, 1.35));
          aura.p1 = Math.min(1, blastT);
          aura.snap(1);
          if (blastT >= 1) {
            mode = 'done';
            prog = 0;
            starburstAlpha = 0;
            aura.p1 = 0;
            aura.snap(0);
          }
        } else if (mode === 'done') {
          craterAlpha = 1;
        }
      })(performance.now());

      api.seal = {
        get state() { return mode; },
        get progress() { return prog; },
        demo: startDemo,
        hold: startHold,
        release: stopHold,
        setProgress(p) {
          demoMode = false;
          mode = 'charge';
          holding = true;
          prog = p;
          aura.level = p;
          aura.snap(1);
          if (fillEl) fillEl.style.width = (p * 100).toFixed(1) + '%';
          btn.classList.add('charging');
          const [cx, cy] = getCenter();
          if (p >= 0.38) {
            setStageHud(2);
            btn.classList.add('imploding');
            setLiveStamp('ゴゴゴゴ!!', { x: cx, y: cy - 96, palette: 'arcane', size: 28, tilt: -8, tremble: 2.3 });
          } else {
            setStageHud(1);
            setLiveStamp(null);
          }
        },
        detonate,
        reset: resetSeal,
      };
    })();
  }

  // <aura-hold label="Hold to delete">  ·  aura-confirm when the hold completes
  bridge({ root }) {
    const label = this.getAttribute('label');
    if (label) { root.querySelector('.seal-btn .en').textContent = label; root.querySelector('.seal-btn').setAttribute('aria-label', label); }
  }
}

define('aura-hold', AuraHold);

return AuraHold;
})();

// --- controls/toast.js ---
const AuraToast = (() => {
// <aura-toast>: generated from the Aura Clash showcase, then edited by hand. See toast/README.md.

const markup = `
<div class="stage" id="s-nm">
  <div class="nm-outer">
    <div class="nm">
      <div class="dim"></div>
      <div class="cutin" aria-hidden="true">
        <svg viewBox="0 0 600 90" preserveAspectRatio="none">
          <!-- Radiating high-speed manga speedlines -->
          <g stroke="#ffffff" stroke-opacity="0.32" stroke-width="2">
            <line x1="0" y1="12" x2="600" y2="12"/><line x1="0" y1="24" x2="600" y2="24"/>
            <line x1="0" y1="68" x2="600" y2="68"/><line x1="0" y1="79" x2="600" y2="79"/>
          </g>
          <g stroke="#34d8ff" stroke-opacity="0.55" stroke-width="3">
            <line x1="40" y1="36" x2="580" y2="32"/><line x1="10" y1="56" x2="550" y2="59"/>
          </g>
          <!-- Fierce stylized anime power-eye glint (pure abstract graphic silhouette) -->
          <g transform="translate(260, 45)">
            <path d="M-86 4 Q-22 -24 72 -12 Q24 14 -86 4 Z" fill="#090b18" stroke="#34d8ff" stroke-width="2.5"/>
            <path d="M-46 0 Q-6 -14 42 -6 Q6 10 -46 0 Z" fill="#ffffff"/>
            <circle cx="0" cy="-2" r="9" fill="#ffbe2e"/>
            <circle cx="0" cy="-2" r="4.5" fill="#e8194a"/>
            <circle cx="2" cy="-4" r="2" fill="#ffffff"/>
            <!-- Blazing horizontal eye-glint flare -->
            <path d="M-160 -2 L0 -6 L190 -2 L0 2 Z" fill="#ffffff" opacity="0.92"/>
            <path d="M-4 -36 L0 -2 L4 34 L-4 -2 Z" fill="#34d8ff" opacity="0.88"/>
          </g>
        </svg>
      </div>
      <div class="toast-slot">
        <div class="toast" role="status" aria-live="polite">
          <div class="ico">!</div>
          <div>
            <b>NEW MESSAGE</b>
            <span class="msg"></span>
          </div>
          <button class="x" type="button" aria-label="Dismiss notification">×</button>
        </div>
      </div>
    </div>
    <button class="nm-send" type="button">Send cut-in alert</button>
  </div>
</div>
<p class="line" id="l-nm">Trigger a super cut-in alert, then click × to bisect it.</p>
`;

class AuraToast extends AuraElement {
  static key = 'nm';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-nm');
      const cell = stage.closest('.cell');
      const box = stage.querySelector('.nm');
      const dim = box.querySelector('.dim');
      const cutin = box.querySelector('.cutin');
      const slot = box.querySelector('.toast-slot');
      const toast = box.querySelector('.toast');
      const msgEl = toast.querySelector('.msg');
      const closeBtn = toast.querySelector('.x');
      const sendBtn = stage.querySelector('.nm-send');
      const line = document.getElementById('l-nm');

      const aura = makeAura(box, { mode: 'flameBar', palette: 'solar', height: 22, speed: 1.5, z: 6 });
      const fx = makeFx(box, { z: 9, bleed: 96 });

      const MESSAGES = [
        'Challenger approaching — lobby match ready in 5s.',
        'Combo rank S++ achieved! Replay saved to gallery.',
        'Super gauge full — Overdrive deployment unlocked.',
        'Frame data updated: zero dropped frames on GPU.',
      ];
      let msgIdx = 0;
      let isUp = false;
      let busy = false;
      let lastToastBolt = 0;

      function placeToastAura() {
        const padX = 40, padTop = 58, padBot = 36;
        const tx = slot.offsetLeft;
        const ty = slot.offsetTop;
        const tw = toast.offsetWidth || (box.clientWidth - 36);
        const th = toast.offsetHeight || 68;
        aura.place(tx - padX, ty - padTop, tw + padX * 2, th + padTop + padBot, {
          cx: padX + tw / 2,
          cy: padTop + th / 2,
          hw: tw / 2,
          hh: th / 2,
          r: 14,
        });
        aura.p1 = padX + tw; // entire width lit!
        aura.level = 1.6;
      }
      layoutCallbacks.push(placeToastAura);

      function arrive(message) {
        if (busy) return;
        nextMessage = typeof message === 'string' ? message : null;
        busy = true;
        isUp = false;
        aura.snap(0);
        toast.classList.remove('up');
        if (window.AuraClash?.glass) window.AuraClash.glass.rectsDirty = true;
        toast.style.opacity = '0';
        msgEl.textContent = nextMessage ?? ctx.host.getAttribute('message') ?? MESSAGES[msgIdx++ % MESSAGES.length];

        flashHot(cell, 1700);
        sound.cutIn();
        line.textContent = 'SUPER CUT-IN INTERRUPT!';

        const w = box.clientWidth, h = box.clientHeight;

        // 1. Stage dims + slanted anime super cut-in blasts across with eye-glint freeze!
        dim.animate([
          { opacity: 0 },
          { opacity: 0.72, offset: 0.14 },
          { opacity: 0.65, offset: 0.74 },
          { opacity: 0 },
        ], { duration: 920, fill: 'forwards' });

        cutin.animate([
          { opacity: 1, transform: 'rotate(-7deg) translateX(-110%) scaleY(0.45)' },
          { opacity: 1, transform: 'rotate(-7deg) translateX(0%) scaleY(1.06)', offset: 0.15 },
          { opacity: 1, transform: 'rotate(-7deg) translateX(2%) scaleY(1.0)', offset: 0.74 },
          { opacity: 0, transform: 'rotate(-7deg) translateX(110%) scaleY(0.35)' },
        ], { duration: 820, easing: 'cubic-bezier(0.14, 0.9, 0.25, 1)', fill: 'forwards' });

        fx.speedLines(0, h * 0.45, w, h * 0.45, { n: 18, spreadY: 56, dur: 640, color: '#38e4ff' });
        spawnSfx(box, 'カッ!!', { x: w * 0.76, y: h * 0.28, palette: 'cyan', size: 32, tilt: -14, dur: 760 });

        // 2. Toast slams down from above with crackling live WebGL fire border!
        setTimeout(() => {
          placeToastAura();
          toast.classList.add('up');
          if (window.AuraClash?.glass) window.AuraClash.glass.rectsDirty = true;
          toast.animate([
            { opacity: 0, transform: 'translateY(-38px) scale(1.08, 0.88)' },
            { opacity: 1, transform: 'translateY(4px) scale(0.98, 1.04)', offset: 0.52 },
            { opacity: 1, transform: 'translateY(0) scale(1)' },
          ], { duration: 280, easing: 'cubic-bezier(0.2, 1.5, 0.35, 1)', fill: 'forwards' });

          shake(box, 5, 220);
          rgbRecoil(toast);
          const elN = getElement();
          const tx = slot.offsetLeft + toast.offsetWidth / 2;
          const ty = slot.offsetTop + toast.offsetHeight / 2;
          fx.ring(tx, ty, { r0: 26, r1: 155, dur: 360, color: elN.hex.sec, outerColor: elN.hex.pri, width: 7, aspect: 0.32 });
          fx.bolt(slot.offsetLeft + 10, slot.offsetTop + 6, slot.offsetLeft + toast.offsetWidth - 10, slot.offsetTop + toast.offsetHeight - 6, {
            dur: 280, width: 2.2, midColor: elN.hex.boltMid, outerColor: elN.hex.boltOut, outerColorDark: elN.hex.boltDark,
          });
          fx.sparks(tx, ty, { n: 18, speed: 230, dur: 440, colors: elN.hex.sparks });
          aura.on = true;
          isUp = true;
          busy = false;
          line.textContent = 'Alert landed with live HDR flame border. Click × to katana-bisect it.';
          announce(`New message: ${msgEl.textContent}`);
        }, 580);
      }

      let nextMessage = null;
      function dismiss({ holdMs = 0 } = {}) {
        if (!isUp || busy) return;
        ctx.emit('aura-dismiss');
        isUp = false;
        busy = true;
        aura.snap(0);
        toast.classList.remove('up');
        if (window.AuraClash?.glass) window.AuraClash.glass.rectsDirty = true;

        const elN = getElement();
        const sx = slot.offsetLeft, sy = slot.offsetTop;
        const tw = toast.offsetWidth, th = toast.offsetHeight;

        // True glowing 14-deg diagonal katana bisect split across the full toast card!
        toast.getAnimations().forEach((a) => a.cancel());
        const topHalf = toast.cloneNode(true);
        const botHalf = toast.cloneNode(true);
        topHalf.className = 'toast half';
        botHalf.className = 'toast half';
        topHalf.style.opacity = '1';
        botHalf.style.opacity = '1';
        topHalf.style.clipPath = 'polygon(0 0, 100% 0, 100% 24%, 0 76%)';
        botHalf.style.clipPath = 'polygon(0 76%, 100% 24%, 100% 100%, 0 100%)';

        const seam = document.createElement('div');
        seam.className = 'bisect-seam';

        toast.style.opacity = '0';
        slot.append(topHalf, botHalf, seam);

        // Blazing diagonal katana slash + molten edge sparks along the exact 14-deg cut!
        sound.slash(1.28);
        shake(box, 7, 260);
        rgbRecoil(box);
        fx.slash(sx + tw + 16, sy + th * 0.14, sx - 16, sy + th * 0.86, {
          dur: 340, bend: -10, width: 18, color: elN.hex.slash, midColor: elN.hex.slashMid,
        });
        for (const frac of [0.22, 0.50, 0.78]) {
          const px = sx + tw * frac;
          const py = sy + th * (0.76 - frac * 0.52);
          fx.sparks(px, py, { n: 10, speed: 235, dur: 460, colors: elN.hex.sparks, size: 3.4 });
        }
        fx.glint(sx + tw * 0.52, sy + th * 0.49, { r: 30, dur: 280, color: '#ffffff' });
        spawnSfx(box, '一刀両断!!', { x: sx + tw * 0.54, y: sy + th + 38, palette: elN.sfx, size: 26, tilt: -11, dur: 740 });

        const dur = 540 + holdMs;
        const splitAt = holdMs > 0 ? 0.18 : 0.20;
        const holdAt = holdMs > 0 ? 0.78 : 0.22;

        seam.animate([
          { opacity: 0, transform: 'translateY(-50%) rotate(-10.5deg) scaleX(0.08) scaleY(1.8)' },
          { opacity: 1, transform: 'translateY(-50%) rotate(-10.5deg) scaleX(1.06) scaleY(1.25)', offset: 0.14 },
          { opacity: 0.95, transform: 'translateY(-50%) rotate(-10.5deg) scaleX(1.02) scaleY(0.95)', offset: holdAt },
          { opacity: 0, transform: 'translateY(-50%) rotate(-10.5deg) scaleX(1.12) scaleY(0.15)' },
        ], { duration: dur, easing: 'cubic-bezier(0.18, 0.9, 0.3, 1)', fill: 'forwards' });

        // Brief katana hit-stop, then both halves shear cleanly apart along the diagonal cut vector!
        const a1 = topHalf.animate([
          { transform: 'translate(0, 0) rotate(0deg)', opacity: 1 },
          { transform: 'translate(-2px, -1px) rotate(0deg)', opacity: 1, offset: splitAt },
          { transform: 'translate(-22px, -14px) rotate(-2.4deg)', opacity: holdMs > 0 ? 0.96 : 0.45, offset: holdAt },
          { transform: 'translate(-34px, -22px) rotate(-4deg)', opacity: 0 },
        ], { duration: dur, easing: 'cubic-bezier(0.22, 0.85, 0.35, 1)', fill: 'forwards' });

        botHalf.animate([
          { transform: 'translate(0, 0) rotate(0deg)', opacity: 1 },
          { transform: 'translate(2px, 1px) rotate(0deg)', opacity: 1, offset: splitAt },
          { transform: 'translate(24px, 15px) rotate(2.6deg)', opacity: holdMs > 0 ? 0.96 : 0.45, offset: holdAt },
          { transform: 'translate(38px, 24px) rotate(4.2deg)', opacity: 0 },
        ], { duration: dur, easing: 'cubic-bezier(0.22, 0.85, 0.35, 1)', fill: 'forwards' });

        a1.onfinish = () => {
          topHalf.remove();
          botHalf.remove();
          seam.remove();
          busy = false;
          line.textContent = 'Clean 14° katana bisect! Press "Send cut-in alert" to fire again.';
          announce('Notification dismissed');
        };
      }

      // Subtle living sparks on landed toast
      (function toastIdle(now) {
        requestAnimationFrame(toastIdle);
        if (isUp && fx.visible && now - lastToastBolt > 1100 + Math.random() * 700) {
          lastToastBolt = now;
          const sx = slot.offsetLeft, sy = slot.offsetTop, tw = toast.offsetWidth;
          const rx = sx + 20 + Math.random() * (tw - 60);
          fx.bolt(rx, sy, rx + 42, sy - 6, { dur: 170, width: 1.5, jag: 0.25, anchorFlare: false });
        }
      })(performance.now());

      sendBtn.addEventListener('click', arrive);
      closeBtn.addEventListener('click', () => dismiss());

      api.nm = {
        get up() { return isUp; },
        arrive,
        dismiss,
      };
    })();
  }

  // <aura-toast heading="Saved" message="All changes are live.">  ·  .arrive('text')  ·  aura-dismiss
  bridge({ root }) {
    if (this.hasAttribute('heading')) root.querySelector('.toast b').textContent = this.getAttribute('heading');
  }
  get open() { return this.up; }
}

define('aura-toast', AuraToast);

return AuraToast;
})();

// --- controls/dropzone.js ---
const AuraDropzone = (() => {
// <aura-dropzone>: generated from the Aura Clash showcase, then edited by hand. See dropzone/README.md.


const markup = `
<div class="stage" id="s-dropzone">
  <div class="drop-wrap">
    <div class="drop-stage">
      <div class="drop-file" role="button" tabindex="0" aria-label="Drag build-v2.zip into the dropbox">
        <svg class="df-ico" viewBox="0 0 24 24" aria-hidden="true">
          <path d="M13 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/>
          <polyline points="13 2 13 9 20 9"/>
        </svg>
        <span>build-v2.zip</span>
        <em class="df-hint">DRAG ME</em>
      </div>
      <svg class="drop-cursor" viewBox="0 0 28 28" aria-hidden="true">
        <path d="M5 3 L5 21 L10.2 16.2 L14 24 L16.8 22.6 L13.1 15 L19.8 15 Z" fill="#ffffff" stroke="#160d28" stroke-width="2" stroke-linejoin="round"/>
      </svg>
      <div class="drop-zone" role="button" tabindex="0" aria-label="Drop file to cast transmutation spell">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 16V4m0 0l-4.5 4.5M12 4l4.5 4.5"/>
          <path d="M4 17v1.5A2.5 2.5 0 0 0 6.5 21h11a2.5 2.5 0 0 0 2.5-2.5V17"/>
        </svg>
        <span class="dz-lbl">Drop file to deploy</span>
      </div>
      <button class="drop-verified" type="button" aria-label="Transmuted build-v2.zip verified relic — click to re-arm">
        <svg class="dv-crest" viewBox="0 0 32 32" aria-hidden="true">
          <defs>
            <linearGradient id="dvAmethyst" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop id="dv-cr-0" offset="0%" stop-color="#f2c4ff"/>
              <stop id="dv-cr-1" offset="48%" stop-color="#a83dff"/>
              <stop id="dv-cr-2" offset="100%" stop-color="#5812b8"/>
            </linearGradient>
          </defs>
          <polygon points="16,2.2 29,11.6 24.1,27.2 7.9,27.2 3,11.6" fill="url(#dvAmethyst)" stroke="#f6ddff" stroke-width="1.8" stroke-linejoin="round"/>
          <polygon points="16,5.8 25.4,12.6 21.8,23.8 10.2,23.8 6.6,12.6" fill="none" stroke="rgba(255,255,255,0.34)" stroke-width="1"/>
          <path d="M10.8 16.4 L14.5 20.1 L21.6 12.6" fill="none" stroke="#ffffff" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>
        <span class="dv-name">build-v2.zip</span>
        <span class="dv-meta">· 4.2 MB</span>
      </button>
    </div>
    <div class="drop-chips" aria-label="Jump to arcane alchemy dropzone stage">
      <button class="chip" type="button" data-dz="demo">Replay Spell</button>
      <button class="chip" type="button" data-dz="hover">01 Pentagon Glyphs</button>
      <button class="chip" type="button" data-dz="lock">02 Alchemy Forge</button>
      <button class="chip" type="button" data-dz="verified">03 Verified Relic</button>
      <button class="chip" type="button" data-dz="reset">Reset</button>
    </div>
  </div>
</div>
<p class="line" id="l-dropzone">Grab build-v2.zip and drag it over the dropbox to ignite the pentagon glyphs, then release to transmute!</p>
`;

class AuraDropzone extends AuraElement {
  static key = 'dropzone';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    // the crystal is lit from wherever the pointer is, relative to this dropzone
    const pointerState = { dropMouse: [0, 0], dropTarget: [0, 0] };
    addEventListener('pointermove', (e) => {
      const st = document.getElementById('s-dropzone'); if (!st) return;
      const r = st.getBoundingClientRect();
      pointerState.dropTarget[0] = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width * 0.5)) / Math.max(120, r.width * 0.5)));
      pointerState.dropTarget[1] = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height * 0.5)) / Math.max(120, r.height * 0.5)));
    }, { passive: true });
    document.documentElement.addEventListener('pointerleave', () => { pointerState.dropTarget[0] = 0; pointerState.dropTarget[1] = 0; }, { passive: true });
    (() => {
      const stage = document.getElementById('s-dropzone');
      if (!stage) return;
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.drop-wrap');
      const stageBox = wrap.querySelector('.drop-stage');
      const zone = stageBox.querySelector('.drop-zone');
      const fileChip = stageBox.querySelector('.drop-file');
      const fileChipName = fileChip.querySelector('span');
      const demoCursor = stageBox.querySelector('.drop-cursor');
      const verifiedBtn = stageBox.querySelector('.drop-verified');
      const verifiedName = verifiedBtn.querySelector('.dv-name');
      const verifiedMeta = verifiedBtn.querySelector('.dv-meta');
      const line = document.getElementById('l-dropzone');

      const fxBack = makeFx(stageBox, { z: 2, bleed: 220 });
      const glVfx = new SakugaDropGL(stageBox, { z: 9, bleed: 220 });
      const fxFront = makeFx(stageBox, { z: 11, bleed: 220 });
      if (glVfx.ok) layoutCallbacks.push(() => glVfx.resize());

      let mode = 'rest'; // 'rest' | 'hover' | 'lock' | 'impact' | 'verified'
      let hoverAlpha = 0;
      let hoverStart = -1;
      let lockStart = -1;
      const lockDur = 480;
      let impactStart = -1;
      let impactDur = 1900;
      let verifyAlpha = 0;
      let liveStamp = null;
      let demoTimers = [];
      let seqTimers = [];

      // Real tactile drag state + animated demo drag path for build-v2.zip!
      const REST_POS = { x: -146, y: -116, rot: -7 };
      let fPos = { x: REST_POS.x, y: REST_POS.y, rot: REST_POS.rot, sc: 1 };
      let fTarget = { x: REST_POS.x, y: REST_POS.y, rot: REST_POS.rot };
      let isUserDragging = false;
      let dragStartPtr = { x: 0, y: 0, fx: 0, fy: 0 };
      let demoDragStart = -1;
      const demoDragDur = 640;

      // 5 Pentagon Arcane Glyph nodes surrounding the dropbox (matches pentVertex() in sakuga-gl.js!)
      const PENT_NODES = [
        { x:    0, y: -144, kanji: '封', delay: 0.00 }, // Top apex: Seal
        { x:  166, y:  -46, kanji: '雷', delay: 0.08 }, // Upper-right: Lightning
        { x:  104, y:  122, kanji: '焔', delay: 0.16 }, // Lower-right: Flame
        { x: -104, y:  122, kanji: '虚', delay: 0.24 }, // Lower-left: Void
        { x: -166, y:  -46, kanji: '陣', delay: 0.32 }, // Upper-left: Array
      ];
      const glyphAlphas = [0, 0, 0, 0, 0];
      const glyphPopped = [false, false, false, false, false];

      // Deterministic 15 sinuous curling ink flame tongues (all curling organically UPWARD!)
      const inkTongues = [
        // Tall billowing ink flames rising behind build-v2.zip
        { ox: -46, oy: -48, len: 92,  w: 38, lean: -16, curl:  22, ph: 0.2, spd: 4.8 },
        { ox: -12, oy: -60, len: 122, w: 46, lean:   8, curl: -26, ph: 1.3, spd: 4.4 },
        { ox:  22, oy: -58, len: 112, w: 42, lean:  18, curl: -20, ph: 2.5, spd: 5.0 },
        { ox:  54, oy: -46, len: 86,  w: 34, lean:  28, curl: -22, ph: 3.6, spd: 4.7 },
        // Left flank licking & curling sharply upward
        { ox: -102, oy: -24, len: 88, w: 36, lean: -34, curl:  26, ph: 0.9, spd: 4.6 },
        { ox: -120, oy:  16, len: 92, w: 38, lean: -44, curl:  32, ph: 2.1, spd: 5.2 },
        { ox: -112, oy:  54, len: 76, w: 34, lean: -40, curl:  30, ph: 3.3, spd: 4.9 },
        { ox:  -78, oy:  74, len: 52, w: 28, lean: -28, curl:  20, ph: 4.4, spd: 5.3 },
        // Right flank licking & curling sharply upward
        { ox:  102, oy: -22, len: 90, w: 36, lean:  34, curl: -26, ph: 1.7, spd: 4.5 },
        { ox:  120, oy:  18, len: 94, w: 38, lean:  46, curl: -34, ph: 2.9, spd: 5.3 },
        { ox:  110, oy:  56, len: 78, w: 34, lean:  40, curl: -28, ph: 4.1, spd: 4.8 },
        { ox:   74, oy:  72, len: 52, w: 28, lean:  28, curl: -20, ph: 0.6, spd: 5.1 },
        // Mid-shoulder connecting swells so silhouette reads as one sinuous roaring aura
        { ox:  -78, oy: -42, len: 74, w: 34, lean: -24, curl:  18, ph: 3.9, spd: 4.9 },
        { ox:   78, oy: -40, len: 76, w: 34, lean:  26, curl: -18, ph: 5.0, spd: 5.0 },
        { ox:    0, oy:  76, len: 38, w: 40, lean:   0, curl:  12, ph: 2.2, spd: 4.6 },
      ];
      // Foreground mini ink flame licks curling over bottom-left & bottom-right corners of dropzone
      const inkFrontLicks = [
        { ox: -102, oy:  64, len: 42, w: 20, lean: -14, curl:  16, ph: 1.2, spd: 5.4 },
        { ox:   94, oy:  54, len: 46, w: 22, lean:  16, curl: -18, ph: 3.1, spd: 5.1 },
      ];

      // 8 levitating dark 3D Yutapon stone cubes hovering around the dropzone in Stage 01
      const hoverCubes = [
        { x: -136, y: -38, sz: 19, rot: -0.25, ph: 0.3 },
        { x: -146, y:  34, sz: 12, rot:  0.40, ph: 1.4 },
        { x:  132, y: -44, sz: 20, rot:  0.22, ph: 2.5 },
        { x:  144, y:  14, sz: 12, rot: -0.45, ph: 3.6 },
        { x:  -74, y: -96, sz: 13, rot:  0.32, ph: 4.2 },
        { x:   78, y: -88, sz: 15, rot: -0.18, ph: 5.1 },
        { x:  -92, y:  88, sz: 11, rot:  0.55, ph: 1.9 },
        { x:   96, y:  82, sz: 12, rot: -0.35, ph: 0.8 },
      ];

      // Sculpted 19-billow cel-shaded anime smoke cloud geometry (rendered back-to-front with unified ink silhouette!)
      const smokeBillows = [
        // Bottom deep charcoal base billows
        { ox: -78, oy:  42, r: 34, tier: 0 },
        { ox: -42, oy:  56, r: 39, tier: 0 },
        { ox:   2, oy:  62, r: 42, tier: 0 },
        { ox:  46, oy:  54, r: 38, tier: 0 },
        { ox:  78, oy:  40, r: 33, tier: 0 },
        // Mid billowing cauliflower body
        { ox: -96, oy:  16, r: 34, tier: 1 },
        { ox: -62, oy:  20, r: 44, tier: 1 },
        { ox: -16, oy:  28, r: 46, tier: 1 },
        { ox:  22, oy:  26, r: 45, tier: 1 },
        { ox:  64, oy:  16, r: 43, tier: 1 },
        { ox:  96, oy:  14, r: 33, tier: 1 },
        // Outer tight cauliflower edge puffs
        { ox: -102, oy: -4, r: 24, tier: 1 },
        { ox:  102, oy: -4, r: 24, tier: 1 },
        { ox:  -52, oy: 42, r: 26, tier: 0 },
        { ox:   54, oy: 42, r: 26, tier: 0 },
        // Upper sunlit / crimson-pillar-lit crowns
        { ox: -72, oy: -18, r: 35, tier: 2 },
        { ox: -34, oy: -28, r: 42, tier: 2 },
        { ox:  34, oy: -26, r: 42, tier: 2 },
        { ox:  74, oy: -16, r: 33, tier: 2 },
      ];

      // 14 tumbling 3D dark basalt Yutapon stone cubes erupting out of Stage 02 Meteor Impact
      // (angled cleanly off-center so they frame the energy pillar & leave ズガァン!! 100% crisp!)
      const blastCubes = [
        { a: -2.82, d: 138, sz: 23, rot0: 0.3, rv: -4.2, up: 28 },
        { a: -2.42, d: 122, sz: 14, rot0: 1.1, rv:  5.4, up: 38 },
        { a: -2.12, d: 158, sz: 18, rot0: 0.6, rv: -5.0, up: 54 },
        { a: -1.04, d: 162, sz: 20, rot0: 2.1, rv:  4.6, up: 54 },
        { a: -0.76, d: 128, sz: 15, rot0: 0.4, rv: -4.8, up: 36 },
        { a: -0.40, d: 142, sz: 24, rot0: 1.5, rv:  3.8, up: 26 },
        { a:  0.16, d: 134, sz: 13, rot0: 2.4, rv: -6.1, up: 14 },
        { a:  0.74, d: 128, sz: 21, rot0: 0.8, rv:  4.4, up: 10 },
        { a:  2.36, d: 122, sz: 16, rot0: 1.8, rv: -5.2, up: 12 },
        { a:  2.90, d: 132, sz: 12, rot0: 0.2, rv:  5.8, up: 18 },
        { a: -1.90, d: 104, sz: 15, rot0: 1.2, rv: -3.5, up: 42 },
        { a: -1.24, d: 102, sz: 19, rot0: 2.7, rv:  3.9, up: 40 },
        { a: -0.14, d: 114, sz: 17, rot0: 0.9, rv: -4.6, up: 22 },
        { a: -2.98, d: 116, sz: 11, rot0: 1.6, rv:  6.4, up: 20 },
      ];

      // 30 warm crimson-gold bokeh ember orbs for Stage 03 Verified
      const bokehEmbers = [...Array(30)].map((_, i) => ({
        x: (Math.random() - 0.5) * 280,
        y: Math.random(),
        vy: 0.14 + Math.random() * 0.24,
        sway: 6 + Math.random() * 14,
        ph: Math.random() * 6.28,
        r: 4.5 + Math.random() * 11.5,
        gold: i % 2 === 0,
        soft: i % 3 !== 0,
      }));

      function setStageHud(st) {
        if (soloKey === 'dropzone') {
          const xSteps = document.getElementById('x-steps');
          if (xSteps) {
            xSteps.querySelectorAll('span[data-st]').forEach((sp) => {
              sp.classList.toggle('on', Number(sp.dataset.st) === st);
            });
          }
        }
      }

      function setLiveStamp(text, opts) {
        if (liveStamp) { liveStamp.remove(); liveStamp = null; }
        if (text) liveStamp = mountLiveSfx(stageBox, text, opts);
      }

      function centerOf() {
        return [(stageBox.offsetWidth || 260) / 2, (stageBox.offsetHeight || 172) / 2];
      }

      // Helper: draw an authentic 3-face cel-shaded isometric Yutapon stone cube!
      function drawYutaponCube(c, x, y, sz, rot, rimCol, dark, alpha = 1) {
        c.save();
        c.translate(x, y);
        c.rotate(rot);
        c.globalAlpha = alpha;
        const h = sz * 0.52;
        const w = sz * 0.56;

        // Top lit face
        c.fillStyle = dark ? '#343248' : '#4a455a';
        c.beginPath();
        c.moveTo(0, -h * 1.15);
        c.lineTo(w, -h * 0.42);
        c.lineTo(0, h * 0.22);
        c.lineTo(-w, -h * 0.42);
        c.closePath();
        c.fill();

        // Left shadow face
        c.fillStyle = dark ? '#1a1928' : '#262232';
        c.beginPath();
        c.moveTo(-w, -h * 0.42);
        c.lineTo(0, h * 0.22);
        c.lineTo(0, h * 1.15);
        c.lineTo(-w, h * 0.48);
        c.closePath();
        c.fill();

        // Right mid-dark face
        c.fillStyle = dark ? '#100f1b' : '#191522';
        c.beginPath();
        c.moveTo(w, -h * 0.42);
        c.lineTo(0, h * 0.22);
        c.lineTo(0, h * 1.15);
        c.lineTo(w, h * 0.48);
        c.closePath();
        c.fill();

        // Outer razor ink / neon catchlight contour
        c.strokeStyle = dark ? rimCol : '#0e0b16';
        c.lineWidth = dark ? 1.5 : 1.8;
        c.beginPath();
        c.moveTo(0, -h * 1.15);
        c.lineTo(w, -h * 0.42);
        c.lineTo(w, h * 0.48);
        c.lineTo(0, h * 1.15);
        c.lineTo(-w, h * 0.48);
        c.lineTo(-w, -h * 0.42);
        c.closePath();
        c.stroke();

        // Inner bright ridge catchlight
        c.strokeStyle = rimCol;
        c.globalAlpha = alpha * (dark ? 0.85 : 0.45);
        c.lineWidth = 1.1;
        c.beginPath();
        c.moveTo(-w * 0.86, -h * 0.36);
        c.lineTo(0, h * 0.18);
        c.lineTo(w * 0.86, -h * 0.36);
        c.stroke();
        c.restore();
      }

      // Helper: draw stark ink sinuous S-curving jet-black flames rimmed in neon violet-magenta!
      function drawInkFlames(c, cx, cy, alpha, T, dark, list = inkTongues) {
        if (alpha <= 0.02) return;
        const t = T * 0.001;
        c.save();
        c.globalAlpha = alpha;

        const traceSinuousTongue = (fl, expand) => {
          const bx = cx + fl.ox;
          const by = cy + fl.oy;
          const pulse = 0.90 + 0.14 * Math.sin(t * fl.spd + fl.ph);
          const len = fl.len * pulse + expand * 1.4;
          const hw = fl.w * 0.5 + expand;
          const wave = Math.sin(t * (fl.spd * 1.15) + fl.ph) * 10;
          const lean = fl.lean + wave * 0.6;
          const curl = fl.curl + Math.cos(t * (fl.spd * 0.9) + fl.ph) * 8;

          // S-curve spine going upward (-Y), swelling in belly then curling sharply to a sinuous anime flame tip!
          const tipX = bx + lean + curl * 0.48;
          const tipY = by - len;

          const l1x = bx - hw * 1.28 + lean * 0.22;
          const l1y = by - len * 0.36;
          const l2x = bx - hw * 0.18 + lean * 0.78 - curl * 0.42;
          const l2y = by - len * 0.74;

          const r1x = bx + hw * 1.24 + lean * 0.24;
          const r1y = by - len * 0.34;
          const r2x = bx + hw * 0.22 + lean * 0.82 - curl * 0.28;
          const r2y = by - len * 0.72;

          c.beginPath();
          c.moveTo(bx - hw * 0.92, by + hw * 0.24);
          c.bezierCurveTo(l1x, l1y, l2x, l2y, tipX, tipY);
          c.bezierCurveTo(r2x, r2y, r1x, r1y, bx + hw * 0.92, by + hw * 0.24);
          c.quadraticCurveTo(bx, by + hw * 0.62, bx - hw * 0.92, by + hw * 0.24);
          c.closePath();
        };

        // Pass 1: Soft neon violet-magenta ink aura bloom
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        c.shadowColor = '#c43eff';
        c.shadowBlur = dark ? 24 : 13;
        c.fillStyle = dark ? 'rgba(184, 52, 255, 0.72)' : 'rgba(170, 52, 248, 0.50)';
        for (const fl of list) { traceSinuousTongue(fl, 6.2); c.fill(); }
        c.restore();

        // Pass 2: Electric violet-magenta rim silhouette (unified across all sinuous tongues!)
        const rimGrad = c.createLinearGradient(cx, cy + 80, cx, cy - 170);
        rimGrad.addColorStop(0, '#962eff');
        rimGrad.addColorStop(0.52, '#d845ff');
        rimGrad.addColorStop(1, '#ff7cf8');
        c.fillStyle = rimGrad;
        for (const fl of list) { traceSinuousTongue(fl, 3.8); c.fill(); }

        // Pass 3: Stark ink JET-BLACK ink inner flame body!
        c.fillStyle = dark ? '#080612' : '#120c1e';
        for (const fl of list) { traceSinuousTongue(fl, -1.2); c.fill(); }
        c.restore();
      }

      // =========================================================================
      // AUTHENTIC SAKUGA ANIME LIGHTNING ENGINE (Studied frame-by-frame from
      // Concept G):
      //  - True recursive midpoint subdivision (depth 3 -> 8 unequal organic runs,
      //    ZERO uniform accordion/ECG sawtooth!)
      //  - Sweeping C/S-curved blade-whip trajectories with long hypodermic tips
      //  - Crisp uncluttered negative space: 3–4 breathing hero bolts + delicate
      //    hairline forks & tiny crooked floating spark shards
      //  - Luminous 3-pass cel-weld glow stack: radiant outer colored halo ->
      //    vivid sharp glowing colored outline -> blazing pure-white core
      // =========================================================================
      function hashRng(s) {
        const x = Math.sin(s * 127.1 + 311.7) * 43758.5453123;
        return x - Math.floor(x);
      }

      // Build a razor-sharp true-mitered tapered polygon ribbon.
      // Supports concentric sheath expansion (`padW` + `tipExt`) so outer glow & neon outline
      // taper cleanly to a 0.0px surgical anime needle point (ZERO Canvas2D stroke miter-bevel chops!)
      function buildJaggedRibbonPoly(pts, widths, padW = 0, tipExt = 0) {
        const n = pts.length;
        if (n < 2) return null;

        // Extend any 0-width needle tips slightly outward along the end tangent for outer colored sheath passes!
        let pArr = pts;
        if (tipExt > 0) {
          pArr = pts.map(([x, y]) => [x, y]);
          if ((widths[0] ?? 0) <= 0.16) {
            const dx = pts[0][0] - pts[1][0], dy = pts[0][1] - pts[1][1];
            const L = Math.hypot(dx, dy) || 1;
            pArr[0] = [pts[0][0] + (dx / L) * tipExt, pts[0][1] + (dy / L) * tipExt];
          }
          if ((widths[n - 1] ?? 0) <= 0.16) {
            const dx = pts[n - 1][0] - pts[n - 2][0], dy = pts[n - 1][1] - pts[n - 2][1];
            const L = Math.hypot(dx, dy) || 1;
            pArr[n - 1] = [pts[n - 1][0] + (dx / L) * tipExt, pts[n - 1][1] + (dy / L) * tipExt];
          }
        }

        const segN = [];
        for (let i = 0; i < n - 1; i++) {
          const dx = pArr[i + 1][0] - pArr[i][0];
          const dy = pArr[i + 1][1] - pArr[i][1];
          const L = Math.hypot(dx, dy) || 1;
          segN.push([-dy / L, dx / L]);
        }
        const left = [];
        const right = [];
        for (let i = 0; i < n; i++) {
          const baseW = widths[i] ?? 0;
          if ((i === 0 || i === n - 1) && baseW <= 0.16) {
            left.push([pArr[i][0], pArr[i][1]]);
            continue;
          }
          const hw = (baseW + padW) * 0.5;
          let bx, by, miter = 1;
          if (i === 0) {
            bx = segN[0][0]; by = segN[0][1];
          } else if (i === n - 1) {
            bx = segN[n - 2][0]; by = segN[n - 2][1];
          } else {
            const n0 = segN[i - 1], n1 = segN[i];
            bx = n0[0] + n1[0];
            by = n0[1] + n1[1];
            const bL = Math.hypot(bx, by);
            if (bL < 0.02) {
              bx = n1[0]; by = n1[1];
            } else {
              bx /= bL; by /= bL;
              const dot = bx * n1[0] + by * n1[1];
              miter = Math.min(2.05, 1 / Math.max(0.44, Math.abs(dot)));
            }
          }
          left.push([pArr[i][0] + bx * hw * miter, pArr[i][1] + by * hw * miter]);
          right.push([pArr[i][0] - bx * hw * miter, pArr[i][1] - by * hw * miter]);
        }
        return [...left, ...right.reverse()];
      }

      // Push a ribbon descriptor `{ pts, widths }` so our 3-pass renderer expands EVERY sheath cleanly to 0px needle points!
      function pushRibbon(list, pts, widths) {
        if (pts && pts.length >= 2) list.push({ pts, widths });
      }

      // True recursive fractal stepped-leader subdivision along a sweeping curved macro arc!
      // Produces unequal organic runs (long sleek blade-segments + crisp sudden angular kinks — NEVER uniform ECG teeth!)
      function subdivideCurvedBolt(p0, ctrl, p1, { seed, step, depth = 3, jagAmp = 0.24, grow = 1 }) {
        const evalCurve = (t) => {
          const u = t * grow;
          const omt = 1 - u;
          return [
            omt * omt * p0[0] + 2 * omt * u * ctrl[0] + u * u * p1[0],
            omt * omt * p0[1] + 2 * omt * u * ctrl[1] + u * u * p1[1],
          ];
        };
        const out = [evalCurve(0)];
        let idx = 0;

        function rec(tA, tB, aPt, bPt, d, dispScale) {
          if (d <= 0) {
            out.push(bPt);
            return;
          }
          idx++;
          // Asymmetric split ratio (0.34..0.66) guarantees UNEQUAL natural anime segment lengths!
          const split = 0.36 + hashRng(seed * 13.7 + idx * 7.3) * 0.28;
          const tM = tA + (tB - tA) * split;
          const cMid = evalCurve(tM);
          const dx = bPt[0] - aPt[0];
          const dy = bPt[1] - aPt[1];
          const segL = Math.hypot(dx, dy) || 1;
          const nx = -dy / segL;
          const ny = dx / segL;

          // Top level (macro kink) stays locked per bolt lifecycle; finer levels crackle subtly on stepped anime twos!
          const rKey = d >= depth
            ? seed * 29.3 + idx * 11.7
            : seed * 29.3 + step * 17.1 + idx * 11.7;
          // Avoid tiny near-zero offsets on macro kink so every bolt has bold, crisp, unmistakable angular character
          const raw = hashRng(rKey) * 2 - 1;
          const signed = (raw >= 0 ? 1 : -1) * (0.32 + Math.abs(raw) * 0.68);
          const disp = signed * segL * dispScale;

          // Pull slightly toward the sweeping Bezier curve while snapping sharply along normal
          const mx = aPt[0] + dx * split + (cMid[0] - (aPt[0] + dx * split)) * 0.65 + nx * disp;
          const my = aPt[1] + dy * split + (cMid[1] - (aPt[1] + dy * split)) * 0.65 + ny * disp;
          const mPt = [mx, my];

          rec(tA, tM, aPt, mPt, d - 1, dispScale * 0.56);
          rec(tM, tB, mPt, bPt, d - 1, dispScale * 0.56);
        }

        rec(0, 1, evalCurve(0), evalCurve(1), depth, jagAmp);
        return out;
      }

      // Emit ONE living anime Sakuga bolt (sweep-curve blade body + variable hot-knot taper + delicate forks + death breakup!)
      function emitLivingAnimeBolt(polys, flares, p0, ctrl, p1, {
        seed,
        microStep,
        u,
        depth = 3,
        jagAmp = 0.24,
        peakW = 7.4,
        taperStart = true,
        taperEnd = true,
        forks = 1,
        splitLoop = false,
      }) {
        // Lifecycle:
        //  0.00..0.14: snaps rapidly out along curved path with blazing ignition flare
        //  0.14..0.70: peak glowing whip-bolt crackling cleanly on stepped anime twos
        //  0.70..1.00: pinches thin & snaps into 2 crooked floating electric fragments before vanishing!
        if (u < 0 || u >= 1) return;
        const grow = u < 0.14 ? (1 - Math.pow(1 - u / 0.14, 2.4)) : 1;
        const dieU = u > 0.70 ? (u - 0.70) / 0.30 : 0;
        const wEnv = (u < 0.09 ? (0.45 + 0.55 * (u / 0.09)) : 1) * (1 - dieU * 0.82);
        if (wEnv <= 0.10) return;

        const pts = subdivideCurvedBolt(p0, ctrl, p1, { seed, step: microStep, depth, jagAmp, grow });
        const n = pts.length;
        const hotPos = 0.24 + hashRng(seed * 9.1) * 0.32;

        // Sleek anime blade-whip thickness profile:
        // wide blazing plasma body around hotPos, crisp pinched neck, tapering to a long hypodermic needle tip!
        const widths = pts.map((_, i) => {
          const f = i / (n - 1);
          if ((i === 0 && taperStart) || (i === n - 1 && taperEnd)) return 0;
          const surge = Math.exp(-Math.pow((f - hotPos) / 0.28, 2));
          const secondary = 0.35 + 0.45 * hashRng(seed * 41.3 + i * 7.1);
          const endFade = (taperStart ? Math.min(1, f * 4.2) : 1) * (taperEnd ? Math.pow(Math.max(0, 1 - f), 0.85) : 1);
          return (1.2 + peakW * (0.28 + 0.72 * surge) * secondary) * endFade * wEnv;
        });

        if (u < 0.24) {
          flares.push({ x: p0[0], y: p0[1], r: (8 + peakW * 1.1) * (1 - u / 0.24) });
        }

        // Fragment into 2 clean crooked floating arcs right before disappearing (classic anime decay!)
        if (dieU > 0.18 && n >= 7) {
          const cut = Math.floor(n * (0.42 + hashRng(seed * 5.7) * 0.18));
          const s1 = pts.slice(0, Math.max(3, cut - 1));
          const w1 = widths.slice(0, s1.length);
          w1[0] = 0; w1[w1.length - 1] = 0;
          pushRibbon(polys, s1, w1);

          const s2 = pts.slice(Math.min(n - 3, cut + 1));
          const w2 = widths.slice(n - s2.length);
          w2[0] = 0; w2[w2.length - 1] = 0;
          pushRibbon(polys, s2, w2);
        } else {
          pushRibbon(polys, pts, widths);
        }

        // Optional clean hollow plasma split-loop
        if (splitLoop && dieU < 0.20 && n >= 8) {
          const aI = 2;
          const bI = n - 3;
          const aP = pts[aI], bP = pts[bI];
          const dx = bP[0] - aP[0], dy = bP[1] - aP[1];
          const L = Math.hypot(dx, dy) || 1;
          const nx = -dy / L, ny = dx / L;
          const side = hashRng(seed * 33.7) < 0.5 ? 1 : -1;
          const ctrlS = [
            (aP[0] + bP[0]) * 0.5 + nx * side * (22 + hashRng(seed * 39.1) * 14),
            (aP[1] + bP[1]) * 0.5 + ny * side * (22 + hashRng(seed * 39.1) * 14),
          ];
          const spPts = subdivideCurvedBolt(aP, ctrlS, bP, { seed: seed + 77.7, step: microStep, depth: 2, jagAmp: 0.22, grow: 1 });
          const spW = spPts.map((_, k) => {
            const sf = k / (spPts.length - 1);
            return (k === 0 || k === spPts.length - 1) ? 1.6 * wEnv : (1.2 + peakW * 0.42 * Math.sin(sf * Math.PI)) * wEnv;
          });
          pushRibbon(polys, spPts, spW);
        }

        // Delicate razor-thin branching hairline forks shooting cleanly into open negative space!
        if (forks > 0 && dieU < 0.45 && n >= 6) {
          for (let fk = 0; fk < forks; fk++) {
            const fIdx = Math.min(n - 3, Math.max(2, Math.floor(n * (0.34 + fk * 0.28))));
            const orig = pts[fIdx];
            const prev = pts[fIdx - 1];
            const dirA = Math.atan2(orig[1] - prev[1], orig[0] - prev[0]);
            const side = ((fk + Math.floor(seed)) % 2 === 0 ? 1 : -1);
            const fAng = dirA + side * (0.48 + hashRng(seed * 53.1 + fk * 7.7) * 0.46);
            const fLen = (28 + hashRng(seed * 61.3 + fk * 9.3) * 32) * grow;
            const fEnd = [orig[0] + Math.cos(fAng) * fLen, orig[1] + Math.sin(fAng) * fLen];
            const fCtrl = [
              (orig[0] + fEnd[0]) * 0.5 - Math.sin(fAng) * side * 12,
              (orig[1] + fEnd[1]) * 0.5 + Math.cos(fAng) * side * 12,
            ];
            const fPts = subdivideCurvedBolt(orig, fCtrl, fEnd, { seed: seed + 41 + fk * 19, step: microStep, depth: 2, jagAmp: 0.24, grow: 1 });
            const fW = fPts.map((_, j) => (j === fPts.length - 1 ? 0 : Math.max(0.8, peakW * 0.40 * (1 - j / (fPts.length - 1)) * wEnv)));
            pushRibbon(polys, fPts, fW);
          }
        }
      }

      // Emit ONE tiny crooked floating anime spark shard
      function emitFloatingSpark(polys, x, y, ang, len, w) {
        const dx = Math.cos(ang), dy = Math.sin(ang);
        const nx = -dy, ny = dx;
        const pts = [
          [x - dx * len * 0.55, y - dy * len * 0.55],
          [x - dx * len * 0.08 + nx * (len * 0.26), y - dy * len * 0.08 + ny * (len * 0.26)],
          [x + dx * len * 0.22 - nx * (len * 0.14), y + dy * len * 0.22 - ny * (len * 0.14)],
          [x + dx * len * 0.60, y + dy * len * 0.60],
        ];
        pushRibbon(polys, pts, [0, w, w * 0.65, 0]);
      }

      // Unified 3-pass concentric filled-sheath Sakuga renderer:
      //  Pass 1: Wide radiant atmospheric colored bloom (tapers to 0px needle tip!)
      //  Pass 2: Crisp glowing saturated neon color outline sheath (extends cleanly into surgical colored needle point!)
      //  Pass 3: Scorching pure-white incandescent core fill (welds every fork & split-loop seamlessly!)
      function renderSakugaPolys(c, ribbons, flares, { coreCol, outlineCol, glowCol, outlineW }, dark, alpha) {
        if ((!ribbons.length && !flares.length) || alpha <= 0.02) return;
        const fillSheath = (padW, tipExt) => {
          for (const r of ribbons) {
            const poly = buildJaggedRibbonPoly(r.pts, r.widths, padW, tipExt);
            if (!poly || poly.length < 3) continue;
            c.beginPath();
            c.moveTo(poly[0][0], poly[0][1]);
            for (let i = 1; i < poly.length; i++) c.lineTo(poly[i][0], poly[i][1]);
            c.closePath();
            c.fill();
          }
        };

        c.save();

        // Pass 1: Wide radiant atmospheric neon energy glow halo (ZERO flat tip bevels!)
        c.save();
        if (dark) c.globalCompositeOperation = 'lighter';
        c.globalAlpha = alpha * (dark ? 0.85 : 0.52);
        c.shadowColor = glowCol;
        c.shadowBlur = dark ? 28 : 14;
        c.fillStyle = glowCol;
        fillSheath(outlineW * 2.2 + (dark ? 3.0 : 1.6), dark ? 9.0 : 6.0);
        c.restore();

        // Pass 2: Razor-sharp glowing saturated neon color outline sheath!
        c.save();
        c.globalAlpha = alpha * 0.98;
        c.shadowColor = outlineCol;
        c.shadowBlur = dark ? 11 : 5.5;
        c.fillStyle = outlineCol;
        fillSheath(outlineW * 1.45, 4.5);
        c.restore();

        // Pass 3: Scorching pure-white incandescent core fill — welds all junctions cleanly!
        c.globalAlpha = alpha;
        c.shadowBlur = 0;
        c.fillStyle = coreCol;
        fillSheath(0, 0);

        // Pass 4: Crisp electric ignition star flares where new bolts erupt off the UI rim!
        if (flares.length) {
          c.save();
          if (dark) c.globalCompositeOperation = 'lighter';
          for (const fl of flares) {
            const g = c.createRadialGradient(fl.x, fl.y, 0.5, fl.x, fl.y, fl.r * 1.45);
            g.addColorStop(0, `rgba(255, 255, 255, ${0.95 * alpha})`);
            g.addColorStop(0.42, glowCol);
            g.addColorStop(1, 'rgba(0, 0, 0, 0)');
            c.globalAlpha = alpha * (dark ? 0.95 : 0.72);
            c.fillStyle = g;
            c.beginPath(); c.arc(fl.x, fl.y, fl.r * 1.45, 0, Math.PI * 2); c.fill();
          }
          c.restore();
        }
        c.restore();
      }

      // Stage 01 · LIVING INK LIGHTNING (uncluttered sweeping violet-white Sakuga blade-whips!)
      function drawInkLightning(c, cx, cy, alpha, T, dark) {
        if (alpha <= 0.02) return;
        const microStep = Math.floor(T / 74); // crisp ~13.5fps anime twos stepping!
        const polys = [];
        const flares = [];

        // 4 clean, high-impact staggered slots with generous negative space (zero hairball clutter!)
        const slots = [
          // 0: Hero top-right curved blade-whip slashing past upper-right corner & soaring up-right (with hollow plasma split!)
          { per: 480, ph:  30, p0: [cx + 96, cy + 4],  ctrl: [cx + 128, cy - 68], p1: [cx + 188, cy - 144], jag: 0.22, w: 8.2, forks: 1, split: true  },
          // 1: Hero bottom-left curved whip snapping around tilted corner & lashing down-left
          { per: 520, ph: 210, p0: [cx - 88, cy + 58], ctrl: [cx - 148, cy + 42], p1: [cx - 188, cy + 98],  jag: 0.23, w: 7.4, forks: 1, split: false },
          // 2: Sweeping left-flank C-curve weaving cleanly through black ink flames
          { per: 430, ph: 115, p0: [cx - 110, cy + 32], ctrl: [cx - 160, cy - 28], p1: [cx - 102, cy - 110], jag: 0.21, w: 6.2, forks: 1, split: false },
          // 3: Lower-right curved whip crackling cleanly around bottom-right corner
          { per: 450, ph: 300, p0: [cx + 62, cy + 74], ctrl: [cx + 144, cy + 74], p1: [cx + 168, cy + 16],  jag: 0.22, w: 6.0, forks: 1, split: false },
        ];

        for (let i = 0; i < slots.length; i++) {
          const s = slots[i];
          const cyc = Math.floor((T + s.ph) / s.per);
          const u = ((T + s.ph) % s.per) / s.per;
          const seed = (i + 1) * 19.7 + cyc * 7.3;
          const dx1 = (hashRng(seed + 1.1) - 0.5) * 32;
          const dy1 = (hashRng(seed + 2.3) - 0.5) * 32;
          const dcx = (hashRng(seed + 3.7) - 0.5) * 28;
          const dcy = (hashRng(seed + 4.9) - 0.5) * 28;
          emitLivingAnimeBolt(
            polys, flares,
            s.p0,
            [s.ctrl[0] + dcx, s.ctrl[1] + dcy],
            [s.p1[0] + dx1, s.p1[1] + dy1],
            {
              seed, microStep, u,
              depth: 3, jagAmp: s.jag, peakW: s.w,
              forks: s.forks, splitLoop: s.split,
            }
          );
        }

        // 2 crisp floating crooked ink spark shards in open negative space
        emitFloatingSpark(polys, cx + 158 + (hashRng(microStep * 3.1) - 0.5) * 22, cy - 64 + (hashRng(microStep * 5.3) - 0.5) * 18, -0.7, 22, 3.0);
        emitFloatingSpark(polys, cx - 156 + (hashRng(microStep * 7.1) - 0.5) * 20, cy + 14 + (hashRng(microStep * 9.3) - 0.5) * 22,  2.2, 20, 2.8);

        renderSakugaPolys(c, polys, flares, {
          coreCol: '#ffffff',
          outlineCol: dark ? '#dc54ff' : '#9420ff',
          glowCol: dark ? '#b82eff' : '#b83eff',
          outlineW: dark ? 3.2 : 2.6,
        }, dark, alpha);
      }

      // Helper: draw Dual Razor-Thin Pure-White Horizontal Shockwave Rings (zero seam at 0 & PI!)
      function drawDualWhiteRings(c, cx, cy, u, dark, pass) {
        const fade = u < 0.08 ? (u / 0.08) : (1 - Math.pow(Math.max(0, (u - 0.56) / 0.44), 1.6));
        if (fade <= 0.02) return;
        const ease = 1 - Math.pow(1 - Math.min(1, u * 1.45), 3.0);
        const rings = [
          { y: cy - 8,  rx: 76 + ease * 72, ry: 20 + ease * 19, w: 4.8 }, // upper tighter shock ring
          { y: cy + 36, rx: 96 + ease * 96, ry: 25 + ease * 25, w: 6.2 }, // lower wide shock ring
        ];
        // Use exact butt-capped ink contour + slightly overlapped white core so back & front fuse with ZERO dark cap seam!
        const inkA0 = pass === 'back' ? Math.PI : 0;
        const inkA1 = pass === 'back' ? Math.PI * 2 : Math.PI;
        const whiteA0 = pass === 'back' ? Math.PI - 0.05 : -0.05;
        const whiteA1 = pass === 'back' ? Math.PI * 2 + 0.05 : Math.PI + 0.05;

        c.save();
        c.globalAlpha = fade;
        for (const rg of rings) {
          if (dark) {
            c.save();
            c.globalCompositeOperation = 'lighter';
            c.shadowColor = '#ffffff';
            c.shadowBlur = 18;
            c.lineCap = 'round';
            c.strokeStyle = 'rgba(214, 244, 255, 0.86)';
            c.lineWidth = rg.w * 1.55;
            c.beginPath(); c.ellipse(cx, rg.y, rg.rx, rg.ry, 0, whiteA0, whiteA1); c.stroke();
            c.restore();
          } else {
            // Crisp dark ink outer hairline (butt-capped at 0 & PI so no dark cap cuts across the white ring!)
            c.lineCap = 'butt';
            c.strokeStyle = '#181224';
            c.lineWidth = rg.w + 2.8;
            c.beginPath(); c.ellipse(cx, rg.y, rg.rx, rg.ry, 0, inkA0, inkA1); c.stroke();
          }
          c.lineCap = 'round';
          c.strokeStyle = '#ffffff';
          c.lineWidth = rg.w;
          c.beginPath(); c.ellipse(cx, rg.y, rg.rx, rg.ry, 0, whiteA0, whiteA1); c.stroke();
        }
        c.restore();
      }

      // Helper: draw sculpted 3-tone cel-shaded anime smoke cloud with unified ink contour!
      function drawCelSmokeCloud(c, cx, cy, u, dark) {
        const fade = u < 0.06 ? (u / 0.06) : (1 - Math.pow(Math.max(0, (u - 0.62) / 0.38), 1.65));
        if (fade <= 0.02) return;
        const expand = 0.42 + 0.72 * (1 - Math.pow(1 - Math.min(1, u * 1.5), 2.8));
        const driftY = -u * 10;

        c.save();
        c.globalAlpha = fade;

        // Pass 1: Unified thick jet-black manga ink silhouette contour around ALL billows
        c.fillStyle = dark ? '#080912' : '#16111e';
        for (const b of smokeBillows) {
          const px = cx + b.ox * expand;
          const py = cy + 16 + b.oy * expand + driftY;
          const r = b.r * expand + 3.2;
          c.beginPath(); c.arc(px, py, r, 0, Math.PI * 2); c.fill();
        }

        // Pass 2: Deep charcoal underside shadow tier
        c.fillStyle = dark ? '#2a2d3e' : '#70685d';
        for (const b of smokeBillows) {
          const px = cx + b.ox * expand;
          const py = cy + 16 + b.oy * expand + driftY;
          const r = b.r * expand;
          c.beginPath(); c.arc(px, py, r, 0, Math.PI * 2); c.fill();
        }

        // Pass 3: Mid-tone sculpted cel smoke body (shifted slightly upward for directional top light!)
        c.fillStyle = dark ? '#64687a' : '#cfc5ad';
        for (const b of smokeBillows) {
          if (b.tier === 0) continue;
          const px = cx + b.ox * expand;
          const py = cy + 12 + b.oy * expand + driftY;
          const r = b.r * expand * 0.94;
          c.beginPath(); c.arc(px, py, r, 0, Math.PI * 2); c.fill();
        }

        // Pass 4: Sunlit / crimson-pillar-lit crisp cel highlight crowns!
        c.fillStyle = dark ? '#eae2d2' : '#f7f2df';
        for (const b of smokeBillows) {
          if (b.tier < 1) continue;
          const px = cx + b.ox * expand * 0.94;
          const py = cy + (b.tier === 2 ? 7 : 10) + b.oy * expand * 0.92 + driftY;
          const r = b.r * expand * (b.tier === 2 ? 0.86 : 0.62);
          c.beginPath(); c.arc(px, py, r, 0, Math.PI * 2); c.fill();
        }

        // Pass 5: Subtle crimson inner bounce-light on the smoke walls flanking the energy spear
        const bounce = c.createRadialGradient(cx, cy + 4 + driftY, 6, cx, cy + 4 + driftY, 62 * expand);
        bounce.addColorStop(0, 'rgba(255, 42, 86, 0.36)');
        bounce.addColorStop(1, 'rgba(255, 42, 86, 0)');
        c.fillStyle = bounce;
        c.beginPath(); c.arc(cx, cy + 4 + driftY, 62 * expand, 0, Math.PI * 2); c.fill();

        // Pass 6: Hand-drawn internal manga smoke fold crevices (curved dark ink lines!)
        c.strokeStyle = dark ? '#161826' : '#241d28';
        c.lineWidth = 2.0;
        c.lineCap = 'round';
        for (let i = 5; i < smokeBillows.length; i++) {
          const b = smokeBillows[i];
          const px = cx + b.ox * expand;
          const py = cy + 14 + b.oy * expand + driftY;
          const r = b.r * expand * 0.78;
          const aStart = b.ox < 0 ? 0.35 : 1.75;
          c.beginPath(); c.arc(px, py, r, aStart, aStart + 1.05); c.stroke();
        }
        c.restore();
      }

      // Helper: draw blinding vertical Crimson-Vermilion & Pure-White Energy Pillar!
      function drawEnergyPillar(c, cx, cy, u, dark) {
        const fade = u < 0.05 ? (u / 0.05) : (1 - Math.pow(Math.max(0, (u - 0.50) / 0.50), 1.45));
        if (fade <= 0.02) return;
        const grow = Math.min(1, u * 4.5);
        const height = (224 * grow) * (1 - Math.max(0, u - 0.55) * 0.30);
        const baseW = (42 * (1 - u * 0.28)) * (0.82 + 0.18 * Math.sin(u * 46));
        const baseY = cy + 32;
        const tipY = baseY - height;

        c.save();
        c.globalAlpha = fade;
        if (dark) c.globalCompositeOperation = 'lighter';

        // Outer radiant crimson bloom glow
        const glow = c.createRadialGradient(cx, baseY - height * 0.52, 8, cx, baseY - height * 0.52, 108);
        glow.addColorStop(0, 'rgba(255, 24, 68, 0.56)');
        glow.addColorStop(0.55, 'rgba(255, 20, 62, 0.18)');
        glow.addColorStop(1, 'rgba(255, 20, 62, 0)');
        c.fillStyle = glow;
        c.beginPath(); c.arc(cx, baseY - height * 0.52, 108, 0, Math.PI * 2); c.fill();

        // Razor-tapered crimson-vermilion spear sheath + jagged base energy whiskers
        const drawSpear = (wMul, col) => {
          const hw = baseW * wMul * 0.5;
          c.fillStyle = col;
          c.beginPath();
          c.moveTo(cx, tipY);
          c.quadraticCurveTo(cx + hw * 0.72, baseY - height * 0.42, cx + hw, baseY);
          c.lineTo(cx - hw, baseY);
          c.quadraticCurveTo(cx - hw * 0.72, baseY - height * 0.42, cx, tipY);
          c.closePath();
          c.fill();
        };
        drawSpear(1.48, 'rgba(255, 24, 72, 0.40)');
        drawSpear(1.06, '#ff1848');
        drawSpear(0.62, '#ff7c9c');
        drawSpear(0.36, '#ffffff');

        // Flickering upward crimson plasma whiskers hugging the base of the beam
        c.fillStyle = '#ff2a58';
        for (let s = -1; s <= 1; s += 2) {
          const wx = cx + s * (baseW * 0.42);
          const wh = height * (0.42 + 0.10 * Math.sin(u * 38 + s));
          c.beginPath();
          c.moveTo(wx, baseY);
          c.quadraticCurveTo(wx + s * 10, baseY - wh * 0.5, wx + s * 4, baseY - wh);
          c.quadraticCurveTo(wx + s * 2, baseY - wh * 0.45, wx - s * 4, baseY);
          c.closePath();
          c.fill();
        }

        // Blinding horizontal anamorphic lens flare glint near the spear crest!
        const fy = tipY + height * 0.25;
        const flareW = 104 * fade;
        const flareH = 38 * fade;
        c.fillStyle = 'rgba(255, 110, 148, 0.45)';
        c.beginPath();
        c.moveTo(cx - flareW * 1.15, fy);
        c.quadraticCurveTo(cx, fy - 8, cx + flareW * 1.15, fy);
        c.quadraticCurveTo(cx, fy + 8, cx - flareW * 1.15, fy);
        c.closePath();
        c.fill();

        c.fillStyle = '#ffffff';
        c.beginPath();
        c.moveTo(cx - flareW, fy);
        c.quadraticCurveTo(cx, fy - 4.5, cx + flareW, fy);
        c.quadraticCurveTo(cx, fy + 4.5, cx - flareW, fy);
        c.closePath();
        c.fill();
        c.beginPath();
        c.moveTo(cx, fy - flareH);
        c.quadraticCurveTo(cx + 4, fy, cx, fy + flareH);
        c.quadraticCurveTo(cx - 4, fy, cx, fy - flareH);
        c.closePath();
        c.fill();
        c.restore();
      }

      // Stage 03 · LIVING ANIME GROUND LIGHTNING around Verified pill!
      // Clean, high-contrast negative space: 4 breathing sweeping curved blade-whips + 1–2 delicate outer rim arcs!
      function drawGroundArcs(c, cx, cy, alpha, T, dark, pass = 'back') {
        if (alpha <= 0.02) return;
        const microStep = Math.floor(T / 70); // crisp ~14fps Sakuga anime lightning stepping!
        const polys = [];
        const flares = [];

        if (pass === 'back') {
          // 4 bold uncluttered hero bolts with open negative space
          const slots = [
            // 0: Hero top-right soaring curved blade-whip with hollow plasma split & delicate fork!
            { per: 480, ph:  25, p0: [cx + 76, cy - 10], ctrl: [cx + 150, cy - 22], p1: [cx + 216, cy - 114], jag: 0.22, w: 8.6, forks: 2, split: true  },
            // 1: Hero bottom-left soaring curved blade-whip mirroring top-right!
            { per: 500, ph: 190, p0: [cx - 76, cy + 10], ctrl: [cx - 150, cy + 24], p1: [cx - 216, cy + 112], jag: 0.22, w: 8.4, forks: 2, split: true  },
            // 2: Sweeping orbital crescent blade arcing gracefully over top-left shoulder!
            { per: 420, ph: 110, p0: [cx - 48, cy - 24], ctrl: [cx - 144, cy - 60], p1: [cx - 196, cy - 42],  jag: 0.19, w: 6.4, forks: 1, split: false },
            // 3: Secondary right-upper whip sweeping cleanly off right curve (keeps bottom-right 100% open for 完了!!)
            { per: 440, ph: 270, p0: [cx + 102, cy + 0], ctrl: [cx + 166, cy - 18], p1: [cx + 188, cy - 68],  jag: 0.21, w: 5.8, forks: 1, split: false },
          ];
          for (let i = 0; i < slots.length; i++) {
            const s = slots[i];
            const cyc = Math.floor((T + s.ph) / s.per);
            const u = ((T + s.ph) % s.per) / s.per;
            const seed = (i + 11) * 23.1 + cyc * 9.7;
            const dx1 = (hashRng(seed + 1.1) - 0.5) * 34;
            const dy1 = (hashRng(seed + 2.3) - 0.5) * 30;
            const dcx = (hashRng(seed + 3.7) - 0.5) * 30;
            const dcy = (hashRng(seed + 4.9) - 0.5) * 26;
            emitLivingAnimeBolt(
              polys, flares,
              s.p0,
              [s.ctrl[0] + dcx, s.ctrl[1] + dcy],
              [s.p1[0] + dx1, s.p1[1] + dy1],
              {
                seed, microStep, u,
                depth: 3, jagAmp: s.jag, peakW: s.w,
                forks: s.forks, splitLoop: s.split,
              }
            );
          }
          // 3 crisp crooked floating electric spark shards in open negative space (zero hairball!)
          emitFloatingSpark(polys, cx + 174 + (hashRng(microStep * 4.1) - 0.5) * 24, cy - 36 + (hashRng(microStep * 6.3) - 0.5) * 22, -0.6, 22, 3.0);
          emitFloatingSpark(polys, cx - 172 + (hashRng(microStep * 8.1) - 0.5) * 24, cy + 32 + (hashRng(microStep * 10.3) - 0.5) * 22, 2.4, 21, 2.8);
          emitFloatingSpark(polys, cx - 142 + (hashRng(microStep * 12.1) - 0.5) * 22, cy - 64 + (hashRng(microStep * 14.3) - 0.5) * 18, -2.5, 17, 2.4);
        } else {
          // FRONT PASS: just 2 sleek, delicate rim-hugging orbital arcs cleanly outside the pill bezel!
          const rimSlots = [
            { per: 340, ph:  60, p0: [cx - 72, cy - 29], ctrl: [cx + 2, cy - 58],  p1: [cx + 76, cy - 28],  jag: 0.16, w: 3.0 },
            { per: 310, ph: 195, p0: [cx - 102, cy - 18], ctrl: [cx - 134, cy + 4], p1: [cx - 98, cy + 24],  jag: 0.16, w: 2.8 },
          ];
          for (let i = 0; i < rimSlots.length; i++) {
            const s = rimSlots[i];
            const cyc = Math.floor((T + s.ph) / s.per);
            const u = ((T + s.ph) % s.per) / s.per;
            const seed = (i + 31) * 29.3 + cyc * 11.1;
            emitLivingAnimeBolt(
              polys, flares,
              s.p0,
              [s.ctrl[0] + (hashRng(seed + 1.5) - 0.5) * 14, s.ctrl[1] + (hashRng(seed + 2.7) - 0.5) * 12],
              s.p1,
              {
                seed, microStep, u,
                depth: 2, jagAmp: s.jag, peakW: s.w,
                forks: 0, splitLoop: false,
              }
            );
          }
        }

        renderSakugaPolys(c, polys, flares, {
          coreCol: '#ffffff',
          outlineCol: dark ? '#20f2ff' : '#00b4ea',
          glowCol: dark ? '#00d4ff' : '#18deff',
          outlineW: pass === 'back' ? (dark ? 3.2 : 2.6) : (dark ? 2.2 : 1.9),
        }, dark, alpha);
      }

      // Helper: collect living fractal lightning segments in centered CSS coordinates for WebGL2 HDR SDF shader!
      function ribbonsToGlSegments(ribbons, cx, cy, layer, outSegs) {
        for (const r of ribbons) {
          const pts = r.pts, ws = r.widths;
          for (let i = 0; i < pts.length - 1; i++) {
            if (outSegs.length >= 96) return;
            outSegs.push({
              ax: pts[i][0] - cx,
              ay: pts[i][1] - cy,
              bx: pts[i + 1][0] - cx,
              by: pts[i + 1][1] - cy,
              wA: ws[i] ?? 0,
              wB: ws[i + 1] ?? 0,
              inten: 1.0,
              layer,
            });
          }
        }
      }

      function buildStageGlBolts(cx, cy, T, isHover) {
        const segs = [];
        const glFlares = [];
        const addFlares = (fls) => {
          for (const fl of fls) {
            if (glFlares.length >= 16) break;
            glFlares.push({ x: fl.x - cx, y: fl.y - cy, r: fl.r, inten: 1.0 });
          }
        };

        if (isHover) {
          const microStep = Math.floor(T / 74);
          const ribbons = [], flares = [];
          const slots = [
            { per: 480, ph:  30, p0: [cx + 96, cy + 4],  ctrl: [cx + 128, cy - 68], p1: [cx + 188, cy - 144], jag: 0.22, w: 6.2, forks: 1, split: true  },
            { per: 520, ph: 210, p0: [cx - 88, cy + 58], ctrl: [cx - 148, cy + 42], p1: [cx - 188, cy + 98],  jag: 0.23, w: 5.8, forks: 1, split: false },
            { per: 430, ph: 115, p0: [cx - 110, cy + 32], ctrl: [cx - 160, cy - 28], p1: [cx - 102, cy - 110], jag: 0.21, w: 4.8, forks: 1, split: false },
            { per: 450, ph: 300, p0: [cx + 62, cy + 74], ctrl: [cx + 144, cy + 74], p1: [cx + 168, cy + 16],  jag: 0.22, w: 4.6, forks: 1, split: false },
          ];
          for (let i = 0; i < slots.length; i++) {
            const s = slots[i];
            const cyc = Math.floor((T + s.ph) / s.per);
            const u = ((T + s.ph) % s.per) / s.per;
            const seed = (i + 1) * 19.7 + cyc * 7.3;
            emitLivingAnimeBolt(
              ribbons, flares,
              s.p0,
              [s.ctrl[0] + (hashRng(seed + 3.7) - 0.5) * 28, s.ctrl[1] + (hashRng(seed + 4.9) - 0.5) * 28],
              [s.p1[0] + (hashRng(seed + 1.1) - 0.5) * 32, s.p1[1] + (hashRng(seed + 2.3) - 0.5) * 32],
              { seed, microStep, u, depth: 3, jagAmp: s.jag, peakW: s.w, forks: s.forks, splitLoop: s.split }
            );
          }
          emitFloatingSpark(ribbons, cx + 158 + (hashRng(microStep * 3.1) - 0.5) * 22, cy - 64 + (hashRng(microStep * 5.3) - 0.5) * 18, -0.7, 20, 2.4);
          emitFloatingSpark(ribbons, cx - 156 + (hashRng(microStep * 7.1) - 0.5) * 20, cy + 14 + (hashRng(microStep * 9.3) - 0.5) * 22,  2.2, 18, 2.2);
          ribbonsToGlSegments(ribbons, cx, cy, 0, segs);
          addFlares(flares);
        } else {
          const microStep = Math.floor(T / 70);
          const backR = [], backF = [];
          const slots = [
            { per: 480, ph:  25, p0: [cx + 76, cy - 10], ctrl: [cx + 150, cy - 22], p1: [cx + 216, cy - 114], jag: 0.22, w: 6.4, forks: 2, split: true  },
            { per: 500, ph: 190, p0: [cx - 76, cy + 10], ctrl: [cx - 150, cy + 24], p1: [cx - 216, cy + 112], jag: 0.22, w: 6.2, forks: 2, split: true  },
            { per: 420, ph: 110, p0: [cx - 48, cy - 24], ctrl: [cx - 144, cy - 60], p1: [cx - 196, cy - 42],  jag: 0.19, w: 5.0, forks: 1, split: false },
            { per: 440, ph: 270, p0: [cx + 102, cy + 0], ctrl: [cx + 166, cy - 18], p1: [cx + 188, cy - 68],  jag: 0.21, w: 4.6, forks: 1, split: false },
          ];
          for (let i = 0; i < slots.length; i++) {
            const s = slots[i];
            const cyc = Math.floor((T + s.ph) / s.per);
            const u = ((T + s.ph) % s.per) / s.per;
            const seed = (i + 11) * 23.1 + cyc * 9.7;
            emitLivingAnimeBolt(
              backR, backF,
              s.p0,
              [s.ctrl[0] + (hashRng(seed + 3.7) - 0.5) * 30, s.ctrl[1] + (hashRng(seed + 4.9) - 0.5) * 26],
              [s.p1[0] + (hashRng(seed + 1.1) - 0.5) * 34, s.p1[1] + (hashRng(seed + 2.3) - 0.5) * 30],
              { seed, microStep, u, depth: 3, jagAmp: s.jag, peakW: s.w, forks: s.forks, splitLoop: s.split }
            );
          }
          emitFloatingSpark(backR, cx + 174 + (hashRng(microStep * 4.1) - 0.5) * 24, cy - 36 + (hashRng(microStep * 6.3) - 0.5) * 22, -0.6, 20, 2.4);
          emitFloatingSpark(backR, cx - 172 + (hashRng(microStep * 8.1) - 0.5) * 24, cy + 32 + (hashRng(microStep * 10.3) - 0.5) * 22, 2.4, 19, 2.2);
          ribbonsToGlSegments(backR, cx, cy, 0, segs);
          addFlares(backF);

          const frontR = [], frontF = [];
          const rimSlots = [
            { per: 340, ph:  60, p0: [cx - 72, cy - 29], ctrl: [cx + 2, cy - 58],  p1: [cx + 76, cy - 28],  jag: 0.16, w: 2.6 },
            { per: 310, ph: 195, p0: [cx - 102, cy - 18], ctrl: [cx - 134, cy + 4], p1: [cx - 98, cy + 24],  jag: 0.16, w: 2.4 },
          ];
          for (let i = 0; i < rimSlots.length; i++) {
            const s = rimSlots[i];
            const cyc = Math.floor((T + s.ph) / s.per);
            const u = ((T + s.ph) % s.per) / s.per;
            const seed = (i + 31) * 29.3 + cyc * 11.1;
            emitLivingAnimeBolt(
              frontR, frontF,
              s.p0,
              [s.ctrl[0] + (hashRng(seed + 1.5) - 0.5) * 14, s.ctrl[1] + (hashRng(seed + 2.7) - 0.5) * 12],
              s.p1,
              { seed, microStep, u, depth: 2, jagAmp: s.jag, peakW: s.w, forks: 0, splitLoop: false }
            );
          }
          ribbonsToGlSegments(frontR, cx, cy, 1, segs);
          addFlares(frontF);
        }
        return { segs, glFlares };
      }

      // Build razor-straight HDR purple laser segments connecting the 5 pentagon points + inner 5-point pentagram star!
      function appendPentagonLasers(segs, glFlares, lockU) {
        // Phase 1 (0.00 -> 0.48): Perimeter purple lasers race rapidly around V0->V1->V2->V3->V4->V0!
        // Phase 2 (0.34 -> 0.88): All 5 inner pentagram star lasers snap across the center where build-v2.zip dissolves!
        const pulse = 0.88 + 0.18 * Math.sin(lockU * 38);
        const wPerim = (3.4 + lockU * 1.8) * pulse;
        const wStar  = (3.0 + lockU * 2.0) * pulse;

        for (let k = 0; k < 5; k++) {
          const a = PENT_NODES[k];
          const b = PENT_NODES[(k + 1) % 5];
          const pProg = Math.max(0, Math.min(1, (lockU - k * 0.065) / 0.22));
          if (pProg > 0.01 && segs.length < 96) {
            const bx = a.x + (b.x - a.x) * pProg;
            const by = a.y + (b.y - a.y) * pProg;
            segs.push({ ax: a.x, ay: a.y, bx, by, wA: wPerim, wB: wPerim * (0.85 + 0.15 * pProg), inten: 1.22, layer: 2 });
            if (pProg < 0.99 && glFlares.length < 16) {
              glFlares.push({ x: bx, y: by, r: 10, inten: 1.2 });
            }
          }
        }

        for (let k = 0; k < 5; k++) {
          const a = PENT_NODES[k];
          const c = PENT_NODES[(k + 2) % 5];
          const sProg = Math.max(0, Math.min(1, (lockU - 0.34 - k * 0.05) / 0.26));
          if (sProg > 0.01 && segs.length < 96) {
            const cx2 = a.x + (c.x - a.x) * sProg;
            const cy2 = a.y + (c.y - a.y) * sProg;
            segs.push({ ax: a.x, ay: a.y, bx: cx2, by: cy2, wA: wStar, wB: wStar * (0.85 + 0.15 * sProg), inten: 1.30, layer: 2 });
          }
        }

        // Blazing 4-point electric star flares at all 5 pentagon vertices + converging center core!
        for (let k = 0; k < 5; k++) {
          if (glFlares.length < 16) {
            glFlares.push({ x: PENT_NODES[k].x, y: PENT_NODES[k].y, r: 10 + lockU * 6, inten: 1.05 + lockU * 0.45 });
          }
        }
        if (lockU > 0.45 && glFlares.length < 16) {
          const cu = (lockU - 0.45) / 0.55;
          glFlares.push({ x: 0, y: 0, r: 12 + cu * 18, inten: 1.05 + cu * 1.25 });
        }
      }

      // Helper: draw crisp hand-inked 5-point Pentagon Arcane Glyph Medallions on fxFront!
      function drawPentagonGlyphs(c, cx, cy, T, dark, lockU, impactU) {
        // Hidden cleanly during Stage 03 Verified
        if (mode === 'verified' && verifyAlpha > 0.6) return;
        const tSec = T * 0.001;
        const showStandby = (mode === 'rest' || mode === 'hover' || mode === 'lock');
        const blastFade = impactU >= 0 ? Math.max(0, 1 - impactU * 5.2) : 0;
        const globalVis = showStandby ? 1 : blastFade;
        if (globalVis <= 0.02) return;

        c.save();
        for (let k = 0; k < 5; k++) {
          const nd = PENT_NODES[k];
          const lit = Math.max(glyphAlphas[k], lockU >= 0 ? 1 : 0, blastFade);
          const alpha = (0.26 + 0.74 * lit) * globalVis;
          const sc = 0.88 + 0.18 * lit + (lockU >= 0 ? Math.sin(lockU * 28 + k) * 0.05 : 0);
          const px = cx + nd.x;
          const py = cy + nd.y;
          const rotDir = k % 2 === 0 ? 1 : -1;

          c.save();
          c.translate(px, py);
          c.scale(sc, sc);
          c.globalAlpha = alpha;

          // Dark backing disc so rune pops cleanly over flames & Warm Paper!
          c.fillStyle = dark
            ? (lit > 0.15 ? 'rgba(26, 12, 48, 0.86)' : 'rgba(18, 16, 36, 0.55)')
            : (lit > 0.15 ? 'rgba(22, 12, 40, 0.90)' : 'rgba(28, 22, 48, 0.12)');
          c.beginPath();
          c.arc(0, 0, 19.5, 0, Math.PI * 2);
          c.fill();

          // Rotating segmented outer arcane rune ring
          const elG = getElement();
          c.save();
          c.rotate(tSec * (0.9 + lit * 1.9) * rotDir + k * 0.8);
          c.strokeStyle = lit > 0.15
            ? (dark ? elG.hex.light : elG.hex.pri)
            : (dark ? elG.crystal.lineD : elG.crystal.lineL);
          c.lineWidth = lit > 0.15 ? 2.2 : 1.5;
          for (let s = 0; s < 4; s++) {
            const a0 = s * (Math.PI * 0.5) + 0.14;
            const a1 = a0 + Math.PI * 0.34;
            c.beginPath();
            c.arc(0, 0, 21.5, a0, a1);
            c.stroke();
          }
          // 4 crisp cardinal arcane tick needles
          for (let s = 0; s < 4; s++) {
            const a = s * (Math.PI * 0.5);
            c.beginPath();
            c.moveTo(Math.cos(a) * 18.5, Math.sin(a) * 18.5);
            c.lineTo(Math.cos(a) * 25.0, Math.sin(a) * 25.0);
            c.stroke();
          }
          c.restore();

          // Counter-rotating inner geometric diamond sigil
          c.save();
          c.rotate(-tSec * (0.7 + lit * 1.3) * rotDir + Math.PI * 0.25);
          c.strokeStyle = lit > 0.15 ? '#ffffff' : (dark ? elG.crystal.innerD : elG.crystal.innerL);
          c.lineWidth = lit > 0.15 ? 1.5 : 1.1;
          c.strokeRect(-11.5, -11.5, 23, 23);
          c.restore();

          // Crisp centered arcane kanji glyph (封 雷 焔 虚 陣)
          c.font = `900 17px 'Noto Sans CJK JP Black', 'Noto Sans CJK JP', 'Noto Sans JP', sans-serif`;
          c.textAlign = 'center';
          c.textBaseline = 'middle';
          if (lit > 0.15) {
            c.shadowColor = elG.hex.pri;
            c.shadowBlur = dark ? 14 : 6;
            c.fillStyle = '#ffffff';
          } else {
            c.fillStyle = dark ? elG.crystal.runeD : elG.crystal.runeL;
          }
          c.fillText(nd.kanji, 0, 1);
          c.restore();
        }
        c.restore();
      }

      // Helper: draw crisp hand-inked Concept 1 · Arcane Alchemy Forge (engraved rune rings + orbiting ellipses + 8-facet amethyst crystal!)
      const ALCHEMY_GLYPHS = ['封', '錬', '陣', '焔', '虚', '晶', '転', '印', '環', '結', '浄', '輝', '魔', '術', '核', '紋'];
      function drawAlchemyForge(c, cx, cy, T, dark, impactU) {
        if (impactU < 0 || impactU >= 1) return;
        const tSec = T * 0.001;
        const openE = 1 - Math.pow(1 - Math.min(1, impactU / 0.24), 3);
        const closeE = impactU > 0.72 ? Math.max(0, 1 - (impactU - 0.72) / 0.28) : 1;
        const fScale = (0.42 + 0.61 * openE) * (0.62 + 0.38 * closeE);
        const fAlpha = Math.min(1, impactU / 0.06) * Math.min(1, (1 - impactU) / 0.18);
        if (fAlpha <= 0.01) return;

        c.save();
        c.translate(cx, cy);
        c.scale(fScale, fScale);
        c.globalAlpha = fAlpha;

        // 1. Engraved concentric outer alchemy rune band (R=84..102) with slowly rotating arcane glyphs!
        const crR = getElement().crystal;
        c.save();
        c.rotate(tSec * 0.36);
        c.strokeStyle = dark ? crR.runeD : 'rgba(255, 250, 255, 0.88)';
        c.lineWidth = 1.4;
        c.beginPath(); c.arc(0, 0, 102, 0, Math.PI * 2); c.stroke();
        c.beginPath(); c.arc(0, 0, 84, 0, Math.PI * 2); c.stroke();
        // Subtle outer tick segments
        c.strokeStyle = dark ? crR.lineD : 'rgba(255, 240, 255, 0.65)';
        c.lineWidth = 1.1;
        for (let k = 0; k < 32; k++) {
          const a = (k / 32) * Math.PI * 2;
          const r0 = k % 2 === 0 ? 102 : 103.5;
          const r1 = k % 2 === 0 ? 108 : 106;
          c.beginPath();
          c.moveTo(Math.cos(a) * r0, Math.sin(a) * r0);
          c.lineTo(Math.cos(a) * r1, Math.sin(a) * r1);
          c.stroke();
        }
        // 16 tiny crisp arcane runes orbiting inside the concentric magic band!
        c.font = `800 9.5px 'Noto Sans CJK JP', 'Noto Sans JP', sans-serif`;
        c.textAlign = 'center';
        c.textBaseline = 'middle';
        c.fillStyle = dark ? crR.runeD : 'rgba(255, 252, 255, 0.94)';
        for (let k = 0; k < ALCHEMY_GLYPHS.length; k++) {
          const a = (k / ALCHEMY_GLYPHS.length) * Math.PI * 2;
          c.save();
          c.rotate(a + Math.PI * 0.5);
          c.translate(0, -93);
          c.fillText(ALCHEMY_GLYPHS[k], 0, 0);
          c.restore();
        }
        c.restore();

        // 2. Three delicate counter-rotating luminous elliptical alchemy orbits intersecting around the crystal!
        c.save();
        c.rotate(-tSec * 0.58);
        c.strokeStyle = dark ? crR.runeD : 'rgba(255, 248, 255, 0.88)';
        c.lineWidth = 1.35;
        for (let k = 0; k < 3; k++) {
          c.save();
          c.rotate((k * Math.PI) / 3);
          c.beginPath();
          c.ellipse(0, 0, 74, 52, 0, 0, Math.PI * 2);
          c.stroke();
          c.restore();
        }
        c.restore();

        // 3. Central 8-Facet Refracted Crystal Relic is now rendered live by WebGL2 MRT HDR
        //    Delaunay Prismatic Crystal Shader (sakuga-gl.js Pass 5) with 4-level Kawase Bloom!
        //    (Fallback to Canvas2D crystal ONLY if WebGL2 context is unavailable.)
        if (!glVfx.ok) {
          const crysPop = Math.min(1, Math.max(0, (impactU - 0.05) / 0.22));
          const crysEase = crysPop < 1 ? (1 - Math.pow(1 - crysPop, 3) + Math.sin(crysPop * Math.PI) * 0.14) : 1;
          const crysFold = impactU > 0.78 ? Math.max(0.25, 1 - (impactU - 0.78) / 0.22) : 1;
          const cSc = crysEase * crysFold;
          const hoverY = Math.sin(tSec * 5.2) * 3.4;

          if (cSc > 0.04) {
            c.save();
            c.translate(0, hoverY);
            c.scale(cSc, cSc);
            const cr = getElement().crystal;
            c.beginPath();
            c.moveTo(0, -47); c.lineTo(25, -15); c.lineTo(20, 18); c.lineTo(0, 47); c.lineTo(-20, 18); c.lineTo(-25, -15);
            c.closePath();
            c.fillStyle = dark ? cr.f1D : cr.f1L;
            c.fill();
            c.strokeStyle = dark ? '#ffffff' : '#18082e';
            c.lineWidth = 2;
            c.stroke();
            c.restore();
          }
        }
        c.restore();
      }

      // Helper: draw calm rotating hairline concentric element rune circles BEHIND the Verified Relic pill (fxBack z:2)!
      function drawVerifiedRuneCircles(c, cx, cy, T, dark, alpha) {
        if (alpha <= 0.02) return;
        const tSec = T * 0.001;
        const sc = 0.86 + 0.14 * Math.min(1, alpha * 1.15);
        const cr = getElement().crystal;
        c.save();
        c.translate(cx, cy);
        c.scale(sc, sc);
        c.globalAlpha = alpha;

        // 1. Twin outer concentric hairline rune rings rotating slowly clockwise (R=94..108)
        c.save();
        c.rotate(tSec * 0.14);
        c.strokeStyle = dark ? cr.lineD : cr.lineL;
        c.lineWidth = 1.25;
        c.beginPath(); c.arc(0, 0, 108, 0, Math.PI * 2); c.stroke();
        c.beginPath(); c.arc(0, 0, 92, 0, Math.PI * 2); c.stroke();

        c.font = `700 8.5px 'Noto Sans CJK JP', 'Noto Sans JP', sans-serif`;
        c.textAlign = 'center';
        c.textBaseline = 'middle';
        c.fillStyle = dark ? cr.runeD : cr.runeL;
        for (let k = 0; k < ALCHEMY_GLYPHS.length; k++) {
          const a = (k / ALCHEMY_GLYPHS.length) * Math.PI * 2;
          c.save();
          c.rotate(a + Math.PI * 0.5);
          c.translate(0, -100);
          c.fillText(ALCHEMY_GLYPHS[k], 0, 0);
          c.restore();
        }
        c.restore();

        // 2. Inner delicate counter-rotating hairline circles & fine ticks (R=72 & R=82)
        c.save();
        c.rotate(-tSec * 0.19);
        c.strokeStyle = dark ? cr.innerD : cr.innerL;
        c.lineWidth = 1.0;
        c.beginPath(); c.arc(0, 0, 82, 0, Math.PI * 2); c.stroke();
        c.setLineDash([4, 6]);
        c.beginPath(); c.arc(0, 0, 72, 0, Math.PI * 2); c.stroke();
        c.setLineDash([]);
        // 6 cardinal tiny diamond nodes on the outer ring
        c.fillStyle = dark ? cr.nodeD : cr.nodeL;
        for (let k = 0; k < 6; k++) {
          const a = (k / 6) * Math.PI * 2;
          const dx = Math.cos(a) * 108;
          const dy = Math.sin(a) * 108;
          c.save();
          c.translate(dx, dy);
          c.rotate(a + Math.PI * 0.25);
          c.fillRect(-2.4, -2.4, 4.8, 4.8);
          c.restore();
        }
        c.restore();

        c.restore();
      }

      function applyFileTransform() {
        fileChip.style.setProperty('--fx', `${fPos.x.toFixed(1)}px`);
        fileChip.style.setProperty('--fy', `${fPos.y.toFixed(1)}px`);
        fileChip.style.setProperty('--frot', `${fPos.rot.toFixed(1)}deg`);
        fileChip.style.setProperty('--fsc', fPos.sc.toFixed(3));
      }

      // Persistent BACK layer: updates drag kinematics, pentagon glyph cascade & drives WebGL2 HDR SakugaDropGL!
      fxBack.addPersistent((c, T, dark) => {
        const tSec = T * 0.001;
        const [cx, cy] = centerOf();

        // Update animated demo drag trajectory when active
        if (demoDragStart >= 0) {
          const du = Math.min(1, (T - demoDragStart) / demoDragDur);
          // Smooth ease-in-out cubic curved arc from REST_POS (-146, -116) into center (0, -4)!
          const ease = du < 0.5 ? 4 * du * du * du : 1 - Math.pow(-2 * du + 2, 3) / 2;
          const arcLift = Math.sin(du * Math.PI) * -28;
          fPos.x = REST_POS.x + (0 - REST_POS.x) * ease;
          fPos.y = REST_POS.y + (-4 - REST_POS.y) * ease + arcLift;
          fPos.rot = REST_POS.rot + (5 - REST_POS.rot) * ease;
          fPos.sc = 1 + Math.sin(du * Math.PI) * 0.06;
          applyFileTransform();
          if (demoCursor) {
            demoCursor.style.setProperty('--cx', `${(fPos.x + 12).toFixed(1)}px`);
            demoCursor.style.setProperty('--cy', `${(fPos.y + 18).toFixed(1)}px`);
          }
          if (du >= 1) demoDragStart = -1;
        } else if (!isUserDragging && mode === 'rest') {
          // Smooth spring back to launch perch + subtle inviting float
          const bob = Math.sin(tSec * 2.8) * 3.2;
          fPos.x += (fTarget.x - fPos.x) * 0.18;
          fPos.y += ((fTarget.y + bob) - fPos.y) * 0.18;
          fPos.rot += (fTarget.rot - fPos.rot) * 0.18;
          fPos.sc += (1 - fPos.sc) * 0.18;
          applyFileTransform();
        } else if (!isUserDragging && mode === 'hover') {
          // Hovering gently over dropbox center
          const bob = Math.sin(tSec * 4.2) * 4.0;
          fPos.x += (0 - fPos.x) * 0.18;
          fPos.y += ((-6 + bob) - fPos.y) * 0.18;
          fPos.rot += (5 - fPos.rot) * 0.18;
          fPos.sc += (1.03 - fPos.sc) * 0.18;
          applyFileTransform();
          if (demoCursor && demoCursor.classList.contains('show')) {
            demoCursor.style.setProperty('--cx', `${(fPos.x + 12).toFixed(1)}px`);
            demoCursor.style.setProperty('--cy', `${(fPos.y + 18).toFixed(1)}px`);
          }
        }

        // Phase 2A: Purple Laser Lock & File Dissolve progression!
        let lockU = -1;
        if (lockStart >= 0) {
          lockU = Math.min(1, (T - lockStart) / lockDur);
          // Tremble, glow incandescent violet & dissolve smoothly into burning purple ash/embers!
          const trem = (1 - lockU) * 3.8;
          fPos.x = Math.sin(T * 0.09) * trem;
          fPos.y = -2 + Math.cos(T * 0.11) * trem - lockU * 14;
          fPos.rot = Math.sin(T * 0.07) * 5 * (1 - lockU);
          fPos.sc = Math.max(0.35, 1.04 - lockU * 0.62);
          applyFileTransform();
          const op = Math.max(0, 1 - Math.pow(Math.max(0, (lockU - 0.22) / 0.72), 1.4));
          fileChip.style.opacity = op.toFixed(3);
          fileChip.style.filter = `brightness(${(1.2 + lockU * 1.8).toFixed(2)}) blur(${(lockU * 2.2).toFixed(1)}px)`;
        }

        // Sequential 5-glyph pentagon cascade ignition when hovering / locking!
        const hoverElapsed = hoverStart >= 0 ? (T - hoverStart) * 0.001 : 0;
        for (let k = 0; k < 5; k++) {
          let targetG = 0;
          if (mode === 'lock') {
            targetG = 1;
          } else if (mode === 'hover') {
            targetG = hoverElapsed >= PENT_NODES[k].delay ? 1 : 0;
            if (targetG > 0.5 && !glyphPopped[k]) {
              glyphPopped[k] = true;
              fxFront.ring(cx + PENT_NODES[k].x, cy + PENT_NODES[k].y, {
                r0: 10, r1: 36, dur: 260, color: '#f0b8ff', outerColor: '#9c28ff', width: 3.4,
              });
            }
          }
          glyphAlphas[k] += (targetG - glyphAlphas[k]) * (targetG > glyphAlphas[k] ? 0.26 : 0.16);
        }

        hoverAlpha += ((mode === 'hover' ? 1 : 0) - hoverAlpha) * 0.16;
        verifyAlpha += ((mode === 'verified' ? 1 : 0) - verifyAlpha) * 0.14;

        let impactU = -1;
        if (impactStart >= 0) {
          impactU = (T - impactStart) / impactDur;
          if (impactU >= 1) {
            impactStart = -1;
            impactU = -1;
          }
        }

        // Concept 1 · Verified Relic: calm rotating hairline concentric violet rune circles BEHIND the obsidian pill (fxBack z:2)!
        if (verifyAlpha > 0.02) {
          drawVerifiedRuneCircles(c, cx, cy, T, dark, verifyAlpha);
        }

        if (glVfx.ok) {
          const el = getElement();
          const useHoverBolts = (hoverAlpha > 0.02 && verifyAlpha < 0.5) || lockU >= 0;
          let segs = [], glFlares = [];
          const boltColors = dark
            ? { core: el.hot, out: el.sec, glow: el.pri }
            : { core: [1.0, 1.0, 1.0], out: el.pri, glow: el.sec };
          if (useHoverBolts) {
            ({ segs, glFlares } = buildStageGlBolts(cx, cy, T, true));
            if (lockU >= 0) appendPentagonLasers(segs, glFlares, lockU);
          }
          pointerState.dropMouse[0] += (pointerState.dropTarget[0] - pointerState.dropMouse[0]) * 0.14;
          pointerState.dropMouse[1] += (pointerState.dropTarget[1] - pointerState.dropMouse[1]) * 0.14;
          glVfx.render({
            timeSec: tSec,
            dark,
            hoverA: hoverAlpha,
            lockU,
            impactU,
            verifyA: verifyAlpha,
            glyphs: glyphAlphas,
            segments: segs,
            flares: glFlares,
            boltColors,
            el,
            mouse: pointerState.dropMouse,
          });
        }

        // Stage 02B · Concept 1 Arcane Alchemy Forge engraved rune rings & orbital arcs (rendered in fxBack BEHIND the 3D WebGL2 crystal!)
        if (impactU >= 0 && impactU < 1) {
          drawAlchemyForge(c, cx, cy, T, dark, impactU);
        }
      });

      // Persistent FRONT layer: 5-point Pentagon Glyphs & Stage 01 cubes (crystal shines unobstructed in foreground!)
      fxFront.addPersistent((c, T, dark) => {
        const tSec = T * 0.001;
        const [cx, cy] = centerOf();
        const lockU = lockStart >= 0 ? Math.min(1, (T - lockStart) / lockDur) : -1;
        const impactU = impactStart >= 0 ? (T - impactStart) / impactDur : -1;
        const el = getElement();

        // 1. Crisp hand-inked 5-point Pentagon Arcane Glyph Medallions (封 雷 焔 虚 陣)!
        drawPentagonGlyphs(c, cx, cy, T, dark, lockU, impactU);

        // 2. Stage 01/02A: Levitating 3D Yutapon stone cubes around the hovered dropbox
        const cubeHoverA = Math.max(hoverAlpha, lockU >= 0 ? 1 : 0);
        if (cubeHoverA > 0.03) {
          for (const cb of hoverCubes) {
            const bob = Math.sin(tSec * 3.8 + cb.ph) * 7;
            drawYutaponCube(
              c,
              cx + cb.x,
              cy + cb.y + bob,
              cb.sz,
              cb.rot + Math.sin(tSec * 2.4 + cb.ph) * 0.18,
              el.hex.cubeRim,
              dark,
              cubeHoverA
            );
          }
        }
      });

      function clearSeqTimers() {
        seqTimers.forEach((id) => clearTimeout(id));
        seqTimers = [];
      }
      function clearDemoTimers() {
        demoTimers.forEach((id) => clearTimeout(id));
        demoTimers = [];
      }
      function clearTimers() {
        clearDemoTimers();
        clearSeqTimers();
      }

      function enterHover(fname = 'build-v2.zip') {
        if (mode === 'hover') return;
        clearSeqTimers();
        mode = 'hover';
        hoverStart = performance.now();
        lockStart = -1;
        impactStart = -1;
        for (let k = 0; k < 5; k++) glyphPopped[k] = false;
        setStageHud(1);
        if (fileChipName) fileChipName.textContent = fname;
        zone.classList.remove('hidden', 'locking');
        zone.classList.add('hover');
        fileChip.classList.remove('dissolving', 'gone');
        fileChip.style.opacity = '';
        fileChip.style.filter = '';
        verifiedBtn.classList.remove('show');
        flashHot(cell, 1600);
        sound.dropHover();
        const [cx, cy] = centerOf();
        const elSfx = getElement().sfx;
        setLiveStamp('ゴゴゴッ!', { x: cx - 108, y: cy - 94, palette: elSfx, size: 28, tilt: -11, tremble: 1.8, zIndex: 20 });
        line.textContent = '01 PENTAGON GLYPHS IGNITED — Release inside the dropbox to connect the purple lasers!';
        announce('Pentagon glyphs awakened around dropbox');
      }

      function triggerLaserLock(fname = 'build-v2.zip', fsize = '4.2 MB', autoVerifyDelay = 1650) {
        clearSeqTimers();
        mode = 'lock';
        demoDragStart = -1;
        isUserDragging = false;
        lockStart = performance.now();
        impactStart = -1;
        setStageHud(2);
        if (demoCursor) demoCursor.classList.remove('show');
        if (fileChipName) fileChipName.textContent = fname;
        if (verifiedName) verifiedName.textContent = fname;
        if (verifiedMeta) verifiedMeta.textContent = `· ${fsize}`;
        zone.classList.remove('hover', 'hidden');
        zone.classList.add('locking');
        fileChip.classList.remove('dragging', 'gone');
        fileChip.classList.add('dissolving');
        verifiedBtn.classList.remove('show');
        flashHot(cell, 1800);
        shake(wrap, 5, 320);
        sound.crackle(1.8);
        const [cx, cy] = centerOf();
        const elSfx = getElement().sfx;
        setLiveStamp('連成!!', { x: cx + 92, y: cy - 108, palette: elSfx, size: 29, tilt: -9, tremble: 2.2, zIndex: 20 });
        line.textContent = '02 PENTAGON LASER SEAL — Purple laser lines locking & dissolving file into arcane flame!';
        announce('Pentagon lasers connecting and dissolving file');

        seqTimers.push(setTimeout(() => {
          triggerImpact(fname, fsize, autoVerifyDelay);
        }, lockDur));
      }

      function triggerImpact(fname = 'build-v2.zip', fsize = '4.2 MB', autoVerifyDelay = 1650) {
        clearSeqTimers();
        mode = 'impact';
        lockStart = -1;
        hoverStart = -1;
        setStageHud(2);
        if (verifiedName) verifiedName.textContent = fname;
        if (verifiedMeta) verifiedMeta.textContent = `· ${fsize}`;
        zone.classList.remove('hover', 'locking');
        zone.classList.add('hidden');
        fileChip.classList.remove('dragging', 'dissolving');
        fileChip.classList.add('gone');
        fileChip.style.opacity = '';
        fileChip.style.filter = '';
        verifiedBtn.classList.remove('show');

        impactStart = performance.now();
        flashHot(cell, 1800);
        shake(wrap, 7, 260);
        sound.dropImpact();
        const [cx, cy] = centerOf();
        const elSfx = getElement().sfx;
        setLiveStamp('錬成!!', { x: cx + 104, y: cy - 114, palette: elSfx, size: 34, tilt: -7, tremble: 1.8, zIndex: 20 });
        line.textContent = '02 ALCHEMY FORGE — Lotus spellfire & concentric rune rings transmuting file into an amethyst relic!';
        announce('Alchemy forge transmuting file into amethyst relic');

        if (autoVerifyDelay > 0) {
          seqTimers.push(setTimeout(() => enterVerified(), autoVerifyDelay));
        }
      }

      function enterVerified() {
        clearSeqTimers();
        mode = 'verified';
        lockStart = -1;
        hoverStart = -1;
        setStageHud(3);
        if (demoCursor) demoCursor.classList.remove('show');
        zone.classList.add('hidden');
        zone.classList.remove('hover', 'locking');
        fileChip.classList.remove('dragging', 'dissolving');
        fileChip.classList.add('gone');
        fileChip.style.opacity = '';
        fileChip.style.filter = '';
        verifiedBtn.classList.add('show');
        flashHot(cell, 1100);
        sound.dropVerify();
        const [cx, cy] = centerOf();
        const el = getElement();
        fxFront.ring(cx, cy, { r0: 26, r1: 122, dur: 420, color: el.hex.ring, outerColor: el.hex.ringOut, width: 4.5, aspect: 0.72 });
        setLiveStamp('完了!!', { x: cx + 104, y: cy + 72, palette: el.sfx, size: 30, tilt: -7, tremble: 1.0, zIndex: 20 });
        line.textContent = '03 VERIFIED RELIC — Sealed with amethyst pentagon crest & rotating hairline rune rings. Click pill to re-arm.';
        announce('File transmuted and verified');
      }

      function resetDrop() {
        clearTimers();
        mode = 'rest';
        hoverAlpha = 0;
        hoverStart = -1;
        lockStart = -1;
        impactStart = -1;
        verifyAlpha = 0;
        isUserDragging = false;
        demoDragStart = -1;
        for (let k = 0; k < 5; k++) { glyphAlphas[k] = 0; glyphPopped[k] = false; }
        fPos = { x: REST_POS.x, y: REST_POS.y, rot: REST_POS.rot, sc: 1 };
        fTarget = { x: REST_POS.x, y: REST_POS.y, rot: REST_POS.rot };
        applyFileTransform();
        setLiveStamp(null);
        setStageHud(0);
        if (demoCursor) {
          demoCursor.classList.remove('show');
          demoCursor.style.setProperty('--cx', `${(REST_POS.x + 12).toFixed(1)}px`);
          demoCursor.style.setProperty('--cy', `${(REST_POS.y + 18).toFixed(1)}px`);
        }
        zone.classList.remove('hover', 'locking', 'hidden');
        fileChip.classList.remove('dragging', 'dissolving', 'gone');
        fileChip.style.opacity = '';
        fileChip.style.filter = '';
        verifiedBtn.classList.remove('show');
        line.textContent = 'Grab build-v2.zip and drag it over the dropbox to ignite the pentagon glyphs, then release to cast!';
      }

      function startDemo() {
        resetDrop();
        // 6.10s cinematic spell sequence:
        //  0.00s..0.25s: 00 DRAG FILE (build-v2.zip perched top-left, faint pentagon glyphs visible)
        //  0.25s..0.89s: Demo cursor grabs build-v2.zip and drags smoothly into center of dropbox
        //  0.50s..1.85s: 01 PENTAGON GLYPHS (5 glyphs ignite in cascade as file hovers over dropbox)
        //  1.85s..2.33s: 02 LASER LOCK & DISSOLVE (10 HDR purple lasers connect pentagon + pentagram, file dissolves!)
        //  2.33s..4.00s: 02 PURPLE SPELL BLAST & FLAMES (roaring purple flames, pentagon seal, I Am Atomic violet pillar!)
        //  4.00s..6.10s: 03 VERIFIED (HDR cyan lightning + optical bokeh embers)
        demoTimers.push(setTimeout(() => {
          if (demoCursor) demoCursor.classList.add('show');
          fileChip.classList.add('dragging');
          demoDragStart = performance.now();
        }, 250));
        demoTimers.push(setTimeout(() => {
          enterHover('build-v2.zip');
        }, 500));
        demoTimers.push(setTimeout(() => {
          triggerLaserLock('build-v2.zip', '4.2 MB', 1670);
        }, 1850));
      }

      // --- Real Pointer / Touch Drag-and-Drop on the tactile build-v2.zip card! ---
      function isOverDropzone(fx, fy) {
        return Math.abs(fx) < 136 && Math.abs(fy) < 96;
      }

      fileChip.addEventListener('pointerdown', (e) => {
        if (mode === 'lock' || mode === 'impact' || mode === 'verified') return;
        e.preventDefault();
        clearDemoTimers();
        demoDragStart = -1;
        if (demoCursor) demoCursor.classList.remove('show');
        isUserDragging = true;
        fileChip.classList.add('dragging');
        try { fileChip.setPointerCapture(e.pointerId); } catch {}
        const rect = stageBox.getBoundingClientRect();
        const scaleX = rect.width / (stageBox.offsetWidth || 260);
        dragStartPtr = { x: e.clientX, y: e.clientY, fx: fPos.x, fy: fPos.y, scale: scaleX || 1 };
      });

      fileChip.addEventListener('pointermove', (e) => {
        if (!isUserDragging) return;
        const sc = dragStartPtr.scale || 1;
        const nx = dragStartPtr.fx + (e.clientX - dragStartPtr.x) / sc;
        const ny = dragStartPtr.fy + (e.clientY - dragStartPtr.y) / sc;
        const vx = nx - fPos.x;
        fPos.x = Math.max(-240, Math.min(240, nx));
        fPos.y = Math.max(-190, Math.min(180, ny));
        fPos.rot = Math.max(-20, Math.min(20, vx * 1.4));
        fPos.sc = 1.06;
        applyFileTransform();

        if (isOverDropzone(fPos.x, fPos.y)) {
          if (mode !== 'hover') enterHover('build-v2.zip');
        } else if (mode === 'hover') {
          mode = 'rest';
          hoverStart = -1;
          setStageHud(0);
          setLiveStamp(null);
          zone.classList.remove('hover');
          for (let k = 0; k < 5; k++) glyphPopped[k] = false;
          line.textContent = 'Drag build-v2.zip back over the dropbox to light up the pentagon glyphs!';
        }
      });

      const endPointerDrag = (e) => {
        if (!isUserDragging) return;
        isUserDragging = false;
        fileChip.classList.remove('dragging');
        try { fileChip.releasePointerCapture(e.pointerId); } catch {}
        if (isOverDropzone(fPos.x, fPos.y)) {
          triggerLaserLock('build-v2.zip', '4.2 MB', 1650);
        } else {
          mode = 'rest';
          hoverStart = -1;
          setStageHud(0);
          setLiveStamp(null);
          zone.classList.remove('hover');
          fTarget = { x: REST_POS.x, y: REST_POS.y, rot: REST_POS.rot };
        }
      };
      fileChip.addEventListener('pointerup', endPointerDrag);
      fileChip.addEventListener('pointercancel', endPointerDrag);

      // Native OS File Drag & Drop support too!
      zone.addEventListener('dragenter', (e) => {
        e.preventDefault();
        clearDemoTimers();
        if (mode === 'rest') {
          fPos = { x: 0, y: -6, rot: 5, sc: 1.03 };
          applyFileTransform();
          enterHover('upload.zip');
        }
      });
      zone.addEventListener('dragover',  (e) => { e.preventDefault(); });
      zone.addEventListener('dragleave', (e) => { if (!zone.contains(e.relatedTarget) && mode === 'hover') resetDrop(); });

      function readDroppedEntry(entry, prefix = '') {
        if (!entry) return Promise.resolve([]);
        if (entry.isFile) {
          return new Promise((resolve) => {
            entry.file((f) => {
              const rel = prefix ? `${prefix}/${f.name}` : f.name;
              try { Object.defineProperty(f, '_relativePath', { value: rel, configurable: true }); } catch { f._relativePath = rel; }
              resolve([f]);
            }, () => resolve([]));
          });
        }
        if (entry.isDirectory) {
          return new Promise((resolve) => {
            const reader = entry.createReader();
            const children = [];
            const nextBatch = () => {
              reader.readEntries((batch) => {
                if (!batch.length) {
                  const subPrefix = prefix ? `${prefix}/${entry.name}` : entry.name;
                  Promise.all(children.map((ch) => readDroppedEntry(ch, subPrefix))).then((res) => resolve(res.flat()));
                  return;
                }
                children.push(...batch);
                nextBatch();
              }, () => resolve([]));
            };
            nextBatch();
          });
        }
        return Promise.resolve([]);
      }

      async function collectDroppedFiles(dt) {
        if (!dt) return [];
        const items = Array.from(dt.items || []);
        const entries = items
          .map((it) => (typeof it.webkitGetAsEntry === 'function' ? it.webkitGetAsEntry() : null))
          .filter(Boolean);
        if (entries.length) {
          const collected = (await Promise.all(entries.map((en) => readDroppedEntry(en, '')))).flat();
          if (collected.length) return collected;
        }
        return Array.from(dt.files || []);
      }

      zone.addEventListener('drop', async (e) => {
        e.preventDefault();
        clearDemoTimers();
        if (ctx.host.hasAttribute('disabled')) { resetDrop(); return; }
        const files = await collectDroppedFiles(e.dataTransfer);
        if (!files.length) { resetDrop(); return; }
        takeFiles(files);
      });

      // a real file input behind the zone: click picks files, and every drop or pick is handed to the page
      const picker = Object.assign(document.createElement('input'), { type: 'file', hidden: true, tabIndex: -1 });
      stage.append(picker);
      const syncPicker = () => { picker.multiple = ctx.host.hasAttribute('multiple'); picker.accept = ctx.host.getAttribute('accept') || ''; };
      syncPicker();
      picker.addEventListener('change', () => { takeFiles(picker.files); picker.value = ''; });
      function takeFiles(files) {
        const f = files?.[0];
        const name = f ? f.name : 'build-v2.zip';
        const sz = f ? `${Math.max(0.1, f.size / 1e6).toFixed(1)} MB` : '4.2 MB';
        triggerLaserLock(name, sz, 1650);
        if (files?.length) {
          ctx.host.files = files;
          ctx.host.dispatchEvent(new CustomEvent('aura-files', { detail: files, bubbles: true, composed: true }));
        }
      }

      // One-click fallback on dropbox (runs full smooth drag -> glyphs -> purple laser lock -> blast!)
      zone.addEventListener('click', () => {
        clearDemoTimers();
        if (ctx.host.hasAttribute('disabled')) return;
        if (!ctx.host.hasAttribute('demo')) { if (mode === 'rest') { syncPicker(); picker.click(); } return; }
        if (mode === 'rest') startDemo();
        else if (mode === 'hover') triggerLaserLock('build-v2.zip', '4.2 MB', 1650);
      });
      zone.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); zone.click(); }
      });
      fileChip.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); startDemo(); }
      });
      verifiedBtn.addEventListener('click', resetDrop);

      stage.querySelectorAll('.drop-chips .chip[data-dz]').forEach((ch) => {
        ch.addEventListener('click', () => {
          const m = ch.dataset.dz;
          clearDemoTimers();
          if (m === 'demo') startDemo();
          else if (m === 'hover') {
            fPos = { x: 0, y: -6, rot: 5, sc: 1.03 };
            applyFileTransform();
            enterHover('build-v2.zip');
          }
          else if (m === 'lock' || m === 'impact') triggerLaserLock('build-v2.zip', '4.2 MB', 1650);
          else if (m === 'verified') { resetDrop(); enterVerified(); }
          else if (m === 'reset') resetDrop();
        });
      });

      resetDrop();

      api.dropzone = {
        demo: startDemo,
        hover: enterHover,
        lock: triggerLaserLock,
        impact: triggerImpact,
        verify: enterVerified,
        reset: resetDrop,
      };
    })();
  }

  // <aura-dropzone label="Drop a file" accept=".zip" multiple>  ·  .files  ·  aura-files event with the FileList
  bridge({ root }) {
    if (this.getAttribute('label')) { root.querySelector('.dz-lbl').textContent = this.getAttribute('label'); root.querySelector('.drop-zone').setAttribute('aria-label', this.getAttribute('label')); }
    this.files = null;
  }
}

define('aura-dropzone', AuraDropzone);

return AuraDropzone;
})();

// --- controls/copy.js ---
const AuraCopy = (() => {
// <aura-copy>: generated from the Aura Clash showcase, then edited by hand. See copy/README.md.


const markup = `
<div class="stage" id="s-copy">
  <div class="copy-wrap">
    <div class="copy-stage">
      <div class="copy-bar" data-text="gh repo clone finktheartist/aura-clash-ui">
        <code class="copy-code"><span class="cc-cmd">gh</span> <span class="cc-pkg">repo</span> <span class="cc-arg">clone finktheartist/aura-clash-ui</span></code>
        <button class="copy-btn" type="button" aria-label="Copy gh repo clone finktheartist/aura-clash-ui">
          <span class="cb-chk" aria-hidden="true">✓</span>
          <span class="cb-lbl">COPY</span>
        </button>
      </div>
      <svg class="copy-cursor" viewBox="0 0 28 28" aria-hidden="true">
        <path d="M5 3 L5 21 L10.2 16.2 L14 24 L16.8 22.6 L13.1 15 L19.8 15 Z" fill="#ffffff" stroke="#160d28" stroke-width="2" stroke-linejoin="round"/>
      </svg>
    </div>
    <div class="copy-chips" aria-label="Jump to thunderclap copy bar stage">
      <button class="chip" type="button" data-cp="demo">Replay Flash</button>
      <button class="chip" type="button" data-cp="stance">01 Stance</button>
      <button class="chip" type="button" data-cp="cleave">02 Flash-Cleave</button>
      <button class="chip" type="button" data-cp="copied">03 Copied</button>
      <button class="chip" type="button" data-cp="reset">Reset</button>
    </div>
  </div>
</div>
<p class="line" id="l-copy">Hover COPY to enter Thunderclap Stance, then click to cleave and copy it!</p>
`;

class AuraCopy extends AuraElement {
  static key = 'copy';
  static markup = markup;

  setup(ctx) {
    const { document, soloKey, state, ELEMENTS, getElement, elStyleIdx, sound, spawnSfx, mountLiveSfx, layoutCallbacks, api, makeAura, makeFx, shake, flashHot, rgbRecoil, announce } = ctx;
    (() => {
      const stage = document.getElementById('s-copy');
      if (!stage) return;
      const cell = stage.closest('.cell');
      const wrap = stage.querySelector('.copy-wrap');
      const stageBox = wrap.querySelector('.copy-stage');
      const bar = stageBox.querySelector('.copy-bar');
      const btn = stageBox.querySelector('.copy-btn');
      const btnLbl = btn.querySelector('.cb-lbl');
      const demoCursor = stageBox.querySelector('.copy-cursor');
      const line = document.getElementById('l-copy');

      const glVfx = new ThunderCopyGL(stageBox, { z: 9, bleedX: 240, bleedY: 200 });
      const fxFront = makeFx(stageBox, { z: 11, bleed: 240 });
      if (glVfx.ok) layoutCallbacks.push(() => glVfx.resize());

      let mode = 'rest'; // 'rest' | 'stance' | 'cleave' | 'copied'
      let stanceAlpha = 0;
      let cleaveStart = -1;
      const cleaveDur = 1420;
      let copiedAlpha = 0;
      let liveStamps = [];
      let demoTimers = [];
      let seqTimers = [];
      let demoCursorStart = -1;
      const demoCursorDur = 360;

      function setStageHud(st) {
        if (soloKey !== 'copy') return;
        const steps = document.getElementById('x-steps');
        if (!steps) return;
        steps.querySelectorAll('span').forEach((s) => s.classList.toggle('on', Number(s.dataset.st) === st));
      }

      function clearLiveStamps() {
        for (const s of liveStamps) s.remove();
        liveStamps = [];
      }
      function pushLiveStamp(text, opts) {
        liveStamps.push(mountLiveSfx(stageBox, text, opts));
      }

      function centerOf() {
        return [stageBox.clientWidth * 0.5, stageBox.clientHeight * 0.5];
      }

      // Deterministic PRNG for crisp sakuga lightning variation
      function mkRng(seed) {
        let s = (seed | 0) ^ 0x9e3779b9;
        return () => {
          s = (s + 0x6d2b79f5) | 0;
          let t = Math.imul(s ^ (s >>> 15), 1 | s);
          t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
          return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
        };
      }

      // Recursive curved unequal-segment fractal arc (matches anime reference study — zero uniform zigzags!)
      function subdivideCurvedBolt(x0, y0, x1, y1, bow, jag, depth, rng) {
        const mx = (x0 + x1) * 0.5;
        const my = (y0 + y1) * 0.5;
        const dx = x1 - x0, dy = y1 - y0;
        const len = Math.hypot(dx, dy) || 1;
        const nx = -dy / len, ny = dx / len;
        const cpx = mx + nx * bow, cpy = my + ny * bow;
        let pts = [[x0, y0], [cpx, cpy], [x1, y1]];
        for (let d = 0; d < depth; d++) {
          const next = [pts[0]];
          const amp = jag * Math.pow(0.56, d);
          for (let i = 0; i < pts.length - 1; i++) {
            const a = pts[i], b = pts[i + 1];
            const tSplit = 0.32 + rng() * 0.36; // unequal split ratios!
            const sx = a[0] + (b[0] - a[0]) * tSplit;
            const sy = a[1] + (b[1] - a[1]) * tSplit;
            const sdx = b[0] - a[0], sdy = b[1] - a[1];
            const sl = Math.hypot(sdx, sdy) || 1;
            const snx = -sdy / sl, sny = sdx / sl;
            const off = (rng() - 0.5) * 2 * sl * amp;
            next.push([sx + snx * off, sy + sny * off]);
            next.push(b);
          }
          pts = next;
        }
        return pts;
      }

      function pushPolyline(segs, pts, w0, w1, inten, layer) {
        const n = pts.length - 1;
        for (let i = 0; i < n; i++) {
          if (segs.length >= 96) return;
          const u0 = i / n, u1 = (i + 1) / n;
          segs.push({
            ax: pts[i][0], ay: pts[i][1],
            bx: pts[i + 1][0], by: pts[i + 1][1],
            wA: w0 + (w1 - w0) * u0,
            wB: w0 + (w1 - w0) * u1,
            inten,
            layer,
          });
        }
      }

      // Build Stage 01 · ground-arc grounding cyan-turquoise + secondary gold bolts into the floor ring!
      function buildStanceBolts(T) {
        const segs = [];
        const flares = [];
        const beat = Math.floor(T / 86); // crisp ~11.6fps sakuga lightning cadence!
        const rng = mkRng(4109 + beat * 97);

        // 1. Primary Hero Cyan-Turquoise Grounding Bolt (top-center -> arcs right over COPY -> grounds into floor ring!)
        const topX = -24 + (rng() - 0.5) * 34;
        const midX = 112 + (rng() - 0.5) * 24;
        const midY = -2 + (rng() - 0.5) * 18;
        const ringX = -22 + (rng() - 0.5) * 16;
        const ringY = 95;

        const upper = subdivideCurvedBolt(topX, -138, midX, midY, -46 + (rng() - 0.5) * 24, 0.36, 3, rng);
        const lower = subdivideCurvedBolt(midX, midY, ringX, ringY, 34 + (rng() - 0.5) * 20, 0.34, 3, rng);
        // Needle-tapered top entry (0.5 -> 6.8 -> 5.4) so top tip looks razor-crisp anime lightning, never sausage-blunt!
        const uHead = upper.slice(0, 3);
        const uBody = upper.slice(2);
        pushPolyline(segs, uHead, 0.4, 7.2, 1.25, 0);
        pushPolyline(segs, uBody, 7.2, 5.4, 1.25, 0);
        pushPolyline(segs, lower, 5.8, 1.8, 1.25, 0);

        // Secondary Cyan-Turquoise Counter-Arc wrapping the right shoulder of COPY
        const sideStart = upper[Math.floor(upper.length * 0.45)];
        const sideBolt = subdivideCurvedBolt(sideStart[0], sideStart[1], 144 + (rng() - 0.5) * 20, -68 + (rng() - 0.5) * 24, -18, 0.38, 2, rng);
        pushPolyline(segs, sideBolt, 4.4, 0.2, 1.1, 0);

        // Lower Cyan Branch licking across the floor ring!
        const lowFork = lower[Math.floor(lower.length * 0.52)];
        const floorArc = subdivideCurvedBolt(lowFork[0], lowFork[1], -88 + (rng() - 0.5) * 30, 88 + (rng() - 0.5) * 14, -22, 0.35, 2, rng);
        pushPolyline(segs, floorArc, 4.8, 0.3, 1.05, 0);

        // 2. Secondary Fine Golden Forks (layer 1!) crackling around the cyan bolts & COPY button!
        const g1A = upper[Math.floor(upper.length * 0.28)];
        const g1 = subdivideCurvedBolt(g1A[0], g1A[1], g1A[0] - 68, g1A[1] - 24, -16, 0.42, 2, rng);
        pushPolyline(segs, g1, 2.8, 0.15, 1.25, 1);

        const g2 = subdivideCurvedBolt(62, -44, 158, 22, 28, 0.40, 2, rng);
        pushPolyline(segs, g2, 3.0, 0.2, 1.20, 1);

        const g3 = subdivideCurvedBolt(44, 24, -12 + (rng() - 0.5) * 26, 94, -18, 0.38, 2, rng);
        pushPolyline(segs, g3, 3.2, 0.2, 1.25, 1);

        const g4 = subdivideCurvedBolt(-44, 52, 48, 86, 18, 0.40, 2, rng);
        pushPolyline(segs, g4, 2.4, 0.15, 1.15, 1);

        // Crisp electric contact flares at top strike, COPY arc bend & floor-ring grounding bullseye!
        flares.push({ x: ringX, y: ringY, r: 14, inten: 1.25 });
        flares.push({ x: midX, y: midY, r: 10, inten: 1.05 });

        return { segs, flares };
      }

      // Helper: Draw Warm Paper hand-inked radial floor-impact speed lines around the turquoise floor ring
      function drawFloorImpactLines(c, cx, cy, T, dark, alpha) {
        if (dark || alpha <= 0.04) return;
        const fcX = cx - 22;
        const fcY = cy + 96;
        const beat = Math.floor(T / 90);
        const rng = mkRng(733 + beat * 31);
        c.save();
        c.translate(fcX, fcY);
        c.globalAlpha = alpha * 0.72;
        c.strokeStyle = '#121826';
        c.lineCap = 'round';
        for (let k = 0; k < 28; k++) {
          const a = (k / 28) * Math.PI * 2 + (rng() - 0.5) * 0.08;
          // Emphasize sweeping diagonal upward bursts left & right!
          const lenBoost = Math.abs(Math.cos(a)) * 28 + (Math.sin(a) < 0 ? 18 : 0);
          const r0 = 1.04 + rng() * 0.08;
          const r1 = 1.24 + rng() * 0.38;
          const x0 = Math.cos(a) * 116 * r0;
          const y0 = Math.sin(a) * 24 * r0;
          const x1 = Math.cos(a) * (116 * r1 + lenBoost);
          const y1 = Math.sin(a) * (24 * r1 + lenBoost * 0.42) - (Math.sin(a) < 0 ? lenBoost * 0.55 : 0);
          c.lineWidth = 0.8 + rng() * 0.9;
          c.beginPath();
          c.moveTo(x0, y0);
          c.lineTo(x1, y1);
          c.stroke();
        }
        c.restore();
      }

      // Helper: Draw razor-sharp hand-inked tapered Golden-White Z-Lightning Cleave & ink slash accents
      function drawThunderCleave(c, cx, cy, T, dark, u) {
        if (u < 0 || u >= 1) return;
        const env = u < 0.06 ? (u / 0.06) : (1 - Math.pow(Math.max(0, (u - 0.52) / 0.48), 1.55));
        if (env <= 0.01) return;
        const sweepEase = 1 - Math.pow(1 - Math.min(1, u * 3.8), 3);
        const zSc = 0.72 + 0.34 * sweepEase;
        const jit = Math.sin(T * 0.09) * 1.4;

        c.save();
        c.translate(cx, cy);
        c.scale(zSc, zSc);
        c.globalAlpha = env;

        // True razor-sharp sleek italic Z-lightning cleave blade (10-vertex acute lightning Z!)
        const zOuter = [
          [-68, -44], // 0 top-left needle tip
          [ 84, -82], // 1 top-right blazing lightning apex
          [ 56, -42], // 2 upper-right outer elbow
          [-26,  42], // 3 inner bottom-left crook
          [ 66,  42], // 4 bottom-right needle tip
          [-84,  82], // 5 bottom-left blazing lightning apex
          [-56,  42], // 6 lower-left outer elbow
          [ 26, -42], // 7 inner top-right crook
        ];
        const zInner = [
          [-50, -46],
          [ 66, -70],
          [ 44, -44],
          [-40,  46],
          [ 48,  46],
          [-66,  70],
          [-44,  44],
          [ 40, -46],
        ];

        const tracePoly = (pts, ox = 0, oy = 0) => {
          c.beginPath();
          c.moveTo(pts[0][0] + ox, pts[0][1] + oy);
          for (let i = 1; i < pts.length; i++) c.lineTo(pts[i][0] + ox, pts[i][1] + oy);
          c.closePath();
        };

        // 1. Element-synced Z-cleave outer edge + crisp sumi outline on Warm Paper!
        const zc = getElement().zCleave;
        if (dark) {
          c.shadowColor = zc.glow;
          c.shadowBlur = 24;
        }
        const zGrad = c.createLinearGradient(-70, -70, 70, 70);
        zGrad.addColorStop(0, zc.g0);
        zGrad.addColorStop(0.5, zc.g1);
        zGrad.addColorStop(1, zc.g2);
        tracePoly(zOuter, jit * 0.4, -jit * 0.3);
        c.fillStyle = zGrad;
        c.fill();

        if (!dark) {
          c.strokeStyle = zc.ink;
          c.lineWidth = 2.4;
          c.lineJoin = 'miter';
          c.stroke();
        }
        c.shadowBlur = 0;

        // 2. Incandescent blinding white-cream inner Z core!
        tracePoly(zInner, jit * 0.2, 0);
        c.fillStyle = '#fffef2';
        c.fill();

        // 3. Secondary razor lightning micro-crackle whips snapping off the Z tips!
        const beat = Math.floor(T / 68);
        const rng = mkRng(9201 + beat * 47);
        c.strokeStyle = dark ? zc.whipD : zc.whipL;
        c.lineWidth = dark ? 2.0 : 2.2;
        c.lineCap = 'round';
        const corners = [
          [88, -82, 118, -104],
          [-88, 84, -122, 102],
          [42, -30, 88, -22],
          [-40, 28, -86, 22],
        ];
        for (const [x0, y0, x1, y1] of corners) {
          const mx = (x0 + x1) * 0.5 + (rng() - 0.5) * 18;
          const my = (y0 + y1) * 0.5 + (rng() - 0.5) * 18;
          c.beginPath();
          c.moveTo(x0, y0);
          c.lineTo(mx, my);
          c.lineTo(x1, y1);
          c.stroke();
        }

        c.restore();
      }

      fxFront.addPersistent((c, T, dark) => {
        const tSec = T * 0.001;
        const [cx, cy] = centerOf();

        // Animate demo pointer gliding onto COPY button
        if (demoCursorStart >= 0 && demoCursor) {
          const du = Math.min(1, (T - demoCursorStart) / demoCursorDur);
          const ease = du < 0.5 ? 2 * du * du : 1 - Math.pow(-2 * du + 2, 2) / 2;
          const x = 195 + (138 - 195) * ease;
          const y = 52 + (6 - 52) * ease;
          demoCursor.style.setProperty('--cx', `${x.toFixed(1)}px`);
          demoCursor.style.setProperty('--cy', `${y.toFixed(1)}px`);
          if (du >= 1) demoCursorStart = -1;
        }

        stanceAlpha += ((mode === 'stance' ? 1 : 0) - stanceAlpha) * 0.22;
        copiedAlpha += ((mode === 'copied' ? 1 : 0) - copiedAlpha) * 0.14;

        let cleaveU = -1;
        if (cleaveStart >= 0) {
          cleaveU = (T - cleaveStart) / cleaveDur;
          if (cleaveU >= 1) {
            cleaveStart = -1;
            cleaveU = -1;
          }
        }

        if (glVfx.ok) {
          let segs = [], flares = [];
          if (stanceAlpha > 0.02) {
            ({ segs, flares } = buildStanceBolts(T));
          }
          glVfx.render({
            timeSec: tSec,
            dark,
            stanceA: stanceAlpha,
            cleaveU,
            copiedA: copiedAlpha,
            segments: segs,
            flares,
            el: getElement(),
          });
        }

        // Crisp vector front accents!
        if (stanceAlpha > 0.04) {
          drawFloorImpactLines(c, cx, cy, T, dark, stanceAlpha);
        }
        if (cleaveU >= 0 && cleaveU < 1) {
          drawThunderCleave(c, cx, cy, T, dark, cleaveU);
        }
      });

      function clearSeqTimers() {
        seqTimers.forEach((id) => clearTimeout(id));
        seqTimers = [];
      }
      function clearDemoTimers() {
        demoTimers.forEach((id) => clearTimeout(id));
        demoTimers = [];
      }
      function clearTimers() {
        clearDemoTimers();
        clearSeqTimers();
      }

      function enterStance() {
        if (mode === 'stance' || mode === 'cleave') return;
        clearSeqTimers();
        mode = 'stance';
        cleaveStart = -1;
        setStageHud(1);
        bar.classList.remove('cleaving', 'copied');
        bar.classList.add('stance');
        btn.classList.remove('copied');
        btnLbl.textContent = 'COPY';
        flashHot(cell, 1400);
        sound.crackle(1.25);
        const [cx, cy] = centerOf();
        const el = getElement();
        clearLiveStamps();
        pushLiveStamp('ピキィン!', { x: cx + 98, y: cy - 92, palette: el.sfx, size: 28, tilt: -9, tremble: 1.5, zIndex: 20 });
        line.textContent = '01 THUNDERCLAP STANCE — ground-arc electric ring grounding under the bar. Click COPY to flash!';
        announce('Thunderclap stance charged');
      }

      function triggerCleave(autoCopiedDelay = 1280) {
        clearSeqTimers();
        mode = 'cleave';
        cleaveStart = performance.now();
        setStageHud(2);
        if (demoCursor) demoCursor.classList.remove('show');
        bar.classList.remove('stance', 'copied');
        bar.classList.add('cleaving');
        btn.classList.remove('copied');
        btnLbl.textContent = 'COPY';
        try { navigator.clipboard?.writeText(bar.dataset.text)?.catch?.(() => {}); } catch {}
        ctx.emit('aura-copy', bar.dataset.text);
        flashHot(cell, 1500);
        shake(wrap, 12, 300);
        rgbRecoil(bar);
        sound.flashStep(true);
        sound.crackle(1.9);
        const [cx, cy] = centerOf();
        const el = getElement();
        const clPal = el.id === 'thunder' ? 'solar' : el.sfx;
        // Upgrade 02 · Localized 2-frame Sakuga Impact Flash + Chromatic Glass Shockwave Bubble!
        fxFront.impactFrame(cx, cy, {
          rMax: 132,
          spikes: 28,
          dur: 460,
          colors: [el.hex.pri, el.hex.sec, el.hex.light, '#ffffff'],
        });
        clearLiveStamps();
        pushLiveStamp('霹靂一閃!!', { x: cx + 10, y: cy - 102, palette: clPal, size: 33, tilt: -7, tremble: 2.2, zIndex: 20 });
        pushLiveStamp('ズバッ!', { x: cx + 114, y: cy + 84, palette: clPal, size: 29, tilt: -11, tremble: 1.8, zIndex: 20 });
        line.textContent = '02 THUNDERCLAP FLASH-CLEAVE — Horizontal cyan smear + golden Z-bolt cleaving command to clipboard!';
        announce('Thunderclap flash cleave executed');

        if (autoCopiedDelay > 0) {
          seqTimers.push(setTimeout(() => enterCopied(), autoCopiedDelay));
        }
      }

      function enterCopied() {
        clearSeqTimers();
        mode = 'copied';
        cleaveStart = -1;
        setStageHud(3);
        if (demoCursor) demoCursor.classList.remove('show');
        bar.classList.remove('stance', 'cleaving');
        bar.classList.add('copied');
        btn.classList.add('copied');
        btnLbl.textContent = 'COPIED';
        flashHot(cell, 900);
        sound.parryClang();
        const [cx, cy] = centerOf();
        const el = getElement();
        const cpPal = el.id === 'thunder' ? 'solar' : el.sfx;
        clearLiveStamps();
        pushLiveStamp('コピー完了!', { x: cx + 112, y: cy - 82, palette: cpPal, size: 26, tilt: -7, tremble: 0.8, zIndex: 20 });
        line.textContent = `03 COPIED · EMBER AFTERGLOW — ${bar.dataset.text} is in your clipboard. Click ✓ COPIED to reset.`;
        announce(`Copied ${bar.dataset.text} to the clipboard`);
      }

      function resetCopy() {
        clearTimers();
        mode = 'rest';
        stanceAlpha = 0;
        cleaveStart = -1;
        copiedAlpha = 0;
        demoCursorStart = -1;
        setStageHud(0);
        clearLiveStamps();
        if (demoCursor) {
          demoCursor.classList.remove('show');
          demoCursor.style.setProperty('--cx', '195px');
          demoCursor.style.setProperty('--cy', '52px');
        }
        bar.classList.remove('stance', 'cleaving', 'copied');
        btn.classList.remove('copied');
        btnLbl.textContent = 'COPY';
        line.textContent = 'Hover COPY to enter Thunderclap Stance, then click to cleave and copy it!';
      }

      function startDemo() {
        resetCopy();
        // 5.60s crisp Thunderclap sequence:
        //  0.00s..0.45s: 00 READY (pointer glides onto COPY)
        //  0.45s..1.85s: 01 THUNDERCLAP STANCE (concentric cyan floor ring + ground-arc grounding bolts)
        //  1.85s..3.15s: 02 FLASH-CLEAVE (horizontal cyan speed smear + golden Z-cleave + vermilion slash arcs)
        //  3.15s..5.60s: 03 COPIED · EMBER AFTERGLOW (glowing ✓ COPIED pill + rising embers & cooling wisps)
        demoTimers.push(setTimeout(() => {
          if (demoCursor) demoCursor.classList.add('show');
          demoCursorStart = performance.now();
        }, 120));
        demoTimers.push(setTimeout(() => {
          enterStance();
        }, 450));
        demoTimers.push(setTimeout(() => {
          triggerCleave(1300);
        }, 1850));
      }

      btn.addEventListener('pointerenter', () => {
        if (mode === 'rest') { clearDemoTimers(); enterStance(); }
      });
      btn.addEventListener('pointerleave', () => {
        if (mode === 'stance') resetCopy();
      });
      btn.addEventListener('focus', () => {
        if (mode === 'rest') enterStance();
      });
      btn.addEventListener('blur', () => {
        if (mode === 'stance') resetCopy();
      });
      btn.addEventListener('click', () => {
        clearDemoTimers();
        if (mode === 'copied') resetCopy();
        else triggerCleave(1300);
      });

      stage.querySelectorAll('.copy-chips .chip[data-cp]').forEach((ch) => {
        ch.addEventListener('click', () => {
          const m = ch.dataset.cp;
          clearDemoTimers();
          if (m === 'demo') startDemo();
          else if (m === 'stance') enterStance();
          else if (m === 'cleave') triggerCleave(1300);
          else if (m === 'copied') { resetCopy(); enterCopied(); }
          else if (m === 'reset') resetCopy();
        });
      });

      resetCopy();

      api.copy = {
        demo: startDemo,
        stance: enterStance,
        cleave: triggerCleave,
        copied: enterCopied,
        reset: resetCopy,
      };
    })();
  }

  // <aura-copy text="gh repo clone finktheartist/aura-clash-ui">  ·  aura-copy event with the text once it is on the clipboard
  bridge({ root }) {
    const text = this.getAttribute('text') || this.textContent.trim() || 'gh repo clone finktheartist/aura-clash-ui';
    this.text = text;
  }
  get text() { return this._text; }
  set text(v) {
    this._text = String(v);
    const root = this.shadowRoot; if (!root) return;
    root.querySelector('.copy-bar').dataset.text = this._text;
    const [a = '', b = '', ...rest] = this._text.split(' ');
    const esc = (s) => s.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);
    root.querySelector('.copy-code').innerHTML = `<span class="cc-cmd">${esc(a)}</span> <span class="cc-pkg">${esc(b)}</span> <span class="cc-arg">${esc(rest.join(' '))}</span>`;
    root.querySelector('.copy-btn').setAttribute('aria-label', 'Copy ' + this._text);
  }
}

define('aura-copy', AuraCopy);

return AuraCopy;
})();

export { R as AuraClash, AuraElement, define, ELEMENTS, AuraButton, AuraSlider, AuraMeter, AuraCheckbox, AuraToggle, AuraTabs, AuraInput, AuraRadio, AuraHold, AuraToast, AuraDropzone, AuraCopy };
