<!--
  Fila del inventario: toca el cuerpo para editar; +/− ajusta un paso, mantener pulsado = ×10.
  El borde izquierdo y la etiqueta toman el color del aviso de caducidad.
-->
<script lang="ts">
  import { inventory } from '../inventory.svelte';
  import { expiryInfo, formatQty, LOCATIONS, LONG_PRESS_FACTOR, STEP, unitLabel } from '../labels';
  import { longPress } from '../longPress';
  import { shopping } from '../shopping.svelte';
  import type { Item } from '../types';

  let { item, showLocation, onedit }: { item: Item; showLocation: boolean; onedit: () => void } =
    $props();

  const expiry = $derived(expiryInfo(item.expiry_date));
  const step = $derived(STEP[item.unit]);
  const low = $derived(item.min_quantity !== null && item.quantity <= item.min_quantity);
  const inList = $derived(shopping.byItem.has(item.id));
  const loc = $derived(LOCATIONS.find((l) => l.value === item.location));
  const big = $derived(step * LONG_PRESS_FACTOR);

  // Indicador breve ("+10") para confirmar que la pulsación larga ha hecho efecto.
  let bump = $state<string | null>(null);
  let bumpTimer: ReturnType<typeof setTimeout>;
  function adjustBig(sign: 1 | -1) {
    inventory.adjust(item, sign * big);
    bump = `${sign > 0 ? '+' : '−'}${formatQty(big)}`;
    clearTimeout(bumpTimer);
    bumpTimer = setTimeout(() => (bump = null), 900);
  }
</script>

<li class="card exp-{expiry.state}" class:empty={item.quantity === 0}>
  <button class="body" onclick={onedit} aria-label="Editar {item.name}">
    <span class="name">{item.name}</span>
    <span class="meta">
      {#if showLocation && loc}<span title={loc.label}>{loc.icon} {loc.label}</span>{/if}
      {#if item.category}<span>{item.category}</span>{/if}
      {#if expiry.text}<span class="badge {expiry.state}">{expiry.text}</span>{/if}
      {#if low}<span class="badge low">Queda poco</span>{/if}
      {#if inList}<span title="En la lista de la compra">🛒</span>{/if}
    </span>
  </button>

  <div class="qty">
    <button
      class="round"
      aria-label="Quitar {formatQty(step)} {unitLabel(item.unit)}"
      title="Mantén pulsado para quitar {formatQty(big)}"
      disabled={item.quantity === 0}
      use:longPress={() => adjustBig(-1)}
      onclick={() => inventory.adjust(item, -step)}>−</button
    >
    <span class="value"
      ><strong>{formatQty(item.quantity)}</strong> <small>{unitLabel(item.unit)}</small>
      {#if bump}<span class="bump" aria-live="polite">{bump}</span>{/if}</span
    >
    <button
      class="round"
      aria-label="Añadir {formatQty(step)} {unitLabel(item.unit)}"
      title="Mantén pulsado para añadir {formatQty(big)}"
      use:longPress={() => adjustBig(1)}
      onclick={() => inventory.adjust(item, step)}>+</button
    >
  </div>
</li>

<style>
  .card {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: var(--sp-2) var(--sp-2) var(--sp-2) 0;
  }
  .card.empty .name {
    color: var(--text-muted);
    text-decoration: line-through;
  }
  .body {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 4px;
    padding: var(--sp-1) var(--sp-3);
    text-align: left;
    background: none;
    border: 0;
    border-radius: var(--radius);
  }
  .name {
    font-weight: 600;
    font-size: 1.02rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 100%;
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 10px;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  /* Franja lateral con el color del aviso: se ve de un vistazo al recorrer la lista. */
  .card.exp-yellow {
    box-shadow: inset 4px 0 0 var(--exp-yellow);
  }
  .card.exp-orange {
    box-shadow: inset 4px 0 0 var(--exp-orange);
  }
  .card.exp-red,
  .card.exp-expired {
    box-shadow: inset 4px 0 0 var(--exp-red);
  }
  .qty {
    display: flex;
    align-items: center;
    gap: var(--sp-1);
  }
  .round {
    touch-action: manipulation;
    user-select: none;
    -webkit-user-select: none;
    -webkit-touch-callout: none;
  }
  .value {
    position: relative;
    min-width: 3.6em;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .value small {
    color: var(--text-muted);
  }
  .bump {
    position: absolute;
    left: 50%;
    top: -1.1em;
    transform: translateX(-50%);
    font-size: 0.75rem;
    font-weight: 700;
    color: var(--accent);
    pointer-events: none;
    animation: rise 0.9s ease-out forwards;
  }
  @keyframes rise {
    from {
      opacity: 1;
      translate: 0 4px;
    }
    to {
      opacity: 0;
      translate: 0 -6px;
    }
  }
</style>
