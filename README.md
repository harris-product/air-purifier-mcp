# air-purifier-mcp

**Giving an AI agent safe, closed-loop control of a device that has no API.**

My Muji Jet Cleaning air purifier has buttons and status LEDs, and nothing else. This project puts an ESP32 inside it that can press the buttons and read the LEDs, then exposes it to Claude (or any MCP client) as a set of tools. Ask "run the purifier on 3 for two hours" and the agent does it, then confirms the result from the device itself.

It's a small, safe stand-in for a much bigger problem: most equipment in the physical world is operated through buttons and lights, not APIs.

> **Status:** software complete and tested against a simulator. Hardware teardown and wiring in progress. See the [deployment log](docs/deployment-log.md).

## How it works

```
Claude ──MCP──► purifier-mcp ──ESPHome API (LAN)──► ESP32-C3 ──optocouplers──► purifier buttons
                     ▲                                   │
                     └─────────── LED state ◄────────────┘◄──optocouplers──── purifier status LEDs
```

Every action is **policy check → press → read LEDs → verify → log**. The purifier's buttons only step through modes (1 → 2 → 3 → auto), so the server works out how many presses it needs, makes them, then checks the LEDs. If someone has pressed a button by hand in the meantime, the next command still lands correctly, and if the device doesn't reach the requested state the agent is told so. If the agent fires several tool calls at once, they run one after another so their presses never interleave.

## Agent tools

| Tool | Does |
|---|---|
| `get_status` | Reads power, speed, jet clean and timer from the LEDs |
| `set_power(on)` | On / off |
| `set_speed("1"\|"2"\|"3"\|"auto")` | Fan speed |
| `set_jet_clean(on)` | High-power boost |
| `set_timer(0\|1\|2\|4)` | Off-timer in hours |
| `get_history(limit)` | Recent actions: before/after state, buttons pressed, refusals, overrides |

Child lock is intentionally **not** exposed. [Here's why.](docs/decisions.md)

## Guardrails

- **Quiet hours.** Overnight (default 22:00–07:00 UK time), speed 3 and jet clean are blocked in code, before any button is pressed. The agent can only get past it by passing an `override_reason` quoting the person's request, and that reason is logged.
- **Audit log.** Every control request, including refusals, is appended to `~/.air-purifier-mcp/actions.jsonl` with the state before and after, read from the device.

| Setting | Default |
|---|---|
| `PURIFIER_QUIET_HOURS` | `22:00-07:00` (empty disables) |
| `PURIFIER_TZ` | `Europe/London` |
| `PURIFIER_LOG` | `~/.air-purifier-mcp/actions.jsonl` (in-memory in `--simulate` unless set) |

## Try it without the hardware

```bash
git clone https://github.com/harris-product/air-purifier-mcp
cd air-purifier-mcp
pip install -e ".[dev]"
pytest                      # 48 tests: control loop, LED decoding, reconnects, parallel calls, quiet hours, audit log
purifier-mcp --simulate     # MCP server over stdio
```

Add it to Claude Desktop (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "muji-purifier": { "command": "purifier-mcp", "args": ["--simulate"] }
  }
}
```

For the real device, install with `pip install -e ".[hardware]"`, flash `firmware/purifier.yaml` with ESPHome, then drop `--simulate` and set `PURIFIER_HOST` and `PURIFIER_KEY`.

## Repo map

| Path | What's there |
|---|---|
| `src/purifier_mcp/controller.py` | Closed-loop control logic |
| `src/purifier_mcp/policy.py` | Quiet hours rule |
| `src/purifier_mcp/audit.py` | Append-only action log |
| `src/purifier_mcp/backends.py` | Simulator and ESPHome hardware backends (same interface) |
| `src/purifier_mcp/server.py` | MCP tools |
| `firmware/purifier.yaml` | ESPHome config for the ESP32 |
| `docs/PRD.md` | Problem, goals, success measures, risks |
| `docs/decisions.md` | Why it's built this way |
| `docs/hardware.md` | Parts, safety, teardown checklist, wiring |
| `docs/deployment-log.md` | What broke and what I changed |

## Safety

This mod means opening a mains-powered appliance and voids its warranty. Read [hardware.md](docs/hardware.md) before you try it. The ESP32 is isolated from the purifier's circuit by optocouplers throughout.

## Licence

MIT
