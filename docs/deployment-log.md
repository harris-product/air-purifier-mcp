# Deployment log

What actually happened on the bench and in the living room: constraints, failures, fixes. Newest first.

| Date | What I tried | What happened | What I changed |
|---|---|---|---|
| 2026-12 | Added quiet hours and an audit log ahead of hardware | 29 tests pass; simulated 23:40 request for speed 3 refused, then allowed with a quoted override, both logged | Refusals return `blocked_by_policy` so the agent explains instead of retrying |
| 2026-12 | Built the MCP server and controller against a simulator | 9 tests pass, including a manual-press drift case | Locked the backend interface so hardware drops in later |

<!-- Teardown, wiring, first flash and the two-week live run go above this line. -->
