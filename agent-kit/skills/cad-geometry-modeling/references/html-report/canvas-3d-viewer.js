/**
 * CAD Geometry Modeling — Zero-Dependency Multi-Viewport Sync 3D B-Rep Viewer
 * Pure Canvas 2D painter's rasterizer: works 100% offline via file:// with no CDN.
 *
 * Compact Mesh Schema (mm, coordinates rounded to 2 decimals):
 * {
 *   center?: [cx, cy, cz],       // Auto-computed from vertex bounds if omitted
 *   radius?: number,             // Bounding radius for orthographic auto-fit
 *   v:  [x0, y0, z0, ...],       // Flat vertex coordinates
 *   bt: [i0, i1, i2, ...],       // Base solid triangle indices
 *   ct: [j0, j1, j2, ...],       // Highlighted feature face triangle indices (optional)
 *   e:  [[x, y, z, ...], ...]    // Sharp / feature edge polylines (optional)
 * }
 */

function shadeHex(hex, k) {
  const r = Math.min(255, Math.max(0, Math.round(parseInt(hex.slice(1, 3), 16) * k)));
  const g = Math.min(255, Math.max(0, Math.round(parseInt(hex.slice(3, 5), 16) * k)));
  const b = Math.min(255, Math.max(0, Math.round(parseInt(hex.slice(5, 7), 16) * k)));
  return `rgb(${r},${g},${b})`;
}

function computeMeshBounds(mesh) {
  if (mesh.center && mesh.radius) return { center: mesh.center, radius: mesh.radius };
  const V = mesh.v || [];
  let xmin = Infinity, ymin = Infinity, zmin = Infinity;
  let xmax = -Infinity, ymax = -Infinity, zmax = -Infinity;
  for (let i = 0; i < V.length; i += 3) {
    if (V[i] < xmin) xmin = V[i];
    if (V[i] > xmax) xmax = V[i];
    if (V[i + 1] < ymin) ymin = V[i + 1];
    if (V[i + 1] > ymax) ymax = V[i + 1];
    if (V[i + 2] < zmin) zmin = V[i + 2];
    if (V[i + 2] > zmax) zmax = V[i + 2];
  }
  const cx = (xmin + xmax) * 0.5 || 0;
  const cy = (ymin + ymax) * 0.5 || 0;
  const cz = (zmin + zmax) * 0.5 || 0;
  const radius = Math.max(10, Math.hypot(xmax - xmin, ymax - ymin, zmax - zmin) * 0.5);
  return { center: [cx, cy, cz], radius };
}

/**
 * Draw a single B-Rep mesh on a Canvas 2D element using orthographic projection,
 * camera-relative key lighting, two-sided normal flip, and optional feature edge overlay.
 */
