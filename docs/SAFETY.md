# Safety Policy

## Default
Printer access is read-only unless a command is explicitly allowed by policy.

## Allowed without print approval
- Discover configured printer.
- Read identity, firmware, state, temperatures, fans, coordinates, storage, and print status.
- Capture/view camera frames.
- Generate and validate CAD/slicer artifacts locally.
- Upload a validated file to the configured printer when upload mode is enabled.

## Requires user authorization (reuse it when already given)
- Start a print. An explicit request to print the identified job is sufficient; do not ask twice.
- Resume a paused print after a safety-triggered pause.
- Any maintenance operation that moves axes or extrudes filament.

## Blocked from natural-language passthrough
- Arbitrary/raw G-code.
- Firmware flashing or bootloader operations.
- Unbounded heater/fan overrides.
- Direct low-level motor commands.

## Fail-closed checks
Before a mutating operation, verify printer identity, configured IP, idle/expected state, command allowlist, temperature/state constraints, artifact hash, and existing user authorization where required. The CLI/MCP flags represent that authorization; they are not a cryptographic permission token.

The implemented checks and their limits are documented in WORKFLOW.md. Preparation and tests do not authorize a physical print.
