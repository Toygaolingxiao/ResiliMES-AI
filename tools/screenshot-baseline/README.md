# Screenshot baseline (Wave 0 / #121)

Isolated Playwright harness. **Does not** add a build step, bundler, or
dependency to the served app (`resilimes/demo/static`).

## Matrix

See `matrix.json`:

- Pages: `/`, `/report`, `/import`, `/timeline`
- Languages: `en` / `zh` / `ja` (`localStorage resilimes.lang`)
- Themes: `light` / `dark` (`resilimes.theme` + `html[data-theme]`)
- Widths: `1440` and `1023`
- Plus one pseudo-localized console shot (copy stretched ~35%)

Expected count: **49** (asserted by `tests/test_guard_checklist.py`).

## Capture

```bash
# terminal 1 — existing demo server, no extra build
python -m resilimes serve  # or whatever starts the mock console

# terminal 2
cd tools/screenshot-baseline
npm ci
npm run capture -- --base=http://127.0.0.1:8000
```

Options: `--base=<url>` (default `http://127.0.0.1:8000`),
`--out=<dir>` (default `./baselines`),
`--ready-timeout-ms=<ms>` (default `300000`; covers a cold SMT book
build of ~3 minutes). All three flags require the `=<value>` form:
a bare `--base`, `--out`, or `--ready-timeout-ms` exits 2 instead of
silently falling back to its default.

PNGs land in `baselines/` (gitignored). Commit the matrix and this tool;
commit PNGs only when a wave intentionally refreshes the visual goldens.

## How a shot becomes ready

`page.goto` waits only for `domcontentloaded` — never for the network
to go idle: slow API calls made the network-idle default kill the
whole run on the first shot. Each page in `matrix.json` declares a
`ready` predicate that proves the page painted its data, and the shot
waits for it (default 5 minutes) before the pseudo-localization
stretch runs and the screenshot is taken. A shot whose predicate
never becomes true is recorded as a failure, never screenshotted as
an empty shell. A page that paints an error state instead (for
example the console fab's `.fx-error`) does not short-circuit the
wait: the ready predicate only checks for the success signal, so a
failed fab burns the full ready timeout on every console shot
(up to 13 shots × 300 s in the worst case) before each is recorded
as a `ready` failure. Kinds: `text` (the selector's text becomes
non-empty), `children` (the selector gains a child element),
`console` (`#version` plus the fab panel's async content when the
panel is shown), `timeline` (row buttons, or the empty state when
the payload legitimately has zero rows).

`goto` also checks the HTTP status: a 404/500 page never reaches
the ready wait. Worst case, a server that hangs on every shot costs
49 x (30 s goto timeout + `--ready-timeout-ms`) (about 4h29m at the
300 s default); the preflight below only proves `GET /` answers,
not that the APIs are up. There is no global deadline: the bound
above is the documented worst case, not a cap.

## Partial runs

A single failed shot does not abort the run: it is recorded in
`manifest.json` under `failures` (with `stage`: `setup`, `goto`,
`ready`, `stretch`, or `screenshot`) and the remaining shots still
run. Once the shot loop starts, the manifest is always written and
carries `complete` (`true` only when every expected shot landed),
the matrix version, the `--ready-timeout-ms` actually used, the
resolved Playwright version, and the Chromium version (`browser`),
so a reader can tell a complete baseline from a partial one. The
process exits 1 unless the run is complete. A preflight failure
(server unreachable, or `GET /` not OK) exits before the loop
starts and leaves no manifest — a stale `manifest.json` from an
earlier run is deleted (best effort) so it cannot be mistaken for
this run's result; only a stderr message and exit 1 remain. Never
read the directory as the result: the manifest is the only
authority, and a partial set must not be committed as goldens.
Before launching the browser the tool probes `GET <base>` and
fails fast when the demo server is not reachable. If the process
itself is killed mid-run (or `browser.close()` hangs), no manifest
is written at all — "always written once the loop starts" holds
only while the process survives to the end of the loop.

## CI

Pytest asserts the matrix is complete. Full capture is optional / local
until Wave 1+ regression comparison wires the goldens. App CI stays
Python-only.
