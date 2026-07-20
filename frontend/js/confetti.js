// Lightweight DOM confetti burst - no canvas, no dependency: a handful of
// absolutely-positioned divs animated with a CSS keyframe (see
// .confetti-piece in style.css), removed once the animation finishes.

const COLORS = ["#c79a3e", "#e0c481", "#c15a34", "#4356a3", "#f3ead8"];

export function burstConfetti(container, { count = 90, durationMs = 2600 } = {}) {
  if (!container) return;
  container.classList.remove("hidden");
  const width = window.innerWidth;

  for (let i = 0; i < count; i++) {
    const piece = document.createElement("div");
    piece.className = "confetti-piece";
    const size = 6 + Math.random() * 8;
    const isCircle = Math.random() < 0.4;
    piece.style.width = `${size}px`;
    piece.style.height = `${isCircle ? size : size * 2.4}px`;
    piece.style.left = `${Math.random() * width}px`;
    piece.style.background = COLORS[(Math.random() * COLORS.length) | 0];
    if (isCircle) piece.style.borderRadius = "50%";
    piece.style.setProperty("--drift", `${(Math.random() - 0.5) * 220}px`);
    piece.style.setProperty("--spin", `${(Math.random() < 0.5 ? -1 : 1) * (360 + Math.random() * 720)}deg`);
    const dur = durationMs * (0.7 + Math.random() * 0.5);
    piece.style.animationDuration = `${dur}ms`;
    piece.style.animationDelay = `${Math.random() * 300}ms`;
    container.appendChild(piece);
    setTimeout(() => piece.remove(), dur + 400);
  }

  setTimeout(() => {
    if (!container.querySelector(".confetti-piece")) container.classList.add("hidden");
  }, durationMs + 800);
}
