// The network of the body: a dense web of electric blue threads, a few thick cables that
// cross and loop, fibres coming from the edges, and one glass sphere for each real element.
// Everything is painted once; then only small lights run along the cables.
import { createScene, fitCanvas, halo, seeded } from "./scene.js";

const TURN = Math.PI * 2;
const SPHERE = 128;
// The cables, from 0 to 1 in the area above the control desk. The first one crosses everything.
const cablePaths = [
  { width: 1, points: [[-.06, 1], [.085, .87], [.31, .74], [.5, .565], [.66, .4], [.87, .2]] },
  { width: .62, points: [[.5, .565], [.36, .49], [.205, .385], [.125, .27], [.2, .2], [.37, .265], [.5, .38], [.5, .565]] },
  { width: .46, points: [[.5, .565], [.545, .7], [.59, .87], [.68, .955], [.785, .93], [.745, .8], [.64, .68], [.5, .565]] },
  { width: .4, points: [[.085, .87], [.06, .74], [.13, .66], [.27, .645], [.4, .6], [.5, .565]] }
];

// Colours of a sphere: body, edge, spark.
const glassTones = {
  ok: ["#0a4f86", "#58d2ff", "#2fb4ff"], off: ["#22384a", "#8fb0c2", "#5f8296"],
  ask: ["#7a4a04", "#ffd27a", "#ffb02e"], bad: ["#7a1430", "#ff9db0", "#ff4f74"]
};
const glass = new Map();

// A sphere of dark glass: a lit web inside, a thin bright edge, and two reflections.
function sphere(tone) {
  if (glass.has(tone)) return glass.get(tone);
  const [body, edge, spark] = glassTones[tone];
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SPHERE;
  const g = canvas.getContext("2d");
  const random = seeded(23);
  const [c, r] = [SPHERE / 2, SPHERE / 2 - 5];
  g.beginPath();
  g.arc(c, c, r, 0, TURN);
  g.fillStyle = "#020a14";
  g.fill();
  g.save();
  g.clip();
  g.globalCompositeOperation = "lighter";
  halo(g, c - r * .35, c + r * .45, r * .95, r * .8, spark, .75);
  halo(g, c, c, r, r, body, .9);
  const points = Array.from({ length: 34 }, () => {
    const [angle, far] = [random() * TURN, Math.sqrt(random()) * r * .9];
    return [c + Math.cos(angle) * far, c + Math.sin(angle) * far];
  });
  g.strokeStyle = edge;
  g.lineWidth = .9;
  g.globalAlpha = .38;
  g.beginPath();
  points.forEach((from, index) => {
    for (const step of [1, 5]) {
      g.moveTo(...from);
      g.quadraticCurveTo(c, c, ...points[(index + step) % points.length]);
    }
  });
  g.stroke();
  g.fillStyle = edge;
  g.globalAlpha = .8;
  for (const [x, y] of points) g.fillRect(x - .8, y - .8, 1.6, 1.6);
  halo(g, c, c, r * .5, r * .5, spark, .95);
  halo(g, c, c, r * .17, r * .17, "#ffffff", 1);
  // The windows of the room, reflected at the top, and their echo at the bottom.
  g.fillStyle = "#e9fbff";
  for (const [x, y, w, h, alpha] of [[-.42, -.78, .34, .2, .6], [-.02, -.86, .3, .19, .42], [-.7, -.5, .18, .24, .34], [.34, .56, .24, .12, .4], [.52, .34, .14, .2, .3]]) {
    g.globalAlpha = alpha;
    g.beginPath();
    g.moveTo(c + x * r, c + (y + h * .35) * r);
    g.quadraticCurveTo(c + (x + w / 2) * r, c + (y - h * .25) * r, c + (x + w) * r, c + y * r);
    g.lineTo(c + (x + w * .86) * r, c + (y + h) * r);
    g.quadraticCurveTo(c + (x + w / 2) * r, c + (y + h * .75) * r, c + (x + w * .16) * r, c + (y + h * 1.25) * r);
    g.fill();
  }
  g.restore();
  const rim = g.createLinearGradient(0, 0, SPHERE, SPHERE);
  for (const [stop, color] of [[0, "#f2fdff"], [.3, edge], [.62, body], [.85, edge], [1, "#ffffff"]]) rim.addColorStop(stop, color);
  g.strokeStyle = rim;
  g.lineWidth = 3;
  g.beginPath();
  g.arc(c, c, r - 1, 0, TURN);
  g.stroke();
  glass.set(tone, canvas);
  return canvas;
}

