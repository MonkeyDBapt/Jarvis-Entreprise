// The scenes made of light: the brain of the home screen and the galaxy of the memory. The body has its own file.
// A scene is painted once. After that only a few small lights move, at most
// 15 times per second, and never while a model needs the processor.
const MOTION_KEY = "valko-animation";
const FRAME = 66;
const TURN = Math.PI * 2;
const SCALE = Math.min(window.devicePixelRatio || 1, 1.5);
const CYAN = "#3fd8ff";
const PINK = "#e35cff";

const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
const scenes = new Set();
const watchers = [];

export function motionWanted() {
  return localStorage.getItem(MOTION_KEY) !== "off";
}

export function setMotion(active) {
  localStorage.setItem(MOTION_KEY, active ? "on" : "off");
  scenes.forEach((scene) => scene.restart());
  watchers.forEach((watch) => watch(active));
}

export function watchMotion(watch) {
  watchers.push(watch);
  watch(motionWanted());
}

const restartAll = () => scenes.forEach((scene) => scene.restart());
document.addEventListener("visibilitychange", restartAll);
reduced.addEventListener("change", restartAll);

// The brain is drawn in a square from -1 to 1.
const cerebrum = new Path2D("M-.92 .12C-1.02-.25-.78-.62-.42-.72-.1-.88 .38-.84 .64-.6 .92-.42 1.02-.08 .9 .16 .84 .3 .7 .36 .56 .33 .4 .4 .2 .34 .1 .42-.02 .56-.34 .56-.44 .4-.5 .3-.6 .34-.72 .32-.84 .3-.9 .24-.92 .12Z");
const cerebellum = new Path2D("M.2 .44C.34 .32 .72 .32 .84 .44 .88 .62 .66 .74 .46 .7 .3 .67 .2 .58 .2 .44Z");
const folds = [
  "M-.44 .36C-.34 .12-.1 .16 .1 .06 .24 0 .36-.04 .5-.14", "M.1-.81C.2-.66-.02-.56 .08-.4 .16-.28-.04-.2 .02-.02",
  "M-.14-.8C-.04-.64-.26-.56-.16-.4-.08-.28-.26-.18-.2 .02", "M-.42-.72C-.3-.58-.5-.48-.4-.34-.32-.22-.5-.14-.42 .04",
  "M-.8-.36C-.64-.42-.62-.24-.7-.14-.78-.02-.62 .06-.6 .18", "M-.62-.6C-.5-.5-.68-.42-.56-.3-.5-.2-.62-.12-.54 0",
  "M.36-.77C.44-.62 .26-.54 .34-.4 .42-.28 .24-.24 .28-.1", "M.62-.6C.62-.46 .46-.44 .52-.32 .6-.22 .76-.3 .84-.2",
  "M.88-.06C.72-.08 .72 .06 .6 .04 .46 .02 .46 .14 .3 .16", "M-.3 .46C-.2 .32-.04 .36 .06 .26 .16 .2 .3 .26 .44 .24",
  "M.72 .3C.66 .2 .78 .16 .74 .08", "M.26 .5C.42 .44 .62 .44 .8 .5", "M.28 .58C.44 .54 .62 .54 .78 .58"
].map((path) => new Path2D(path));

// Always the same points: a fixed seed keeps the brain identical on every screen.
export function seeded(seed) {
  return () => {
    seed = Math.imul(seed ^ seed >>> 15, 1 | seed) + 0x6D2B79F5 | 0;
    return ((seed ^ seed >>> 14) >>> 0) / 4294967296;
  };
}

const neurons = (() => {
  const context = document.createElement("canvas").getContext("2d");
  const random = seeded(11);
  const points = [];
  for (let attempt = 0; attempt < 5200 && points.length < 150; attempt += 1) {
    const x = random() * 2 - 1;
    const y = random() * 1.7 - .9;
    const inside = context.isPointInPath(cerebrum, x, y) || context.isPointInPath(cerebellum, x, y);
    if (inside && !points.some((point) => Math.hypot(point.x - x, point.y - y) < .085)) points.push({ x, y, light: random() });
  }
  return points;
})();

function glowSprite(color) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 36;
  const context = canvas.getContext("2d");
  const glow = context.createRadialGradient(18, 18, 0, 18, 18, 18);
  glow.addColorStop(0, "#fff");
  glow.addColorStop(.18, color);
  glow.addColorStop(.45, color + "55");
  glow.addColorStop(1, color + "00");
  context.fillStyle = glow;
  context.fillRect(0, 0, 36, 36);
  return canvas;
}
const sprites = { cyan: glowSprite(CYAN), pink: glowSprite(PINK) };
const neuronSprite = (point) => (point.x > .35 ? sprites.pink : sprites.cyan);

