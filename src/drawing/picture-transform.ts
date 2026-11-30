/** Bounded data shared by Picture tools and the isolated family-copy verifier.
 * A recipe is not an admission: the server must bind and admit its exact parent
 * and independently compare the result with the retained derivative pixels. */
export interface PictureTransform {
  schema: 'jems.picture-transform.v1';
  left: number; top: number; right: number; bottom: number; turns: number;
  flip: boolean; paper: boolean; smooth: boolean;
  /** Optional alpha-only corrections in the cropped picture's coordinates. */
  mask?: PictureMaskStroke[];
}
export interface PictureMaskStroke {
  action: 'include' | 'exclude';
  radius: number;
  points: {x: number; y: number}[];
}
const edges = ['left', 'top', 'right', 'bottom'] as const;
const keys = ['schema', ...edges, 'turns', 'flip', 'paper', 'smooth'];
const invalid = () => Error('ARTWORK_PICTURE_TRANSFORM_INVALID');
export function parsePictureTransform(value: unknown): PictureTransform {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).some(key => !keys.includes(key) && key !== 'mask') || keys.some(key => !(key in value))) throw invalid();
  const input = value as PictureTransform;
  if (input.schema !== 'jems.picture-transform.v1' || edges.some(edge => !Number.isInteger(input[edge]) || input[edge] < 0 || input[edge] > 45) ||
      !Number.isInteger(input.turns) || input.turns < 0 || input.turns > 3 ||
      [input.flip, input.paper, input.smooth].some(flag => typeof flag !== 'boolean')) throw invalid();
  if (input.mask !== undefined) {
    let points = 0;
    if (!Array.isArray(input.mask) || input.mask.length > 256 || input.mask.some(stroke => {
      if (!stroke || typeof stroke !== 'object' || Object.keys(stroke).length !== 3 ||
          Object.keys(stroke).some(key => !['action','radius','points'].includes(key)) ||
          !['include','exclude'].includes(stroke.action) || !Number.isFinite(stroke.radius) || stroke.radius < .002 || stroke.radius > .15 ||
          !Array.isArray(stroke.points) || !stroke.points.length || stroke.points.length > 128) return true;
      points += stroke.points.length;
      return points > 8192 || stroke.points.some(point => !point || typeof point !== 'object' ||
        Object.keys(point).length !== 2 || Object.keys(point).some(key => key !== 'x' && key !== 'y') ||
        !Number.isFinite(point.x) || !Number.isFinite(point.y) || point.x < 0 || point.x > 1 || point.y < 0 || point.y > 1);
    })) throw invalid();
  }
  return {schema: input.schema, left: input.left, top: input.top, right: input.right, bottom: input.bottom,
    turns: input.turns, flip: input.flip, paper: input.paper, smooth: input.smooth,
    ...(input.mask === undefined ? {} : {mask: structuredClone(input.mask)})};
}

/** Deterministic pixel-center masks avoid browser-dependent brush antialiasing.
 * Restore can only recover the exact alpha of a pixel in the source picture. */
export function applyPictureMask(image: ImageData, originalAlpha: Uint8Array, strokes: PictureMaskStroke[]): void {
  const {data, width, height} = image;
  for (const stroke of strokes) {
    const radius = stroke.radius * Math.min(width, height), squared = radius * radius;
    const points = stroke.points.map(point => ({x: point.x * width, y: point.y * height}));
    for (let i = 0; i < points.length; i++) {
      const a = points[Math.max(0, i - 1)], b = points[i], dx = b.x - a.x, dy = b.y - a.y;
      const length = dx * dx + dy * dy;
      const left = Math.max(0, Math.floor(Math.min(a.x, b.x) - radius));
      const right = Math.min(width - 1, Math.ceil(Math.max(a.x, b.x) + radius));
      const top = Math.max(0, Math.floor(Math.min(a.y, b.y) - radius));
      const bottom = Math.min(height - 1, Math.ceil(Math.max(a.y, b.y) + radius));
      for (let y = top; y <= bottom; y++) for (let x = left; x <= right; x++) {
        const t = length ? Math.max(0, Math.min(1, ((x + .5 - a.x) * dx + (y + .5 - a.y) * dy) / length)) : 0;
        if ((x + .5 - a.x - t * dx) ** 2 + (y + .5 - a.y - t * dy) ** 2 > squared) continue;
        const pixel = y * width + x;
        data[pixel * 4 + 3] = stroke.action === 'include' ? originalAlpha[pixel] : 0;
      }
    }
  }
}

