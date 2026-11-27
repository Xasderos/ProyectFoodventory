<!-- Pantalla principal: buscador + pestañas de ubicación + lista + botón flotante de alta. -->
<script lang="ts">
  import ItemCard from './lib/components/ItemCard.svelte';
  import ItemDialog from './lib/components/ItemDialog.svelte';
  import Toast from './lib/components/Toast.svelte';
  import { inventory } from './lib/inventory.svelte';
  import { LOCATIONS } from './lib/labels';
  import type { Item, Location } from './lib/types';

  type Tab = Location | 'all';

  let tab = $state<Tab>('all');
  let query = $state('');
  let dialog: ItemDialog;

  inventory.load();

  // Búsqueda insensible a mayúsculas y tildes ("platano" encuentra "Plátano").
  const norm = (s: string) =>
    s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();

  // Orden: caduca antes primero, sin fecha al final, luego alfabético (igual que el backend).
  const byExpiryThenName = (a: Item, b: Item) =>
    (a.expiry_date ?? '9999').localeCompare(b.expiry_date ?? '9999') ||
    a.name.localeCompare(b.name, 'es');

  const searched = $derived.by(() => {
    const q = norm(query.trim());
    return q
      ? inventory.items.filter((i) => norm(`${i.name} ${i.category ?? ''}`).includes(q))
      : inventory.items;
  });

  const visible = $derived(
    searched.filter((i) => tab === 'all' || i.location === tab).sort(byExpiryThenName),
  );

  const count = (t: Tab) => (t === 'all' ? searched.length : searched.filter((i) => i.location === t).length);

  const tabs: { value: Tab; label: string }[] = [
    { value: 'all', label: 'Todo' },
    ...LOCATIONS.map((l) => ({ value: l.value as Tab, label: l.label })),
  ];

  function openNew() {
    dialog.open(null, tab === 'all' ? 'pantry' : tab);
  }

  // Atajo de teclado en escritorio: "n" = nuevo, "/" = buscar.
  function onKey(e: KeyboardEvent) {
    const t = e.target as HTMLElement;
    if (t.closest('input, textarea, select, dialog')) return;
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
  <h1>Foodventory</h1>
  <input
    id="search"
    type="search"
    placeholder="Buscar producto o categoría…"
    bind:value={query}
    autocomplete="off"
    aria-label="Buscar"
  />
  <nav class="tabs" aria-label="Ubicación">
    {#each tabs as t (t.value)}
      <button class:active={tab === t.value} aria-pressed={tab === t.value} onclick={() => (tab = t.value)}>
        {t.label} <span class="count">{count(t.value)}</span>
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
      {#if query}
        <p>Nada coincide con «{query}».</p>
      {:else}
        <p>Aquí no hay nada todavía.</p>
        <button class="primary" onclick={openNew}>Añadir el primer producto</button>
      {/if}
    </div>
  {:else}
    <ul class="list">
      {#each visible as item (item.id)}
        <ItemCard {item} showLocation={tab === 'all'} onedit={() => dialog.open(item)} />
      {/each}
    </ul>
  {/if}
</main>

<button class="fab primary" aria-label="Añadir producto (n)" onclick={openNew}>+</button>

<ItemDialog bind:this={dialog} />
<Toast />

<style>
  .top {
    position: sticky;
    top: 0;
    z-index: 10;
    display: grid;
    gap: var(--sp-2);
    padding: calc(var(--sp-3) + env(safe-area-inset-top)) var(--sp-4) var(--sp-2);
    background: color-mix(in srgb, var(--bg) 92%, transparent);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--border);
  }
  h1 {
    margin: 0;
    font-size: 1.25rem;
    color: var(--accent);
  }
  .tabs {
    display: flex;
    gap: var(--sp-1);
    overflow-x: auto;
    scrollbar-width: none;
  }
  .tabs button {
    flex: none;
    border: 1px solid var(--border);
    background: var(--surface);
    border-radius: 999px;
    padding: 6px 14px;
    font-weight: 600;
  }
  @media (max-width: 480px) {
    .tabs button {
      padding: 6px 9px;
      font-size: 0.85rem;
    }
  }
  .tabs button.active {
    background: var(--accent);
    border-color: var(--accent);
    color: var(--on-accent);
  }
  .count {
    opacity: 0.7;
    font-weight: 500;
    margin-left: 2px;
  }
  main {
    padding: var(--sp-3) var(--sp-4) calc(96px + env(safe-area-inset-bottom));
  }
  .list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: var(--sp-2);
  }
  .state {
    text-align: center;
    color: var(--text-muted);
    padding: var(--sp-6) var(--sp-4);
    display: grid;
    justify-items: center;
    gap: var(--sp-3);
  }
  .state p {
    margin: 0;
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
