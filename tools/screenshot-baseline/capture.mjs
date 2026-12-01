/**
 * Capture the Wave 0 screenshot matrix.
 *
 * Usage (from repo root, with the demo server already running):
 *   cd tools/screenshot-baseline && npm ci && npm run capture -- --base http://127.0.0.1:8000
 *
 * Does not modify or rebuild the served app. Writes PNGs under ./baselines/
 * and a manifest.json of paths + metadata.
 *
 * Behaviour (F6/F7/F8 fixes):
 * - goto waits only for domcontentloaded, never for the network to
 *   go idle: slow API calls (cold book build ~3 min) made the
 *   network-idle default kill the whole run on the first shot.
 *   Readiness comes only from the per-page `ready` predicate in
 *   matrix.json, which proves the page painted its data — so the
 *   pseudo-localization stretch still runs after paint(), never on
 *   an empty shell.
 * - One fresh page per shot: a crashed page cannot poison the rest,
 *   and addInitScript registers exactly once per page instead of
 *   accumulating 49 times on one shared page.
 * - A failed shot is recorded in manifest.failures and the run
 *   continues; the manifest is written once the shot loop starts.
 *   Exit code is 0 if and only if the run is complete.
 * - Worst case, a server that hangs on every shot costs
 *   49 x (30s goto timeout + --ready-timeout-ms) (about 4h29m at the
 *   300s default); the preflight below only proves GET / answers.
 * - The argv guard and the preflight run before playwright is
 *   loaded (see below): rejecting bad flags or an unreachable
 *   server must work with no browser dependency installed, so the
 *   CLI tests can run in CI without `npm ci`.
 */
import { readFileSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";
import { buildManifest, pageIsReady, shotName } from "./lib.mjs";

const require = createRequire(import.meta.url);
// Playwright is intentionally NOT imported statically: a static
// import would die with ERR_MODULE_NOT_FOUND before the argv guard
// or the preflight ever runs, in any checkout without node_modules
// (CI has no `npm ci` step). It is loaded dynamically just before
// the browser is launched, below.

const __dir = dirname(fileURLToPath(import.meta.url));
const matrix = JSON.parse(readFileSync(join(__dir, "matrix.json"), "utf8"));

function arg(name, fallback) {
  const hit = process.argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? hit.slice(name.length + 3) : fallback;
}

// A bare `--base` / `--out` / `--ready-timeout-ms` (space form) would
// silently fall back to the default; refuse it instead of guessing.
// (Catching --base matters most: a mistyped flag could otherwise
// capture a whole baseline set against the wrong server and report
// it complete.)
for (const name of ["base", "out", "ready-timeout-ms"]) {
  if (process.argv.includes(`--${name}`)) {
    console.error(`--${name} requires --${name}=<value>`);
    process.exit(2);
  }
}

const base = arg("base", "http://127.0.0.1:8000").replace(/\/$/, "");
const outDir = arg("out", join(__dir, "baselines"));
const readyTimeoutMs = Number(arg("ready-timeout-ms", "300000"));
if (!Number.isFinite(readyTimeoutMs) || readyTimeoutMs <= 0) {
  console.error(`--ready-timeout-ms must be a positive number, got ${arg("ready-timeout-ms", "300000")}`);
  process.exit(2);
}

function stretchText(root = document.body, factor = 1.35) {
  if (!root) return;
  const walk = (node) => {
    if (node.nodeType === 3) {
      const t = node.nodeValue;
      if (t && /\S/.test(t) && t.trim().length > 1) {
        node.nodeValue = t.replace(/\S+/g, (w) => w + "x".repeat(Math.max(1, Math.round(w.length * (factor - 1)))));
      }
      return;
    }
    if (node.nodeType === 1 && node.tagName !== "SCRIPT" && node.tagName !== "STYLE") {
      for (const child of [...node.childNodes]) walk(child);
    }
  };
  walk(root);
}

async function applyPrefs(page, lang, theme) {
  await page.addInitScript(
    ({ langKey, themeKey, lang, theme }) => {
      try {
        localStorage.setItem(langKey, lang);
        if (theme === "dark") localStorage.setItem(themeKey, "dark");
        else localStorage.removeItem(themeKey);
      } catch (_) {}
    },
    {
      langKey: matrix.storage.lang,
      themeKey: matrix.storage.theme,
      lang,
      theme,
    },
  );
}

async function shot(browser, pageSpec, lang, theme, width, { pseudo = false } = {}) {
  const id = shotName(pageSpec, lang, theme, width, pseudo);
  // Stage starts at "setup" before the page exists, so a newPage()
  // failure is recorded as a setup failure, never as "unknown".
  let stage = "setup";
  let page;
  try {
    page = await browser.newPage();
    await page.setViewportSize({ width, height: matrix.height_px });
    await applyPrefs(page, lang, theme);
    stage = "goto";
    const response = await page.goto(base + pageSpec.path, { waitUntil: "domcontentloaded" });
    if (!response || !response.ok()) {
      throw new Error(`GET ${pageSpec.path} returned HTTP ${response ? response.status() : "no response"}`);
    }
    if (theme === "dark") {
      await page.evaluate(() => {
        document.documentElement.dataset.theme = "dark";
      });
    } else {
      await page.evaluate(() => {
        delete document.documentElement.dataset.theme;
      });
    }
    // The language click is a no-op until the page's init() registers
    // its [data-lang] listeners (after its data fetch); the language
    // itself comes from the init script above, so a click that lands
    // early changes nothing and one that lands late repaints in the
    // same language.
    await page.evaluate((lang) => {
      localStorage.setItem("resilimes.lang", lang);
      document.documentElement.lang = lang === "zh" ? "zh-Hans" : lang;
      document.querySelectorAll("[data-lang]").forEach((btn) => {
        if (btn.getAttribute("data-lang") === lang) btn.click();
      });
    }, lang);
    stage = "ready";
    await page.waitForFunction(pageIsReady, pageSpec.ready, {
      timeout: readyTimeoutMs,
    });
    if (pseudo) {
      stage = "stretch";
      await page.evaluate(stretchText);
    }
    stage = "screenshot";
    const file = join(outDir, `${id}.png`);
    await page.screenshot({ path: file, fullPage: true });
    return { id, file, page: pageSpec.id, lang, theme, width, pseudo, ready: pageSpec.ready };
  } catch (error) {
    error.stage = stage;
    throw error;
  } finally {
    // A close failure must not replace the shot's own error (or a
    // success) — the page is already done either way.
    if (page) {
      try {
        await page.close();
      } catch (_) {}
    }
  }
}

// Fail fast when the server is not there at all, instead of letting
// the first goto die with ERR_CONNECTION_REFUSED after launching.
// This only probes GET /; a server whose APIs are down still passes
// here and fails per shot at the ready wait instead.
// A stale manifest from an earlier complete run must not survive a
// failed preflight: a reviewer could otherwise mistake it for this
// run's result. Remove it (best effort) before exiting.
function dropStaleManifest() {
  try {
    rmSync(join(outDir, "manifest.json"), { force: true });
  } catch (_) {}
}
try {
  const probe = await fetch(base, { signal: AbortSignal.timeout(5000) });
  if (!probe.ok) {
    console.error(`preflight: GET ${base} returned ${probe.status}, refusing to capture`);
    dropStaleManifest();
    process.exit(1);
  }
} catch (error) {
  console.error(`preflight: cannot reach ${base} (${error.message}) — is the demo server running?`);
  dropStaleManifest();
  process.exit(1);
}

mkdirSync(outDir, { recursive: true });

// Playwright is loaded only here, after the argv guard and the
// preflight have had their say. A missing package is a clear error
// telling the operator to run `npm ci`, not a module-resolution
// stack trace — and it can only happen on the real capture path,
// never on the early exits.
let chromium;
// NOTE: this `let` doubles as a tripwire — re-adding a static
// `import { chromium } from "playwright"` at the top turns this
// into a duplicate declaration (SyntaxError) instead of silently
// resurrecting the CI failure the lazy import fixes.
let playwrightVersion = "unknown";
try {
  ({ chromium } = await import("playwright"));
} catch (error) {
  console.error(
    `playwright is not installed (${error.code || error.message}) — run \`npm ci\` in tools/screenshot-baseline`,
  );
  process.exit(1);
}
try {
  // Cosmetic metadata only: a missing or unreadable package.json
  // must not kill the capture.
  ({ version: playwrightVersion } = require("playwright/package.json"));
} catch (_) {}

const browser = await chromium.launch();
const browserVersion = browser.version();
const shots = [];
const failures = [];

try {
  for (const pageSpec of matrix.pages) {
    if (pageSpec.pseudo_l10n) {
      for (const lang of matrix.pseudo_langs) {
        for (const theme of matrix.pseudo_themes) {
          for (const width of matrix.pseudo_widths) {
            try {
              shots.push(await shot(browser, pageSpec, lang, theme, width, { pseudo: true }));
            } catch (error) {
              failures.push({
                id: shotName(pageSpec, lang, theme, width, true),
                page: pageSpec.id,
                lang,
                theme,
                width,
                pseudo: true,
                stage: error.stage || "unknown",
                error: error.message,
              });
            }
          }
        }
      }
      continue;
    }
    for (const lang of matrix.langs) {
      for (const theme of matrix.themes) {
        for (const width of matrix.widths_px) {
          try {
            shots.push(await shot(browser, pageSpec, lang, theme, width));
          } catch (error) {
            failures.push({
              id: shotName(pageSpec, lang, theme, width, false),
              page: pageSpec.id,
              lang,
              theme,
              width,
              pseudo: false,
              stage: error.stage || "unknown",
              error: error.message,
            });
          }
        }
      }
    }
  }
} finally {
  try {
    await browser.close();
  } catch (_) {}
}

const manifest = buildManifest({
  base,
  shots,
  failures,
  expectedShotCount: matrix.expected_shot_count,
  matrixVersion: matrix.version,
  readyTimeoutMs,
  playwright: playwrightVersion,
  browser: browserVersion,
});
let manifestWritten = true;
try {
  writeFileSync(
    join(outDir, "manifest.json"),
    JSON.stringify(manifest, null, 2),
  );
} catch (error) {
  console.error(`failed to write manifest: ${error.message}`);
  console.error(`shots: ${shots.length}/${matrix.expected_shot_count}, failures: ${failures.length}`);
  process.exitCode = 1;
  manifestWritten = false;
}
if (manifestWritten) {
  if (manifest.complete) {
    console.log(`wrote ${shots.length} shots → ${outDir}`);
  } else {
    console.error(
      `incomplete: ${shots.length}/${matrix.expected_shot_count} shots, ${failures.length} failed — see ${join(outDir, "manifest.json")}`,
    );
    process.exitCode = 1;
  }
}
