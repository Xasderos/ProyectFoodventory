<!--
  Vista Recetas: «Sugeridas» (se pueden hacer con lo que hay o faltan 1–2 ingredientes; primero
  las que aprovechan lo abierto o a punto de caducar) · «Favoritas» · «Todas». Búsqueda por
  nombre/ingrediente. El carrito apunta en la compra lo que falta (cantidad y unidad reales); tocar abre
  la receta (ingredientes, raciones y pasos).
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { onMount } from 'svelte';
  import { norm, plural } from '../labels';
  import { MAX_MISSING, recipes, type RecipeStatus } from '../recipes.svelte';
  import type { Recipe } from '../types';
  import NavBar from './NavBar.svelte';
  import { dragScroll } from '../dragScroll';
  import RecipeDialog from './RecipeDialog.svelte';
  import RecipeEditDialog from './RecipeEditDialog.svelte';
  import SearchBox from './SearchBox.svelte';

  type Tab = 'suggested' | 'favorites' | 'all';
  const TABS: { value: Tab; label: string }[] = [
    { value: 'suggested', label: 'Sugeridas' },
    { value: 'favorites', label: 'Favoritas' },
    { value: 'all', label: 'Todas' },
  ];

  let tab = $state<Tab>('suggested');
  let query = $state('');
  let category = $state<string | null>(null);
  let dialog: RecipeDialog;
  let editor: RecipeEditDialog;

  // Si la categoría elegida desaparece (receta editada o borrada), se quita el filtro.
  $effect(() => {
    if (category && !recipes.categories.includes(category)) category = null;
  });

  function reset() {
    query = '';
    category = null;
    tab = 'suggested';
  }

  const edit = (r: Recipe | null) => editor.open(r, (saved) => dialog.open(saved));

  onMount(() => {
    if (!recipes.loaded) recipes.load();
  });

  const shown = $derived.by(() => {
    const base =
      tab === 'suggested'
        ? recipes.suggested
        : recipes.all
            .filter((s) => tab === 'all' || s.recipe.favorite)
            .sort((a, b) => a.missing - b.missing || a.recipe.name.localeCompare(b.recipe.name, 'es'));
    const q = norm(query.trim());
    return base.filter(
      (s) =>
        (!category || s.recipe.category === category) &&
        (!q ||
          norm(s.recipe.name).includes(q) ||
          s.recipe.ingredients.some((i) => [i.name, ...i.alts].some((n) => norm(n).includes(q)))),
    );
  });

  const missingNames = (s: RecipeStatus) =>
    s.ings.filter((i) => i.state === 'missing' || i.state === 'some').map((i) => i.ing.name);
</script>

