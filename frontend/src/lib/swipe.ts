// Acción Svelte (`use:swipe={{ onmove, onend }}`): deslizar horizontalmente un elemento (táctil y
// ratón) sin romper el scroll vertical. Solo detecta el gesto; quien la usa decide qué hacer.
// - Se bloquea en horizontal si el movimiento es claramente lateral; si es vertical, se ignora.
// - Tras un deslizamiento se anula el click que llega al soltar (no abre el editor).
// - Ignora gestos que empiezan en elementos marcados con [data-noswipe] (p. ej. botones +/−).
// Requiere en CSS `touch-action: pan-y` en el nodo.
type Opts = {
  onmove: (dx: number) => void;
  onend: (dx: number) => void;
  disabled?: boolean;
};

const LOCK_PX = 10;

export function swipe(node: HTMLElement, opts: Opts) {
  let x0 = 0;
  let y0 = 0;
  let id: number | null = null;
  let locked = false;
  let suppressClick = false;

  function down(e: PointerEvent) {
    if (opts.disabled || id !== null || e.button !== 0) return;
    if ((e.target as HTMLElement).closest('[data-noswipe]')) return;
    id = e.pointerId;
    x0 = e.clientX;
    y0 = e.clientY;
    locked = false;
  }
  function move(e: PointerEvent) {
    if (e.pointerId !== id) return;
    const dx = e.clientX - x0;
    const dy = e.clientY - y0;
    if (!locked) {
      if (Math.abs(dx) < LOCK_PX && Math.abs(dy) < LOCK_PX) return;
      if (Math.abs(dx) <= Math.abs(dy) * 1.2) return reset(); // gesto vertical: scroll normal
      locked = true;
      node.setPointerCapture(e.pointerId);
    }
    e.preventDefault();
    opts.onmove(dx);
  }
  function up(e: PointerEvent) {
    if (e.pointerId !== id) return;
    if (locked) {
      suppressClick = true;
      setTimeout(() => (suppressClick = false), 0); // por si el navegador no envía click
      opts.onend(e.clientX - x0);
    }
    reset();
  }
  function cancel(e: PointerEvent) {
    if (e.pointerId !== id) return;
    if (locked) opts.onend(0);
    reset();
  }
  function reset() {
    id = null;
    locked = false;
  }
  function click(e: MouseEvent) {
    if (suppressClick) {
      e.preventDefault();
      e.stopImmediatePropagation();
      suppressClick = false;
    }
  }

  node.addEventListener('pointerdown', down);
  node.addEventListener('pointermove', move);
  node.addEventListener('pointerup', up);
  node.addEventListener('pointercancel', cancel);
  node.addEventListener('click', click, true);
  return {
    update(o: Opts) {
      opts = o;
    },
    destroy() {
      node.removeEventListener('pointerdown', down);
      node.removeEventListener('pointermove', move);
      node.removeEventListener('pointerup', up);
      node.removeEventListener('pointercancel', cancel);
      node.removeEventListener('click', click, true);
    },
  };
}
