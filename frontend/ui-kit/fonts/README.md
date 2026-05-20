# Fonts

The system uses **Inter** (UI / body / headings) and **JetBrains Mono** (data: readiness labels, ids, SHAs, code).

Both are loaded via Google Fonts (`@import` in `colors_and_type.css`) — no local font files are shipped. This keeps the design system light and the licensing trivially safe.

## Substitution

If your team wants a different family — Oracle Sans, IBM Plex, Geist, Berkeley Mono — change the `@import` line and the `--font-sans` / `--font-mono` variables in `colors_and_type.css`. Nothing else in the system depends on the specific family.

The original spec mentioned:

- Inter ✓ (in use)
- Geist (not used)
- IBM Plex Sans (not used)
- IBM Plex Mono (substituted for JetBrains Mono)
- JetBrains Mono ✓ (in use)
- Oracle Sans (only if licensed — not used)

Flag this to the user if a different stack is required.