<header class="top">
  <NavBar />
  <SearchBox
    bind:value={query}
    placeholder="Buscar receta o ingrediente"
    label="Buscar recetas"
    resettable={tab !== 'suggested' || category !== null}
    onreset={reset}
  />
  <div class="tabs" role="group" aria-label="Filtro">
    {#each TABS as t (t.value)}
      <button
        class="chip"
        class:active={tab === t.value}
        aria-pressed={tab === t.value}
        onclick={() => (tab = t.value)}>{t.label}</button
      >
    {/each}
  </div>
  {#if recipes.categories.length > 1}
    <nav class="hscroll cats" aria-label="Categoría" use:dragScroll>
      <button class="chip" class:active={!category} aria-pressed={!category} onclick={() => (category = null)}
        >Todas</button
      >
      {#each recipes.categories as c (c)}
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
  {#if !recipes.loaded}
    <p class="state">Cargando…</p>
  {:else if recipes.error}
    <div class="state">
      <p>No se pudo cargar: {recipes.error}</p>
      <button onclick={() => recipes.load()}>Reintentar</button>
    </div>
  {:else if !shown.length}
    <div class="state">
      {#if query || category}
        <p>Nada coincide{query ? ` con «${query}»` : ''}{category ? ` en ${category}` : ''}.</p>
        <button onclick={reset}>Quitar búsqueda y filtros</button>
      {:else if tab === 'favorites'}
        <p>Aún no tienes favoritas. Abre una receta y toca la estrella para guardarla.</p>
      {:else if tab === 'suggested'}
        <p>Con lo que hay en casa no sale ninguna receta (faltan más de {MAX_MISSING} ingredientes).</p>
        <button onclick={() => (tab = 'all')}>Ver todas</button>
      {:else}
        <p>No hay recetas.</p>
      {/if}
    </div>
  {:else}
    <ul class="list">
      {#each shown as s (s.recipe.id)}
        {@const miss = missingNames(s)}
        <li class="row">
          <button class="body" onclick={() => dialog.open(s.recipe)}>
            <span class="name"
              >{#if s.recipe.favorite}<span class="star"><Icon name="star" filled label="Favorita" /></span>
              {/if}{s.recipe.name}</span
            >
            <span class="meta">
              {#if s.missing === 0}<span class="need ok"><Icon name="check" /> Tienes todo</span>
              {:else}<span class="need {s.missing <= MAX_MISSING ? 'some' : 'many'}"
                  >Falta{s.missing > 1 ? 'n' : ''}: {miss.join(', ')}</span
                >{/if}
              {#if s.urgent.length}<span class="need use"><Icon name="hourglass" /> Aprovecha: {s.urgent.join(', ')}</span
                >{/if}
              {#if s.recipe.minutes}<span><Icon name="clock" /> {s.recipe.minutes} min</span>{/if}
              <span>{s.have}/{s.total}</span>
            </span>
          </button>
          {#if s.missing}
            <button
              class="ghost cart"
              aria-label="Añadir a la compra lo que falta de {s.recipe.name}"
              title="Añadir a la compra lo que falta"
              onclick={() => recipes.addMissing(s)}><Icon name="cart" /></button
            >
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
  {#if recipes.loaded && recipes.hiddenCount && tab === 'all' && !query && !category}
    <button class="ghost restore" onclick={() => recipes.restoreHidden()}
      ><Icon name="reset" /> Restaurar {plural(recipes.hiddenCount, 'receta borrada', 'recetas borradas')}</button
    >
  {/if}
</main>

<button class="fab primary" aria-label="Nueva receta" title="Nueva receta" onclick={() => edit(null)}
  ><Icon name="plus" /></button
>

<RecipeDialog bind:this={dialog} onedit={edit} />
<RecipeEditDialog bind:this={editor} />

<style>
  .restore {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    margin: var(--sp-4) auto 0;
  }
  .cats {
    padding-block: 2px;
  }
  .tabs {
    display: flex;
    gap: var(--sp-2);
  }
  .row {
    display: flex;
    align-items: center;
    gap: var(--sp-1);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: var(--sp-1);
  }
  .body {
    flex: 1;
    min-width: 0;
    display: grid;
    gap: var(--sp-1);
    justify-items: start;
    padding: var(--sp-2);
    text-align: left;
    background: none;
    border: 0;
  }
  .name {
    font-weight: 600;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .star {
    color: var(--exp-orange);
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    gap: var(--sp-1) var(--sp-3);
    font-size: 0.85rem;
    color: var(--text-muted);
    font-variant-numeric: tabular-nums;
  }
  /* Estado de la receta en texto con color, sin fondo: la lista no parece un aviso continuo. */
  .need {
    font-weight: 500;
  }
  .need.ok {
    color: var(--accent);
  }
  .need.some {
    color: var(--exp-yellow);
  }
  .need.many {
    color: var(--text-muted);
  }
  .need.use {
    color: var(--exp-orange);
  }
  .cart {
    flex: none;
    width: 44px;
    height: 44px;
    padding: 0;
    font-size: 1.15rem;
  }
</style>
