# Decision log

Short records of choices made and why. Newest first.

---

### 007 · One action at a time
**Decision:** The controller holds a lock for the whole of each control request (read, press, verify, log), and `get_status` waits for it too.
**Why:** MCP clients can call tools in parallel, and Claude often does ("speed 2 and a 2-hour timer" can arrive as two calls in one turn). On step-through buttons each request plans its presses from a reading, so two interleaved sequences each see the other's half-finished state: results came back mid-flight and each audit entry listed the other request's presses. Serialising is the simple fix, and it matches the device: it only has one set of fingers.
**Trade-off:** A second request waits for the first, roughly 0.4 s per press on hardware. Fine for a purifier; a long queue would be a sign the agent is thrashing.

### 006 · Log every request, including refusals
**Decision:** Each control request writes one append-only JSONL line: time, request, state before and after (from the LEDs), buttons pressed, error, override reason. Status reads aren't logged.
**Why:** The first question anyone asks about an agent operating equipment is "what did it do, and why?" Recording refusals matters as much as actions: it shows the guardrail working. JSONL keeps it greppable and easy to ship to a real log pipeline later.
**Trade-off:** The file grows forever. At a few dozen actions a day that's years before it matters; rotation can come later.
**Update:** A damaged line (process killed mid-write, hand edit) is skipped and counted, not fatal. `get_history` returns `unreadable_lines` when that happens, so the agent can say the record has a gap instead of the whole history going dark.

### 005 · Quiet hours are enforced in code, not in the prompt
**Decision:** Speed 3 and jet clean are refused overnight before any button is pressed. The only way past is an `override_reason` quoting the person, which is logged.
**Why:** A prompt instruction is a suggestion; a code check is an interlock. The agent gets a clear, structured refusal (`blocked_by_policy: true`) so it can explain the rule rather than retry blindly. Requiring a quoted reason, and logging it, makes overrides deliberate and reviewable.
**Options considered:** Prompt-only rule (unenforceable); hard block with no override (annoying when someone burns the toast at 23:00); separate human-approval step (right for a factory, overkill for a living room).

### 004 · Child lock is not an agent tool
**Decision:** The MCP server cannot engage or release child lock.
**Why:** Child lock exists to stop people changing the purifier. If an agent can set it, a person standing at the device can be locked out by software they can't see. Agents act; humans keep the override.

### 003 · Closed loop over open loop
**Decision:** Every action reads the LEDs back and fails loudly if the device didn't reach the requested state.
**Why:** Step-through buttons mean a command is really "press N times". If anyone touches the purifier by hand, an open-loop system's idea of the state is wrong forever. Reading the LEDs costs two optocouplers per signal and removes that whole class of bug.
**Trade-off:** More wiring, more pins. Timer readback may get dropped if GPIO runs out.
**Update:** The hardware backend also refuses to guess when the LEDs don't make sense. If the purifier is on and zero or several speed LEDs are lit, it re-reads once (LEDs can be mid-change right after a press) and then fails with a clear error, rather than defaulting to `auto`. A wrong "confirmed" state is worse than an honest "can't tell".
**Update:** The same goes for a lost connection. When the ESP32 drops off the network (reboot, Wi-Fi), the cached LED readings are thrown away and the next call reconnects, instead of serving the last values seen as if they were current. While it can't be reached, tools return `device_unreachable: true` and the attempt is logged. A missing power-LED reading is an error too, not "off".

### 002 · Simulator ships with the server
**Decision:** The simulator implements the same backend interface as the hardware.
**Why:** Most people looking at this repo won't own the purifier. It also let the controller be built and tested before teardown.

### 001 · ESP32 mod instead of SwitchBot or a smart plug
**Decision:** Modify the device rather than poke it from outside.
**Options considered:**
- *Smart plug:* on/off only, and only if the unit resumes after power loss.
- *SwitchBot Bot:* presses one button, can't see state, so speed is a guess.
- *ESP32 inside:* presses every button and reads every LED.
**Why:** Only the ESP32 can report true state, which is what makes agent control trustworthy.
**Cost:** Voids the warranty; requires working inside a mains appliance.