// The same sphere as an element, for the buttons placed on the scene.
export function glassSphere(tone) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SPHERE;
  canvas.setAttribute("aria-hidden", "true");
  canvas.getContext("2d").drawImage(sphere(tone), 0, 0);
  return canvas;
}

// A smooth line through the points, as many short segments.
function smooth(points, detail = 22) {
  const line = [];
  for (let index = 0; index < points.length - 1; index += 1) {
    const [a, b, c, d] = [points[Math.max(0, index - 1)], points[index], points[index + 1], points[Math.min(points.length - 1, index + 2)]];
    for (let step = 0; step < detail; step += 1) {
      const t = step / detail;
      line.push([0, 1].map((axis) => .5 * (2 * b[axis] + (c[axis] - a[axis]) * t + (2 * a[axis] - 5 * b[axis] + 4 * c[axis] - d[axis]) * t * t +
        (3 * b[axis] - a[axis] - 3 * c[axis] + d[axis]) * t * t * t)));
    }
  }
  line.push(points[points.length - 1]);
  return line;
}

function trace(g, line, shift = () => 0) {
  g.beginPath();
  line.forEach(([x, y], index) => {
    const [before, after] = [line[Math.max(0, index - 1)], line[Math.min(line.length - 1, index + 1)]];
    const length = Math.hypot(after[0] - before[0], after[1] - before[1]) || 1;
    const far = shift(index / (line.length - 1));
    g.lineTo(x - (after[1] - before[1]) / length * far, y + (after[0] - before[0]) / length * far);
  });
  g.stroke();
}

// A bright heart, a wide glow, and loose strands around it.
function drawCable(g, line, width, random) {
  g.lineCap = g.lineJoin = "round";
  for (const [size, alpha, color] of [[40, .05, "#0a5cff"], [25, .09, "#0d7dff"], [14, .2, "#1a9cff"], [7, .42, "#38c0ff"], [2.6, .95, "#c9f5ff"]]) {
    g.globalAlpha = alpha;
    g.strokeStyle = color;
    g.lineWidth = Math.max(1, size * width);
    trace(g, line);
  }
  for (let index = 0; index < 20; index += 1) {
    const [far, turns, start] = [(random() - .5) * 46 * width, 1 + random() * 2, random() * TURN];
    g.globalAlpha = .25 + random() * .45;
    g.strokeStyle = random() > .5 ? "#2aa8ff" : "#7fe0ff";
    g.lineWidth = .6 + random() * .8;
    trace(g, line, (t) => far * (.35 + .65 * Math.sin(t * Math.PI)) + Math.sin(t * TURN * turns + start) * 4 * width);
  }
  g.fillStyle = "#d8f8ff";
  for (let index = 0; index < 70 * width; index += 1) {
    const [x, y] = line[Math.floor(random() * line.length)];
    const size = 1 + random() * 2;
    g.globalAlpha = .4 + random() * .6;
    g.fillRect(x + (random() - .5) * 44 * width, y + (random() - .5) * 44 * width, size, size);
  }
}

// Faint technical details in the dark: arcs, slabs, dashes and small blocks of signs.
function drawRoom(g, width, height, [cx, cy], random) {
  g.strokeStyle = "#2b7fa6";
  for (let index = 0; index < 13; index += 1) {
    const start = random() * TURN;
    g.globalAlpha = .1 + random() * .14;
    g.lineWidth = random() > .75 ? 5 : 1;
    g.setLineDash(random() > .5 ? [2 + random() * 26, 4 + random() * 12] : []);
    g.beginPath();
    g.ellipse(cx, cy, width * (.36 + index * .021), height * (.5 + index * .035), 0, start, start + .3 + random() * .9);
    g.stroke();
  }
  g.setLineDash([]);
  for (let index = 0; index < 46; index += 1) {
    const angle = random() * TURN;
    const [far, long] = [.62 + random() * .5, .05 + random() * .16];
    const slab = random() > .8;
    g.globalAlpha = slab ? .13 : .2;
    g.lineWidth = slab ? 5 + random() * 10 : .8;
    g.beginPath();
    g.moveTo(cx + Math.cos(angle) * far * width * .6, cy + Math.sin(angle) * far * height * .75);
    g.lineTo(cx + Math.cos(angle) * (far + long) * width * .6, cy + Math.sin(angle) * (far + long) * height * .75);
    g.stroke();
  }
  for (let index = 0; index < 26; index += 1) {
    const [x, y] = [random() * width, random() * height];
    const [rows, columns] = [1 + Math.floor(random() * 4), 3 + Math.floor(random() * 7)];
    g.fillStyle = random() > .9 ? "#ffa95c" : "#58c8ee";
    g.globalAlpha = .2 + random() * .3;
    for (let row = 0; row < rows; row += 1) {
      for (let column = 0; column < columns; column += 1) if (random() > .3) g.fillRect(x + column * 5, y + row * 5, 1 + random() * 3, 1.6);
    }
  }
  for (let index = 0; index < 150; index += 1) {
    g.fillStyle = random() > .95 ? "#ffb877" : "#7fdcff";
    g.globalAlpha = .15 + random() * .5;
    g.fillRect(random() * width, random() * height, 1 + random() * (random() > .85 ? 9 : 1.5), 1.2);
  }
}

