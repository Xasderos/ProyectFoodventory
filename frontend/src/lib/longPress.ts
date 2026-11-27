// Acción Svelte (`use:longPress={fn}`): mantener pulsado ≥ LONG_MS ejecuta `fn` (con vibración)
// y anula el click normal que llega al soltar. El click/teclado normal sigue funcionando igual.
const LONG_MS = 450;

export function longPress(node: HTMLElement, onLong: () => void) {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let fired = false;

  const cancel = () => clearTimeout(timer);
  function down(e: PointerEvent) {
    if (e.button !== 0 || (node as HTMLButtonElement).disabled) return;
    fired = false;
    timer = setTimeout(() => {
      fired = true;
      navigator.vibrate?.(20);
      onLong();
    }, LONG_MS);
  }
  function click(e: MouseEvent) {
    if (fired) {
      e.preventDefault();
      e.stopImmediatePropagation();
      fired = false;
    }
  }
  // Evita el menú contextual / selección que abre el navegador al mantener pulsado en móvil.
  const noMenu = (e: Event) => e.preventDefault();

  node.addEventListener('pointerdown', down);
  node.addEventListener('pointerup', cancel);
  node.addEventListener('pointerleave', cancel);
  node.addEventListener('pointercancel', cancel);
  node.addEventListener('click', click, true);
  node.addEventListener('contextmenu', noMenu);
  return {
    update(fn: () => void) {
      onLong = fn;
    },
    destroy() {
      cancel();
      node.removeEventListener('pointerdown', down);
      node.removeEventListener('pointerup', cancel);
      node.removeEventListener('pointerleave', cancel);
      node.removeEventListener('pointercancel', cancel);
      node.removeEventListener('click', click, true);
      node.removeEventListener('contextmenu', noMenu);
    },
  };
}
