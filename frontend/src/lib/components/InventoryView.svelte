<!-- Vista Inventario: Alimentos/Hogar + buscador + orden/filtros + pestañas de ubicación +
     caducados (aviso fijo arriba) + lista + botones flotantes: ticket · escribir · dictar · + alta. -->
<script lang="ts">
  import Icon from './Icon.svelte';
  import type { IconName } from '../icons';
  import { dragScroll, revealActive } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import { tick } from 'svelte';
  import {
    consumeOrder,
    daysUntil,
    formatQty,
    effectiveExpiry,
    isLow,
    KINDS,
    kindOf,
    locationsOf,
    norm,
    openLot,
    productKey,
    shortDate,
    unitLabel,
  } from '../labels';
  import type { Item } from '../types';
  import { ui, type Show, type Sort, type Tab } from '../ui.svelte';
  import ItemCard from './ItemCard.svelte';
  import IngestDialog from './IngestDialog.svelte';
  import ItemDialog from './ItemDialog.svelte';
  import NavBar from './NavBar.svelte';
  import SearchBox from './SearchBox.svelte';

  let dialog: ItemDialog;
  let ingestDialog: IngestDialog;
  let tabsEl: HTMLElement;
  let filtersOpen = $state(false);

  // La pestaña activa siempre visible dentro de la fila desplazable.
  $effect(() => {
    void ui.tab;
    if (tabsEl) requestAnimationFrame(() => revealActive(tabsEl));
  });

  // Desde el resumen de avisos: desplazar hasta la tarjeta y resaltarla.
  $effect(() => {
    const sel = ui.focus;
    if (!sel || inventory.loading) return;
    tick().then(() => {
      const el = document.querySelector<HTMLElement>(sel);
      ui.focus = null;
      if (!el) return;
      el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el.animate(
        [{ outline: '3px solid var(--accent)', outlineOffset: '2px' }, { outline: '3px solid transparent' }],
        { duration: 1600, easing: 'ease-in' },
      );
    });
  });

  type Group = { key: string; lots: Item[]; head: Item };

  // Lotes del inventario visible (alimentos u hogar) que casan con la búsqueda.
  const searched = $derived.by(() => {
    const q = norm(ui.query.trim());
    return inventory.items.filter(
      (i) =>
        kindOf(i.location) === ui.kind &&
        (!q || norm(`${i.name} ${i.category ?? ''}`).includes(q)),
    );
  });

  /** Lotes de una pestaña agrupados por producto. head = el que se gasta primero (FEFO, con
   * existencias). */
  function groupsOf(t: Tab): Group[] {
    const map = new Map<string, Item[]>();
    for (const i of searched) {
      if (t !== 'all' && i.location !== t) continue;
      const k = productKey(i.name);
      map.set(k, [...(map.get(k) ?? []), i]);
    }
    return [...map].map(([key, lots]) => {
      lots.sort((a, b) => a.id - b.id);
      const order = consumeOrder(lots);
      return { key, lots, head: order.find((l) => l.quantity > 0) ?? order[0] };
    });
  }

  const categoryOf = (g: Group) => g.lots[g.lots.length - 1].category ?? '';

  /** Filtros del panel: por producto (con todos sus lotes de la pestaña). Caducidad: solo lo que
   * queda en casa (o el aviso de caducado). */
  function passes(g: Group): boolean {
    if (ui.categories.size && !ui.categories.has(categoryOf(g))) return false;
    if (ui.show === 'all') return true;
    const stock = g.lots.filter((l) => l.quantity > 0);
    const within = (n: number) =>
      g.lots.some((l) => l.expired_qty !== null) ||
      stock.some((l) => l.expiry_date && daysUntil(l.expiry_date)! <= n);
    switch (ui.show) {
      case 'exp3':
        return within(3);
      case 'exp7':
        return within(7);
      case 'exp30':
        return within(30);
      case 'noexp':
        return stock.length > 0 && stock.every((l) => !l.expiry_date);
      case 'opened':
        return !!openLot(g.lots);
      case 'low':
        return isLow(g.lots) || !stock.length;
      case 'new':
        return g.lots.some((l) => daysUntil(l.added_on)! >= -7);
    }
  }

  const name = (g: Group) => g.head.name;
  /** Gastado: sin existencias ni aviso de caducado pendiente. */
  const spent = (g: Group) => g.lots.every((l) => l.quantity <= 0 && l.expired_qty === null);
  /** Clave del orden «caduca antes»: caducidad efectiva del lote con existencias que se gasta
   * primero (abierto ≥2 d sube progresivamente, ver `effectiveExpiry`). Gastado ⇒ al final. */
  const exp = (g: Group) => {
    if (spent(g)) return '~';
    const lot = consumeOrder(g.lots.filter((l) => l.quantity > 0))[0];
    if (!lot) return '0000';
    return effectiveExpiry(lot).date ?? '9999';
  };
  const bought = (g: Group) => g.lots.reduce((m, l) => (l.added_on > m ? l.added_on : m), '');
  const stockRatio = (g: Group) => {
    const full = Math.max(...g.lots.map((l) => l.full_quantity));
    const qty = g.lots.reduce((s, l) => s + l.quantity, 0);
    return full > 0 ? qty / full : qty > 0 ? 1 : 0;
  };
  const byName = (a: Group, b: Group) => name(a).localeCompare(name(b), 'es');
  const SORTERS: Record<Sort, (a: Group, b: Group) => number> = {
    // caduca antes primero, sin fecha al final, luego alfabético (igual que el backend)
    // comparación ordinal: con localeCompare «~» (gastado) iría antes que las fechas
    expiry: (a, b) => (exp(a) < exp(b) ? -1 : exp(a) > exp(b) ? 1 : 0) || byName(a, b),
    az: byName,
    za: (a, b) => byName(b, a),
    recent: (a, b) => bought(b).localeCompare(bought(a)) || byName(a, b),
    stock: (a, b) => stockRatio(a) - stockRatio(b) || byName(a, b),
  };

  const groups = $derived(groupsOf(ui.tab).filter(passes).sort(SORTERS[ui.sort]));
  // Divisor «Gastados» (solo en «caduca antes», donde van al final): primer gastado tras alguno con stock.
  const firstSpent = $derived(
    ui.sort === 'expiry' ? groups.findIndex((g, i) => i > 0 && spent(g) && !spent(groups[i - 1])) : -1,
  );

  const tabs = $derived<{ value: Tab; label: string; icon: IconName }[]>([
    { value: 'all', label: 'Todo', icon: 'home' },
    ...locationsOf(ui.kind).map((l) => ({ value: l.value as Tab, label: l.label, icon: l.icon })),
  ]);

  // Lotes visibles por pestaña (con búsqueda y filtros).
  const counts = $derived(
    new Map(
      tabs.map((t) => [
        t.value,
        groupsOf(t.value)
          .filter(passes)
          .reduce((n, g) => n + g.lots.length, 0),
      ]),
    ),
  );

  // Categorías del inventario visible (para el filtro); '' = sin categoría.
  const categories = $derived(
    [...new Set(groupsOf('all').map(categoryOf))].sort((a, b) =>
      !a ? 1 : !b ? -1 : a.localeCompare(b, 'es'),
    ),
  );

  const SORTS: { value: Sort; label: string }[] = [
    { value: 'expiry', label: 'Caduca antes' },
    { value: 'az', label: 'A–Z' },
    { value: 'za', label: 'Z–A' },
    { value: 'recent', label: 'Comprado reciente' },
    { value: 'stock', label: 'Menos stock' },
  ];
  const SHOWS: { value: Show; label: string }[] = [
    { value: 'all', label: 'Todo' },
    { value: 'exp3', label: 'Caduca ≤3 días' },
    { value: 'exp7', label: '≤1 semana' },
    { value: 'exp30', label: '≤1 mes' },
    { value: 'noexp', label: 'Sin fecha' },
    { value: 'opened', label: 'Abiertos' },
    { value: 'low', label: 'Queda poco' },
    { value: 'new', label: 'Comprado esta semana' },
  ];
  const filterCount = $derived(
    (ui.show !== 'all' ? 1 : 0) + ui.categories.size + (ui.sort !== 'expiry' ? 1 : 0),
  );

  function toggleCategory(c: string) {
    if (!ui.categories.delete(c)) ui.categories.add(c);
  }

  function resetFilters() {
    ui.clearFilters();
    ui.setSort('expiry');
  }

  function resetAll() {
    ui.query = '';
    resetFilters();
  }

  function openNew() {
    dialog.open(null, ui.newLocation);
  }

  // Atajos de teclado en escritorio: "n" = nuevo, "/" = buscar.
  function onKey(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (t.closest('input, textarea, select, dialog') || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'n') {
      e.preventDefault();
      openNew();
    } else if (e.key === '/') {
      e.preventDefault();
      document.getElementById('search')?.focus();
    }
  }
