<!--
  Alta / edición de un producto del catálogo (valores por defecto al añadirlo al inventario).
  Mismo patrón que ItemDialog: <dialog class="sheet">. Borrar = sin confirmación, con Deshacer.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { catalog } from '../catalog.svelte';
  import { dragScroll } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import {
    EXPIRY_PRESETS,
    kindOf,
    LOW_ALERTS,
    openLimitByRules,
    productKey,
    UNITS,
  } from '../labels';
  import { toast } from '../toast.svelte';
  import type { Product, ProductInput } from '../types';
  import LocationPicker from './LocationPicker.svelte';

  let dialog: HTMLDialogElement;
  let nameInput: HTMLInputElement;
  let editing = $state<Product | null>(null);
  let form = $state<ProductInput>(blank());
  let saving = $state(false);

  function blank(): ProductInput {
    return {
      name: '',
      quantity: 1,
      unit: 'unit',
      location: 'fridge',
      category: null,
      low_alert: 0,
      expiry_days: null,
      open_days: null,
      aliases: [],
    };
  }

  // ---- Alias (otros nombres: cómo sale en el ticket…) ----
  let alias = $state('');

  function addAlias() {
    const a = alias.trim();
    const keys = [form.name, ...form.aliases].map(productKey);
    if (a && !keys.includes(productKey(a))) form.aliases = [...form.aliases, a];
    alias = '';
  }

  function onAliasKey(e: KeyboardEvent) {
    if (e.key === 'Enter') {
      e.preventDefault(); // no envía el formulario: añade el alias
      addAlias();
    }
  }

  /** Margen de abierto que pondrían las reglas (se muestra como sugerencia; vacío = reglas). */
  const ruleOpenDays = $derived(openLimitByRules({ name: form.name, category: form.category }));

  const isPreset = $derived(EXPIRY_PRESETS.some((p) => p.days === form.expiry_days));

  // Categorías del inventario y del catálogo, para autocompletar.
  const categories = $derived(
    [
      ...new Set([
        ...inventory.categories,
        ...catalog.products.map((p) => p.category).filter((c): c is string => !!c),
      ]),
    ].sort((a, b) => a.localeCompare(b, 'es')),
  );

  /** API pública del componente (vía bind:this). */
  export function open(product: Product | null) {
    editing = product;
    if (product) {
      const { id: _i, updated_at: _u, ...data } = product;
      form = { ...data, aliases: [...data.aliases] };
    } else form = blank();
    alias = '';
    dialog.showModal();
    if (!product) requestAnimationFrame(() => nameInput.focus());
  }

  function close() {
    dialog.close();
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    saving = true;
    addAlias(); // lo escrito sin pulsar Intro también cuenta
    const days = form.expiry_days as number | null | undefined | '';
    const open = form.open_days as number | null | undefined | '';
    const data: ProductInput = {
      ...form,
      quantity: Number(form.quantity) || 0,
      expiry_days: days === '' || days == null ? null : Math.max(0, Math.round(Number(days))),
      // Vacío o igual que las reglas = sin fijar (sigue a las reglas si cambian).
      open_days:
        open === '' || open == null || Math.round(Number(open)) === ruleOpenDays
          ? null
          : Math.min(365, Math.max(1, Math.round(Number(open)))),
    };
    try {
      if (editing) await catalog.update(editing.id, data);
      else await catalog.create(data);
      toast.show(editing ? 'Cambios guardados' : `«${data.name.trim()}» añadido al catálogo`, null, 2500);
      close();
    } catch (err) {
      toast.show(`No se pudo guardar: ${(err as Error).message}`);
    } finally {
      saving = false;
    }
  }

  function remove() {
    if (!editing) return;
    catalog.remove(editing);
    close();
  }
</script>