export function halo(g, x, y, rx, ry, color, alpha) {
  g.save();
  g.translate(x, y);
  g.scale(rx, ry);
  const glow = g.createRadialGradient(0, 0, 0, 0, 0, 1);
  glow.addColorStop(0, color);
  glow.addColorStop(1, color + "00");
  g.globalAlpha = alpha;
  g.fillStyle = glow;
  g.fillRect(-1, -1, 2, 2);
  g.restore();
}

// A neon line: the same stroke, wide and faint, then thin and bright. Much cheaper than a blur.
export function neon(g, stroke, color, width, alpha = 1) {
  g.strokeStyle = color;
  for (const [size, opacity] of [[7, .07], [3.4, .18], [1, 1]]) {
    g.globalAlpha = opacity * alpha;
    g.lineWidth = width * size;
    stroke();
  }
  g.globalAlpha = 1;
}

function drawBrain(g, x, y, size) {
  halo(g, x, y - .1 * size, 1.6 * size, 1.35 * size, "#2f6bff", .42);
  halo(g, x + .3 * size, y, 1.1 * size, size, "#a03cff", .3);
  g.save();
  g.translate(x, y);
  g.scale(size, size);
  const edge = g.createLinearGradient(-1, -.4, 1, .4);
  edge.addColorStop(0, "#35e0ff");
  edge.addColorStop(.5, "#5b9dff");
  edge.addColorStop(1, "#d264ff");
  const flesh = g.createRadialGradient(-.1, -.2, 0, 0, 0, 1.05);
  flesh.addColorStop(0, "#1a3a92");
  flesh.addColorStop(1, "#0a1038");
  g.fillStyle = flesh;
  g.fill(cerebellum);
  g.fill(cerebrum);
  g.globalCompositeOperation = "lighter";
  g.lineCap = "round";
  g.lineWidth = .8 / size;
  g.strokeStyle = edge;
  g.globalAlpha = .34;
  g.beginPath();
  neurons.forEach((from, index) => {
    for (const to of neurons.slice(index + 1)) {
      if (Math.hypot(from.x - to.x, from.y - to.y) >= .17) continue;
      g.moveTo(from.x, from.y);
      g.lineTo(to.x, to.y);
    }
  });
  g.stroke();
  for (const fold of folds) neon(g, () => g.stroke(fold), edge, 1.5 / size, .85);
  for (const outline of [cerebellum, cerebrum]) neon(g, () => g.stroke(outline), edge, 2 / size);
  for (const point of neurons) {
    const radius = (point.light > .8 ? 9 : 4.5) / size;
    g.globalAlpha = .35 + .65 * point.light;
    g.drawImage(neuronSprite(point), point.x - radius, point.y - radius, radius * 2, radius * 2);
  }
  g.restore();
}

export function fitCanvas(canvas, width, height) {
  canvas.width = Math.round(width * SCALE);
  canvas.height = Math.round(height * SCALE);
  const context = canvas.getContext("2d");
  context.setTransform(SCALE, 0, 0, SCALE, 0, 0);
  return context;
}

// What every scene shares: canvases of the right size, painted when the box appears or
// changes, and a last layer where only a few small lights move.
// paint(contexts, width, height) draws; move(put, time) places the lights with put(x, y, size, alpha, sprite).
export function createScene(box, { layers = 1, paint, move, isBusy = () => false }) {
  const canvases = Array.from({ length: layers + 1 }, () => {
    const canvas = document.createElement("canvas");
    canvas.className = "scene-layer";
    canvas.setAttribute("aria-hidden", "true");
    return canvas;
  });
  box.prepend(...canvases);
  let context = null;
  let dirty = [];
  let timer = 0;
  let size = "";

  function put(x, y, size, alpha, sprite = sprites.cyan) {
    context.globalAlpha = alpha;
    context.drawImage(sprite, x - size / 2, y - size / 2, size, size);
    dirty.push([x - size / 2 - 2, y - size / 2 - 2, size + 4]);
  }

  function clear() {
    for (const [x, y, size] of dirty) context.clearRect(x, y, size, size);
    dirty = [];
  }

  function frame(time) {
    timer = 0;
    if (!running()) return;
    // The lights stand still while Valko answers: the processor belongs to the model.
    if (!isBusy()) {
      clear();
      move(put, time);
    }
    schedule();
  }

  const running = () => context && box.clientWidth > 0 && !document.hidden && !reduced.matches && motionWanted();
  const schedule = () => { timer = window.setTimeout(() => window.requestAnimationFrame(frame), isBusy() ? 1000 : FRAME); };

  const scene = {
    paint() {
      const [width, height] = [box.clientWidth, box.clientHeight];
      // A hidden panel has no size: it is painted when it opens.
      if (!width || !height) return;
      size = width + "x" + height;
      const contexts = canvases.map((canvas) => fitCanvas(canvas, width, height));
      context = contexts.pop();
      dirty = [];
      paint(contexts, width, height);
      scene.restart();
    },
    restart() {
      if (context) clear();
      if (!timer && running()) schedule();
    }
  };
  scenes.add(scene);
  // Coming back to a screen changes nothing: only the lights start again.
  new ResizeObserver(() => (size === box.clientWidth + "x" + box.clientHeight ? scene.restart() : scene.paint())).observe(box);
  return scene;
}

