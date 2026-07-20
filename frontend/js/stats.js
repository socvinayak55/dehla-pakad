// Purely local play history - counts matches played/won on this browser.
// Never sent to the server; it's just a nicety for the person at this
// device, keyed by nothing more than "have I seen a match_complete event".

const STORAGE_KEY = "dehla-pakad:stats";

function load() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY));
    if (raw && typeof raw.played === "number" && typeof raw.won === "number") return raw;
  } catch {
    /* corrupt or missing - fall through to defaults */
  }
  return { played: 0, won: 0, cleanSweepsWon: 0 };
}

export function getStats() {
  return load();
}

export function recordMatchResult(won, hadCleanSweepWin) {
  const stats = load();
  stats.played += 1;
  if (won) stats.won += 1;
  if (hadCleanSweepWin) stats.cleanSweepsWon += 1;
  localStorage.setItem(STORAGE_KEY, JSON.stringify(stats));
  return stats;
}

export function resetStats() {
  localStorage.removeItem(STORAGE_KEY);
}