<dialog class="sheet" bind:this={dialog} onclick={(e) => e.target === dialog && close()}>
  <form onsubmit={submit}>
    <header>
      <h2>{editing ? 'Editar producto del catálogo' : 'Nuevo producto del catálogo'}</h2>
      <button type="button" class="icon" aria-label="Cerrar" onclick={close}><Icon name="x" /></button>
    </header>

    <label>
      Nombre
      <input
        bind:this={nameInput}
        bind:value={form.name}
        required
        maxlength="120"
        placeholder="Ej. Leche semidesnatada"
        autocomplete="off"
        enterkeyhint="done"
      />
    </label>

    <div class="row">
      <label class="grow">
        Cantidad habitual
        <input type="number" inputmode="decimal" min="0" step="any" bind:value={form.quantity} />
      </label>
      <label>
        Unidad
        <select bind:value={form.unit}>
          {#each UNITS as u (u.value)}<option value={u.value}>{u.label}</option>{/each}
        </select>
      </label>
    </div>

    <LocationPicker bind:value={form.location} />

    <fieldset>
      <legend>Suele durar</legend>
      <div class="hscroll chips" use:dragScroll>
        <button
          type="button"
          class="chip"
          class:active={form.expiry_days === null}
          aria-pressed={form.expiry_days === null}
          onclick={() => (form.expiry_days = null)}>Sin fecha</button
        >
        {#each EXPIRY_PRESETS as p (p.days)}
          <button
            type="button"
            class="chip"
            class:active={form.expiry_days === p.days}
            aria-pressed={form.expiry_days === p.days}
            onclick={() => (form.expiry_days = p.days)}>{p.label}</button
          >
        {/each}
      </div>
      <label class="days">
        <span>o días exactos</span>
        <input
          type="number"
          inputmode="numeric"
          min="0"
          max="3650"
          step="1"
          placeholder="—"
          class:custom={form.expiry_days !== null && !isPreset}
          bind:value={form.expiry_days}
        />
      </label>
    </fieldset>

    {#if kindOf(form.location) === 'food'}
      <label class="days">
        <span>Abierto aguanta <small>(días; vacío = {ruleOpenDays} según su tipo)</small></span>
        <input
          type="number"
          inputmode="numeric"
          min="1"
          max="365"
          step="1"
          placeholder={String(ruleOpenDays)}
          class:custom={form.open_days != null && String(form.open_days) !== ''}
          bind:value={form.open_days}
        />
      </label>
    {/if}

    <label>
      Categoría
      <input bind:value={form.category} list="product-categories" maxlength="60" placeholder="Opcional" />
    </label>
    <datalist id="product-categories">
      {#each categories as c (c)}<option value={c}></option>{/each}
    </datalist>

    <fieldset>
      <legend>Otros nombres <small>(como sale en el ticket…; cuentan como este producto)</small></legend>
      {#if form.aliases.length}
        <div class="aliases">
          {#each form.aliases as a (a)}
            <span class="chip active"
              >{a}
              <button
                type="button"
                class="x"
                aria-label="Quitar alias {a}"
                onclick={() => (form.aliases = form.aliases.filter((x) => x !== a))}><Icon name="x" /></button
              ></span
            >
          {/each}
        </div>
      {/if}
      <div class="alias-add">
        <input
          bind:value={alias}
          onkeydown={onAliasKey}
          maxlength="120"
          placeholder="Ej. LECHE SEMI HACEND."
          autocomplete="off"
          enterkeyhint="enter"
          aria-label="Nuevo alias"
        />
        <button type="button" class="ghost" disabled={!alias.trim()} onclick={addAlias}>Añadir</button>
      </div>
    </fieldset>

    <fieldset>
      <legend>Avisar y añadir a la compra cuando quede</legend>
      <div class="hscroll chips" use:dragScroll>
        {#each LOW_ALERTS as a (a.value)}
          <button
            type="button"
            class="chip"
            class:active={form.low_alert === a.value}
            aria-pressed={form.low_alert === a.value}
            onclick={() => (form.low_alert = a.value)}>{a.label}</button
          >
        {/each}
      </div>
    </fieldset>

    <footer>
      {#if editing}
        <button type="button" class="ghost danger-text" onclick={remove}>Quitar del catálogo</button>
      {/if}
      <span class="spacer"></span>
      <button type="submit" class="primary" disabled={saving}>
        {saving ? 'Guardando…' : editing ? 'Guardar' : 'Añadir'}
      </button>
    </footer>
  </form>
</dialog>

<style>
  .chips {
    padding-block: 2px;
  }
  .days {
    flex-direction: row;
    align-items: center;
    gap: var(--sp-2);
    margin-top: var(--sp-2);
    font-weight: 500;
  }
  .days input {
    width: 7em;
  }
  .days input.custom {
    border-color: var(--accent);
  }
  legend small,
  .days small {
    font-weight: 400;
    color: var(--text-muted);
  }
  .aliases {
    display: flex;
    flex-wrap: wrap;
    gap: var(--sp-2);
    margin-bottom: var(--sp-2);
  }
  .aliases .chip {
    display: inline-flex;
    align-items: center;
    gap: var(--sp-1);
    max-width: 100%;
    overflow-wrap: anywhere;
    padding-right: 0;
  }
  .x {
    min-width: 36px;
    min-height: 36px;
    background: none;
    border: 0;
    color: inherit;
    padding: 0;
  }
  .alias-add {
    display: flex;
    gap: var(--sp-2);
  }
  .alias-add input {
    flex: 1;
    min-width: 0;
  }
</style>
