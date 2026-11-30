<!--
  Alta / edición de una receta. Solo el nombre y un ingrediente son obligatorios.
  Ingrediente: «Leche entera / Leche semi» = alternativas; sin cantidad = básico «al gusto».
  Pasos: uno por línea. Editar una predeterminada la hace propia (ya no se actualiza sola).
  Borrar sin confirmación, con Deshacer (una predeterminada se oculta y se puede restaurar).
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { catalog } from '../catalog.svelte';
  import { UNITS } from '../labels';
  import { recipes } from '../recipes.svelte';
  import { toast } from '../toast.svelte';
  import type { Recipe, RecipeInput, Unit } from '../types';

  type Row = { name: string; qty: number | '' | null; unit: Unit };

  let dialog: HTMLDialogElement;
  let nameInput: HTMLInputElement;
  let editing = $state<Recipe | null>(null);
  let name = $state('');
  let category = $state('');
  let servings = $state<number | ''>(4);
  let minutes = $state<number | '' | null>(null);
  let rows = $state<Row[]>([]);
  let steps = $state('');
  let saving = $state(false);
  let saved: ((r: Recipe) => void) | undefined;

  const blankRow = (): Row => ({ name: '', qty: null, unit: 'unit' });

  /** API pública (vía bind:this). onSaved recibe la receta guardada. */
  export function open(recipe: Recipe | null, onSaved?: (r: Recipe) => void) {
    saved = onSaved;
    editing = recipe;
    name = recipe?.name ?? '';
    category = recipe?.category ?? '';
    servings = recipe?.servings ?? 4;
    minutes = recipe?.minutes ?? null;
    rows = recipe
      ? recipe.ingredients.map((i) => ({
          name: [i.name, ...i.alts].join(' / '),
          qty: i.quantity,
          unit: i.unit ?? 'unit',
        }))
      : [];
    rows.push(blankRow());
    steps = recipe?.steps.join('\n') ?? '';
    dialog.showModal();
    if (!recipe) requestAnimationFrame(() => nameInput.focus());
  }
  function close() {
    dialog.close();
  }

  /** Al elegir un producto del catálogo sin cantidad aún, toma su unidad. */
  function onIngName(r: Row) {
    const p = catalog.find(r.name.split('/')[0].trim());
    if (p && (r.qty === null || r.qty === '')) r.unit = p.unit;
    if (r === rows[rows.length - 1] && r.name.trim()) rows.push(blankRow());
  }

  function removeRow(n: number) {
    rows.splice(n, 1);
    if (!rows.length || rows[rows.length - 1].name.trim()) rows.push(blankRow());
  }

  const filled = $derived(rows.filter((r) => r.name.trim()));

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (!filled.length) return toast.show('Añade al menos un ingrediente');
    saving = true;
    const data: RecipeInput = {
      name: name.trim(),
      servings: Math.max(1, Math.round(Number(servings) || 1)),
      minutes: minutes === '' || minutes == null ? null : Math.max(1, Math.round(Number(minutes))),
      category: category.trim() || null,
      ingredients: filled.map((r) => {
        const [first, ...alts] = r.name
          .split('/')
          .map((x) => x.trim())
          .filter(Boolean);
        const q = r.qty === '' || r.qty == null ? null : Number(r.qty);
        return {
          name: first,
          alts,
          quantity: q && q > 0 ? q : null,
          unit: q && q > 0 ? r.unit : null,
        };
      }),
      steps: steps
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean),
    };
    try {
      const r = editing ? await recipes.update(editing.id, data) : await recipes.create(data);
      toast.show(editing ? 'Receta guardada' : `«${r.name}» añadida a tus recetas`, null, 2500);
      close();
      saved?.(r);
    } catch (err) {
      toast.show(`No se pudo guardar: ${(err as Error).message}`);
    } finally {
      saving = false;
    }
  }

  function remove() {
    if (!editing) return;
    recipes.remove(editing);
    close();
  }
</script>

