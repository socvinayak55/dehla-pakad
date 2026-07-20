// Thin wrapper around the vendored qrcode-generator library (see
// vendor/qrcode-generator.mjs and vendor/LICENSE-qrcode-generator.txt) -
// renders a join link to a <canvas> so a phone can scan straight into the
// lobby instead of someone typing the 5-letter code by hand.

import { qrcode } from "./vendor/qrcode-generator.mjs";

export function renderQrToCanvas(canvas, text, { cellSize = 5, margin = 3, dark = "#1c140d", light = "#ffffff" } = {}) {
  const qr = qrcode(0, "L"); // typeNumber 0 = auto-pick the smallest version that fits
  qr.addData(text);
  qr.make();

  const count = qr.getModuleCount();
  const size = (count + margin * 2) * cellSize;
  canvas.width = size;
  canvas.height = size;

  const ctx = canvas.getContext("2d");
  ctx.fillStyle = light;
  ctx.fillRect(0, 0, size, size);
  ctx.fillStyle = dark;
  for (let row = 0; row < count; row++) {
    for (let col = 0; col < count; col++) {
      if (!qr.isDark(row, col)) continue;
      ctx.fillRect((col + margin) * cellSize, (row + margin) * cellSize, cellSize, cellSize);
    }
  }
}