function drawBRepCanvas3D(canvasEl, mesh, cam, opts = {}) {
  const {
    baseHex = "#cbd5e1",
    accentHex = "#0d9488",
    bgHex = "#f8fafc",
    edgeStroke = "rgba(15, 23, 42, 0.72)",
    showEdges = true,
    highlightFeature = true,
  } = opts;

  const dpr = window.devicePixelRatio || 1;
  const w = canvasEl.clientWidth || 520;
  const h = canvasEl.clientHeight || 320;
  if (canvasEl.width !== Math.round(w * dpr) || canvasEl.height !== Math.round(h * dpr)) {
    canvasEl.width = Math.round(w * dpr);
    canvasEl.height = Math.round(h * dpr);
  }
  const ctx = canvasEl.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = bgHex;
  ctx.fillRect(0, 0, w, h);

  if (!mesh || !mesh.v || mesh.v.length < 9) {
    ctx.fillStyle = "#64748b";
    ctx.font = "13px sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("暂无三维实测网格", w * 0.5, h * 0.5);
    return;
  }

  const bounds = computeMeshBounds(mesh);
  const cx = cam.tx !== undefined ? cam.tx : bounds.center[0];
  const cy = cam.ty !== undefined ? cam.ty : bounds.center[1];
  const cz = cam.tz !== undefined ? cam.tz : bounds.center[2];
  const scale = ((Math.min(w, h) * 0.42) / bounds.radius) * (cam.zoom || 1.0);

  const cyaw = Math.cos(cam.yaw), syaw = Math.sin(cam.yaw);
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);

  // Camera basis: view vector from target toward camera
  const vx = cp * cyaw, vy = cp * syaw, vz = sp;
  const rx = -syaw, ry = cyaw, rz = 0;
  const ux = -sp * cyaw, uy = -sp * syaw, uz = cp;

  // Camera-relative key light for consistent shading from any orbit angle
  let lx = 0.68 * vx + 0.52 * ux + 0.35 * rx;
  let ly = 0.68 * vy + 0.52 * uy + 0.35 * ry;
  let lz = 0.68 * vz + 0.52 * uz + 0.35 * rz;
  const ll = Math.hypot(lx, ly, lz) || 1;
  lx /= ll; ly /= ll; lz /= ll;

  function proj(x, y, z) {
    const dx = x - cx, dy = y - cy, dz = z - cz;
    const sx = dx * rx + dy * ry + dz * rz;
    const sy = dx * ux + dy * uy + dz * uz;
    const depth = dx * vx + dy * vy + dz * vz;
    return [w * 0.5 + sx * scale, h * 0.52 - sy * scale, depth];
  }

  const V = mesh.v;
  const nV = V.length / 3;
  const P = new Array(nV);
  for (let i = 0; i < nV; i++) P[i] = proj(V[i * 3], V[i * 3 + 1], V[i * 3 + 2]);

  const tris = [];
  function pushTris(indices, hex) {
    if (!indices) return;
    for (let i = 0; i < indices.length; i += 3) {
      const a = indices[i], b = indices[i + 1], c = indices[i + 2];
      const ax = V[b * 3] - V[a * 3], ay = V[b * 3 + 1] - V[a * 3 + 1], az = V[b * 3 + 2] - V[a * 3 + 2];
      const bx = V[c * 3] - V[a * 3], by = V[c * 3 + 1] - V[a * 3 + 1], bz = V[c * 3 + 2] - V[a * 3 + 2];
      let nx = ay * bz - az * by, ny = az * bx - ax * bz, nz = ax * by - ay * bx;
      const nl = Math.hypot(nx, ny, nz) || 1;
      nx /= nl; ny /= nl; nz /= nl;
      if (nx * vx + ny * vy + nz * vz < 0) { nx = -nx; ny = -ny; nz = -nz; }
      const lit = 0.56 + 0.44 * Math.max(0, nx * lx + ny * ly + nz * lz);
      const depth = (P[a][2] + P[b][2] + P[c][2]) / 3;
      tris.push([depth, a, b, c, shadeHex(hex, lit)]);
    }
  }

  pushTris(mesh.bt, baseHex);
  pushTris(mesh.ct, highlightFeature ? accentHex : "#94a3b8");
  tris.sort((p, q) => p[0] - q[0]);

  for (let i = 0; i < tris.length; i++) {
    const t = tris[i];
    ctx.beginPath();
    ctx.moveTo(P[t[1]][0], P[t[1]][1]);
    ctx.lineTo(P[t[2]][0], P[t[2]][1]);
    ctx.lineTo(P[t[3]][0], P[t[3]][1]);
    ctx.closePath();
    ctx.fillStyle = t[4];
    ctx.fill();
  }

  if (showEdges && Array.isArray(mesh.e)) {
    ctx.strokeStyle = edgeStroke;
    ctx.lineWidth = 1.05;
    for (const poly of mesh.e) {
      ctx.beginPath();
      for (let j = 0; j < poly.length; j += 3) {
        const p = proj(poly[j], poly[j + 1], poly[j + 2]);
        if (j === 0) ctx.moveTo(p[0], p[1]);
        else ctx.lineTo(p[0], p[1]);
      }
      ctx.stroke();
    }
  }
}

/**
 * Bind synchronized pointer orbit + wheel zoom across a list of canvas elements.
 */
function bindSyncOrbitControls(canvasIds, sharedCam, onRender) {
  canvasIds.forEach((id) => {
    const cv = document.getElementById(id);
    if (!cv) return;
    cv.style.touchAction = "none";
    let dragging = false, lx = 0, ly = 0;
    cv.addEventListener("pointerdown", (e) => {
      dragging = true;
      lx = e.clientX;
      ly = e.clientY;
      cv.setPointerCapture(e.pointerId);
    });
    cv.addEventListener("pointerup", () => { dragging = false; });
    cv.addEventListener("pointercancel", () => { dragging = false; });
    cv.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      sharedCam.yaw -= (e.clientX - lx) * 0.011;
      sharedCam.pitch = Math.max(-1.48, Math.min(1.48, sharedCam.pitch + (e.clientY - ly) * 0.011));
      lx = e.clientX;
      ly = e.clientY;
      onRender();
    });
    cv.addEventListener("wheel", (e) => {
      e.preventDefault();
      sharedCam.zoom = Math.max(0.45, Math.min(6.0, sharedCam.zoom * (e.deltaY > 0 ? 0.92 : 1.08)));
      onRender();
    }, { passive: false });
  });
}

/**
 * Mandatory Safari fallback for <dialog closedby="any">.
 */
function installDialogBackdropCloseFallback(dialogEl) {
  if (!dialogEl || "closedBy" in HTMLDialogElement.prototype) return;
  dialogEl.addEventListener("click", (event) => {
    if (event.target !== dialogEl) return;
    const r = dialogEl.getBoundingClientRect();
    const inside = r.top <= event.clientY && event.clientY <= r.top + r.height &&
                   r.left <= event.clientX && event.clientX <= r.left + r.width;
    if (!inside) dialogEl.close();
  });
}
