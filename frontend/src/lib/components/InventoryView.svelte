<!-- Vista Inventario: buscador + pestañas de ubicación + caducados (aviso fijo arriba) + lista +
     botones flotantes: ticket · dictar · + alta manual. -->
<script lang="ts">
  import Icon from './Icon.svelte';
  import type { IconName } from '../icons';
  import { dragScroll, revealActive } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import { tick } from 'svelte';
  import {
    consumeOrder,
    formatQty,
    LOCATIONS,
    norm,
    productKey,
    shortDate,
    unitLabel,
  } from '../labels';
  import type { Item } from '../types';
  import { ui, type Tab } from '../ui.svelte';
  import ItemCard from './ItemCard.svelte';
  import IngestDialog from './IngestDialog.svelte';
  import ItemDialog from './ItemDialog.svelte';
  import NavBar from './NavBar.svelte';

  let dialog: ItemDialog;
  let ingestDialog: IngestDialog;
  let tabsEl: HTMLElement;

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

  const tabs: { value: Tab; label: string; icon: IconName }[] = [
    { value: 'all', label: 'Todo', icon: 'home' },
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
        <span class="ticon"><Icon name={t.icon} /></span>
        <span>{t.label} <span class="count">{count(t.value)}</span></span>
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
            <strong>CADUCADO · {lot.name}</strong>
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

<div class="fabs">
  <button
    class="mini"
    aria-label="Leer un ticket de la compra"
    title="Ticket de la compra (foto o PDF)"
    onclick={() => ingestDialog.openTicket('inventory')}><Icon name="receipt" /></button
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
  .expired {
    margin-bottom: var(--sp-3);
  }
  .expired li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--sp-2) var(--sp-3);
    padding: var(--sp-3);
    border-radius: var(--radius);
    background: var(--exp-red);
    color: var(--surface);
    box-shadow: 0 0 0 3px var(--exp-red-bg);
  }
  .expired .icon {
    font-size: 1.6rem;
    animation: pulse 1.6s ease-in-out infinite;
  }
  .expired .msg {
    flex: 1;
    min-width: 12em;
    display: grid;
  }
  .expired strong {
    letter-spacing: 0.02em;
  }
  .expired .actions {
    display: flex;
    gap: var(--sp-2);
    margin-left: auto;
  }
  .expired button {
    min-height: 40px;
    padding: 0 var(--sp-3);
    border-radius: var(--radius);
    border: 2px solid var(--surface);
    background: transparent;
    color: var(--surface);
    font-weight: 700;
  }
  .expired button.keep {
    background: var(--surface);
    color: var(--exp-red);
  }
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
