<!--
  Vista Recetas: «Sugeridas» (se pueden hacer con lo que hay o faltan 1–2 ingredientes; primero
  las que aprovechan lo abierto o a punto de caducar) · «Favoritas» · «Todas». Búsqueda por
  nombre/ingrediente. El carrito apunta en la compra lo que falta (cantidad y unidad reales); tocar abre
  la receta (ingredientes, raciones y pasos).
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { onMount } from 'svelte';
  import { norm } from '../labels';
  import { MAX_MISSING, recipes, type RecipeStatus } from '../recipes.svelte';
  import NavBar from './NavBar.svelte';
  import RecipeDialog from './RecipeDialog.svelte';

  type Tab = 'suggested' | 'favorites' | 'all';
  const TABS: { value: Tab; label: string }[] = [
    { value: 'suggested', label: 'Sugeridas' },
    { value: 'favorites', label: 'Favoritas' },
    { value: 'all', label: 'Todas' },
  ];

  let tab = $state<Tab>('suggested');
  let query = $state('');
  let dialog: RecipeDialog;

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
    if (!q) return base;
    return base.filter(
      (s) =>
        norm(s.recipe.name).includes(q) ||
        s.recipe.ingredients.some((i) => [i.name, ...i.alts].some((n) => norm(n).includes(q))),
    );
  });

  const missingNames = (s: RecipeStatus) =>
    s.ings.filter((i) => i.state === 'missing' || i.state === 'some').map((i) => i.ing.name);
</script>

<header class="top">
  <NavBar />
  <input
    type="search"
    bind:value={query}
    placeholder="Buscar receta o ingrediente…"
    aria-label="Buscar recetas"
    autocomplete="off"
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
      {#if query}
        <p>Nada coincide con «{query}».</p>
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
              {#if s.missing === 0}<span class="badge open-fresh"><Icon name="check" /> Tienes todo</span>
              {:else}<span class="badge {s.missing <= MAX_MISSING ? 'yellow' : 'low'}"
                  >Falta{s.missing > 1 ? 'n' : ''}: {miss.join(', ')}</span
                >{/if}
              {#if s.urgent.length}<span class="badge orange"><Icon name="hourglass" /> Aprovecha: {s.urgent.join(', ')}</span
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
</main>

<RecipeDialog bind:this={dialog} />

<style>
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
    gap: 4px;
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
    gap: 4px 10px;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .cart {
    flex: none;
    width: 44px;
    height: 44px;
    padding: 0;
    font-size: 1.15rem;
  }
</style>
