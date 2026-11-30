<!--
  Fila de la lista de la compra, con los mismos gestos que el inventario:
  deslizar ← = comprado (si está vinculado, entra en el inventario) · deslizar → = quitar de la
  lista (sin confirmar: Deshacer). +/− (si está vinculado) = paso; mantener pulsado = ×10.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { catalog } from '../catalog.svelte';
  import { inventory } from '../inventory.svelte';
  import { formatQty, kindOf, LONG_PRESS_FACTOR, STEP, unitLabel } from '../labels';
  import { longPress } from '../longPress';
  import { shopping } from '../shopping.svelte';
  import { swipe } from '../swipe';
  import type { ShoppingEntry } from '../types';

  let { entry }: { entry: ShoppingEntry } = $props();

  const item = $derived(
    entry.item_id === null ? undefined : inventory.items.find((i) => i.id === entry.item_id),
  );
  // Sin lotes en casa pero en el catálogo: al comprarla se crea el lote con sus datos.
  const product = $derived(item ? undefined : catalog.find(entry.name));
  const unit = $derived(item?.unit ?? product?.unit);
  // Del hogar (papel, limpieza…): icono junto al nombre para distinguirlo en la lista única.
  const loc = $derived(item?.location ?? product?.location);
  const home = $derived(!!loc && kindOf(loc) === 'home');
  const step = $derived(unit ? STEP[unit] : 1);
  const big = $derived(step * LONG_PRESS_FACTOR);
  // Lo que hay en casa, sumando todos los lotes del producto.
  const have = $derived(item ? inventory.lotsOf(item).reduce((sum, l) => sum + l.quantity, 0) : 0);

  /** Cantidad a comprar; nunca por debajo de un paso. */
  function change(delta: number) {
    if (entry.quantity === null) return;
    shopping.setQuantity(entry, Math.max(step, +(entry.quantity + delta).toFixed(3)));
  }

  // ---- Deslizar ----
  let width = $state(0);
  let dx = $state(0);
  let dragging = $state(false);
  const threshold = $derived(Math.min(110, width * 0.33));
  const armed = $derived(Math.abs(dx) >= threshold);
  const dir = $derived(dx > 0 ? 'del' : dx < 0 ? 'shop' : null);

  function onmove(d: number) {
    const wasArmed = armed;
    dragging = true;
    dx = Math.max(-width, Math.min(width, d));
    if (armed && !wasArmed) navigator.vibrate?.(15);
  }
  function onend(d: number) {
    dragging = false;
    if (d <= -threshold) {
      dx = -width; // sale de la vista mientras se marca
      shopping.purchase(entry).finally(() => (dx = 0));
    } else if (d >= threshold) {
      dx = width;
      shopping.remove(entry).finally(() => (dx = 0));
    } else dx = 0;
  }
</script>

<li class="swipe" bind:clientWidth={width}>
  {#if dir}
    <div class="under {dir}" class:armed>
      <span><Icon name={dir === 'del' ? 'trash' : 'check'} /> {dir === 'del' ? 'Quitar' : 'Comprado'}</span>
    </div>
  {/if}

  <div
    class="row"
    class:dragging
    style:transform={dx ? `translateX(${dx}px)` : undefined}
    use:swipe={{ onmove, onend }}
  >
    <div class="body">
      <span class="name"
        >{#if home}<span class="kind" title="Hogar" aria-label="Hogar"><Icon name="sofa" /></span
          >{/if}{entry.name}</span
      >
      {#if item}
        <span class="meta">Hay {formatQty(+have.toFixed(3))} {unitLabel(item.unit)}</span>
      {:else if product}
        <span class="meta">No hay en casa</span>
      {/if}
    </div>

    {#if unit && entry.quantity !== null}
      <div class="qty" data-noswipe aria-label="Cantidad a comprar">
        <button
          class="round"
          aria-label="Comprar {formatQty(step)} {unitLabel(unit)} menos"
          title="Mantén pulsado para quitar {formatQty(big)}"
          disabled={entry.quantity <= step}
          use:longPress={() => change(-big)}
          onclick={() => change(-step)}>−</button
        >
        <span class="value"
          ><strong>{formatQty(entry.quantity)}</strong> <small>{unitLabel(unit)}</small></span
        >
        <button
          class="round"
          aria-label="Comprar {formatQty(step)} {unitLabel(unit)} más"
          title="Mantén pulsado para añadir {formatQty(big)}"
          use:longPress={() => change(big)}
          onclick={() => change(step)}>+</button
        >
      </div>
    {/if}
  </div>
</li>

<style>
  .kind {
    margin-right: 6px;
    color: var(--text-muted);
  }
  .row {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: var(--sp-2) var(--sp-2) var(--sp-2) var(--sp-4);
    min-height: 60px;
    touch-action: pan-y; /* scroll vertical nativo; el horizontal es el gesto de deslizar */
    transition: transform 0.2s ease-out;
    cursor: grab;
  }
  .row.dragging {
    transition: none;
    cursor: grabbing;
  }
  .body {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }
  .name {
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .meta {
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .qty {
    display: flex;
    align-items: center;
    gap: var(--sp-1);
    cursor: auto;
  }
  .round {
    touch-action: manipulation;
    -webkit-touch-callout: none;
  }
  .value {
    min-width: 3.2em;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .value small {
    color: var(--text-muted);
  }
</style>
