<!--
  Vista Lista de la compra.
  - Arriba: campo para añadir (autocompleta con el inventario; si coincide, queda vinculado).
  - Deslizar ← = comprado (si está vinculado suma la cantidad al inventario) · → = quitar. Con Deshacer.
  - Los productos con "queda poco" aparecen solos (los añade el backend).
  - Dictar: añadir varios productos, gastar («me he comido…») o quitar («ya no necesito…») ·
    ticket (lo comprado entra al inventario y se tacha) ·
    «Comprar todo» al volver del súper (un solo Deshacer).
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { inventory } from '../inventory.svelte';
  import { shopping } from '../shopping.svelte';
  import { toast } from '../toast.svelte';
  import { plural } from '../labels';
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
      placeholder="Añadir a la lista… (p. ej. Pan)"
      aria-label="Añadir a la lista"
      autocomplete="off"
      enterkeyhint="done"
      maxlength="120"
    />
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
    <ul class="list">
      {#each sorted as entry (entry.id)}
        <ShoppingRow {entry} />
      {/each}
    </ul>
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
  .hint {
    text-align: center;
    color: var(--text-muted);
    font-size: 0.8rem;
  }
</style>
