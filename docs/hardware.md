# Hardware

## ⚠️ Safety first

The purifier runs from mains power. Before opening it:

1. Unplug it and wait at least 10 minutes for the power supply capacitors to discharge.
2. Treat anything near the power supply (large capacitors, transformer, the mains inlet) as live.
3. Never power the purifier from mains while the case is open.
4. The ESP32 must never be wired to the purifier's circuit directly. Every connection goes through an optocoupler.

This mod voids the warranty. Do it at your own risk.

## Parts

| Part | Qty | Purpose |
|---|---|---|
| ESP32-C3 SuperMini | 1 (+1 spare) | Wi-Fi microcontroller running ESPHome |
| PC817 optocoupler | ~10 | 4 for buttons, up to 9 for LEDs |
| 1 kΩ resistors | ~10 | Optocoupler LED current limiting |
| 30 AWG kynar wire | — | Fine wiring to switch pads |
| Perfboard | 1 | Mounts the optocouplers |
| Mini-360 buck converter | 1 | Only if the board's rail is above 5 V |
| Kapton tape, heat shrink | — | Insulation inside the case |

## Teardown checklist

Fill these in when the unit is open, then resolve every `TODO(teardown)` in `firmware/purifier.yaml`.

- [ ] Photos of both sides of the control board (in `docs/images/`)
- [ ] Button type: tactile / capacitive
- [ ] Which two pads each switch shorts
- [ ] LED drive: direct / multiplexed
- [ ] Available low-voltage rail: ___ V, at test point ___
- [ ] Space inside the case for ESP32 + perfboard
- [ ] Timer LED behaviour and cycle order

## Wiring (planned)

```
ESP32 GPIO ──1kΩ──► PC817 LED ─┐            PC817 transistor ──► across purifier switch pads
                    GND ◄──────┘

Purifier LED supply ──R──► PC817 LED ─► purifier LED       PC817 transistor ──► ESP32 GPIO (pull-up)
```

Final schematic goes here after teardown.