</script>

<svelte:window onkeydown={onKey} />

<header class="top">
  <NavBar />
  <div class="searchrow">
    <div class="kinds" role="radiogroup" aria-label="Inventario">
      {#each KINDS as k (k.value)}
        <button
          type="button"
          role="radio"
          aria-checked={ui.kind === k.value}
          class:active={ui.kind === k.value}
          title={k.label}
          onclick={() => ui.setKind(k.value)}
          ><Icon name={k.icon} /><span class="klabel">{k.label}</span></button
        >
      {/each}
    </div>
    <SearchBox
      id="search"
      bind:value={ui.query}
      label="Buscar producto o categoría"
      resettable={filterCount > 0}
      onreset={resetAll}
    />
    <button
      type="button"
      class="icon filter-btn"
      class:on={filtersOpen || filterCount > 0}
      aria-expanded={filtersOpen}
      aria-controls="filters"
      aria-label="Ordenar y filtrar"
      title="Ordenar y filtrar"
      onclick={() => (filtersOpen = !filtersOpen)}
      ><Icon name="sliders" />{#if filterCount}<span class="dot">{filterCount}</span>{/if}</button
    >
  </div>
  {#if filtersOpen}
    <div id="filters" class="filters">
      <div class="frow">
        <span class="flabel">Ordenar</span>
        <div class="hscroll" use:dragScroll>
          {#each SORTS as o (o.value)}
            <button
              type="button"
              class="chip"
              class:active={ui.sort === o.value}
              aria-pressed={ui.sort === o.value}
              onclick={() => ui.setSort(o.value)}>{o.label}</button
            >
          {/each}
        </div>
      </div>
      <div class="frow">
        <span class="flabel">Mostrar</span>
        <div class="hscroll" use:dragScroll>
          {#each SHOWS as o (o.value)}
            <button
              type="button"
              class="chip"
              class:active={ui.show === o.value}
              aria-pressed={ui.show === o.value}
              onclick={() => (ui.show = o.value)}>{o.label}</button
            >
          {/each}
        </div>
      </div>
      {#if categories.length > 1 || ui.categories.size}
        <div class="frow">
          <span class="flabel">Categoría</span>
          <div class="hscroll" use:dragScroll>
            {#each categories as c (c)}
              <button
                type="button"
                class="chip"
                class:active={ui.categories.has(c)}
                aria-pressed={ui.categories.has(c)}
                onclick={() => toggleCategory(c)}>{c || 'Sin categoría'}</button
              >
            {/each}
          </div>
        </div>
      {/if}
      {#if filterCount}
        <button
          type="button"
          class="link"
          onclick={resetFilters}>Quitar orden y filtros</button
        >
      {/if}
    </div>
  {/if}
  <nav class="tabs hscroll" aria-label="Ubicación" bind:this={tabsEl} use:dragScroll>
    {#each tabs as t (t.value)}
      <button
        class="chip"
        class:active={ui.tab === t.value}
        aria-pressed={ui.tab === t.value}
        onclick={() => (ui.tab = t.value)}
      >
        <span class="ticon"><Icon name={t.icon} /></span>
        <span>{t.label} <span class="count">{counts.get(t.value) ?? 0}</span></span>
      </button>
    {/each}
  </nav>
</header>

<main>
  {#if inventory.expired.length}
    <!-- Caducados: el servidor los ha dado por agotados; aviso que no se puede pasar por alto. -->
    <ul class="list expired" aria-label="Caducados">
      {#each inventory.expired as lot (lot.id)}
        <li id="expired-{lot.id}" role="alert">
          <span class="icon"><Icon name="alert" /></span>
          <div class="msg">
            <strong>Caducado · {lot.name}</strong>
            <small
              >Caducó el {shortDate(lot.expiry_date!)}. Se ha dado por agotado (había {formatQty(
                lot.expired_qty!,
              )}
              {unitLabel(lot.unit)}).</small
            >
          </div>
          <div class="actions">
            <button onclick={() => inventory.resolveExpired(lot, false)}><Icon name="trash" /> Tirado</button>
            <button class="keep" onclick={() => inventory.resolveExpired(lot, true)}
              >Sigue bueno</button
            >
          </div>
        </li>
      {/each}
    </ul>
  {/if}
  {#if inventory.loading && inventory.items.length === 0}
    <p class="state">Cargando…</p>
  {:else if inventory.error}
    <div class="state">
      <p>No se pudo conectar con el servidor.<br /><small>{inventory.error}</small></p>
      <button class="ghost" onclick={() => inventory.load()}>Reintentar</button>
    </div>
  {:else if groups.length === 0}
    <div class="state">
      {#if ui.filtered}
        <p>Nada coincide con los filtros{ui.query ? ` ni con «${ui.query}»` : ''}.</p>
        <button class="ghost" onclick={() => ui.clearFilters()}>Quitar filtros</button>
      {:else if ui.query}
        <p>Nada coincide con «{ui.query}».</p>
      {:else}
        <p>
          {ui.kind === 'home'
            ? 'Aún no hay productos del hogar (papel, limpieza, higiene…).'
            : 'Aquí no hay nada todavía.'}
        </p>
        <button class="primary" onclick={openNew}>Añadir un producto</button>
      {/if}
    </div>
  {:else}
    <ul class="list">
      {#each groups as g, i (g.key)}
        {#if i === firstSpent}
          <li>
            <button class="divider" aria-expanded={ui.showSpent} onclick={() => ui.toggleSpent()}>
              Gastados ({groups.length - firstSpent})
              <Icon name="chevron" />
            </button>
          </li>
        {/if}
        {#if firstSpent >= 0 && i >= firstSpent && !ui.showSpent}
          <!-- plegado -->
        {:else if g.lots.length === 1}
          <ItemCard
            item={g.head}
            showLocation={ui.tab === 'all'}
            onedit={() => dialog.open(g.head)}
          />
        {:else}
          {@const open = ui.expanded.has(g.key)}
          <ItemCard
            item={g.head}
            group={g.lots}
            expanded={open}
            showLocation={ui.tab === 'all'}
            onedit={() => ui.toggleExpanded(g.key)}
          />
          {#if open}
            {#each consumeOrder(g.lots) as lot (lot.id)}
              <ItemCard
                item={lot}
                nested
                showLocation={ui.tab === 'all'}
                onedit={() => dialog.open(lot)}
              />
            {/each}
          {/if}
        {/if}
      {/each}
    </ul>
    <p class="hint">Desliza ← a la compra · → eliminar</p>
  {/if}
</main>

<div class="fabs">
  <button
    class="mini"
    aria-label="Leer un ticket de la compra"
    title="Ticket de la compra (foto o PDF)"
    onclick={() => ingestDialog.openTicket('inventory')}><Icon name="receipt" /></button
  >
  <button
    class="mini"
    aria-label="Añadir escribiendo una lista"
    title="Escribir una lista («2 leche», «12 huevos»…)"
    onclick={() => ingestDialog.openText('inventory')}><Icon name="list" /></button
  >
  <button
    class="mini"
    aria-label="Añadir por voz"
    title="Añadir por voz"
    onclick={() => ingestDialog.openVoice('inventory')}><Icon name="mic" /></button
  >
  <button class="fab primary" aria-label="Añadir producto (n)" onclick={openNew}>+</button>
</div>

<ItemDialog bind:this={dialog} />
<IngestDialog bind:this={ingestDialog} />

<style>
  .divider {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    width: 100%;
    min-height: 40px;
    margin-top: var(--sp-2);
    padding: 0;
    border: 0;
    background: none;
    color: var(--text-muted);
    font: inherit;
    font-size: 0.85rem;
    cursor: pointer;
  }
  .divider :global(svg) {
    order: 1;
    transition: transform 0.15s;
  }
  .divider[aria-expanded='true'] :global(svg) {
    transform: rotate(180deg);
  }
  .divider::after {
    content: '';
    flex: 1;
    border-top: 1px solid var(--border);
  }
  .expired {
    margin-bottom: var(--sp-3);
  }
  .expired li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--sp-2) var(--sp-3);
    padding: var(--sp-3) var(--sp-4);
    border-radius: var(--radius);
    background: var(--exp-red-bg);
    border: 1px solid color-mix(in srgb, var(--exp-red) 35%, transparent);
    box-shadow: inset 4px 0 0 var(--exp-red);
  }
  .expired .icon {
    font-size: 1.4rem;
    color: var(--exp-red);
  }
  .expired .msg {
    flex: 1;
    min-width: 12em;
    display: grid;
  }
  .expired strong {
    font-weight: 600;
    color: var(--exp-red);
  }
  .expired small {
    color: var(--text-muted);
    font-size: 0.85rem;
  }
  .expired .actions {
    display: flex;
    gap: var(--sp-2);
    margin-left: auto;
  }
  .expired button {
    min-height: 40px;
    padding: 0 var(--sp-3);
    border-radius: var(--radius-ctl);
    border: 1px solid var(--border);
    background: var(--surface);
    color: var(--text);
    font-weight: 500;
  }
  .expired button.keep {
    border-color: var(--text);
    background: var(--text);
    color: var(--surface);
  }
  .searchrow {
    display: flex;
    gap: var(--sp-2);
    align-items: center;
  }
  .kinds {
    display: flex;
    gap: var(--sp-1);
    padding: var(--sp-1);
    border-radius: var(--radius);
    background: var(--chip);
    flex: none;
  }
  .kinds button {
    display: inline-flex;
    align-items: center;
    gap: var(--sp-2);
    min-height: 36px;
    min-width: 40px;
    justify-content: center;
    padding: 0 var(--sp-3);
    border: 0;
    border-radius: var(--radius-sm);
    background: transparent;
    color: var(--text-muted);
    font-weight: 500;
    transition: background-color 0.15s var(--ease);
  }
  .kinds button.active {
    background: var(--surface);
    color: var(--text);
    box-shadow: 0 1px 2px rgb(0 0 0 / 0.08);
  }
  @media (max-width: 560px) {
    .klabel {
      display: none;
    }
    .kinds button {
      padding: 0 var(--sp-2);
    }
  }
  .filter-btn {
    position: relative;
    flex: none;
  }
  .filter-btn.on {
    background: var(--accent);
    color: var(--on-accent);
  }
  .dot {
    position: absolute;
    top: -4px;
    right: -4px;
    min-width: 18px;
    height: 18px;
    padding: 0 4px;
    border-radius: 999px;
    background: var(--danger);
    color: #fff;
    font-size: 0.75rem;
    font-weight: 600;
    line-height: 18px;
    font-variant-numeric: tabular-nums;
  }
  .filters {
    display: grid;
    gap: var(--sp-2);
  }
  .frow {
    display: grid;
    gap: 2px;
  }
  .flabel {
    font-size: 0.8rem;
    font-weight: 500;
    color: var(--text-muted);
  }
  .filters .link {
    justify-self: start;
    min-height: 32px;
    padding: 0;
    border: 0;
    background: none;
    color: var(--accent);
    font-weight: 500;
  }
  .tabs {
    padding-block: 2px; /* deja ver el anillo de foco */
  }
  .count {
    opacity: 0.7;
    font-weight: 400;
    font-variant-numeric: tabular-nums;
  }
  .hint {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
