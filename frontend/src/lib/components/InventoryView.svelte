<!-- Vista Inventario: buscador + pestañas de ubicación + lista + botón flotante de alta. -->
<script lang="ts">
  import { dragScroll, revealActive } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import { LOCATIONS } from '../labels';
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

  // Búsqueda insensible a mayúsculas y tildes ("platano" encuentra "Plátano").
  const norm = (s: string) =>
    s
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase();

  // Orden: caduca antes primero, sin fecha al final, luego alfabético (igual que el backend).
  const byExpiryThenName = (a: Item, b: Item) =>
    (a.expiry_date ?? '9999').localeCompare(b.expiry_date ?? '9999') ||
    a.name.localeCompare(b.name, 'es');

  const searched = $derived.by(() => {
    const q = norm(ui.query.trim());
    return q
      ? inventory.items.filter((i) => norm(`${i.name} ${i.category ?? ''}`).includes(q))
      : inventory.items;
  });

  const visible = $derived(
    searched.filter((i) => ui.tab === 'all' || i.location === ui.tab).sort(byExpiryThenName),
  );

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
  {:else if visible.length === 0}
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
      {#each visible as item (item.id)}
        <ItemCard {item} showLocation={ui.tab === 'all'} onedit={() => dialog.open(item)} />
      {/each}
    </ul>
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
  .fab {
    position: fixed;
    right: max(var(--sp-4), calc((100vw - var(--max-w)) / 2 + var(--sp-4)));
    bottom: calc(var(--sp-4) + env(safe-area-inset-bottom));
    width: 60px;
    height: 60px;
    border-radius: 50%;
    font-size: 2rem;
    line-height: 1;
    box-shadow: var(--shadow);
  }
</style>