// Fibres that enter by an edge, spread, and tighten near the web.
function drawFibres(g, from, spread, middle, to, count, random) {
  for (let index = 0; index < count; index += 1) {
    const side = random() - .5;
    const line = smooth([
      [from[0] + spread[0] * side, from[1] + spread[1] * side],
      [middle[0] + spread[0] * side * .7 + (random() - .5) * 16, middle[1] + spread[1] * side * .7 + (random() - .5) * 16],
      [to[0] + (random() - .5) * 60, to[1] + (random() - .5) * 60]
    ], 14);
    g.globalAlpha = .14 + random() * .4;
    g.strokeStyle = random() > .6 ? "#74dcff" : "#1f97e0";
    g.lineWidth = .5 + random();
    trace(g, line, (t) => Math.sin(t * 5 + side * 9) * 6);
    g.fillStyle = "#c3f2ff";
    g.globalAlpha = .75;
    for (let dot = 0; dot < 3; dot += 1) {
      const [x, y] = line[Math.floor(random() * line.length)];
      g.fillRect(x, y, 1.8, 1.8);
    }
  }
}

// layout({ width, height }) places the buttons and returns { area, nodes, links }, in pixels:
// area is what the web may fill, and a node with a target gets rings around it.
// chosen() returns the links to light up: [{ x1, y1, x2, y2 }].
export function createNetwork(box, { layout, chosen, isBusy }) {
  let painted = "";
  let front = null;
  let lit = [];
  let cables = [];

  function drawWeb(g, width, height, { area, nodes, links }) {
    const random = seeded(7);
    const at = ([x, y]) => [x * area.width, y * area.height];
    const heart = at([.5, .565]);
    const unit = Math.min(area.width / 1.5, area.height);
    g.fillStyle = "#01040a";
    g.fillRect(0, 0, width, height);
    halo(g, ...heart, area.width * .62, area.height * .8, "#06305c", .75);
    g.globalCompositeOperation = "lighter";
    drawRoom(g, width, height, heart, random);
    const fibres = (from, spread, middle, to, count) => drawFibres(g, from, spread, at(middle), at(to), count, random);
    fibres([-10, area.height * .72], [0, area.height * .26], [.2, .7], [.42, .6], 34);
    fibres([width + 10, area.height * .36], [0, area.height * .26], [.86, .42], [.7, .42], 34);
    fibres([width + 10, area.height * .74], [0, area.height * .3], [.85, .64], [.64, .56], 26);
    fibres([area.width * .67, -10], [area.width * .08, 0], [.63, .16], [.57, .42], 24);

    // The web is densest around the heart. Flat screens get a wide one.
    const points = Array.from({ length: unit < 340 ? 110 : 190 }, () => {
      const [angle, far] = [random() * TURN, (random() + random() * random()) * .5];
      return [heart[0] + Math.cos(angle) * far * area.width * .37, heart[1] + Math.sin(angle) * far * area.height * .58];
    });
    const nearest = ([x, y]) => points.map((point) => [Math.hypot(point[0] - x, point[1] - y), point]).sort((a, b) => a[0] - b[0]).map(([, point]) => point);
    for (const [shade, share, alpha] of [["#167fd0", 5, .42], ["#45c4f7", 3, .36]]) {
      g.strokeStyle = shade;
      g.lineWidth = .8;
      g.globalAlpha = alpha;
      g.beginPath();
      for (const point of points) {
        const near = nearest(point);
        for (let index = 0; index < share; index += 1) {
          g.moveTo(...point);
          g.lineTo(...near[1 + Math.floor(random() * (index ? 26 : 5))]);
        }
      }
      g.stroke();
    }
    // Every real element throws a fan of threads into the web.
    for (const node of nodes) {
      const near = nearest([node.x, node.y]);
      g.strokeStyle = "#3dbcf5";
      g.lineWidth = .8;
      for (let index = 0; index < 15; index += 1) {
        const target = near[Math.floor(random() * Math.min(near.length, 70))];
        g.globalAlpha = .2 + random() * .4;
        g.beginPath();
        g.moveTo(node.x, node.y);
        g.lineTo(...target);
        g.stroke();
      }
    }
    // Curled threads at the heart.
    g.strokeStyle = "#59d0ff";
    for (let index = 0; index < 90; index += 1) {
      const spot = () => [heart[0] + (random() - .5) * area.width * .26, heart[1] + (random() - .5) * area.height * .42];
      g.globalAlpha = .12 + random() * .3;
      g.lineWidth = .5 + random() * .7;
      g.beginPath();
      g.moveTo(...spot());
      g.bezierCurveTo(...spot(), ...spot(), ...spot());
      g.stroke();
    }
    for (const [index, [x, y]] of points.entries()) {
      if (index % 5) {
        g.globalAlpha = .85;
        g.fillStyle = "#b5efff";
        g.fillRect(x - 1, y - 1, 2, 2);
      } else {
        const size = 8 + random() * random() * 22;
        g.globalAlpha = .9;
        g.drawImage(sphere("ok"), x - size / 2, y - size / 2, size, size);
      }
    }
    for (const link of links) {
      for (const [size, alpha, color] of [[7, .09, "#1a9cff"], [3, .22, "#2fb4ff"], [1.1, .85, "#a9ebff"]]) {
        g.globalAlpha = alpha;
        g.strokeStyle = color;
        g.lineWidth = size;
        trace(g, [[link.x1, link.y1], [link.x2, link.y2]]);
      }
    }
    cables = cablePaths.map(({ width: size, points: path }) => ({ size, line: smooth(path.map(at)) }));
    const scale = Math.min(1, unit / 520);
    for (const { size, line } of cables) drawCable(g, line, size * scale, random);
    halo(g, ...heart, unit * .3, unit * .3, "#1f9dff", .6);
    halo(g, ...heart, unit * .12, unit * .12, "#8fe6ff", .7);
    // The main spheres glow, and one of them is in the sights.
    for (const node of nodes) {
      halo(g, node.x, node.y, node.size * 1.05, node.size * 1.05, "#1fa2ff", .42);
      if (!node.target) continue;
      g.strokeStyle = "#45d3f5";
      for (const [reach, thick, start, long, alpha] of [[.72, 1, 0, TURN, .35], [.86, 6, -1.4, 1.1, .75], [.86, 6, .1, .4, .55], [.98, 1.4, 2.2, 2.2, .6], [1.08, 3, -.9, .8, .7], [1.08, 1, .6, 3, .35]]) {
        g.globalAlpha = alpha;
        g.lineWidth = thick * scale;
        g.beginPath();
        g.arc(node.x, node.y, node.size * reach, start, start + long);
        g.stroke();
      }
    }
    g.globalCompositeOperation = "source-over";
    g.globalAlpha = 1;
  }

  // Choosing an element only redraws its links, not the web.
  function choose() {
    if (!front) return;
    const g = front;
    g.clearRect(0, 0, box.clientWidth, box.clientHeight);
    lit = chosen();
    for (const { x1, y1, x2, y2 } of lit) {
      for (const [size, alpha, color] of [[12, .16, "#1a9cff"], [5, .4, "#54cdff"], [2, 1, "#eafbff"]]) {
        g.globalAlpha = alpha;
        g.strokeStyle = color;
        g.lineWidth = size;
        trace(g, [[x1, y1], [x2, y2]]);
      }
    }
  }

  const scene = createScene(box, {
    layers: 2,
    isBusy,
    paint([back, links], width, height) {
      front = links;
      const plan = layout({ width, height });
      painted = JSON.stringify([width, height, plan]);
      drawWeb(back, width, height, plan);
      choose();
    },
    move(put, time) {
      for (const [index, { line, size }] of cables.entries()) {
        for (const shift of index ? [.15] : [0, .33, .66]) {
          const done = (time / (index ? 7000 : 5200) + shift + index * .2) % 1;
          const [x, y] = line[Math.floor(done * (line.length - 1))];
          put(x, y, 18 + 26 * size, Math.sin(done * Math.PI));
        }
      }
      for (const [index, link] of lit.slice(0, 10).entries()) {
        const done = (time / 2200 + index * .29) % 1;
        put(link.x1 + (link.x2 - link.x1) * done, link.y1 + (link.y2 - link.y1) * done, 22, Math.sin(done * Math.PI));
      }
    }
  });
  return {
    choose,
    // The web is long to paint: a new state that moves nothing only changes the buttons.
    update() {
      const [width, height] = [box.clientWidth, box.clientHeight];
      if (!width || !height) return;
      if (JSON.stringify([width, height, layout({ width, height })]) === painted) choose();
      else scene.paint();
    }
  };
}

