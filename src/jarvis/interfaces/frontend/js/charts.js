// Two small drawings shared by the screens: a curve and a gauge.
const SVG = "http://www.w3.org/2000/svg";
let count = 0;

function draw(tag, attributes, ...children) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.append(...children);
  return node;
}

// A smooth filled curve. The label says in words what the drawing shows.
export function curve(values, [from, to], label) {
  const [width, height] = [300, 100];
  const top = Math.max(...values, 1);
  const points = values.map((value, index) => [index * width / Math.max(1, values.length - 1), height - 5 - value / top * (height - 16)]);
  let path = "M" + points[0];
  for (let index = 1; index < points.length; index += 1) {
    const [before, now] = [points[index - 1], points[index]];
    const middle = (before[0] + now[0]) / 2;
    path += "C" + middle + " " + before[1] + " " + middle + " " + now[1] + " " + now;
  }
  const id = "curve-" + (count += 1);
  const gradient = (name, vertical, ...stops) => draw("linearGradient", { id: name, x1: 0, x2: vertical ? 0 : 1, y1: 0, y2: vertical ? 1 : 0 },
    ...stops.map(([offset, color, opacity]) => draw("stop", { offset, "stop-color": color, "stop-opacity": opacity })));
  return draw("svg", { viewBox: "0 0 " + width + " " + height, preserveAspectRatio: "none", role: "img", "aria-label": label },
    draw("defs", {}, gradient(id + "-line", false, [0, from, 1], [1, to, 1]), gradient(id + "-fill", true, [0, to, .5], [1, from, .04])),
    draw("path", { d: path + "L" + width + " " + height + "L0 " + height + "Z", fill: "url(#" + id + "-fill)" }),
    draw("path", { d: path, fill: "none", stroke: "url(#" + id + "-line)", "stroke-width": 2.5, "vector-effect": "non-scaling-stroke" }));
}

// Three quarters of a circle, filled from 0 to 1.
export function gauge(share, full) {
  const arc = (name, length) => draw("circle", {
    cx: 60, cy: 60, r: 50, pathLength: 100, transform: "rotate(135 60 60)", class: name, "stroke-dasharray": length + " 100"
  });
  const text = draw("text", { x: 60, y: 68 });
  text.textContent = Math.round(share * 100) + " %";
  return draw("svg", { viewBox: "0 0 120 120", class: "gauge" + (full ? " full" : ""), "aria-hidden": "true" }, arc("track", 75), arc("fill", 75 * share), text);
}
