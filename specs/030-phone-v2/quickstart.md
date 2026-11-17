# Quickstart: checking phone v2

## Gates (every slice)

```powershell
python -m pytest engine                 # no new failures (baseline in context.md)
cd web; npx.cmd tsc -b --force          # clean
cd mobile; npx.cmd tsc -b --force       # clean
python tools/check_parity.py            # clean apart from i18n/v2/plates.ts
python tools/check_parity.py --no-fixtures
```

## By eye

- Design: launch config `phone-design` → `http://localhost:8094/VisionGuard-Phone.dc.html` (use its plan/role/language/theme/orientation switches).
- App: `clip-mobile` (admin) and `clip-mobile-it` (IT) → `http://localhost:5174/`. Emulate a phone (`resize_window` 390×844; landscape 844×390), dark and Arabic from More.
- Licence states come from the engine (spec 028 dev tooling), never from the design's switches.

## Slice 1 scenarios

1. Top bar: chip appears after the licence loads; admin taps → Plan; IT taps → nothing. Orb opens Ask; camera line opens Health.
2. Ask: tab bar hidden, Back returns to the opening screen; a question gets the engine's answer; New chat clears; Free meter shows the engine's numbers.
3. Home order: greeting, live cameras strip (swipe), Ask card, tiles, needs attention.
4. Tools: five rows (four for IT, no Attendance); Pro/Paused tags follow the licence.
5. More: email under the name, Plan row (admin), Help + Learn more links, serial only.
6. Bell: alerts only. Sign-in: no language picker.
7. Landscape: short top bar, tabs icon-beside-label, Plan cards side by side.
