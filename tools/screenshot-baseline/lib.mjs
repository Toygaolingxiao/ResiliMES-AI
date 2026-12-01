/**
 * Pure helpers for the Wave 0 screenshot baseline (capture.mjs).
 *
 * Kept free of Playwright so node behaviour tests can drive them
 * without a browser. Anything here must also work when serialized
 * into the page: pageIsReady only touches `document`.
 */

export const READY_KINDS = ["text", "children", "console", "timeline"];

/** File stem for one shot. */
export function shotName(pageSpec, lang, theme, width, pseudo = false) {
  return [pageSpec.id, lang, theme, `${width}w`, pseudo ? "pseudo" : null]
    .filter(Boolean)
    .join("__");
}

/**
 * Runs inside the page (passed to page.waitForFunction). Returns true
 * once the page has painted its data — never on a bare shell:
 * - text: the selector's textContent is non-empty after trimming.
 *   The selector must be an element the page fills only after its
 *   data fetch resolves (e.g. report #seed-label, filled by
 *   paintChrome() once i18n loads).
 * - children: the selector has at least one child element.
 *   Used where the page renders rows into an initially empty host.
 * - console: the selector is #version (filled by paint() after i18n
 *   + /api/health + /api/scenarios), AND, when the fab panel is
 *   shown, its async content has rendered too: paint() fills
 *   #version before Fab.show() starts the async render, and the
 *   fab panel shows a loading placeholder until loadMeta() resolves,
 *   so #version alone would screenshot the placeholder on a cold
 *   start. When the panel is hidden (sample mode, or Fab failed to
 *   load) #version alone suffices.
 * - timeline: the selector is .tl-labels (row buttons, filled by
 *   draw() only once the payload exists), OR the empty state is
 *   shown: a payload that legitimately has zero rows leaves
 *   .tl-labels empty, so .tl-empty visible with text also counts
 *   as ready instead of burning the whole timeout.
 */
export function pageIsReady({ kind, selector }) {
  const node = document.querySelector(selector);
  if (!node) return false;
  if (kind === "text") return (node.textContent || "").trim().length > 0;
  if (kind === "children") return node.children.length > 0;
  if (kind === "console") {
    if (!(node.textContent || "").trim()) return false;
    const fab = document.querySelector("#panel-fab");
    if (!fab || fab.hidden) return true;
    return Boolean(document.querySelector("#panel-fab .fx-body"));
  }
  if (kind === "timeline") {
    if (node.children.length > 0) return true;
    const empty = document.querySelector(".tl-empty");
    return Boolean(empty && !empty.hidden && (empty.textContent || "").trim());
  }
  return false;
}

/**
 * Assemble the run manifest. Written once the shot loop starts,
 * complete or partial: consumers must read `complete`, never infer
 * it from the file existing. A preflight failure or an invalid CLI
 * flag exits before the loop starts and leaves no manifest.
 * `shots` holds the captures that landed; `failures` holds one
 * entry per shot that did not, with its stage.
 */
export function buildManifest({
  base,
  shots,
  failures,
  expectedShotCount,
  matrixVersion,
  readyTimeoutMs,
  playwright,
  browser,
}) {
  return {
    captured_at: new Date().toISOString(),
    base,
    complete: shots.length === expectedShotCount && failures.length === 0,
    expected_shot_count: expectedShotCount,
    matrix_version: matrixVersion,
    ready_timeout_ms: readyTimeoutMs,
    shots,
    failures,
    playwright,
    browser,
  };
}