const lights = { ok: "#58d2ff", off: "#3c6880", ask: "#ffb02e", bad: "#ff6480" };

// A screen of the control desk: a drawing for the family, then one light per real element.
export function drawMonitor(canvas, kind, tones) {
  const [width, height] = [canvas.clientWidth, canvas.clientHeight];
  if (!width || !height) return;
  const g = fitCanvas(canvas, width, height);
  const random = seeded(kind.length * 31 + kind.charCodeAt(0));
  const [cx, cy, r] = [width * .3, height * .44, Math.min(width * .24, height * .42)];
  const path = (points) => {
    g.beginPath();
    for (const point of points) g.lineTo(...point);
    g.stroke();
  };
  const around = (count, reach, start = 0) => Array.from({ length: count }, (_, index) => [cx + Math.cos(start + index / count * TURN) * reach, cy + Math.sin(start + index / count * TURN) * reach]);
  g.strokeStyle = g.fillStyle = "#4cc8f5";
  g.lineWidth = 1;
  g.globalAlpha = .85;
  if (kind === "voice") {
    path(Array.from({ length: 60 }, (_, index) => [index / 59 * width * .62, cy + Math.sin(index * 1.9) * r * Math.sin(index / 59 * Math.PI) * (.35 + random() * .65)]));
  } else if (kind === "missions") {
    for (let row = 0; row < 5; row += 1) g.fillRect(row * 7, 3 + row * (height * .72 / 5), width * (.2 + random() * .24), 4);
  } else if (kind === "security") {
    for (const reach of [1, .72, .4]) path([...around(6, r * reach, .52), around(6, r * reach, .52)[0]]);
  } else if (kind === "memory") {
    for (let index = 0; index < 90; index += 1) {
      const [angle, far] = [random() * TURN, Math.sqrt(random()) * r];
      g.fillRect(cx + Math.cos(angle) * far, cy + Math.sin(angle) * far, 1.3, 1.3);
    }
  } else if (kind === "tools") {
    for (const [reach, dash] of [[1, [3, 3]], [.7, []], [.35, []]]) {
      g.setLineDash(dash);
      g.beginPath();
      g.arc(cx, cy, r * reach, 0, TURN);
      g.stroke();
    }
    g.setLineDash([]);
  } else {
    const points = around(kind === "agents" ? 7 : 11, r, .3);
    g.globalAlpha = .5;
    for (const [index, point] of points.entries()) {
      path([[cx, cy], point, points[(index + (kind === "agents" ? 1 : 4)) % points.length]]);
      g.fillRect(point[0] - 1.5, point[1] - 1.5, 3, 3);
    }
  }
  g.globalAlpha = 1;
  tones.slice(0, 24).forEach((tone, index) => {
    g.fillStyle = lights[tone];
    g.fillRect(width * .68 + index % 4 * 8, 3 + Math.floor(index / 4) * 8, 5, 5);
  });
}

