<!-- Fila de la lista de la compra: [○ comprar] nombre + contexto · [−qty+] si vinculado · [✕]. -->
<script lang="ts">
  import { inventory } from '../inventory.svelte';
  import { formatQty, STEP, unitLabel } from '../labels';
  import { shopping } from '../shopping.svelte';
  import type { ShoppingEntry } from '../types';

  let { entry }: { entry: ShoppingEntry } = $props();

  const item = $derived(
    entry.item_id === null ? undefined : inventory.items.find((i) => i.id === entry.item_id),
  );
  const step = $derived(item ? STEP[item.unit] : 1);
  // Lo que hay en casa, sumando todos los lotes del producto.
  const have = $derived(item ? inventory.lotsOf(item).reduce((sum, l) => sum + l.quantity, 0) : 0);
</script>

<li class="row">
  <button
    class="check"
    aria-label="Comprado: {entry.name}"
    title="Marcar como comprado"
    onclick={() => shopping.purchase(entry)}
  ></button>

  <div class="body">
    <span class="name">{entry.name}</span>
    {#if item}
      <span class="meta">Hay {formatQty(+have.toFixed(3))} {unitLabel(item.unit)}</span>
    {/if}
  </div>

  {#if item && entry.quantity !== null}
    <div class="qty" aria-label="Cantidad a comprar">
      <button
        class="round"
        aria-label="Comprar menos"
        disabled={entry.quantity <= step}
        onclick={() => shopping.setQuantity(entry, +(entry.quantity! - step).toFixed(3))}>−</button
      >
      <span class="value"
        ><strong>{formatQty(entry.quantity)}</strong> <small>{unitLabel(item.unit)}</small></span
      >
      <button
        class="round"
        aria-label="Comprar más"
        onclick={() => shopping.setQuantity(entry, +(entry.quantity! + step).toFixed(3))}>+</button
      >
    </div>
  {/if}

  <button class="remove" aria-label="Quitar {entry.name} de la lista" onclick={() => shopping.remove(entry)}
    >✕</button
  >
</li>

<style>
  .row {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: var(--sp-2);
    min-height: 60px;
  }
  .check {
    flex: none;
    width: 32px;
    height: 32px;
    margin: 0 var(--sp-1);
    border-radius: 50%;
    border: 2px solid var(--accent);
    background: transparent;
  }
  .check:hover,
  .check:active {
    background: var(--accent);
    box-shadow: inset 0 0 0 4px var(--surface);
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
  }
  .value {
    min-width: 3.2em;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .value small {
    color: var(--text-muted);
  }
  .remove {
    flex: none;
    width: 36px;
    height: 36px;
    border: 0;
    border-radius: 50%;
    background: none;
    color: var(--text-muted);
  }
  .remove:hover {
    background: var(--chip);
  }
</style>
