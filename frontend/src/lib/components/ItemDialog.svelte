<!--
  Alta / edición de producto. <dialog> nativo: Esc cierra, foco atrapado, accesible.
  En móvil se muestra como hoja inferior; en escritorio, centrado.
  Solo el nombre es obligatorio: el resto tiene valores por defecto razonables.
  En altas, si el nombre coincide con un producto del catálogo se precargan sus propiedades
  (visibles y editables antes de añadir); mientras se escribe se sugieren coincidencias.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { catalog } from '../catalog.svelte';
  import { dragScroll } from '../dragScroll';
  import { inventory } from '../inventory.svelte';
  import {
    EXPIRY_PRESETS,
    expiryInfo,
    formatDate,
    formatQty,
    frozenInfo,
    isoInDays,
    LOW_ALERTS,
    lowThreshold,
    norm,
    kindOf,
    openedInfo,
    productKey,
    shortDate,
    unitLabel,
    UNITS,
  } from '../labels';
  import { shopping } from '../shopping.svelte';
  import { toast } from '../toast.svelte';
  import { ui } from '../ui.svelte';
  import type { Item, ItemInput, Location, Product } from '../types';
  import LocationPicker from './LocationPicker.svelte';

  let dialog: HTMLDialogElement;
  let nameInput: HTMLInputElement;
  let editing = $state<Item | null>(null);
  let form = $state<ItemInput>(blank('fridge'));
  let saving = $state(false);
  let confirmDelete = $state(false);
  let more = $state(false); // campos secundarios plegados
  // Al editar: false = el cambio queda solo en este lote; true = también el producto del catálogo.
  let updateCatalog = $state(false);
  // Caducidad: atajo elegido (días) para resaltarlo; null = ninguno / fecha manual.
  let preset = $state<number | null>(null);
  let manualDate = $state(false); // input de fecha visible (fecha exacta)
  // Última fecha quitada con «Sin fecha» (o la habitual del catálogo si el lote no tiene): se ofrece
  // como chip «↩» para volver a ponerla con un toque.
  let lastDate = $state<string | null>(null);

  function pickPreset(days: number) {
    if (preset === days) return clearExpiry(); // segundo toque = deseleccionar
    preset = days;
    form.expiry_date = isoInDays(days);
  }
  function clearExpiry() {
    if (form.expiry_date) lastDate = form.expiry_date;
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

  // ---- Catálogo (solo altas) ----
  let fromCatalog = $state<Product | null>(null); // producto cuyos datos están cargados
  let dismissedKey: string | null = null; // "Descartar": no volver a cargar ese mismo producto
  let beforeCatalog: { form: ItemInput; preset: number | null; more: boolean } | null = null;

  const suggestions = $derived.by(() => {
    const q = norm(form.name.trim());
    if (editing || fromCatalog || !q) return [];
    const hits = catalog.products.filter((p) => norm(p.name).includes(q));
    // primero los que empiezan por lo escrito
    hits.sort((a, b) => Number(!norm(a.name).startsWith(q)) - Number(!norm(b.name).startsWith(q)));
    return hits.slice(0, 6);
  });

  function applyProduct(p: Product) {
    if (!fromCatalog) beforeCatalog = { form: { ...form }, preset, more };
    fromCatalog = p;
    Object.assign(form, {
      quantity: p.quantity,
      unit: p.unit,
      location: p.location,
      category: p.category,
      low_alert: p.low_alert,
      expiry_date: p.expiry_days === null ? null : isoInDays(p.expiry_days),
    });
    preset = EXPIRY_PRESETS.some((x) => x.days === p.expiry_days) ? p.expiry_days : null;
    manualDate = false;
    if (p.low_alert !== 0) more = true;
  }

  /** Vuelve a los valores de antes de cargar el catálogo (conserva el nombre escrito). */
  function undoCatalog() {
    if (beforeCatalog) {
      form = { ...beforeCatalog.form, name: form.name };
      preset = beforeCatalog.preset;
      more = beforeCatalog.more;
    }
    manualDate = false;
    fromCatalog = null;
    beforeCatalog = null;
  }

  function onNameInput(name: string) {
    if (editing) return;
    const p = catalog.find(name);
    if (p && p !== fromCatalog && productKey(p.name) !== dismissedKey) applyProduct(p);
    else if (!p && fromCatalog) undoCatalog();
  }

  function pickSuggestion(p: Product) {
    form.name = p.name;
    applyProduct(p);
  }

  function dismissCatalog() {
    dismissedKey = fromCatalog && productKey(fromCatalog.name);
    undoCatalog();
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
    updateCatalog = false;
    fromCatalog = null;
    beforeCatalog = null;
    dismissedKey = null;
    preset = null;
    manualDate = false;
    lastDate = null;
    // Lote sin fecha cuyo producto suele tenerla: proponer la habitual desde su fecha de compra.
    const days = item && !item.expiry_date ? catalog.find(item.name)?.expiry_days : null;
    if (item && days != null) {
      const d = new Date(item.added_on + 'T00:00:00');
      d.setDate(d.getDate() + days);
      lastDate = d.toLocaleDateString('sv-SE'); // yyyy-mm-dd local
    }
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
      if (editing) await inventory.update(editing.id, data, updateCatalog || !product);
      else {
        await inventory.create(data);
        ui.rememberLocation(data.location);
      }
      toast.show(
        editing
          ? updateCatalog
            ? 'Cambios guardados (también en el catálogo)'
            : 'Cambios guardados'
          : `«${data.name.trim()}» añadido`,
        null,
        2500,
      );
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

  const inList = $derived(editing ? shopping.has(editing.name) : false);

  // Producto del catálogo del lote editado (sin él, guardar lo crea como siempre).
  const product = $derived(editing ? catalog.find(editing.name) : undefined);
  // Algún cambio que afecta al «modelo» del producto: se ofrece actualizarlo en el catálogo.
  const catalogDirty = $derived(
    !!editing &&
      !!product &&
      (['name', 'quantity', 'unit', 'location', 'category', 'low_alert', 'expiry_date'] as const).some(
        (k) => String(form[k] ?? '').trim() !== String(editing![k] ?? '').trim(),
      ),
  );

  // Lote abierto (estado en vivo: «Marcar como cerrado» lo cambia sin cerrar el diálogo).
  const openedNow = $derived.by(() => {
    const lot = editing && inventory.items.find((i) => i.id === editing!.id);
    const info = lot ? openedInfo(lot) : null;
    return lot && info ? { lot, info } : null;
  });

  async function addToShopping() {
    if (!editing) return;
    try {
      await shopping.addItem(editing);
    } catch (err) {
      toast.show(`No se pudo añadir: ${(err as Error).message}`);
    }
  }

  /** Congelar/descongelar el lote al momento (sin guardar el resto del formulario). */
  function freeze() {
    if (!editing) return;
    inventory.freeze([editing], editing.location !== 'freezer');
    close();
  }

  /** Cerrar el lote abierto: si se había separado al abrirlo vuelve a su lote (este deja de
   * existir y el diálogo se cierra). */
  async function closeLot() {
    if (openedNow && (await inventory.close(openedNow.lot))) close();
  }

  function remove() {
    if (!editing) return;
    inventory.remove(editing);
    close();
  }
</script>

<dialog class="sheet" bind:this={dialog} onclick={(e) => e.target === dialog && close()}>
  <form onsubmit={submit}>
    <header>
      <h2>{editing ? 'Editar producto' : 'Nuevo producto'}</h2>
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
        oninput={(e) => onNameInput(e.currentTarget.value)}
      />
    </label>
    {#if openedNow}
      <div class="catalog-line opened">
        <span class="badge open-{openedNow.info.state}" title="Aguanta abierto {openedNow.info.limit} días"
          ><Icon name="opened" /> {openedNow.info.text}</span
        >
        <label class="opened-date">
          Desde
          <input
            type="date"
            aria-label="Abierto desde"
            max={isoInDays(0)}
            value={openedNow.lot.opened_on}
            onchange={(e) =>
              e.currentTarget.value && inventory.setOpened(openedNow.lot, e.currentTarget.value)}
          />
        </label>
        <button type="button" class="link muted" onclick={closeLot}>Cerrar</button>
      </div>
    {/if}
    {#if fromCatalog}
      <p class="catalog-line">
        <span><Icon name="book" /> Datos de tu catálogo: revísalos y añade.</span>
        <button type="button" class="link muted" onclick={dismissCatalog}>Descartar</button>
      </p>
    {:else if suggestions.length}
      <div class="hscroll suggest" use:dragScroll aria-label="Productos conocidos">
        {#each suggestions as p (p.id)}
          <button type="button" class="chip" onclick={() => pickSuggestion(p)}><Icon name="book" /> {p.name}</button>
        {/each}
      </div>
    {/if}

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

    <LocationPicker bind:value={form.location} />

    <fieldset>
      <legend>Caduca en</legend>
      <div class="hscroll presets" use:dragScroll>
        {#if lastDate && !form.expiry_date}
          <button
            type="button"
            class="chip restore"
            title="Volver a poner la fecha {formatDate(lastDate)}"
            onclick={() => (form.expiry_date = lastDate)}><Icon name="undo" /> {shortDate(lastDate)}</button
          >
        {/if}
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
          }}><Icon name="calendar" /> Fecha exacta</button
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
      {@const food = kindOf(editing.location) === 'food'}
      <div class="actions">
        {#if food}
          <button type="button" class="ghost" onclick={freeze}>
            {#if editing.location === 'freezer'}<Icon name="fridge" /> Descongelar{:else}<Icon
                name="snowflake"
              /> Congelar{/if}
          </button>
        {/if}
        <button type="button" class="ghost" disabled={inList} onclick={addToShopping}>
          <Icon name="cart" /> {inList ? 'Ya en la compra' : 'A la compra'}
        </button>
      </div>
      {#if food}<small class="hint"
        >{editing.location === 'freezer'
          ? `${frozenInfo(editing.frozen_on) ?? 'En el congelador'}. Al descongelar, gástalo en 1–2 días.`
          : 'Congelar lo pasa al congelador y alarga la caducidad (2–3 meses).'}</small
      >{/if}
    {/if}

    {#if catalogDirty}
      <button
        type="button"
        class="chip catalog-toggle"
        class:active={updateCatalog}
        aria-pressed={updateCatalog}
        onclick={() => (updateCatalog = !updateCatalog)}
        ><Icon name={updateCatalog ? 'check' : 'book'} /> Actualizar también el producto del catálogo</button
      >
      <small class="hint"
        >{updateCatalog
          ? 'Los próximos lotes y compras usarán estos datos.'
          : 'Solo cambia este lote del inventario.'}</small
      >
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
  .catalog-line {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--sp-1) var(--sp-3);
    margin: calc(-1 * var(--sp-1)) 0 0;
    font-size: 0.85rem;
    color: var(--accent);
    font-weight: 600;
  }
  .suggest {
    margin-top: calc(-1 * var(--sp-1));
    padding-block: 2px;
  }
  .presets {
    /* el diálogo tiene padding --sp-4: la fila llega a los bordes como en la vista */
    padding-block: 2px;
  }
  .restore {
    border-style: dashed;
  }
  .date {
    margin-top: var(--sp-2);
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--sp-2);
  }
  .actions button {
    flex: 1;
  }
  .hint {
    margin-top: calc(-1 * var(--sp-2));
    color: var(--text-muted);
  }
  .opened-date {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    color: var(--text-muted);
    font-weight: 400;
  }
  .opened-date input {
    width: auto;
  }
  .catalog-toggle {
    align-self: flex-start;
    min-height: 40px;
  }
  .expiry-line {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--sp-3);
    margin: var(--sp-2) 0 0;
    font-size: 0.9rem;
  }
</style>
