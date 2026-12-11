# Decision log

Short records of choices made and why. Newest first.

---

### 004 · Child lock is not an agent tool
**Decision:** The MCP server cannot engage or release child lock.
**Why:** Child lock exists to stop people changing the purifier. If an agent can set it, a person standing at the device can be locked out by software they can't see. Agents act; humans keep the override.

### 003 · Closed loop over open loop
**Decision:** Every action reads the LEDs back and fails loudly if the device didn't reach the requested state.
**Why:** Step-through buttons mean a command is really "press N times". If anyone touches the purifier by hand, an open-loop system's idea of the state is wrong forever. Reading the LEDs costs two optocouplers per signal and removes that whole class of bug.
**Trade-off:** More wiring, more pins. Timer readback may get dropped if GPIO runs out.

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
