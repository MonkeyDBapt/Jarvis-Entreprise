// The night scenes: a brain made of light on its platform, and what surrounds it.
// The whole scene is painted once. After that only a few small lights move, at
// most 15 times per second, and never while a model needs the processor.
const MOTION_KEY = "valko-animation";
const FRAME = 66;
const TURN = Math.PI * 2;
const SCALE = Math.min(window.devicePixelRatio || 1, 1.5);
const CYAN = "#3fd8ff";
const PINK = "#e35cff";
const AMBER = "#ffc65c";
const toneColors = { ok: "#43e6b0", ask: AMBER, bad: "#ff8d9f", off: "#7b86ae" };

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
function seeded(seed) {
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
const sprites = { cyan: glowSprite(CYAN), pink: glowSprite(PINK), amber: glowSprite(AMBER) };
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

function ring(g, x, y, radius, flat, from = 0, to = TURN) {
  g.beginPath();
  g.ellipse(x, y, radius, radius * flat, 0, from, to);
  g.stroke();
}

export function drawBrain(g, x, y, size) {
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

function drawPedestal(g, x, y, size, selected, tones) {
  const diamond = (dy, zoom) => {
    g.beginPath();
    g.moveTo(x, y + dy - size * .5 * zoom);
    g.lineTo(x + size * zoom, y + dy);
    g.lineTo(x, y + dy + size * .5 * zoom);
    g.lineTo(x - size * zoom, y + dy);
    g.closePath();
  };
  halo(g, x, y, size * 2.1, size * 1.4, selected ? CYAN : "#8a3cff", selected ? .5 : .32);
  diamond(size * .36, 1.18);
  g.fillStyle = "#0b0b26";
  g.fill();
  neon(g, () => g.stroke(), selected ? CYAN : "#b04dff", 1.3, .8);
  g.fillStyle = "#14123c";
  g.beginPath();
  g.moveTo(x - size, y);
  g.lineTo(x, y + size * .5);
  g.lineTo(x + size, y);
  g.lineTo(x + size, y + size * .2);
  g.lineTo(x, y + size * .7);
  g.lineTo(x - size, y + size * .2);
  g.fill();
  diamond(0, 1);
  g.fillStyle = selected ? "#1d5fae" : "#231c62";
  g.fill();
  neon(g, () => g.stroke(), selected ? "#9beeff" : PINK, 1.5);
  // One light for each real element, with the colour of its state.
  tones.forEach((tone, index) => {
    const place = (index + 1) / (tones.length + 1) * 2 - 1;
    const px = x + place * size * .92;
    const py = y + size * .1 + size * .5 * (1 - Math.abs(place * .92));
    if (tone !== "off") halo(g, px, py, 7, 7, toneColors[tone], .7);
    g.fillStyle = toneColors[tone];
    g.beginPath();
    g.arc(px, py, Math.max(1.8, size * .055), 0, TURN);
    g.fill();
  });
}

// From the edge of the platform to the inner corner of a pedestal, so that the
// beam never crosses its name or its icon.
function beamPath(cx, cy, radius, flat, x, y, size, small) {
  const middle = Math.abs(x - cx) < 2;
  const ex = middle ? x : x + Math.sign(cx - x) * size * 1.22;
  const ey = middle ? y - size * .62 - (small ? 34 : 44) : y;
  const angle = Math.atan2((ey - cy) / flat, ex - cx);
  return { x1: cx + Math.cos(angle) * radius * 1.03, y1: cy + Math.sin(angle) * radius * flat * 1.03 + radius * .05, x2: ex, y2: ey };
}

function drawBeam(g, beam, selected, waiting, small) {
  const length = Math.hypot(beam.x2 - beam.x1, beam.y2 - beam.y1) || 1;
  const nx = -(beam.y2 - beam.y1) / length;
  const ny = (beam.x2 - beam.x1) / length;
  const color = g.createLinearGradient(beam.x1, beam.y1, beam.x2, beam.y2);
  color.addColorStop(0, "#7fe9ff");
  color.addColorStop(1, waiting ? AMBER : "#b04dff");
  for (const offset of small ? [0] : [-4, 0, 4]) {
    neon(g, () => {
      g.beginPath();
      g.moveTo(beam.x1 + nx * offset, beam.y1 + ny * offset);
      g.lineTo(beam.x2 + nx * offset, beam.y2 + ny * offset);
      g.stroke();
    }, color, offset ? .8 : selected ? 3.4 : 1.9, offset ? .55 : selected ? 1 : .75);
  }
}

export function fitCanvas(canvas, width, height) {
  canvas.width = Math.round(width * SCALE);
  canvas.height = Math.round(height * SCALE);
  const context = canvas.getContext("2d");
  context.setTransform(SCALE, 0, 0, SCALE, 0, 0);
  return context;
}

// spots() returns the pedestals: { x, y, tones, selected, waiting }, x and y from 0 to 1.
// onLayout receives the sizes, so that the page can place its buttons on the scene.
export function createScene(box, { spots = () => [], isBusy = () => false, onLayout = () => {} } = {}) {
  const [back, front] = [document.createElement("canvas"), document.createElement("canvas")];
  for (const canvas of [front, back]) {
    canvas.className = "scene-layer";
    canvas.setAttribute("aria-hidden", "true");
    box.prepend(canvas);
  }
  let context = null;
  let beams = [];
  let twinkles = [];
  let dirty = [];
  let timer = 0;

  function paint() {
    const width = box.clientWidth;
    const height = box.clientHeight;
    // A hidden panel has no size: it is painted when it opens.
    if (!width || !height) return;
    const g = fitCanvas(back, width, height);
    context = fitCanvas(front, width, height);
    dirty = [];
    const pedestals = spots();
    const alone = !pedestals.length;
    const small = width < 560;
    const flat = .36;
    const cx = width / 2;
    const radius = alone ? Math.min(width * .33, 130) : small ? width * .17 : Math.min(width * .185, height * .27);
    const cy = height * (alone ? .645 : .575);
    const size = alone ? Math.min(width * .3, 118, height * .235) : small ? width * .19 : Math.min(width * .165, height * .235);
    const top = cy - size * .98;
    const step = small ? 24 : Math.min(44, width * .052);

    drawFloor(g, width, height, height * (alone ? .5 : .36));
    beams = pedestals.map((spot, index) => ({
      ...beamPath(cx, cy, radius, flat, width * spot.x, height * spot.y, step, small),
      sprite: spot.waiting ? sprites.amber : sprites.cyan, start: index * .29 % 1
    }));
    g.save();
    g.globalCompositeOperation = "lighter";
    if (!alone) neon(g, () => ring(g, cx, cy, width * .31, .62), "#3f63d8", 1, .4);
    beams.forEach((beam, index) => drawBeam(g, beam, pedestals[index].selected, pedestals[index].waiting, small));
    g.restore();
    for (const spot of pedestals) drawPedestal(g, width * spot.x, height * spot.y, step, spot.selected, spot.tones);
    drawPlatform(g, cx, cy, radius, flat);
    drawBrain(g, cx, top, size);
    twinkles = neurons.filter((point) => point.light > .72)
      .map((point, index) => ({ x: cx + point.x * size, y: top + point.y * size, start: index * 1.7, sprite: neuronSprite(point) }));
    onLayout({ width, height, small, step, core: { x: cx, y: top, size } });
  }

  function put(sprite, x, y, size, alpha) {
    context.globalAlpha = alpha;
    context.drawImage(sprite, x - size / 2, y - size / 2, size, size);
    dirty.push([x - size / 2 - 2, y - size / 2 - 2, size + 4]);
  }

  function move(time) {
    timer = 0;
    if (!running()) return;
    // The lights stand still while Valko answers: the processor belongs to the model.
    if (!isBusy()) {
      for (const [x, y, size] of dirty) context.clearRect(x, y, size, size);
      dirty = [];
      for (const beam of beams) {
        for (const shift of [0, .5]) {
          const done = (time / 3600 + beam.start + shift) % 1;
          put(beam.sprite, beam.x1 + (beam.x2 - beam.x1) * done, beam.y1 + (beam.y2 - beam.y1) * done, 22, Math.sin(done * Math.PI));
        }
      }
      for (const light of twinkles) {
        const level = Math.sin(time / 700 + light.start);
        if (level > .35) put(light.sprite, light.x, light.y, 20, (level - .35) * 1.4);
      }
    }
    schedule();
  }

  const running = () => context && box.clientWidth > 0 && !document.hidden && !reduced.matches && motionWanted();
  const schedule = () => { timer = window.setTimeout(() => window.requestAnimationFrame(move), isBusy() ? 1000 : FRAME); };

  const scene = {
    paint() {
      paint();
      scene.restart();
    },
    restart() {
      if (context) {
        context.clearRect(0, 0, box.clientWidth, box.clientHeight);
        dirty = [];
      }
      if (!timer && running()) schedule();
    }
  };
  scenes.add(scene);
  new ResizeObserver(() => scene.paint()).observe(box);
  return scene;
}
