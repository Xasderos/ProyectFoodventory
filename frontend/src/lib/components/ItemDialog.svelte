<!--
  Alta / edición de producto. <dialog> nativo: Esc cierra, foco atrapado, accesible.
  En móvil se muestra como hoja inferior; en escritorio, centrado.
  Solo el nombre es obligatorio: el resto tiene valores por defecto razonables.
-->
<script lang="ts">
  import { inventory } from '../inventory.svelte';
  import { LOCATIONS, UNITS } from '../labels';
  import { toast } from '../toast.svelte';
  import type { Item, ItemInput, Location } from '../types';

  let dialog: HTMLDialogElement;
  let nameInput: HTMLInputElement;
  let editing = $state<Item | null>(null);
  let form = $state<ItemInput>(blank('pantry'));
  let saving = $state(false);
  let confirmDelete = $state(false);
  let more = $state(false); // campos secundarios plegados

  function blank(location: Location): ItemInput {
    return {
      name: '',
      quantity: 1,
      unit: 'unit',
      location,
      category: null,
      expiry_date: null,
      min_quantity: null,
      notes: null,
    };
  }

  /** API pública del componente (vía bind:this). */
  export function open(item: Item | null, defaultLocation: Location = 'pantry') {
    editing = item;
    if (item) {
      const { id: _i, created_at: _c, updated_at: _u, ...data } = item;
      form = { ...data };
    } else {
      form = blank(defaultLocation);
    }
    confirmDelete = false;
    more = !!(item && (item.min_quantity !== null || item.notes));
    dialog.showModal();
    // En alta, foco directo al nombre para escribir sin tocar nada más.
    if (!item) requestAnimationFrame(() => nameInput.focus());
  }

  function close() {
    dialog.close();
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    saving = true;
    // Inputs numéricos vacíos llegan como null/'' → normalizar.
    const data: ItemInput = {
      ...form,
      quantity: Number(form.quantity) || 0,
      min_quantity:
        form.min_quantity === null || (form.min_quantity as unknown) === ''
          ? null
          : Number(form.min_quantity),
      expiry_date: form.expiry_date || null,
    };
    try {
      if (editing) await inventory.update(editing.id, data);
      else await inventory.create(data);
      toast.show(editing ? 'Cambios guardados' : `«${data.name.trim()}» añadido`, null, 2500);
      close();
    } catch (err) {
      toast.show(`No se pudo guardar: ${(err as Error).message}`);
    } finally {
      saving = false;
    }
  }

  function remove() {
    if (!editing) return;
    inventory.remove(editing);
    close();
  }
</script>

<dialog bind:this={dialog} onclick={(e) => e.target === dialog && close()}>
  <form onsubmit={submit}>
    <header>
      <h2>{editing ? 'Editar producto' : 'Nuevo producto'}</h2>
      <button type="button" class="icon" aria-label="Cerrar" onclick={close}>✕</button>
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
        Cantidad
        <input type="number" inputmode="decimal" min="0" step="any" bind:value={form.quantity} />
      </label>
      <label>
        Unidad
        <select bind:value={form.unit}>
          {#each UNITS as u (u.value)}<option value={u.value}>{u.label}</option>{/each}
        </select>
      </label>
    </div>

    <fieldset>
      <legend>Ubicación</legend>
      <div class="segmented">
        {#each LOCATIONS as l (l.value)}
          <label class:active={form.location === l.value}>
            <input type="radio" name="location" value={l.value} bind:group={form.location} />
            {l.icon} {l.label}
          </label>
        {/each}
      </div>
    </fieldset>

    <div class="row">
      <label class="grow">
        Caducidad
        <input type="date" bind:value={form.expiry_date} />
      </label>
      <label class="grow">
        Categoría
        <input bind:value={form.category} list="categories" maxlength="60" placeholder="Opcional" />
      </label>
    </div>
    <datalist id="categories">
      {#each inventory.categories as c (c)}<option value={c}></option>{/each}
    </datalist>

    {#if more}
      <label>
        Avisar cuando queden ≤
        <input
          type="number"
          inputmode="decimal"
          min="0"
          step="any"
          bind:value={form.min_quantity}
          placeholder="Sin aviso"
        />
      </label>
      <label>
        Notas
        <textarea bind:value={form.notes} rows="2"></textarea>
      </label>
    {:else}
      <button type="button" class="link" onclick={() => (more = true)}>+ Más opciones</button>
    {/if}

    <footer>
      {#if editing}
        {#if confirmDelete}
          <button type="button" class="danger" onclick={remove}>Sí, eliminar</button>
          <button type="button" class="ghost" onclick={() => (confirmDelete = false)}>No</button>
        {:else}
          <button type="button" class="ghost danger-text" onclick={() => (confirmDelete = true)}
            >Eliminar</button
          >
        {/if}
      {/if}
      <span class="spacer"></span>
      <button type="submit" class="primary" disabled={saving}>
        {saving ? 'Guardando…' : editing ? 'Guardar' : 'Añadir'}
      </button>
    </footer>
  </form>
</dialog>

<style>
  dialog {
    border: 0;
    padding: 0;
    width: min(520px, 100%);
    max-height: 92dvh;
    border-radius: var(--radius-lg);
    background: var(--surface);
    color: var(--text);
    box-shadow: var(--shadow);
  }
  dialog::backdrop {
    background: rgb(0 0 0 / 0.4);
  }
  /* Móvil: hoja inferior */
  @media (max-width: 600px) {
    dialog {
      margin: auto 0 0;
      max-width: 100%;
      border-radius: var(--radius-lg) var(--radius-lg) 0 0;
      padding-bottom: env(safe-area-inset-bottom);
    }
  }
  form {
    display: flex;
    flex-direction: column;
    gap: var(--sp-3);
    padding: var(--sp-4);
  }
  header,
  footer,
  .row {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
  }
  .row {
    align-items: flex-end;
  }
  h2 {
    flex: 1;
    margin: 0;
    font-size: 1.15rem;
  }
  label {
    display: flex;
    flex-direction: column;
    gap: 4px;
    font-size: 0.85rem;
    font-weight: 600;
    color: var(--text-muted);
  }
  .grow {
    flex: 1;
    min-width: 0;
  }
  fieldset {
    border: 0;
    margin: 0;
    padding: 0;
  }
  legend {
    font-size: 0.85rem;
    font-weight: 600;
    color: var(--text-muted);
    margin-bottom: 4px;
  }
  .segmented {
    display: flex;
    gap: 4px;
    background: var(--chip);
    padding: 4px;
    border-radius: var(--radius);
  }
  .segmented label {
    flex: 1;
    flex-direction: row;
    justify-content: center;
    padding: var(--sp-2) 4px;
    border-radius: calc(var(--radius) - 4px);
    color: var(--text);
    cursor: pointer;
    white-space: nowrap;
    font-size: 0.85rem;
  }
  .segmented label.active {
    background: var(--surface);
    box-shadow: 0 1px 3px rgb(0 0 0 / 0.15);
  }
  .segmented input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }
  .segmented label:has(input:focus-visible) {
    outline: 2px solid var(--accent);
  }
  .link {
    align-self: flex-start;
    background: none;
    border: 0;
    color: var(--accent);
    font-weight: 600;
    padding: 0;
  }
  footer {
    padding-top: var(--sp-2);
  }
  .spacer {
    flex: 1;
  }
</style>
