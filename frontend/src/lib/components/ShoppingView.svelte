<!--
  Vista Lista de la compra.
  - Arriba: campo para añadir (autocompleta con el inventario; si coincide, queda vinculado).
  - Deslizar ← = comprado (si está vinculado suma la cantidad al inventario) · → = quitar. Con Deshacer.
  - Los productos con "queda poco" aparecen solos (los añade el backend).
  - Escribir (botón lista, o pegar varias líneas en el campo): lista con cantidades → revisión.
  - Dictar: añadir varios productos, gastar («me he comido…») o quitar («ya no necesito…») ·
    ticket (lo comprado entra al inventario y se tacha) ·
    «Comprar todo» al volver del súper (un solo Deshacer).
  - Agrupar (fv:shopGroup): sin agrupar · por inventario (Alimentos/Hogar) · por categoría (pasillos:
    primero las de alimentos, luego las del hogar, A–Z). Datos del lote vinculado o, si no, del
    catálogo; texto libre desconocido → «Sin clasificar» / «Sin categoría» al final.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { inventory } from '../inventory.svelte';
  import { shopping } from '../shopping.svelte';
  import { toast } from '../toast.svelte';
  import { catalog } from '../catalog.svelte';
  import { KINDS, kindOf, plural } from '../labels';
  import type { IconName } from '../icons';
  import type { Kind, ShoppingEntry } from '../types';
  import { ui, type ShopGroup } from '../ui.svelte';
  import IngestDialog from './IngestDialog.svelte';
  import NavBar from './NavBar.svelte';
  import ShoppingRow from './ShoppingRow.svelte';

  let name = $state('');
  let busy = $state(false);
  let ingestDialog: IngestDialog;

  // Sugerencias del campo: productos del inventario que aún no están en la lista. Un nombre por
  // producto (los lotes comparten nombre: repetirlo rompía el {#each} con clave).
  const suggestions = $derived(
    [...inventory.lots.values()]
      .map((lots) => lots[lots.length - 1].name)
      .filter((n) => !shopping.has(n))
      .sort((a, b) => a.localeCompare(b, 'es')),
  );

  // Vinculados al inventario primero, texto libre al final (sort estable: respeta orden de alta).
  const sorted = $derived(
    [...shopping.entries].sort((a, b) => Number(a.item_id === null) - Number(b.item_id === null)),
  );

  /** Pegar una lista (varias líneas) en el campo abre «Escribir» con ella para revisarla. */
  function onpaste(e: ClipboardEvent) {
    const text = e.clipboardData?.getData('text') ?? '';
    if (!/\S\s*\n\s*\S/.test(text)) return;
    e.preventDefault();
    ingestDialog.openText('shopping', [name.trim(), text.trim()].filter(Boolean).join('\n'));
    name = '';
  }

  /** Inventario y categoría de una entrada: del lote vinculado o, si no, del catálogo. */
  function infoOf(e: ShoppingEntry): { kind: Kind | null; category: string | null } {
    const item = e.item_id === null ? undefined : inventory.items.find((i) => i.id === e.item_id);
    const p = catalog.find(item?.name ?? e.name);
    const loc = item?.location ?? p?.location;
    return { kind: loc ? kindOf(loc) : null, category: item?.category ?? p?.category ?? null };
  }

  type Section = { key: string; label: string; icon: IconName | null; entries: ShoppingEntry[] };
  const KIND_ORDER: (Kind | null)[] = ['food', 'home', null];

  const sections = $derived.by<Section[]>(() => {
    if (ui.shopGroup === 'none') return [{ key: '', label: '', icon: null, entries: sorted }];
    const map = new Map<string, Section & { rank: number }>();
    for (const e of sorted) {
      const { kind, category } = infoOf(e);
      const k = KINDS.find((x) => x.value === kind);
      const rank = KIND_ORDER.indexOf(kind);
      const byKind = ui.shopGroup === 'kind';
      const key = byKind ? String(kind) : `${rank}:${category ?? ''}`;
      const label = byKind
        ? (k?.label ?? 'Sin clasificar')
        : (category ?? (kind ? `Sin categoría (${k!.label.toLowerCase()})` : 'Sin categoría'));
      const sec = map.get(key) ?? { key, label, icon: byKind ? (k?.icon ?? 'tag') : null, entries: [], rank };
      sec.entries.push(e);
      map.set(key, sec);
    }
    // Inventario: alimentos, hogar, sin clasificar. Categoría: por inventario y A–Z, sin categoría al
    // final de su inventario.
    return [...map.values()].sort(
      (a, b) =>
        a.rank - b.rank ||
        Number(a.label.startsWith('Sin ')) - Number(b.label.startsWith('Sin ')) ||
        a.label.localeCompare(b.label, 'es'),
    );
  });

  const GROUPS: { value: ShopGroup; label: string }[] = [
    { value: 'none', label: 'Sin agrupar' },
    { value: 'kind', label: 'Por inventario' },
    { value: 'category', label: 'Por categoría' },
  ];

  async function add(e: SubmitEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    busy = true;
    try {
      await shopping.addByName(name);
      name = ''; // el foco se queda en el campo: se pueden añadir varias cosas seguidas
    } catch (err) {
      toast.show(`No se pudo añadir: ${(err as Error).message}`);
    } finally {
      busy = false;
    }
  }