/** Remove connected near-white border paper only. Enclosed white details remain. */
export function removeBorderPaper(image: ImageData): void {
  const {data, width: w, height: h} = image, seen = new Uint8Array(w * h), queue = new Uint32Array(w * h);
  let start = 0, end = 0;
  const visit = (i: number) => {
    if (seen[i]) return;
    seen[i] = 1;
    const p = i * 4;
    if (data[p + 3] === 0 || Math.min(data[p], data[p + 1], data[p + 2]) >= 230 && Math.max(data[p], data[p + 1], data[p + 2]) - Math.min(data[p], data[p + 1], data[p + 2]) < 25) {
      queue[end++] = i; data[p + 3] = 0;
    }
  };
  for (let x = 0; x < w; x++) {visit(x); visit((h - 1) * w + x);}
  for (let y = 0; y < h; y++) {visit(y * w); visit(y * w + w - 1);}
  while (start < end) {
    const i = queue[start++], x = i % w;
    if (x > 0) visit(i - 1);
    if (x < w - 1) visit(i + 1);
    if (i >= w) visit(i - w);
    if (i < w * (h - 1)) visit(i + w);
  }
}

/** Read alpha from a snapshot so one softened corner cannot grow into another. */
export function softenCutoutCorners(image: ImageData): void {
  const {data, width, height} = image, alpha = new Uint8Array(width * height);
  for (let i = 0; i < alpha.length; i++) alpha[i] = data[i * 4 + 3];
  for (let y = 1; y + 1 < height; y++) for (let x = 1; x + 1 < width; x++) {
    const i = y * width + x;
    if (alpha[i] < 128) continue;
    const horizontal = alpha[i - 1] === 0 && alpha[i + 1] >= 128 || alpha[i + 1] === 0 && alpha[i - 1] >= 128;
    const vertical = alpha[i - width] === 0 && alpha[i + width] >= 128 || alpha[i + width] === 0 && alpha[i - width] >= 128;
    if (horizontal && vertical) data[i * 4 + 3] = alpha[i] - 8;
  }
}

export function createPictureTransformBase(source: CanvasImageSource, width: number, height: number): HTMLCanvasElement {
  if (![width, height].every(value => Number.isInteger(value) && value >= 1 && value <= 4096)) throw invalid();
  const base = document.createElement('canvas'), ratio = Math.min(1, 1600 / Math.max(width, height));
  base.width = Math.max(1, Math.round(width * ratio)); base.height = Math.max(1, Math.round(height * ratio));
  const context = base.getContext('2d');
  if (!context) throw invalid();
  context.drawImage(source, 0, 0, base.width, base.height);
  return base;
}

export function renderPictureTransform(canvas: HTMLCanvasElement, base: HTMLCanvasElement, input: PictureTransform): void {
  const edit = parsePictureTransform(input);
  if (![base.width, base.height].every(value => Number.isInteger(value) && value >= 1 && value <= 1600)) throw invalid();
  const x = Math.round(base.width * edit.left / 100), y = Math.round(base.height * edit.top / 100);
  const w = Math.max(1, Math.round(base.width * (100 - edit.left - edit.right) / 100));
  const h = Math.max(1, Math.round(base.height * (100 - edit.top - edit.bottom) / 100));
  const cut = document.createElement('canvas'); cut.width = w; cut.height = h;
  const context = cut.getContext('2d');
  if (!context) throw invalid();
  try {
    context.drawImage(base, x, y, w, h, 0, 0, w, h);
    if (edit.paper || edit.smooth || edit.mask?.length) {
      const pixels = context.getImageData(0, 0, w, h);
      const originalAlpha = edit.mask?.length ? Uint8Array.from({length: w * h}, (_, i) => pixels.data[i * 4 + 3]) : undefined;
      if (edit.paper) removeBorderPaper(pixels);
      if (edit.smooth) softenCutoutCorners(pixels);
      if (originalAlpha && edit.mask) applyPictureMask(pixels, originalAlpha, edit.mask);
      context.putImageData(pixels, 0, 0);
    }
    canvas.width = edit.turns % 2 ? h : w; canvas.height = edit.turns % 2 ? w : h;
    const target = canvas.getContext('2d');
    if (!target) throw invalid();
    target.save();
    try {
      target.translate(canvas.width / 2, canvas.height / 2); target.rotate(edit.turns * Math.PI / 2);
      target.scale(edit.flip ? -1 : 1, 1); target.drawImage(cut, -w / 2, -h / 2);
    } finally {target.restore();}
  } finally {cut.width = cut.height = 1;}
}