function ring(g, x, y, radius, flat, from = 0, to = TURN) {
  g.beginPath();
  g.ellipse(x, y, radius, radius * flat, 0, from, to);
  g.stroke();
}

function drawFloor(g, width, height, horizon) {
  const depth = height - horizon;
  g.save();
  g.strokeStyle = "#5a48d8";
  g.lineWidth = 1;
  for (let index = 1; index < 14; index += 1) {
    const near = (index / 14) ** 2;
    g.globalAlpha = .05 + .2 * near;
    g.beginPath();
    g.moveTo(0, horizon + depth * near);
    g.lineTo(width, horizon + depth * near);
    g.stroke();
  }
  g.globalAlpha = .13;
  g.beginPath();
  for (let index = -16; index <= 16; index += 1) {
    g.moveTo(width / 2 + index * width * .035, horizon);
    g.lineTo(width / 2 + index * width * .17, height);
  }
  g.stroke();
  g.restore();
  const mist = g.createLinearGradient(0, horizon - 2, 0, horizon + depth * .5);
  mist.addColorStop(0, "#060817");
  mist.addColorStop(1, "#06081700");
  g.fillStyle = mist;
  g.fillRect(0, horizon - 2, width, depth * .5);
}

function drawPlatform(g, x, y, radius, flat) {
  halo(g, x, y, radius * 1.9, radius * 1.2, "#2a6cff", .45);
  g.fillStyle = "#090c26";
  g.beginPath();
  g.ellipse(x, y + radius * .14, radius, radius * flat, 0, 0, TURN);
  g.fill();
  const top = g.createLinearGradient(x - radius, 0, x + radius, 0);
  top.addColorStop(0, "#142a66");
  top.addColorStop(.5, "#1d3f95");
  top.addColorStop(1, "#3a1c78");
  g.fillStyle = top;
  g.beginPath();
  g.ellipse(x, y, radius, radius * flat, 0, 0, TURN);
  g.fill();
  g.save();
  g.globalCompositeOperation = "lighter";
  neon(g, () => ring(g, x, y + radius * .14, radius, flat, 0, Math.PI), PINK, 2);
  neon(g, () => ring(g, x, y, radius, flat), CYAN, 2.4);
  neon(g, () => ring(g, x, y, radius * .76, flat), "#9a78ff", 1.6);
  neon(g, () => ring(g, x, y, radius * .46, flat), "#9beeff", 1.5);
  g.setLineDash([3, 9]);
  neon(g, () => ring(g, x, y, radius * .88, flat), CYAN, 1.6, .6);
  g.setLineDash([]);
  halo(g, x, y, radius * .7, radius * .7 * flat, "#8ff0ff", .75);
  const rise = g.createLinearGradient(0, y - radius * .95, 0, y);
  rise.addColorStop(0, CYAN + "00");
  rise.addColorStop(1, CYAN);
  g.globalAlpha = .24;
  g.fillStyle = rise;
  g.beginPath();
  g.moveTo(x - radius * .62, y - radius * .95);
  g.lineTo(x + radius * .62, y - radius * .95);
  g.lineTo(x + radius * .4, y);
  g.lineTo(x - radius * .4, y);
  g.fill();
  g.restore();
}

