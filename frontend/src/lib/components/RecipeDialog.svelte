<!--
  Hoja de una receta: raciones (−/+, se recuerdan para todas), ingredientes con lo que hay en casa
  (icono: hay · no llega · falta · básicos «al gusto») y qué comprar en la unidad del producto;
  «Añadir lo que falta» lo apunta en la compra de una vez (Deshacer). Estrella = favorita.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import type { IconName } from '../icons';
  import { formatQty, unitLabel } from '../labels';
  import { recipes, type IngState } from '../recipes.svelte';
  import type { Recipe, Unit } from '../types';

  let { onedit }: { onedit: (r: Recipe) => void } = $props();

  let dialog: HTMLDialogElement;
  let id = $state<number | null>(null);

  const s = $derived(recipes.all.find((x) => x.recipe.id === id));

  export function open(recipe: Recipe) {
    id = recipe.id;
    dialog.showModal();
  }
  function close() {
    dialog.close();
  }

  const ICON: Record<IngState, IconName> = { ok: 'check', some: 'half', missing: 'x', basic: 'dot' };

  /** 1000 g → 1 kg; 1500 ml → 1,5 l. */
  function amount(q: number, unit: Unit): string {
    if ((unit === 'g' || unit === 'ml') && q >= 1000)
      return `${formatQty(q / 1000)} ${unit === 'g' ? 'kg' : 'l'}`;
    return `${formatQty(q)} ${unitLabel(unit)}`;
  }
</script>

<dialog
  class="sheet"
  bind:this={dialog}
  onclick={(e) => e.target === dialog && close()}
  aria-labelledby="recipe-title"
>
  {#if s}
    <div class="wrap">
      <header>
        <h2 id="recipe-title">{s.recipe.name}</h2>
        <button
          type="button"
          class="icon fav"
          class:on={s.recipe.favorite}
          aria-pressed={s.recipe.favorite}
          aria-label={s.recipe.favorite ? 'Quitar de favoritas' : 'Guardar en favoritas'}
          onclick={() => recipes.toggleFavorite(s.recipe)}
          ><Icon name="star" filled={s.recipe.favorite} /></button
        >
        <button
          type="button"
          class="icon"
          aria-label="Editar receta"
          title="Editar receta"
          onclick={() => {
            close();
            onedit(s.recipe);
          }}><Icon name="pencil" /></button
        >
        <button type="button" class="icon" aria-label="Cerrar" onclick={close}><Icon name="x" /></button>
      </header>

      <div class="info">
        {#if s.recipe.minutes}<span><Icon name="clock" /> {s.recipe.minutes} min</span>{/if}
        {#if s.recipe.category}<span>{s.recipe.category}</span>{/if}
        {#if !s.recipe.builtin}<span>Tuya</span>{/if}
        <span class="servings" role="group" aria-label="Raciones">
          <button
            class="round"
            aria-label="Una ración menos"
            disabled={s.servings <= 1}
            onclick={() => recipes.setServings(s.servings - 1)}>−</button
          >
          <b>{s.servings}</b>
          {s.servings === 1 ? 'ración' : 'raciones'}
          <button
            class="round"
            aria-label="Una ración más"
            disabled={s.servings >= 20}
            onclick={() => recipes.setServings(s.servings + 1)}>+</button
          >
        </span>
      </div>

      <section>
        <h3>Ingredientes · tienes {s.have} de {s.total}</h3>
        <ul>
          {#each s.ings as i, n (n)}
            <li class={i.state}>
              <span class="mark"><Icon name={ICON[i.state]} /></span>
              <span class="txt">
                <span class="line">
                  <span class="ing">{i.stock?.name ?? i.ing.name}</span>
                  <span class="need"
                    >{i.need !== null && i.ing.unit ? amount(i.need, i.ing.unit) : 'al gusto'}</span
                  >
                </span>
                <small>
                  {#if i.stock && i.stock.qty > 0}Tienes {amount(i.stock.qty, i.stock.unit)}{#if i.urgent}
                      · <b class="urgent">{i.urgent}</b>{/if}
                  {:else if i.state !== 'basic'}No tienes{/if}
                  {#if i.buy}· <b>Comprar {i.buy.quantity !== null && i.buy.unit
                        ? amount(i.buy.quantity, i.buy.unit)
                        : i.buy.name}</b>{/if}
                  {#if i.ing.alts.length && !i.stock}· o {i.ing.alts.join(', ')}{/if}
                </small>
              </span>
            </li>
          {/each}
        </ul>
      </section>

      {#if s.missing}
        <button class="primary" onclick={() => recipes.addMissing(s)}
          ><Icon name="cart" /> Añadir lo que falta ({s.missing})</button
        >
      {:else}
        <p class="all"><Icon name="check" /> Tienes todo para hacerla</p>
      {/if}

      {#if s.recipe.steps.length}
        <section>
          <h3>Preparación</h3>
          <ol>
            {#each s.recipe.steps as step, n (n)}<li>{step}</li>{/each}
          </ol>
        </section>
      {/if}

      <button
        class="ghost danger-text remove"
        onclick={() => {
          close();
          recipes.remove(s.recipe);
        }}><Icon name="trash" /> Borrar receta</button
      >
    </div>
  {/if}
</dialog>

<style>
  .remove {
    justify-self: start;
  }
  .wrap,
  section,
  ul {
    grid-template-columns: minmax(0, 1fr);
  }
  .wrap {
    display: grid;
    gap: var(--sp-3);
    padding: var(--sp-4);
    overflow-y: auto;
    max-height: 92dvh;
    box-sizing: border-box;
  }
  .fav {
    font-size: 1.3rem;
    color: var(--text-muted);
  }
  .fav.on {
    color: var(--exp-orange);
  }
  .info {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--sp-2) var(--sp-4);
    color: var(--text-muted);
    font-size: 0.9rem;
  }
  .servings {
    display: inline-flex;
    align-items: center;
    gap: var(--sp-2);
    color: var(--text);
  }
  section {
    display: grid;
    gap: var(--sp-2);
  }
  h3 {
    margin: 0;
    font-size: 0.9rem;
    color: var(--text-muted);
  }
  ul {
    display: grid;
    gap: var(--sp-2);
    list-style: none;
    margin: 0;
    padding: 0;
  }
  ul li {
    display: flex;
    gap: var(--sp-2);
    align-items: flex-start;
  }
  .mark {
    flex: none;
    width: 1.4em;
    text-align: center;
    font-weight: 700;
  }
  .ok .mark {
    color: var(--accent);
  }
  .some .mark {
    color: var(--exp-orange);
  }
  .missing .mark {
    color: var(--exp-red);
  }
  .basic .mark,
  .basic .need {
    color: var(--text-muted);
  }
  .txt {
    flex: 1;
    min-width: 0;
    display: grid;
  }
  .line {
    display: flex;
    gap: var(--sp-2);
    justify-content: space-between;
  }
  .ing {
    font-weight: 500;
  }
  .need {
    flex: none;
    font-variant-numeric: tabular-nums;
  }
  small {
    color: var(--text-muted);
  }
  .urgent {
    color: var(--exp-orange);
  }
  .all {
    margin: 0;
    color: var(--accent);
    font-weight: 600;
  }
  ol {
    margin: 0;
    padding-left: 1.3em;
    display: grid;
    gap: var(--sp-2);
    line-height: 1.45;
  }
</style>
