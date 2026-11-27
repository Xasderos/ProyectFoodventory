<!--
  Alta / edición de producto. <dialog> nativo: Esc cierra, foco atrapado, accesible.
  En móvil se muestra como hoja inferior; en escritorio, centrado.
  Solo el nombre es obligatorio: el resto tiene valores por defecto razonables.
-->
<script lang="ts">
  import { dragScroll } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import {
    EXPIRY_PRESETS,
    expiryInfo,
    formatDate,
    formatQty,
    isoInDays,
    LOCATIONS,
    LOW_ALERTS,
    lowThreshold,
    unitLabel,
    UNITS,
  } from '../labels';
  import { shopping } from '../shopping.svelte';
  import { toast } from '../toast.svelte';
  import { ui } from '../ui.svelte';
  import type { Item, ItemInput, Location } from '../types';

  let dialog: HTMLDialogElement;
  let nameInput: HTMLInputElement;
  let editing = $state<Item | null>(null);
  let form = $state<ItemInput>(blank('fridge'));
  let saving = $state(false);
  let confirmDelete = $state(false);
  let more = $state(false); // campos secundarios plegados
  // Caducidad: atajo elegido (días) para resaltarlo; null = ninguno / fecha manual.
  let preset = $state<number | null>(null);
  let manualDate = $state(false); // input de fecha visible (fecha exacta)

  function pickPreset(days: number) {
    if (preset === days) return clearExpiry(); // segundo toque = deseleccionar
    preset = days;
    form.expiry_date = isoInDays(days);
  }
  function clearExpiry() {
    preset = null;
    manualDate = false;
    form.expiry_date = null;
  }
  const expiry = $derived(expiryInfo(form.expiry_date));

  function blank(location: Location): ItemInput {
    return {
      name: '',
      quantity: 1,
      unit: 'unit',
      location,
      category: null,
      expiry_date: null,
      low_alert: 0, // por defecto avisa al agotarse
      notes: null,
    };
  }

  /** API pública del componente (vía bind:this). */
  export function open(item: Item | null, defaultLocation: Location = ui.lastLocation) {
    editing = item;
    if (item) {
      const { id: _i, full_quantity: _f, created_at: _c, updated_at: _u, ...data } = item;
      form = { ...data };
    } else {
      form = blank(defaultLocation);
    }
    confirmDelete = false;
    preset = null;
    manualDate = false;
    more = !!(item && (item.low_alert !== 0 || item.notes));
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
      expiry_date: form.expiry_date || null,
    };
    try {
      if (editing) await inventory.update(editing.id, data);
      else {
        await inventory.create(data);
        ui.rememberLocation(data.location);
      }
      toast.show(editing ? 'Cambios guardados' : `«${data.name.trim()}» añadido`, null, 2500);
      close();
    } catch (err) {
      toast.show(`No se pudo guardar: ${(err as Error).message}`);
    } finally {
      saving = false;
    }
  }

  // 100 % del aviso: al editar la cantidad a mano pasa a ser el nuevo "stock completo" (backend).
  const full = $derived(
    editing && Number(form.quantity) === editing.quantity
      ? editing.full_quantity
      : Number(form.quantity) || 0,
  );
  const threshold = $derived(lowThreshold(form.low_alert, full));

  const inList = $derived(editing ? shopping.byItem.has(editing.id) : false);

  async function addToShopping() {
    if (!editing) return;
    try {
      await shopping.addItem(editing);
    } catch (err) {
      toast.show(`No se pudo añadir: ${(err as Error).message}`);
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
            <span aria-hidden="true">{l.icon}</span> {l.label}
          </label>
        {/each}
      </div>
    </fieldset>

    <fieldset>
      <legend>Caduca en</legend>
      <div class="hscroll presets" use:dragScroll>
        {#each EXPIRY_PRESETS as p (p.days)}
          <button
            type="button"
            class="chip"
            class:active={preset === p.days}
            aria-pressed={preset === p.days}
            onclick={() => pickPreset(p.days)}>{p.label}</button
          >
        {/each}
        <button
          type="button"
          class="chip"
          class:active={manualDate}
          aria-pressed={manualDate}
          onclick={() => {
            manualDate = true;
            preset = null;
          }}>📅 Fecha exacta</button
        >
      </div>
      {#if manualDate}
        <input
          class="date"
          type="date"
          aria-label="Fecha de caducidad"
          bind:value={form.expiry_date}
        />
      {/if}
      {#if form.expiry_date}
        <p class="expiry-line">
          <span class="badge {expiry.state}">{formatDate(form.expiry_date)}</span>
          {#if !manualDate}
            <button type="button" class="link" onclick={() => (manualDate = true)}>Ajustar</button>
          {/if}
          <button type="button" class="link muted" onclick={clearExpiry}>Sin fecha</button>
        </p>
      {/if}
    </fieldset>

    <label>
      Categoría
      <input bind:value={form.category} list="categories" maxlength="60" placeholder="Opcional" />
    </label>
    <datalist id="categories">
      {#each inventory.categories as c (c)}<option value={c}></option>{/each}
    </datalist>

    {#if more}
      <fieldset>
        <legend>Avisar y añadir a la compra cuando quede</legend>
        <div class="hscroll" use:dragScroll>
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
        {#if threshold !== null && form.low_alert}
          <p class="hint">
            Avisará con ≤ {formatQty(threshold)}
            {unitLabel(form.unit)} (100 % = {formatQty(full)}
            {unitLabel(form.unit)})
          </p>
        {/if}
      </fieldset>
      <label>
        Notas
        <textarea bind:value={form.notes} rows="2"></textarea>
      </label>
    {:else}
      <button type="button" class="link" onclick={() => (more = true)}>+ Más opciones</button>
    {/if}

    {#if editing}
      <button type="button" class="ghost" disabled={inList} onclick={addToShopping}>
        {inList ? '🛒 Ya está en la lista de la compra' : '🛒 Añadir a la lista de la compra'}
      </button>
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
    /* por defecto min-width: min-content → las filas desplazables desbordaban el diálogo */
    min-width: 0;
  }
  .hint {
    margin: var(--sp-2) 0 0;
    font-size: 0.85rem;
    color: var(--text-muted);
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
  @media (max-width: 480px) {
    .segmented label {
      flex-direction: column;
      align-items: center;
      gap: 0;
      font-size: 0.75rem;
    }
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
  .link.muted {
    color: var(--text-muted);
  }
  .presets {
    /* el diálogo tiene padding --sp-4: la fila llega a los bordes como en la vista */
    padding-block: 2px;
  }
  fieldset .chip {
    font-size: 0.9rem;
  }
  .date {
    margin-top: var(--sp-2);
  }
  .expiry-line {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--sp-3);
    margin: var(--sp-2) 0 0;
    font-size: 0.9rem;
  }
  footer {
    padding-top: var(--sp-2);
  }
  .spacer {
    flex: 1;
  }
</style>
