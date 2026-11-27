<!-- Vista Inventario: buscador + pestañas de ubicación + lista + botón flotante de alta. -->
<script lang="ts">
  import { dragScroll, revealActive } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import { consumeOrder, LOCATIONS, norm, productKey } from '../labels';
  import type { Item } from '../types';
  import { ui, type Tab } from '../ui.svelte';
  import ItemCard from './ItemCard.svelte';
  import ItemDialog from './ItemDialog.svelte';
  import NavBar from './NavBar.svelte';

  let dialog: ItemDialog;
  let tabsEl: HTMLElement;

  // La pestaña activa siempre visible dentro de la fila desplazable.
  $effect(() => {
    void ui.tab;
    if (tabsEl) requestAnimationFrame(() => revealActive(tabsEl));
  });

  type Group = { key: string; lots: Item[]; head: Item };

  const searched = $derived.by(() => {
    const q = norm(ui.query.trim());
    return q
      ? inventory.items.filter((i) => norm(`${i.name} ${i.category ?? ''}`).includes(q))
      : inventory.items;
  });

  /** Lotes visibles agrupados por producto. head = el que se gasta primero (FEFO, con existencias).
   * Orden: caduca antes primero, sin fecha al final, luego alfabético (igual que el backend). */
  const groups = $derived.by(() => {
    const map = new Map<string, Item[]>();
    for (const i of searched) {
      if (ui.tab !== 'all' && i.location !== ui.tab) continue;
      const k = productKey(i.name);
      map.set(k, [...(map.get(k) ?? []), i]);
    }
    const out: Group[] = [...map].map(([key, lots]) => {
      lots.sort((a, b) => a.id - b.id);
      const order = consumeOrder(lots);
      return { key, lots, head: order.find((l) => l.quantity > 0) ?? order[0] };
    });
    const exp = (g: Group) => consumeOrder(g.lots)[0].expiry_date ?? '9999';
    return out.sort(
      (a, b) => exp(a).localeCompare(exp(b)) || a.head.name.localeCompare(b.head.name, 'es'),
    );
  });

  const count = (t: Tab) =>
    t === 'all' ? searched.length : searched.filter((i) => i.location === t).length;

  const tabs: { value: Tab; label: string; icon: string }[] = [
    { value: 'all', label: 'Todo', icon: '🏠' },
    ...LOCATIONS.map((l) => ({ value: l.value as Tab, label: l.label, icon: l.icon })),
  ];

  function openNew() {
    dialog.open(null, ui.tab === 'all' ? ui.lastLocation : ui.tab);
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
  <input
    id="search"
    type="search"
    placeholder="Buscar producto o categoría…"
    bind:value={ui.query}
    autocomplete="off"
    aria-label="Buscar"
  />
  <nav class="tabs hscroll" aria-label="Ubicación" bind:this={tabsEl} use:dragScroll>
    {#each tabs as t (t.value)}
      <button
        class="chip"
        class:active={ui.tab === t.value}
        aria-pressed={ui.tab === t.value}
        onclick={() => (ui.tab = t.value)}
      >
        <span class="ticon" aria-hidden="true">{t.icon}</span>
        <span>{t.label} <span class="count">{count(t.value)}</span></span>
      </button>
    {/each}
  </nav>
</header>

<main>
  {#if inventory.loading && inventory.items.length === 0}
    <p class="state">Cargando…</p>
  {:else if inventory.error}
    <div class="state">
      <p>No se pudo conectar con el servidor.<br /><small>{inventory.error}</small></p>
      <button class="ghost" onclick={() => inventory.load()}>Reintentar</button>
    </div>
  {:else if groups.length === 0}
    <div class="state">
      {#if ui.query}
        <p>Nada coincide con «{ui.query}».</p>
      {:else}
        <p>Aquí no hay nada todavía.</p>
        <button class="primary" onclick={openNew}>Añadir un producto</button>
      {/if}
    </div>
  {:else}
    <ul class="list">
      {#each groups as g (g.key)}
        {#if g.lots.length === 1}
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
    <p class="hint">Desliza ← para añadir a la compra · → para eliminar</p>
  {/if}
</main>

<button class="fab primary" aria-label="Añadir producto (n)" onclick={openNew}>+</button>

<ItemDialog bind:this={dialog} />

<style>
  .tabs {
    padding-block: 2px; /* deja ver el anillo de foco */
  }
  .count {
    opacity: 0.7;
    font-weight: 500;
    margin-left: 2px;
  }
  .hint {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
