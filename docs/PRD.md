# PRD: Agent control for a dumb air purifier

**Owner:** Harris · **Status:** Software done against simulator; hardware pending teardown

## Problem

Most physical equipment in homes, offices and plants has no API. It has buttons and lights. If AI agents are going to act in the physical world, they need a safe way to operate equipment like this without the manufacturer's help, and they need to know what state it is *actually* in.

The Muji Jet Cleaning purifier is a small, low-risk stand-in for that problem: four step-through buttons, a row of status LEDs, no connectivity.

## Users

- **Primary:** me, at home. I want to say "run the purifier on high for two hours" from my phone, or have an agent do it when air quality drops.
- **Proxy for:** an operator who wants an agent to run legacy equipment they can't replace.

## Goals

1. An agent can turn the purifier on/off and set speed, jet clean and timer.
2. Every reported state comes from the device's own LEDs, never from the agent's memory.
3. Manual use of the purifier keeps working exactly as before.
4. Anyone can run and test the software without owning the hardware.
5. Loud modes can't be triggered overnight without an explicit, logged human request.
6. Every agent action can be reviewed afterwards.

## Non-goals

- Cloud control. Everything runs on the local network.
- Exposing child lock to the agent (see [decisions](decisions.md)).
- Replacing the purifier's own air-quality logic. "Auto" defers to it.

## Approach

ESP32 inside the case, isolated from the purifier's circuit by optocouplers. It presses buttons and reads LEDs, exposed over ESPHome's local API. An MCP server turns that into agent tools and runs a **press → read → verify** loop for every action.

## Success measures

| Measure | Target |
|---|---|
| Commands that end in the requested state | ≥ 99% over 2 weeks of daily use |
| State reported vs. what the LEDs show | 100% match |
| Manual button use after the mod | Unchanged |
| Time from agent request to confirmed state | < 3 s |

## Risks

| Risk | Mitigation |
|---|---|
| Mains voltage inside the case | Work unplugged only; ESP32 fully isolated via optocouplers; see hardware safety notes |
| Buttons are capacitive, not tactile | Teardown first; fall back to a capacitive injection approach |
| LEDs are multiplexed | Sample in firmware instead of reading pins directly |
| Not enough free GPIO for every LED | Drop timer readback or add an I/O expander |

## Milestones

1. ✅ MCP server, closed-loop controller and simulator, with tests
1b. ✅ Quiet hours policy and audit log
2. ⏳ Teardown: map buttons, LEDs and power rail
3. ⏳ Wire, flash, verify each button and LED
4. ⏳ Two-week live run, fill in success measures
5. ⏳ Air-quality trigger: agent acts on outdoor/indoor AQ readings
