<!-- Fila del inventario: toca el cuerpo para editar; botones +/- para ajustes rápidos. -->
<script lang="ts">
  import { inventory } from '../inventory.svelte';
  import { expiryInfo, formatQty, LOCATIONS, STEP, unitLabel } from '../labels';
  import type { Item } from '../types';

  let { item, showLocation, onedit }: { item: Item; showLocation: boolean; onedit: () => void } =
    $props();

  const expiry = $derived(expiryInfo(item.expiry_date));
  const step = $derived(STEP[item.unit]);
  const low = $derived(item.min_quantity !== null && item.quantity <= item.min_quantity);
  const loc = $derived(LOCATIONS.find((l) => l.value === item.location));
</script>

<li class="card" class:empty={item.quantity === 0}>
  <button class="body" onclick={onedit} aria-label="Editar {item.name}">
    <span class="name">{item.name}</span>
    <span class="meta">
      {#if showLocation && loc}<span title={loc.label}>{loc.icon} {loc.label}</span>{/if}
      {#if item.category}<span>{item.category}</span>{/if}
      {#if expiry.text}<span class="badge {expiry.state}">{expiry.text}</span>{/if}
      {#if low}<span class="badge low">Queda poco</span>{/if}
    </span>
  </button>

  <div class="qty">
    <button
      class="round"
      aria-label="Quitar {formatQty(step)} {unitLabel(item.unit)}"
      disabled={item.quantity === 0}
      onclick={() => inventory.adjust(item, -step)}>−</button
    >
    <span class="value"
      ><strong>{formatQty(item.quantity)}</strong> <small>{unitLabel(item.unit)}</small></span
    >
    <button
      class="round"
      aria-label="Añadir {formatQty(step)} {unitLabel(item.unit)}"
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
  .badge {
    padding: 1px 8px;
    border-radius: 999px;
    font-weight: 600;
  }
  .badge.ok {
    background: var(--chip);
  }
  .badge.soon {
    background: var(--warn-bg);
    color: var(--warn);
  }
  .badge.expired {
    background: var(--danger-bg);
    color: var(--danger);
  }
  .badge.low {
    background: var(--info-bg);
    color: var(--info);
  }
  .qty {
    display: flex;
    align-items: center;
    gap: var(--sp-1);
  }
  .value {
    min-width: 3.6em;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .value small {
    color: var(--text-muted);
  }
</style>
