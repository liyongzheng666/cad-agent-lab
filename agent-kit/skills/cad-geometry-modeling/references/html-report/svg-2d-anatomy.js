/**
 * CAD Geometry Modeling — 1:1 True-Coordinate 2D Engineering Anatomy SVG Toolkit
 * Zero external dependencies. Maps exact kernel (X, Z) coordinates to SVG viewBox
 * with engineering markers, angle sectors, right-angle symbols, anti-overlap pill
 * labels, and progressive layer focus highlighting.
 */

function makeWorldMapper(xmin, xmax, zmin, zmax, W, H, pad = 26) {
  const sc = Math.min((W - 2 * pad) / (xmax - xmin), (H - 2 * pad) / (zmax - zmin));
  const ox = pad + ((W - 2 * pad) - sc * (xmax - xmin)) * 0.5;
  const oy = H - pad - ((H - 2 * pad) - sc * (zmax - zmin)) * 0.5;
  return {
    sc,
    X: (x) => +(ox + (x - xmin) * sc).toFixed(2),
    Z: (z) => +(oy - (z - zmin) * sc).toFixed(2),
  };
}

function svgArrowDefs(prefix) {
  const colors = [
    ["d", "#ea580c"], // Distance D (orange)
    ["g", "#059669"], // Angle alpha (emerald)
    ["k", "#334155"], // Baseline (slate)
    ["b", "#0284c7"], // NX / Info (blue)
    ["p", "#6d28d9"], // SW / Parity (purple)
    ["t", "#007377"], // Teal primary
  ];
  return `<defs>${colors.map(([id, col]) =>
    `<marker id="${prefix}-arr-${id}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse"><path d="M1,1.5 L9,5 L1,8.5 Z" fill="${col}"/></marker>`
  ).join("")}</defs>`;
}

function svgCoordGrid(map, xmin, xmax, zmin, zmax, step = 10) {
  let s = `<g opacity="0.55">`;
  for (let gx = Math.ceil(xmin / step) * step; gx <= xmax; gx += step) {
    s += `<line x1="${map.X(gx)}" y1="${map.Z(zmin)}" x2="${map.X(gx)}" y2="${map.Z(zmax)}" stroke="#e2e8f0" stroke-width="1"/>`;
    s += `<text x="${map.X(gx)}" y="${map.Z(zmin) + 14}" text-anchor="middle" font-size="10" fill="#94a3b8" font-family="monospace">${gx}</text>`;
  }
  for (let gz = Math.ceil(zmin / step) * step; gz <= zmax; gz += step) {
    s += `<line x1="${map.X(xmin)}" y1="${map.Z(gz)}" x2="${map.X(xmax)}" y2="${map.Z(gz)}" stroke="#e2e8f0" stroke-width="1"/>`;
    s += `<text x="${map.X(xmin) - 5}" y="${map.Z(gz) + 3.5}" text-anchor="end" font-size="10" fill="#94a3b8" font-family="monospace">${gz}</text>`;
  }
  s += `</g>`;
  s += `<rect x="${map.X(xmin)}" y="${map.Z(zmax)}" width="${map.X(xmax) - map.X(xmin)}" height="${map.Z(zmin) - map.Z(zmax)}" fill="none" stroke="#cbd5e1" stroke-width="1"/>`;
  return s;
}

function svgArcPath(map, cx, cz, r, a1Deg, a2Deg, steps = 48) {
  let d = "";
  for (let i = 0; i <= steps; i++) {
    const a = ((a1Deg + ((a2Deg - a1Deg) * i) / steps) * Math.PI) / 180;
    const px = map.X(cx + r * Math.cos(a));
    const pz = map.Z(cz + r * Math.sin(a));
    d += i === 0 ? `M${px},${pz}` : `L${px},${pz}`;
  }
  return d;
}

function svgAngleSector(map, vx, vz, rWorld, dir1, dir2, fillCol, strokeCol, cls = "") {
  const a1 = Math.atan2(dir1[1], dir1[0]);
  const a2 = Math.atan2(dir2[1], dir2[0]);
  let da = a2 - a1;
  while (da > Math.PI) da -= 2 * Math.PI;
  while (da < -Math.PI) da += 2 * Math.PI;
  const steps = 28;
  const pts = [`M${map.X(vx)},${map.Z(vz)}`];
  let arcOnly = "";
  for (let i = 0; i <= steps; i++) {
    const a = a1 + (da * i) / steps;
    const sx = map.X(vx + rWorld * Math.cos(a));
    const sz = map.Z(vz + rWorld * Math.sin(a));
    pts.push(`L${sx},${sz}`);
    arcOnly += (i === 0 ? "M" : "L") + `${sx},${sz}`;
  }
  pts.push("Z");
  return (
    `<path class="${cls}" d="${pts.join(" ")}" fill="${fillCol}" fill-opacity="0.24" stroke="none"/>` +
    `<path class="${cls}" d="${arcOnly}" fill="none" stroke="${strokeCol}" stroke-width="2.1"/>`
  );
}

function svgRightAngle(map, vx, vz, u1, u2, szWorld, strokeCol = "#334155", cls = "") {
  const p1 = [vx + u1[0] * szWorld, vz + u1[1] * szWorld];
  const p2 = [vx + (u1[0] + u2[0]) * szWorld, vz + (u1[1] + u2[1]) * szWorld];
  const p3 = [vx + u2[0] * szWorld, vz + u2[1] * szWorld];
  return `<polyline class="${cls}" points="${map.X(p1[0])},${map.Z(p1[1])} ${map.X(p2[0])},${map.Z(p2[1])} ${map.X(p3[0])},${map.Z(p3[1])}" fill="none" stroke="${strokeCol}" stroke-width="1.5"/>`;
}

/**
 * Anti-overlap pill callout label with automatic CJK/ASCII width estimation.
 */
function pillLabel(x, y, text, bg, border, fg, cls = "", anchor = "middle") {
  let wPx = 0;
  for (const ch of text) wPx += ch.charCodeAt(0) > 255 ? 11.2 : 6.3;
  const estW = Math.max(52, wPx + 14);
  const rx = anchor === "start" ? x : anchor === "end" ? x - estW : x - estW * 0.5;
  const tx = rx + estW * 0.5;
  return `<g class="${cls}">
    <rect x="${rx.toFixed(1)}" y="${(y - 11.5).toFixed(1)}" width="${estW.toFixed(1)}" height="19" rx="4.5" fill="${bg}" stroke="${border}" stroke-width="1.15"/>
    <text x="${tx.toFixed(1)}" y="${(y + 2.0).toFixed(1)}" text-anchor="middle" font-size="10.5" font-weight="700" fill="${fg}">${text}</text>
  </g>`;
}

/**
 * Toggle progressive focus classes across multiple anatomy SVGs:
 * CSS convention:
 *   svg.focus-d .dim-non-d { opacity: 0.16; }
 *   svg.focus-a .dim-non-a { opacity: 0.16; }
 *   svg.hide-aux .layer-aux { opacity: 0.08; }
 */
function applySvgFocusMode(svgSelector, mode) {
  document.querySelectorAll(svgSelector).forEach((svg) => {
    svg.classList.remove("focus-d", "focus-a");
    if (mode === "d") svg.classList.add("focus-d");
    if (mode === "a") svg.classList.add("focus-a");
  });
}
