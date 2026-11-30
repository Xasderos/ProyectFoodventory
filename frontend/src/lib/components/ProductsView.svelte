<!--
  Vista Catálogo de productos: los "modelos" que se recuerdan aunque se borren del inventario.
  Se rellena sola al añadir/editar en el inventario. Tocar = editar · carrito = a la lista de la compra
  · "+" = añadir al inventario (si ya hay, entra como lote nuevo con la fecha de hoy).
  Filtro Todos/Alimentos/Hogar (por ubicación) y por categoría (chips) · al final, cargar/quitar el catálogo predeterminado (solo los que
  no se han tocado: editarlos o usarlos en el inventario los hace tuyos).
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { catalog } from '../catalog.svelte';
  import { dragScroll } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import { shopping } from '../shopping.svelte';
  import {
    formatQty,
    isoInDays,
    KINDS,
    kindOf,
    LOCATIONS,
    LOW_ALERTS,
    norm,
    plural,
    shelfLifeLabel,
    unitLabel,
  } from '../labels';
  import { toast } from '../toast.svelte';
  import type { Kind, Product } from '../types';
  import NavBar from './NavBar.svelte';
  import ProductDialog from './ProductDialog.svelte';
  import SearchBox from './SearchBox.svelte';

  let dialog: ProductDialog;
  let query = $state('');
  let category = $state<string | null>(null);
  let kind = $state<Kind | null>(null); // null = todos

  const ofKind = $derived(
    kind ? catalog.products.filter((p) => kindOf(p.location) === kind) : catalog.products,
  );
  const categories = $derived(
    [...new Set(ofKind.map((p) => p.category).filter((c): c is string => !!c))].sort(
      (a, b) => a.localeCompare(b, 'es'),
    ),
  );
  const builtin = $derived(catalog.products.filter((p) => p.builtin).length);

  const visible = $derived.by(() => {
    const q = norm(query.trim());
    return ofKind.filter(
      (p) =>
        (!category || p.category === category) &&
        (!q || norm(`${p.name} ${p.aliases.join(' ')} ${p.category ?? ''}`).includes(q)),
    );
  });

  function setKind(k: Kind | null) {
    kind = k;
    if (category && !ofKind.some((p) => p.category === category)) category = null;
  }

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
  <SearchBox
    bind:value={query}
    placeholder="Buscar en el catálogo…"
    label="Buscar en el catálogo"
    resettable={kind !== null || category !== null}
    onreset={() => {
      query = '';
      kind = null;
      category = null;
    }}
  />
  <div class="kinds" role="radiogroup" aria-label="Tipo de producto">
    {#each [{ value: null, label: 'Todos', icon: null }, ...KINDS] as k (k.value)}
      <button
        type="button"
        role="radio"
        class="chip"
        class:active={kind === k.value}
        aria-checked={kind === k.value}
        onclick={() => setKind(k.value)}
        >{#if k.icon}<Icon name={k.icon} />{/if}{k.label}</button
      >
    {/each}
  </div>
  {#if categories.length > 1}
    <nav class="hscroll cats" aria-label="Categoría" use:dragScroll>
      <button class="chip" class:active={!category} onclick={() => (category = null)}>Todas</button>
      {#each categories as c (c)}
        <button
          class="chip"
          class:active={category === c}
          aria-pressed={category === c}
          onclick={() => (category = category === c ? null : c)}>{c}</button
        >
      {/each}
    </nav>
  {/if}
</header>

<main>
  {#if !catalog.loaded}
    <p class="state">Cargando…</p>
  {:else if visible.length === 0}
    <div class="state">
      {#if query || category}
        <p>Nada coincide{query ? ` con «${query}»` : ''}{category ? ` en ${category}` : ''}.</p>
      {:else}
        <p>Aún no hay productos en el catálogo.</p>
        <small>Se guardan solos al añadir productos al inventario.</small>
        <button class="primary load" onclick={() => catalog.loadDefaults()}
          >Cargar catálogo predeterminado</button
        >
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
              {#if l}<span><Icon name={l.icon} /> {l.label}</span>{/if}
              {#if p.category}<span>{p.category}</span>{/if}
              {#if p.expiry_days !== null}<span><Icon name="hourglass" /> {shelfLifeLabel(p.expiry_days)}</span>{/if}
              {#if alertLabel(p)}<span><Icon name="bell" /> {alertLabel(p)}</span>{/if}
              {#if p.aliases.length}<span title={p.aliases.join(' · ')}
                  ><Icon name="tag" /> {plural(p.aliases.length, 'alias', 'alias')}</span
                >{/if}
            </span>
          </button>
          <button
            class="round cart"
            class:listed
            aria-label={listed ? `${p.name} ya está en la compra` : `Añadir ${p.name} a la compra`}
            title={listed ? 'Ya está en la lista de la compra' : 'Añadir a la lista de la compra'}
            onclick={() => shopping.addProduct(p.name)}><Icon name="cart" /></button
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
  {#if catalog.loaded && catalog.products.length}
    <section class="defaults" aria-label="Catálogo predeterminado">
      <p>
        <strong>Catálogo predeterminado</strong>
        <small
          >{builtin
            ? `${plural(builtin, 'producto sin usar', 'productos sin usar')}. Los que edites o añadas al inventario pasan a ser tuyos.`
            : 'Productos comunes con su vida útil y cómo salen en los tickets.'}</small
        >
      </p>
      <div>
        <button class="ghost" onclick={() => catalog.loadDefaults()}
          >{builtin ? 'Completar' : 'Cargar'}</button
        >
        {#if builtin}
          <button class="ghost" onclick={() => catalog.removeDefaults()}>Quitar</button>
        {/if}
      </div>
    </section>
  {/if}
</main>

<button class="fab primary" aria-label="Nuevo producto del catálogo" onclick={() => dialog.open(null)}
  >+</button
>

<ProductDialog bind:this={dialog} />

<style>
  .kinds {
    display: flex;
    gap: var(--sp-1);
  }
  .kinds .chip {
    flex: 1;
    justify-content: center;
  }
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
    color: var(--on-accent);
    background: var(--accent);
    border-color: var(--accent);
  }
  .cats {
    margin-top: var(--sp-2);
  }
  .load {
    margin-top: var(--sp-3);
    min-height: 44px;
    padding: 0 var(--sp-4);
  }
  .defaults {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--sp-2);
    margin: var(--sp-4) 0 calc(var(--sp-4) + 72px); /* sitio para el + flotante */
    padding: var(--sp-3);
    border: 1px dashed var(--border);
    border-radius: var(--radius);
  }
  .defaults p {
    flex: 1 1 14rem;
    margin: 0;
    display: grid;
    gap: 2px;
  }
  .defaults small {
    color: var(--text-muted);
    font-size: 0.8rem;
  }
  .defaults div {
    display: flex;
    gap: var(--sp-2);
  }
  .defaults button {
    min-height: 40px;
    padding: 0 var(--sp-3);
  }
  .hint {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
