<!--
  Vista Catálogo de productos: los "modelos" que se recuerdan aunque se borren del inventario.
  Se rellena sola al añadir/editar en el inventario. Tocar = editar · 🛒 = a la lista de la compra
  · "+" = añadir al inventario (si ya hay, entra como lote nuevo con la fecha de hoy).
-->
<script lang="ts">
  import { catalog } from '../catalog.svelte';
  import { inventory } from '../inventory.svelte';
  import { shopping } from '../shopping.svelte';
  import {
    formatQty,
    isoInDays,
    LOCATIONS,
    LOW_ALERTS,
    norm,
    plural,
    shelfLifeLabel,
    unitLabel,
  } from '../labels';
  import { toast } from '../toast.svelte';
  import type { Product } from '../types';
  import NavBar from './NavBar.svelte';
  import ProductDialog from './ProductDialog.svelte';

  let dialog: ProductDialog;
  let query = $state('');

  const visible = $derived.by(() => {
    const q = norm(query.trim());
    return q
      ? catalog.products.filter((p) => norm(`${p.name} ${p.aliases.join(' ')} ${p.category ?? ''}`).includes(q))
      : catalog.products;
  });

  const loc = (p: Product) => LOCATIONS.find((l) => l.value === p.location);
  const alertLabel = (p: Product) =>
    p.low_alert === 0 ? '' : (LOW_ALERTS.find((a) => a.value === p.low_alert)?.label ?? '');

  /** Alta directa en el inventario con los datos del catálogo, con Deshacer. */
  async function addToInventory(p: Product) {
    const isLot = inventory.lotsOf(p).length > 0;
    try {
      const item = await inventory.create({
        name: p.name,
        quantity: p.quantity,
        unit: p.unit,
        location: p.location,
        category: p.category,
        low_alert: p.low_alert,
        expiry_date: p.expiry_days === null ? null : isoInDays(p.expiry_days),
        notes: null,
      });
      toast.show(`«${p.name}» añadido al inventario${isLot ? ' (lote nuevo)' : ''}`, {
        label: 'Deshacer',
        run: () => inventory.remove(item),
      });
    } catch (err) {
      toast.show(`No se pudo añadir: ${(err as Error).message}`);
    }
  }
</script>

<header class="top">
  <NavBar />
  <input
    type="search"
    placeholder="Buscar en el catálogo…"
    bind:value={query}
    autocomplete="off"
    aria-label="Buscar en el catálogo"
  />
</header>

<main>
  {#if !catalog.loaded}
    <p class="state">Cargando…</p>
  {:else if visible.length === 0}
    <div class="state">
      {#if query}
        <p>Nada coincide con «{query}».</p>
      {:else}
        <p>Aún no hay productos en el catálogo.</p>
        <small>Se guardan solos al añadir productos al inventario.</small>
      {/if}
    </div>
  {:else}
    <ul class="list">
      {#each visible as p (p.id)}
        {@const l = loc(p)}
        {@const listed = shopping.has(p.name)}
        <li class="row">
          <button class="body" onclick={() => dialog.open(p)} aria-label="Editar {p.name}">
            <span class="name">{p.name}</span>
            <span class="meta">
              <span>{formatQty(p.quantity)} {unitLabel(p.unit)}</span>
              {#if l}<span>{l.icon} {l.label}</span>{/if}
              {#if p.category}<span>{p.category}</span>{/if}
              {#if p.expiry_days !== null}<span>⏳ {shelfLifeLabel(p.expiry_days)}</span>{/if}
              {#if alertLabel(p)}<span>🔔 {alertLabel(p)}</span>{/if}
              {#if p.aliases.length}<span title={p.aliases.join(' · ')}
                  >🏷️ {plural(p.aliases.length, 'alias', 'alias')}</span
                >{/if}
            </span>
          </button>
          <button
            class="round cart"
            class:listed
            aria-label={listed ? `${p.name} ya está en la compra` : `Añadir ${p.name} a la compra`}
            title={listed ? 'Ya está en la lista de la compra' : 'Añadir a la lista de la compra'}
            onclick={() => shopping.addProduct(p.name)}>🛒</button
          >
          <button
            class="round"
            aria-label="Añadir {p.name} al inventario"
            title="Añadir al inventario"
            onclick={() => addToInventory(p)}>+</button
          >
        </li>
      {/each}
    </ul>
    <p class="hint">Se actualiza solo con lo último que añadas o edites en el inventario.</p>
  {/if}
</main>

<button class="fab primary" aria-label="Nuevo producto del catálogo" onclick={() => dialog.open(null)}
  >+</button
>

<ProductDialog bind:this={dialog} />

<style>
  .row {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: var(--sp-2) var(--sp-3) var(--sp-2) 0;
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
  }
  .name {
    font-weight: 600;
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
  .cart {
    font-size: 1.05rem;
  }
  /* Ya en la lista: botón "encendido" (sigue pulsable: avisa de que ya está). */
  .cart.listed {
    background: var(--accent);
    border-color: var(--accent);
  }
  .hint {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
