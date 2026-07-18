// Card artwork: classic vector playing-card SVGs (MIT-licensed, bundled
// locally under assets/cards/ - see LICENSE-svg-playing-cards.txt there),
// served as plain static files so this still works with zero internet
// access at runtime. No external CDN, no per-card generation - this
// module just maps a wire code like "10H" or "AS" to the right file.

const RANK_LABELS = {
  2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9",
  10: "10", 11: "J", 12: "Q", 13: "K", 14: "A",
};

const RANK_FILE_WORD = {
  2: "2", 3: "3", 4: "4", 5: "5", 6: "6", 7: "7", 8: "8", 9: "9", 10: "10",
  11: "jack", 12: "queen", 13: "king", 14: "ace",
};

const SUIT_FILE_WORD = { S: "spades", H: "hearts", D: "diamonds", C: "clubs" };
const SUIT_NAME = { S: "Spades", H: "Hearts", D: "Diamonds", C: "Clubs" };

const ASSET_DIR = "assets/cards";

export const ALL_CARD_CODES = (() => {
  const codes = [];
  for (const suit of Object.keys(SUIT_FILE_WORD)) {
    for (const rank of Object.keys(RANK_LABELS)) {
      codes.push(`${RANK_LABELS[rank]}${suit}`);
    }
  }
  return codes;
})();

function parseCode(code) {
  const suit = code.slice(-1);
  const label = code.slice(0, -1);
  const rank = Number(Object.keys(RANK_LABELS).find((r) => RANK_LABELS[r] === label));
  return { rank, suit };
}

const _faceCache = new Map();
let _backCache = null;

export function getCardFaceSrc(code) {
  if (_faceCache.has(code)) return _faceCache.get(code);
  const { rank, suit } = parseCode(code);
  const src = `${ASSET_DIR}/${RANK_FILE_WORD[rank]}_of_${SUIT_FILE_WORD[suit]}.svg`;
  _faceCache.set(code, src);
  return src;
}

export function getCardBackSrc() {
  if (!_backCache) _backCache = `${ASSET_DIR}/back.svg`;
  return _backCache;
}

export function warmCardCache() {
  // Static files are cached by the browser's own HTTP cache once
  // requested; a lightweight prefetch just gets that cache warm before
  // the first card needs to render.
  for (const code of ALL_CARD_CODES) {
    const img = new Image();
    img.src = getCardFaceSrc(code);
  }
  const back = new Image();
  back.src = getCardBackSrc();
}

export function suitColor(suitKey) {
  return suitKey === "H" || suitKey === "D" ? "#df0000" : "#000000";
}

export function suitName(suitKey) {
  return SUIT_NAME[suitKey];
}

export const RANK_LABEL_MAP = RANK_LABELS;