<dialog class="sheet" bind:this={dialog} onclick={(e) => e.target === dialog && close()}>
  <form onsubmit={submit}>
    <header>
      <h2>{editing ? 'Editar receta' : 'Nueva receta'}</h2>
      <button type="button" class="icon" aria-label="Cerrar" onclick={close}><Icon name="x" /></button>
    </header>

    {#if editing?.builtin}
      <p class="note">Es una receta predeterminada: al guardar pasa a ser tuya y ya no se actualizará sola.</p>
    {/if}

    <label>
      Nombre
      <input
        bind:this={nameInput}
        bind:value={name}
        required
        maxlength="120"
        placeholder="Ej. Lentejas de la abuela"
        autocomplete="off"
      />
    </label>

    <div class="row">
      <label class="grow">
        Categoría
        <input bind:value={category} list="recipe-categories" maxlength="60" placeholder="Opcional" />
      </label>
      <label class="num">
        Raciones
        <input type="number" inputmode="numeric" min="1" max="50" step="1" bind:value={servings} />
      </label>
      <label class="num">
        Minutos
        <input type="number" inputmode="numeric" min="1" max="1440" step="1" placeholder="—" bind:value={minutes} />
      </label>
    </div>
    <datalist id="recipe-categories">
      {#each recipes.categories as c (c)}<option value={c}></option>{/each}
    </datalist>

    <fieldset>
      <legend>Ingredientes <small>(«A / B» = vale cualquiera; sin cantidad = al gusto)</small></legend>
      <ul class="ings">
        {#each rows as r, n (n)}
          <li>
            <input
              class="iname"
              bind:value={r.name}
              oninput={() => onIngName(r)}
              list="recipe-products"
              maxlength="250"
              placeholder={n === 0 ? 'Ej. Huevos' : 'Otro ingrediente…'}
              autocomplete="off"
              aria-label="Ingrediente {n + 1}"
            />
            <input
              class="iqty"
              type="number"
              inputmode="decimal"
              min="0"
              step="any"
              placeholder="al gusto"
              bind:value={r.qty}
              aria-label="Cantidad"
            />
            <select class="iunit" bind:value={r.unit} aria-label="Unidad">
              {#each UNITS as u (u.value)}<option value={u.value}>{u.label}</option>{/each}
            </select>
            {#if r.name.trim()}
              <button type="button" class="x" aria-label="Quitar {r.name}" onclick={() => removeRow(n)}
                ><Icon name="x" /></button
              >
            {:else}
              <span class="x"></span>
            {/if}
          </li>
        {/each}
      </ul>
    </fieldset>
    <datalist id="recipe-products">
      {#each catalog.products as p (p.id)}<option value={p.name}></option>{/each}
    </datalist>

    <label>
      Preparación <small>(un paso por línea)</small>
      <textarea bind:value={steps} rows="5" placeholder="Pela y corta las patatas…"></textarea>
    </label>

    <footer>
      {#if editing}
        <button type="button" class="ghost danger-text" onclick={remove}>Borrar receta</button>
      {/if}
      <span class="spacer"></span>
      <button type="submit" class="primary" disabled={saving || !name.trim()}>
        {saving ? 'Guardando…' : editing ? 'Guardar' : 'Añadir'}
      </button>
    </footer>
  </form>
</dialog>

<style>
  .note {
    margin: 0;
    font-size: 0.85rem;
    color: var(--text-muted);
  }
  .num {
    width: 6.5em;
    flex: none;
  }
  legend small,
  label small {
    font-weight: 400;
    color: var(--text-muted);
  }
  .ings {
    display: grid;
    gap: var(--sp-2);
    list-style: none;
    margin: 0;
    padding: 0;
  }
  .ings li {
    display: flex;
    gap: var(--sp-1);
    align-items: center;
  }
  .iname {
    flex: 1;
    min-width: 0;
  }
  .iqty {
    width: 5.5em;
    flex: none;
  }
  .iunit {
    width: auto;
    flex: none;
    padding-inline: var(--sp-2);
  }
  .x {
    flex: none;
    display: grid;
    place-items: center;
    width: 36px;
    min-height: 36px;
    background: none;
    border: 0;
    color: var(--text-muted);
    padding: 0;
  }
</style>
