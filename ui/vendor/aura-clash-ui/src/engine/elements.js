// Shared Global Element Registry for Aura Clash · Neon.
// Drives CSS custom properties, WebGL2 shaders (aura-gl, sakuga-gl, thunder-gl),
// Canvas2D Sakuga vectors (crystals, lightning, runes, Z-cleaves), and Japanese SFX bursts.

export const ELEMENTS = {
  arcane: {
    id: 'arcane',
    label: 'Arcane',
    aura: 'arcane',
    sfx: 'arcane',
    // Normalized linear-ish RGB vectors for WebGL2 shaders
    pri:  [0.64, 0.22, 1.00], // electric royal violet
    sec:  [0.95, 0.34, 1.00], // neon orchid magenta
    deep: [0.30, 0.06, 0.64], // deep amethyst plum
    hot:  [1.00, 0.94, 1.00], // lavender white
    ink:  [0.16, 0.05, 0.28], // dark violet sumi ink
    // Hex & RGBA palette for Canvas2D / DOM / SVG
    hex: {
      pri: '#a84dff',
      sec: '#f056ff',
      light: '#f0c4ff',
      deep: '#4c129e',
      darkInk: '#18082e',
      sparks: ['#a84dff', '#f056ff', '#e4b6ff', '#ffffff'],
      ring: '#f0c4ff',
      ringOut: '#9c2eff',
      boltMid: '#e8b6ff',
      boltOut: '#7e22ff',
      boltDark: '#d874ff',
      slash: '#a83dff',
      slashMid: '#f486ff',
      cubeRim: '#d874ff',
      crest0: '#f2c4ff',
      crest1: '#a83dff',
      crest2: '#5812b8',
    },
    crystal: {
      f0D: '#df8cff', f0L: '#cc66ff',
      f1D: '#9a36f0', f1L: '#8020d8',
      f2D: '#4c1288', f2L: '#3a0c6e',
      f3D: '#2d0a56', f3L: '#240748',
      f4D: '#6e20c4', f4L: '#5814a8',
      f5D: '#f8dcff', f5L: '#efc6ff',
      t0D: '#fff2ff', t0L: '#f7d8ff',
      t1D: '#b850ff', t1L: '#9c34f2',
      t2D: '#4c1494', t2L: '#400e7e',
      glow: '#d45cff',
      glint: '#e69cff',
      runeD: 'rgba(238, 198, 255, 0.78)',
      runeL: 'rgba(138, 52, 214, 0.62)',
      lineD: 'rgba(212, 152, 255, 0.54)',
      lineL: 'rgba(148, 62, 224, 0.46)',
      innerD: 'rgba(196, 128, 255, 0.36)',
      innerL: 'rgba(156, 76, 228, 0.34)',
      nodeD: 'rgba(236, 196, 255, 0.70)',
      nodeL: 'rgba(154, 62, 232, 0.60)',
    },
    zCleave: {
      g0: '#9c28ff', g1: '#f062ff', g2: '#6a12d8',
      glow: '#d454ff', ink: '#1a062c', whipD: '#f8d2ff', whipL: '#a838ff',
    },
  },

  thunder: {
    id: 'thunder',
    label: 'Thunder',
    aura: 'volt',
    sfx: 'cyan',
    pri:  [0.08, 0.90, 0.96], // electric turquoise cyan
    sec:  [1.00, 0.76, 0.16], // solar gold
    deep: [0.05, 0.32, 0.56], // deep cobalt teal
    hot:  [1.00, 0.99, 0.88], // blinding electric cream
    ink:  [0.05, 0.18, 0.24], // dark teal sumi ink
    hex: {
      pri: '#24f0ff',
      sec: '#ffca2c',
      light: '#c2fcff',
      deep: '#0e4c86',
      darkInk: '#091826',
      sparks: ['#24f0ff', '#ffca2c', '#98f8ff', '#ffffff'],
      ring: '#b8fcff',
      ringOut: '#1698ff',
      boltMid: '#c4fbff',
      boltOut: '#1688ff',
      boltDark: '#38f2ff',
      slash: '#1698ff',
      slashMid: '#ffcf38',
      cubeRim: '#38f2ff',
      crest0: '#e2ffff',
      crest1: '#24dcff',
      crest2: '#0e58b8',
    },
    crystal: {
      f0D: '#9efcff', f0L: '#62e8ff',
      f1D: '#18a8f0', f1L: '#1084d8',
      f2D: '#0d4488', f2L: '#0a3670',
      f3D: '#07224d', f3L: '#051a3c',
      f4D: '#1c78c8', f4L: '#1462b0',
      f5D: '#fff6c4', f5L: '#ffe68c',
      t0D: '#ffffff', t0L: '#e6fcff',
      t1D: '#38dcff', t1L: '#18b4f0',
      t2D: '#0d4288', t2L: '#0a3674',
      glow: '#28f0ff',
      glint: '#9ef8ff',
      runeD: 'rgba(196, 250, 255, 0.82)',
      runeL: 'rgba(14, 124, 178, 0.68)',
      lineD: 'rgba(92, 236, 255, 0.56)',
      lineL: 'rgba(14, 148, 198, 0.48)',
      innerD: 'rgba(255, 212, 92, 0.40)',
      innerL: 'rgba(218, 148, 18, 0.38)',
      nodeD: 'rgba(255, 224, 120, 0.78)',
      nodeL: 'rgba(20, 148, 198, 0.65)',
    },
    zCleave: {
      g0: '#ff8c12', g1: '#ffd838', g2: '#ff5c10',
      glow: '#ffaa18', ink: '#1a0c04', whipD: '#fff6ba', whipL: '#ffae18',
    },
  },

  solar: {
    id: 'solar',
    label: 'Solar',
    aura: 'solar',
    sfx: 'solar',
    pri:  [1.00, 0.22, 0.30], // crimson scarlet
    sec:  [1.00, 0.72, 0.14], // molten solar gold
    deep: [0.48, 0.04, 0.14], // deep ember crimson
    hot:  [1.00, 0.96, 0.84], // incandescent white-gold
    ink:  [0.22, 0.04, 0.08], // dark crimson sumi ink
    hex: {
      pri: '#ff3454',
      sec: '#ffbe2e',
      light: '#ffe0a8',
      deep: '#7a0c26',
      darkInk: '#240810',
      sparks: ['#ff3454', '#ffbe2e', '#ff8c42', '#ffffff'],
      ring: '#ffe0a8',
      ringOut: '#e8194a',
      boltMid: '#ffe294',
      boltOut: '#e8194a',
      boltDark: '#ff6438',
      slash: '#e8194a',
      slashMid: '#ffbe2e',
      cubeRim: '#ff7040',
      crest0: '#fff0b8',
      crest1: '#ff5a30',
      crest2: '#a80c30',
    },
    crystal: {
      f0D: '#ffcf70', f0L: '#ffb048',
      f1D: '#ff3856', f1L: '#e62044',
      f2D: '#8a0e2c', f2L: '#6e0a22',
      f3D: '#4a0618', f3L: '#3a0412',
      f4D: '#c81c40', f4L: '#a61432',
      f5D: '#fff0c2', f5L: '#ffe09a',
      t0D: '#fff6dc', t0L: '#ffedd0',
      t1D: '#ff5a3c', t1L: '#e83828',
      t2D: '#7a0a24', t2L: '#62081c',
      glow: '#ff4258',
      glint: '#ffd888',
      runeD: 'rgba(255, 224, 174, 0.82)',
      runeL: 'rgba(196, 32, 64, 0.66)',
      lineD: 'rgba(255, 134, 112, 0.56)',
      lineL: 'rgba(214, 42, 74, 0.48)',
      innerD: 'rgba(255, 198, 78, 0.40)',
      innerL: 'rgba(222, 128, 22, 0.36)',
      nodeD: 'rgba(255, 218, 124, 0.78)',
      nodeL: 'rgba(214, 42, 74, 0.64)',
    },
    zCleave: {
      g0: '#e8194a', g1: '#ffbe2e', g2: '#ff4a18',
      glow: '#ff5432', ink: '#22060c', whipD: '#ffe8a2', whipL: '#e82848',
    },
  },

  sunny: {
    id: 'sunny',
    label: 'Sunny Gold',
    aura: 'sunny',
    sfx: 'sunny',
    pri:  [0.95, 0.77, 0.42],
    sec:  [0.09, 0.85, 0.63],
    deep: [0.42, 0.29, 0.06],
    hot:  [1.00, 0.97, 0.89],
    ink:  [0.12, 0.08, 0.02],
    hex: {
      pri: '#f0c46a',
      sec: '#18d8a0',
      light: '#fff2cc',
      deep: '#6b4a10',
      darkInk: '#1b1407',
      sparks: ['#f0c46a', '#18d8a0', '#ffe9a8', '#ffffff'],
      ring: '#fff2cc',
      ringOut: '#d89b28',
      boltMid: '#ffeeb8',
      boltOut: '#18d8a0',
      boltDark: '#f0c46a',
      slash: '#d89b28',
      slashMid: '#18d8a0',
      cubeRim: '#f0c46a',
      crest0: '#fff6d6',
      crest1: '#f0c46a',
      crest2: '#8a6016',
    },
    crystal: {
      f0D: '#ffe8a8', f0L: '#f0c46a',
      f1D: '#d89b28', f1L: '#b87c18',
      f2D: '#6b4a10', f2L: '#52380c',
      f3D: '#3b2808', f3L: '#2d1e06',
      f4D: '#18d8a0', f4L: '#12a87c',
      f5D: '#fff6dc', f5L: '#ffebc2',
      t0D: '#fffaf0', t0L: '#fff2d8',
      t1D: '#f0c46a', t1L: '#d89b28',
      t2D: '#6b4a10', t2L: '#52380c',
      glow: '#f0c46a',
      glint: '#9cf5dc',
      runeD: 'rgba(255, 238, 184, 0.82)',
      runeL: 'rgba(138, 96, 22, 0.68)',
      lineD: 'rgba(24, 216, 160, 0.54)',
      lineL: 'rgba(184, 131, 36, 0.48)',
      innerD: 'rgba(240, 196, 106, 0.40)',
      innerL: 'rgba(184, 131, 36, 0.36)',
      nodeD: 'rgba(255, 242, 204, 0.78)',
      nodeL: 'rgba(24, 184, 138, 0.64)',
    },
    zCleave: {
      g0: '#d89b28', g1: '#f0c46a', g2: '#18d8a0',
      glow: '#f0c46a', ink: '#1a1204', whipD: '#fff6d2', whipL: '#d89b28',
    },
  },
};

export const ELEMENT_KEYS = ['arcane', 'thunder', 'solar', 'sunny'];

let currentElement = 'arcane';
const listeners = new Set();

export function getElementKey() {
  return currentElement;
}

export function getElement() {
  return ELEMENTS[currentElement] || ELEMENTS.arcane;
}

export function onElementChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function setGlobalElement(key) {
  const next = ELEMENTS[key] ? key : 'arcane';
  currentElement = next;
  const spec = ELEMENTS[next];
  for (const fn of listeners) fn(spec, next);
  return spec;
}