// The heart of the home screen: the brain above its platform.
export function createBrain(box, isBusy) {
  let twinkles = [];
  return createScene(box, {
    isBusy,
    paint([g], width, height) {
      const [cx, cy] = [width / 2, height * .645];
      const size = Math.min(width * .3, 118, height * .235);
      const top = cy - size * .98;
      drawFloor(g, width, height, height * .5);
      drawPlatform(g, cx, cy, Math.min(width * .33, 130), .36);
      drawBrain(g, cx, top, size);
      twinkles = neurons.filter((point) => point.light > .72)
        .map((point, index) => ({ x: cx + point.x * size, y: top + point.y * size, start: index * 1.7, sprite: neuronSprite(point) }));
    },
    move(put, time) {
      for (const light of twinkles) {
        const level = Math.sin(time / 700 + light.start);
        if (level > .35) put(light.x, light.y, 20, (level - .35) * 1.4, light.sprite);
      }
    }
  });
}

// The galaxy: a bright heart, green and gold threads, and one globe for each real memory.
export function drawGalaxy(g, width, height, globes) {
  const random = seeded(5);
  const cx = width / 2;
  const cy = height / 2;
  const reach = Math.min(width, height);
  const wide = width > height ? 1.12 : 1;
  g.globalCompositeOperation = "lighter";
  for (let index = 0; index < 2200; index += 1) {
    const angle = random() * TURN;
    const far = reach * (.2 + .5 * random() ** .7) * wide;
    g.globalAlpha = .1 + .45 * random();
    g.fillStyle = random() > .93 ? "#d9a05b" : "#8fb9b4";
    g.fillRect(cx + Math.cos(angle) * far * 1.1, cy + Math.sin(angle) * far * .92, 1.3, 1.3);
  }
  const globe = (x, y, radius, color, count, alpha) => {
    halo(g, x, y, radius * 1.25, radius * 1.25, color, .28 * alpha);
    const dots = Array.from({ length: count }, () => {
      // Points spread over a sphere seen from the front.
      const level = random() * 2 - 1;
      return [x + Math.sqrt(1 - level * level) * Math.cos(random() * TURN) * radius, y + level * radius];
    });
    g.fillStyle = g.strokeStyle = color;
    g.lineWidth = .6;
    g.globalAlpha = .3 * alpha;
    g.beginPath();
    dots.forEach((dot, index) => {
      g.moveTo(...dot);
      g.lineTo(...dots[(index * 7 + 3) % count]);
    });
    g.stroke();
    g.globalAlpha = .85 * alpha;
    for (const [px, py] of dots) g.fillRect(px, py, 1.6, 1.6);
  };
  for (let index = 0; index < 110; index += 1) {
    const angle = random() * TURN;
    const far = reach * (.21 + .23 * random());
    globe(cx + Math.cos(angle) * far * 1.08, cy + Math.sin(angle) * far, 3 + random() * 6, "#4f8f88", 12, .5);
  }
  halo(g, cx, cy, reach * .27, reach * .27, "#2f8f8c", .7);
  for (let index = 0; index < 560; index += 1) {
    const angle = random() * TURN;
    const far = reach * (.05 + .16 * random() ** .8);
    const bend = angle + (random() - .5) * .9;
    const gold = random() > .88;
    g.globalAlpha = gold ? .55 : .3;
    g.lineWidth = gold ? 1.3 : .8;
    g.strokeStyle = g.fillStyle = gold ? "#e0a04c" : random() > .5 ? "#69d6b8" : "#7fd0ea";
    const [x, y] = [cx + Math.cos(angle) * far, cy + Math.sin(angle) * far];
    g.beginPath();
    g.moveTo(cx + Math.cos(bend) * 8, cy + Math.sin(bend) * 8);
    g.quadraticCurveTo(cx + Math.cos(bend) * far * .6, cy + Math.sin(bend) * far * .6, x, y);
    g.stroke();
    g.globalAlpha = .8;
    g.fillRect(x, y, 1.8, 1.8);
  }
  halo(g, cx, cy, reach * .12, reach * .12, "#a6f0f5", .9);
  halo(g, cx, cy, reach * .05, reach * .05, "#ffffff", .8);
  for (const { x, y, radius, color } of globes) {
    g.globalAlpha = .35;
    g.lineWidth = 1;
    g.strokeStyle = color;
    g.beginPath();
    g.moveTo(cx, cy);
    g.quadraticCurveTo((cx + x) / 2 + 20, (cy + y) / 2 - 20, x, y);
    g.stroke();
    globe(x, y, radius, color, 80, 1);
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = "source-over";
}
