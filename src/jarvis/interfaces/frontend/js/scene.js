// The scenes made of light: the network of the body, the galaxy of the memory, and a small brain.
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

export function fitCanvas(canvas, width, height) {
  canvas.width = Math.round(width * SCALE);
  canvas.height = Math.round(height * SCALE);
  const context = canvas.getContext("2d");
  context.setTransform(SCALE, 0, 0, SCALE, 0, 0);
  return context;
}

// The web of threads behind the elements. Always the same drawing for the same size.
function drawWeb(g, width, height, { x: cx, y: cy }, nodes) {
  const random = seeded(7);
  const rx = width * .5;
  const ry = height * .5;
  const small = width < 560;
  const at = (x, y) => [cx + x * rx, cy + y * ry];
  halo(g, cx, cy, rx * 1.4, ry * 1.5, "#0a4a78", .6);
  g.globalCompositeOperation = "lighter";
  for (let index = 0; index < 220; index += 1) {
    g.globalAlpha = .1 + .3 * random();
    g.fillStyle = random() > .9 ? "#ffcf9b" : "#4fbfe8";
    g.fillRect(random() * width, random() * height, 2 + random() * 9, 1.3);
  }
  g.strokeStyle = "#2fa9de";
  g.lineWidth = .8;
  for (const [side, target] of [[1, .4], [1, -.5], [-1, .35], [-1, -.3]]) {
    for (let index = 0; index < 18; index += 1) {
      const [x1, y1] = at(side * .3, (random() - .5) * .5);
      const [x2, y2] = at(side * 1.05, target + (random() - .5) * .4);
      g.globalAlpha = .08 + .14 * random();
      g.beginPath();
      g.moveTo(x1, y1);
      g.bezierCurveTo(x1 + (x2 - x1) * .4, y1 + (random() - .5) * 90, x1 + (x2 - x1) * .6, y2 + (random() - .5) * 50, x2, y2);
      g.stroke();
    }
  }
  const points = nodes.map(({ x, y }) => [x, y]);
  for (let index = 0; index < (small ? 80 : 150); index += 1) {
    const angle = random() * TURN;
    const reach = random() ** .75 * .84;
    points.push(at(Math.cos(angle) * reach * .9, Math.sin(angle) * reach));
  }
  g.strokeStyle = "#38bdf0";
  points.forEach((from, index) => {
    const near = points.map((to) => [Math.hypot(from[0] - to[0], from[1] - to[1]), to]).sort((a, b) => a[0] - b[0]);
    g.globalAlpha = .27;
    g.beginPath();
    for (const step of [1, 2, 3, 4, 8 + Math.floor(random() * 30), 8 + Math.floor(random() * 30)]) {
      if (!near[step]) continue;
      g.moveTo(...from);
      g.lineTo(...near[step][1]);
    }
    g.stroke();
    if (index % 2) {
      g.globalAlpha = .13;
      g.beginPath();
      g.moveTo(...from);
      g.lineTo(cx, cy);
      g.stroke();
    }
    g.globalAlpha = .7;
    g.fillStyle = "#9be8ff";
    g.beginPath();
    g.arc(...from, 1.2 + random() * 1.5, 0, TURN);
    g.fill();
  });
  // The large loops around the core, then the beam that crosses the scene.
  const loop = ([tx, ty], [a, b, c, d], [e, f, h, i]) => {
    for (let index = -2; index < 3; index += 1) {
      const shift = index * .022;
      neon(g, () => {
        g.beginPath();
        g.moveTo(cx, cy);
        g.bezierCurveTo(...at(a + shift, b + shift), ...at(c + shift, d - shift), ...at(tx, ty));
        g.bezierCurveTo(...at(e - shift, f + shift), ...at(h, i - shift), cx, cy);
        g.stroke();
      }, "#7fdcff", index ? .7 : 1.8, index ? .3 : .7);
    }
  };
  loop([-.84, -.62], [-.4, -.2, -1, -.35], [-.72, -.84, -.3, -.6]);
  loop([.74, .82], [.35, .2, .75, .5], [.6, 1.02, .14, .82]);
  loop([-.9, .78], [-.2, .35, -.88, .2], [-.95, .75, -.7, .65]);
  loop([.86, -.76], [.2, -.35, .86, -.2], [.9, -.75, .7, -.65]);
  for (let index = -3; index < 4; index += 1) {
    neon(g, () => {
      g.beginPath();
      g.moveTo(...at(-1.06, .98));
      g.quadraticCurveTo(cx + index * 9, cy + index * 9, ...at(1.06, -.98));
      g.stroke();
    }, "#a5ebff", index ? .7 : small ? 2 : 3.4, index ? .35 : .8);
  }
  halo(g, cx, cy, 120, 120, "#8fe6ff", .85);
  halo(g, cx, cy, 40, 40, "#ffffff", .9);
  g.globalCompositeOperation = "source-over";
}

// layout({ width, height }) places the buttons and returns { core, nodes, links }, in pixels.
// chosen() returns the links to light up: [{ x1, y1, x2, y2 }].
export function createNetwork(box, { layout, chosen, isBusy = () => false }) {
  const canvases = [0, 1, 2].map(() => {
    const canvas = document.createElement("canvas");
    canvas.className = "scene-layer";
    canvas.setAttribute("aria-hidden", "true");
    return canvas;
  });
  box.prepend(...canvases);
  let context = null;
  let lit = [];
  let dirty = [];
  let timer = 0;

  function paint() {
    const width = box.clientWidth;
    const height = box.clientHeight;
    // A hidden panel has no size: it is painted when it opens.
    if (!width || !height) return;
    const { core, nodes, links } = layout({ width, height });
    const g = fitCanvas(canvases[0], width, height);
    drawWeb(g, width, height, core, nodes);
    g.globalCompositeOperation = "lighter";
    for (const link of links) line(g, link, "#4cc8f5", 1, .55);
    context = fitCanvas(canvases[2], width, height);
    dirty = [];
    choose();
  }

  function line(g, { x1, y1, x2, y2 }, color, width, alpha) {
    neon(g, () => {
      g.beginPath();
      g.moveTo(x1, y1);
      g.lineTo(x2, y2);
      g.stroke();
    }, color, width, alpha);
  }

  // Choosing an element only redraws its links, not the web.
  function choose() {
    if (!context) return;
    const g = fitCanvas(canvases[1], box.clientWidth, box.clientHeight);
    lit = chosen();
    for (const link of lit) line(g, link, "#dff8ff", 1.8, 1);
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
      const width = box.clientWidth;
      const height = box.clientHeight;
      for (const shift of [0, .5]) {
        const done = (time / 6000 + shift) % 1;
        put(sprites.cyan, width * (1.03 * done - .03 * (1 - done)), height * (.99 * (1 - done) + .01 * done), 34, Math.sin(done * Math.PI));
      }
      for (const [index, link] of lit.slice(0, 16).entries()) {
        const done = (time / 2200 + index * .29) % 1;
        put(sprites.cyan, link.x1 + (link.x2 - link.x1) * done, link.y1 + (link.y2 - link.y1) * done, 22, Math.sin(done * Math.PI));
      }
    }
    schedule();
  }

  const running = () => context && box.clientWidth > 0 && !document.hidden && !reduced.matches && motionWanted();
  const schedule = () => { timer = window.setTimeout(() => window.requestAnimationFrame(move), isBusy() ? 1000 : FRAME); };

  const scene = {
    choose,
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