// The slanted keyboards in front of the screens.
export function drawDeck(canvas) {
  const [width, height] = [canvas.clientWidth, canvas.clientHeight];
  if (!width || !height) return;
  const g = fitCanvas(canvas, width, height);
  const random = seeded(3);
  // Seen in perspective: the front edge is wider, and the middle is the farthest.
  const at = (x, y) => [width * (.5 + (x - .5) * (.94 + .06 * y)), height * (.05 + .8 * y + .1 * Math.cos((x - .5) * 3) * (1 - 2 * y))];
  const panel = (x1, y1, x2, y2) => {
    g.beginPath();
    for (const corner of [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]) g.lineTo(...at(...corner));
    g.closePath();
  };
  for (let index = 0; index < 9; index += 1) {
    const [x1, x2] = [index / 9 + .004, (index + 1) / 9 - .004];
    panel(x1, 0, x2, 1);
    g.globalAlpha = 1;
    g.fillStyle = "#031627";
    g.fill();
    g.strokeStyle = "#1c7ca8";
    g.stroke();
    g.fillStyle = "#3fbdea";
    for (let row = 0; row < 3; row += 1) {
      for (let key = 0; key < 7; key += 1) {
        if (random() < .28) continue;
        const [x, y] = [x1 + (key + .7) / 8.2 * (x2 - x1), .2 + row * .24];
        g.globalAlpha = .25 + random() * .6;
        panel(x, y, x + .004 + random() * .006, y + .1);
        g.fill();
      }
    }
  }
}
