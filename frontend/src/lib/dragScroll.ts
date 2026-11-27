// Acción Svelte (`use:dragScroll`) para filas con scroll horizontal:
// - Táctil: scroll nativo (overflow-x) — no se toca.
// - Ratón: arrastrar desplaza la fila; si hubo arrastre se anula el click para no activar un botón.
// - Rueda vertical → desplazamiento horizontal (escritorio sin trackpad).
// Requiere en CSS `overflow-x: auto` en el nodo.
export function dragScroll(node: HTMLElement) {
  let startX = 0;
  let startScroll = 0;
  let dragging = false;
  let moved = false;

  function down(e: PointerEvent) {
    if (e.pointerType !== 'mouse' || e.button !== 0) return;
    dragging = true;
    moved = false;
    startX = e.clientX;
    startScroll = node.scrollLeft;
  }
  function move(e: PointerEvent) {
    if (!dragging) return;
    const dx = e.clientX - startX;
    if (!moved && Math.abs(dx) > 5) {
      moved = true;
      node.setPointerCapture(e.pointerId);
      node.classList.add('dragging');
    }
    if (moved) node.scrollLeft = startScroll - dx;
  }
  function up() {
    dragging = false;
    node.classList.remove('dragging');
  }
  function click(e: MouseEvent) {
    if (moved) {
      e.preventDefault();
      e.stopPropagation();
      moved = false;
    }
  }
  function wheel(e: WheelEvent) {
    if (Math.abs(e.deltaY) <= Math.abs(e.deltaX) || node.scrollWidth <= node.clientWidth) return;
    e.preventDefault();
    node.scrollLeft += e.deltaY;
  }

  node.addEventListener('pointerdown', down);
  node.addEventListener('pointermove', move);
  node.addEventListener('pointerup', up);
  node.addEventListener('pointercancel', up);
  node.addEventListener('click', click, true);
  node.addEventListener('wheel', wheel, { passive: false });
  return {
    destroy() {
      node.removeEventListener('pointerdown', down);
      node.removeEventListener('pointermove', move);
      node.removeEventListener('pointerup', up);
      node.removeEventListener('pointercancel', up);
      node.removeEventListener('click', click, true);
      node.removeEventListener('wheel', wheel);
    },
  };
}

/** Desplaza la fila para que el elemento activo quede visible (p. ej. al cambiar de pestaña). */
export function revealActive(node: HTMLElement) {
  node.querySelector<HTMLElement>('.active')?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
}