</script>

<header class="top">
  <NavBar />
  <form class="add" onsubmit={add}>
    <input
      bind:value={name}
      list="shopping-suggestions"
      {onpaste}
      placeholder="Añadir a la lista… (p. ej. Pan)"
      aria-label="Añadir a la lista"
      autocomplete="off"
      enterkeyhint="done"
      maxlength="120"
    />
    <button
      type="button"
      class="ghost mic"
      aria-label="Escribir una lista"
      title="Escribir o pegar una lista («2 leche», «12 huevos»…)"
      onclick={() => ingestDialog.openText('shopping')}><Icon name="list" /></button
    >
    <button
      type="button"
      class="ghost mic"
      aria-label="Dictar: añadir, gastar o quitar"
      title="Dictar: añadir, gastar («me he comido…») o quitar («ya no necesito…»)"
      onclick={() => ingestDialog.openVoice('shopping')}><Icon name="mic" /></button
    >
    <button class="primary" disabled={busy || !name.trim()} aria-label="Añadir">+</button>
  </form>
  <datalist id="shopping-suggestions">
    {#each suggestions as s (s)}<option value={s}></option>{/each}
  </datalist>
</header>

<main>
  {#if !shopping.loaded}
    <p class="state">Cargando…</p>
  {:else if sorted.length === 0}
    <div class="state">
      <p>Nada que comprar</p>
      <small>Los productos con aviso «queda poco» aparecerán aquí solos.</small>
    </div>
  {:else}
    <div class="bar">
      <span>{plural(sorted.length, 'producto', 'productos')}</span>
      <button
        class="ghost"
        title="Lo que reconozca entra al inventario y se tacha de la lista"
        onclick={() => ingestDialog.openTicket('inventory')}><Icon name="receipt" /> Ticket</button
      >
      <button class="primary" onclick={() => shopping.purchaseAll()}><Icon name="check" /> Comprar todo</button>
    </div>
    <div class="groups hscroll" role="radiogroup" aria-label="Agrupar la lista">
      {#each GROUPS as g (g.value)}
        <button
          type="button"
          role="radio"
          class="chip"
          class:active={ui.shopGroup === g.value}
          aria-checked={ui.shopGroup === g.value}
          onclick={() => ui.setShopGroup(g.value)}>{g.label}</button
        >
      {/each}
    </div>
    {#each sections as sec (sec.key)}
      <section aria-label={sec.label || undefined}>
        {#if sec.label}
          <h3>
            {#if sec.icon}<Icon name={sec.icon} />{/if}
            {sec.label} <span>{sec.entries.length}</span>
          </h3>
        {/if}
        <ul class="list">
          {#each sec.entries as entry (entry.id)}
            <ShoppingRow {entry} />
          {/each}
        </ul>
      </section>
    {/each}
    <p class="hint">Desliza ← al comprarlo (se suma al inventario) · → para quitarlo.</p>
  {/if}
</main>

<IngestDialog bind:this={ingestDialog} />

<style>
  .bar {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    margin-bottom: var(--sp-3);
  }
  .bar span {
    flex: 1;
    color: var(--text-muted);
    font-size: 0.9rem;
  }
  .bar button {
    min-height: 40px;
    padding: 0 var(--sp-3);
  }
  .add .mic {
    font-size: 1.2rem;
  }
  .add {
    display: flex;
    gap: var(--sp-2);
  }
  .add button {
    flex: none;
    width: 48px;
    padding: 0;
    font-size: 1.5rem;
  }
  .groups {
    margin-bottom: var(--sp-3);
  }
  section + section {
    margin-top: var(--sp-4);
  }
  h3 {
    display: flex;
    align-items: center;
    gap: 6px;
    margin: 0 0 var(--sp-2);
    font-size: 0.85rem;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.03em;
  }
  h3 span {
    font-weight: 500;
    opacity: 0.8;
  }
  .hint {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
