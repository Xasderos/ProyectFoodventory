<!--
  Alta semiautomática, con revisión antes de añadir nada:
  - Voz (openVoice): reconocimiento del navegador si existe y la página es segura (HTTPS/localhost);
    si no, un campo de texto donde usar el micrófono del teclado del móvil (o escribir
    «2 l de leche, pan y 6 huevos»). El texto manda: la vista previa se recalcula al editarlo.
  - Escribir (openText): lo mismo sin micrófono, con un campo grande para escribir o pegar una lista
    (un producto por línea, cantidad delante: «12 Huevos», «una docena de huevos»).
  - Ticket (openTicket): foto (OCR en el servidor) o ticket digital PDF (su texto, sin OCR) →
    filas a incluir o no.
  - Al añadir, cada fila tiene botón de ubicación (toque = siguiente) y un desplegable para ajustarla
    entera (nombre, cantidad, ubicación, caducidad, categoría) con lo que se sabe de ella (catálogo,
    en casa, lista, línea del ticket) y si se aprende el nombre leído como alias. En voz, lo
    ajustado se guarda por el nombre dictado (el texto se re-interpreta al editarlo).
  Destino: inventario (lo que esté en la lista de la compra se tacha) o lista de la compra.
  Voz: «Añadir», «Gastar» (FEFO; sin cantidad = todo; se guarda en el historial de consumo) o
  «Quitar» de la lista («ya no necesito…»; el chip solo se ve en la vista Compra o si se dicta).
  Se elige solo por el verbo del dictado («me he comido…», «ya no necesito…») salvo que se toque.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import {
    aliasFor,
    consumeAmount,
    freezeLots,
    ingest,
    isPdf,
    plan,
    resolve,
    type IngestRow,
  } from '../ingest.svelte';
  import {
    formatEuros,
    formatQty,
    kindOf,
    locationsOf,
    LOCATIONS,
    pluralLots,
    shortDate,
    locationLabel,
    norm,
    plural,
    productKey,
    shelfLifeLabel,
    unitLabel,
    UNITS,
    VOICE_ISSUES,
    type VoiceIssue,
  } from '../labels';
  import { intentOf, matchExact, parseSpoken, type Intent } from '../parse';
  import { catalog } from '../catalog.svelte';
  import { ui } from '../ui.svelte';
  import type { Location, Unit } from '../types';
  import LocationPicker from './LocationPicker.svelte';

  type Target = 'inventory' | 'shopping';
  type Row = IngestRow & { on: boolean; key: string; raw?: string; price?: number | null };

  // Web Speech API (Chrome/Edge/Safari; no Firefox). Solo en contexto seguro.
  type Rec = {
    lang: string;
    interimResults: boolean;
    continuous: boolean;
    start(): void;
    stop(): void;
    onresult: (e: {
      resultIndex: number;
      results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
    }) => void;
    onend: () => void;
    onerror: (e: { error: string }) => void;
  };
  const w = window as unknown as Record<string, (new () => Rec) | undefined>;
  const SR = w.SpeechRecognition ?? w.webkitSpeechRecognition;
  type Policy = { allowsFeature(f: string): boolean };
  const doc = document as unknown as { permissionsPolicy?: Policy; featurePolicy?: Policy };
  const policy = doc.permissionsPolicy ?? doc.featurePolicy; // solo Chromium

  function detectIssue(): VoiceIssue | null {
    if (!window.isSecureContext) return 'insecure';
    if (!SR) return 'unsupported';
    if (policy && !policy.allowsFeature('microphone')) return 'policy';
    return null;
  }

  let dialog: HTMLDialogElement;
  let fileInput: HTMLInputElement;
  let textArea = $state<HTMLTextAreaElement>();

  let mode = $state<'voice' | 'ticket'>('voice');
  let typed = $state(false); // modo «Escribir»: voz sin micrófono (lista escrita o pegada)
  let target = $state<Target>('inventory');
  let location = $state<Location>('fridge');
  let text = $state('');
  let interim = $state('');
  let voiceIssue = $state<VoiceIssue | null>(detectIssue());
  const canListen = $derived(!voiceIssue);
  let listening = $state(false);
  let rec: Rec | null = null;
  let ticketRows = $state<Row[]>([]);
  let ocrText = $state('');
  let check = $state<{ store: string | null; total: number | null; sum: number | null } | null>(
    null,
  );
  let reading = $state(false);
  let error = $state<string | null>(null);
  let busy = $state(false);
  let picked = $state<Intent | null>(null); // elegido a mano: gana al verbo dictado
  let voiceEdits = $state<Record<string, Partial<IngestRow>>>({}); // por nombre dictado
  let expanded = $state<string | null>(null); // fila desplegada (key)

  const action = $derived<Intent>(
    mode === 'voice' ? (picked ?? intentOf(text, target) ?? 'add') : 'add',
  );
  const consuming = $derived(action === 'consume');
  const removing = $derived(action === 'remove');
  const freezing = $derived(action === 'freeze' || action === 'thaw');
  const ACTIONS = $derived(
    [
      { value: 'add' as const, label: 'Añadir', icon: 'plus' as const },
      { value: 'consume' as const, label: 'Gastar', icon: 'minus' as const },
      { value: 'remove' as const, label: 'Quitar', icon: 'x' as const },
      { value: 'freeze' as const, label: 'Congelar', icon: 'snowflake' as const },
      { value: 'thaw' as const, label: 'Descongelar', icon: 'fridge' as const },
    ].filter((a) =>
      a.value === 'remove'
        ? target === 'shopping' || removing
        : a.value === 'freeze'
          ? target === 'inventory' || freezing
          : a.value === 'thaw'
            ? freezing
            : true,
    ),
  );
  const PLACEHOLDER: Record<Intent, string> = {
    add: '«2 litros de leche, 6 huevos y pan»',
    consume: '«Me he comido 2 yogures y se acabó la leche»',
    remove: '«Ya no necesito pan ni huevos»',
    freeze: '«Congela el pollo y el pan»',
    thaw: '«Descongela las pechugas»',
  };

  const rows = $derived<Row[]>(
    mode === 'voice'
      ? parseSpoken(`${text} ${interim}`).map((r) => {
          const key = norm(r.name);
          return { ...r, on: true, key, ...voiceEdits[key] };
        })
      : ticketRows,
  );
  const chosen = $derived(
    rows.filter(
      (r) =>
        r.on &&
        r.name.trim() &&
        (!consuming || consumeAmount(r)) &&
        (!removing || resolve(r).entry) &&
        (!freezing || freezeLots(r, action === 'freeze').length),
    ),
  );
  const editable = $derived(action === 'add');
  const toInv = $derived(target === 'inventory' && editable);
  // Ubicación común solo para productos nuevos (ni en el catálogo ni en casa) sin ubicación propia.
  const needsLocation = $derived(
    toInv && chosen.some((r) => r.location === undefined && !plan(r, location).known),
  );

  function reset(t: Target) {
    target = t;
    location = ui.newLocation;
    text = interim = ocrText = '';
    check = null;
    ticketRows = [];
    voiceEdits = {};
    expanded = null;
    error = null;
    picked = null;
    busy = reading = false;
  }

  // ---- API pública (bind:this) ----
  export function openVoice(t: Target) {
    reset(t);
    mode = 'voice';
    typed = false;
    dialog.showModal();
    if (canListen) listen();
    else requestAnimationFrame(() => textArea?.focus()); // teclado con su micrófono
  }

  /** Lista escrita o pegada: un producto por línea o separados por comas. */
  export function openText(t: Target, initial = '') {
    reset(t);
    mode = 'voice';
    typed = true;
    text = initial;
    dialog.showModal();
    requestAnimationFrame(() => textArea?.focus());
  }

  /** Abre el selector de foto (cámara o galería); el diálogo se abre al elegirla. */
  export function openTicket(t: Target) {
    reset(t);
    fileInput.value = '';
    fileInput.click();
  }

  async function onFile() {
    const file = fileInput.files?.[0];
    if (!file) return;
    mode = 'ticket';
    reading = true;
    dialog.showModal();
    try {
      const out = await ingest.scan(file);
      ticketRows = out.rows.map((r, i) => ({ ...r, on: true, key: String(i) }));
      ocrText = out.text;
      check = { store: out.store, total: out.total, sum: out.sum };
      if (!out.rows.length)
        error = isPdf(file)
          ? 'No he reconocido productos en este PDF. ¿Es el ticket digital del supermercado?'
          : 'No he reconocido productos en el ticket. Prueba con otra foto (recta, con luz y sin sombras) o con el ticket digital en PDF.';
    } catch (e) {
      error = (e as Error).message;
    } finally {
      reading = false;
    }
  }

  function close() {
    rec?.stop();
    dialog.close();
  }

  // ---- Voz ----
  function listen() {
    if (!SR) return;
    if (listening) return rec?.stop();
    rec = new SR();
    rec.lang = 'es-ES';
    rec.interimResults = true;
    rec.continuous = false;
    rec.onresult = (e) => {
      let fin = '';
      let part = '';
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) fin += r[0].transcript;
        else part += r[0].transcript;
      }
      if (fin.trim()) text = text.trim() ? `${text.trim()}, ${fin.trim()}` : fin.trim();
      interim = part;
    };
    rec.onend = () => {
      listening = false;
      interim = '';
    };
    rec.onerror = (e) => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        // Sin permiso: queda el dictado del teclado, pero se explica por qué.
        voiceIssue =
          e.error === 'service-not-allowed' ? 'service' : policy?.allowsFeature('microphone') === false ? 'policy' : 'denied';
        listening = false;
        requestAnimationFrame(() => textArea?.focus());
      } else if (e.error !== 'no-speech' && e.error !== 'aborted') error = `Micrófono: ${e.error}`;
    };
    error = null;
    try {
      rec.start();
      listening = true;
    } catch (e) {
      error = `Micrófono: ${(e as Error).message}`;
    }
  }

  // ---- Edición de filas (desplegable) ----
  /** Ticket: la fila es estado; voz: se guarda aparte por el nombre dictado. */
  function edit(row: Row, patch: Partial<IngestRow>) {
    if (mode === 'ticket') Object.assign(row, patch);
    else voiceEdits[row.key] = { ...voiceEdits[row.key], ...patch };
  }

  /** Renombrar a mano vuelve a proponer aprender el nombre del ticket como alias del nuevo. */
  function rename(row: Row, name: string) {
    edit(row, { name: matchExact(name, catalog.products)?.name ?? name.trim(), learn: true });
  }

  /** Siguiente ubicación del mismo inventario (alimentos u hogar); el desplegable permite todas. */
  function nextLocation(row: Row, cur: Location) {
    const locs = locationsOf(kindOf(cur));
    const i = locs.findIndex((l) => l.value === cur);
    edit(row, { location: locs[(i + 1) % locs.length].value });
  }

  const categories = $derived(
    [...new Set(catalog.products.map((p) => p.category).filter((c): c is string => !!c))].sort(),
  );

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (!chosen.length || busy) return;
    busy = true;
    rec?.stop();
    const list: IngestRow[] = chosen.map(({ on: _o, key: _k, raw: _r, price: _p, ...row }) => ({
      ...row,
      name: row.name.trim(),
    }));
    if (consuming) await ingest.consume(list);
    else if (removing) await ingest.remove(list);
    else if (freezing) await ingest.freeze(list, action === 'freeze');
    else if (target === 'inventory') {
      if (needsLocation) ui.rememberLocation(location);
      await ingest.toInventory(list, location);
    } else await ingest.toShopping(list);
    busy = false;
    dialog.close();
  }

  const UNIT_OPTIONS: { value: Unit | ''; label: string }[] = [
    { value: '', label: '—' },
    ...UNITS,
  ];
</script>

<input
  bind:this={fileInput}
  type="file"
  accept="image/*,application/pdf,.pdf"
  hidden
  onchange={onFile}
  aria-label="Foto o PDF del ticket"
/>

<dialog
  class="sheet"
  bind:this={dialog}
  onclick={(e) => e.target === dialog && close()}
  onclose={() => rec?.stop()}
  aria-labelledby="ingest-title"
>
  <form onsubmit={submit}>
    <header>
      <h2 id="ingest-title">
        <Icon name={mode === 'ticket' ? 'receipt' : typed ? 'list' : 'mic'} />
        {mode === 'ticket' ? 'Ticket' : typed ? 'Escribir' : 'Dictar'}
        <small
          >{#if consuming}← gastar del inventario{:else if action === 'freeze'}<Icon
              name="snowflake"
            /> al congelador{:else if action === 'thaw'}<Icon name="fridge" /> del congelador al frigorífico{:else if removing}<Icon name="x" /> quitar de la lista{:else}→
            {target === 'inventory' ? 'inventario' : 'lista de la compra'}{/if}</small
        >
      </h2>
      <button type="button" class="icon" aria-label="Cerrar" onclick={close}><Icon name="x" /></button>
    </header>

    {#if mode === 'voice'}
      <div class="seg" role="radiogroup" aria-label="Acción">
        {#each ACTIONS as a (a.value)}
          <button
            type="button"
            role="radio"
            aria-checked={action === a.value}
            class="chip"
            class:active={action === a.value}
            onclick={() => (picked = a.value)}><Icon name={a.icon} /> {a.label}</button
          >
        {/each}
      </div>
      <div class="voice">
        {#if canListen && !typed}
          <button
            type="button"
            class="mic"
            class:on={listening}
            aria-pressed={listening}
            aria-label={listening ? 'Parar' : 'Hablar'}
            onclick={listen}><Icon name="mic" /></button
          >
        {/if}
        <textarea
          bind:this={textArea}
          bind:value={text}
          rows={typed ? 6 : 2}
          placeholder={typed && action === 'add' ? '1 Carne\n1 Leche\n12 Huevos' : PLACEHOLDER[action]}
          aria-label={typed ? 'Lista de productos' : 'Productos dictados'}
        ></textarea>
      </div>
      <p class="hint">
        {#if typed}Un producto por línea (o separados por comas), con la cantidad delante: «12 huevos»,
          «2 l leche», «una docena de huevos». Sin cantidad = la habitual.{:else if listening}Escuchando… {interim}{:else if canListen}Toca el micrófono para seguir dictando o
          corrige el texto.{:else}{#if voiceIssue}<strong>{VOICE_ISSUES[voiceIssue]}</strong><br />{/if}Usa el micrófono del teclado para dictar (o escribe). Separa con comas o
          «y».{/if}
      </p>
    {:else if reading}
      <p class="state">Leyendo el ticket… <small>(puede tardar unos segundos)</small></p>
    {/if}

    {#if error}<p class="error" role="alert">{error}</p>{/if}

    {#if mode === 'ticket' && check && ticketRows.length}
      {@const ok = check.total != null && check.sum != null && Math.abs(check.total - check.sum) < 0.015}
      <p class="check" class:warn={check.total != null && !ok}>
        <Icon name={ok ? 'check' : 'receipt'} />
        {[check.store, plural(ticketRows.length, 'línea', 'líneas')].filter(Boolean).join(' · ')}
        {#if ok}· cuadra con el total ({formatEuros(check.total!)}){:else if check.total != null}·
          suma {formatEuros(check.sum ?? 0)} de {formatEuros(check.total)}: revisa si falta o sobra algo{/if}
      </p>
    {/if}

    {#if rows.length}
      <ul class="rows">
        {#each rows as row, i (i)}
          {@const r = resolve(row)}
          {@const isOpen = editable && expanded === row.key}
          <li class:off={!row.on} class:open={isOpen}>
            <div class="head">
              {#if editable}
                {@const pl = plan(row, location, r)}
                {#if mode === 'ticket'}
                  <input
                    type="checkbox"
                    checked={row.on}
                    onchange={(e) => (row.on = e.currentTarget.checked)}
                    aria-label="Incluir {r.name}"
                  />
                {/if}
                <button
                  type="button"
                  class="summary"
                  aria-expanded={isOpen}
                  onclick={() => (expanded = isOpen ? null : row.key)}
                >
                  <span class="name">{r.name}</span>
                  <small>
                    {#if r.product}<span title="En tu catálogo"><Icon name="book" /></span>{/if}
                    {#if r.entry && target === 'inventory'}<Icon name="cart" /> se tacha ·{/if}
                    {formatQty(r.quantity)} {unitLabel(r.unit)}
                    {#if row.price != null}· {formatEuros(row.price)}{/if}
                    {#if toInv && pl.expiry}· cad. {shortDate(pl.expiry)}{/if}
                  </small>
                </button>
                {#if toInv}
                  <button
                    type="button"
                    class="icon loc"
                    class:changed={pl.location !== pl.base}
                    title="{locationLabel(pl.location)} (toca para cambiar)"
                    aria-label="Ubicación: {locationLabel(pl.location)}. Toca para cambiar"
                    onclick={() => nextLocation(row, pl.location)}
                    ><Icon name={LOCATIONS.find((l) => l.value === pl.location)!.icon} /></button
                  >
                {/if}
                <button
                  type="button"
                  class="icon caret-btn"
                  aria-label={isOpen ? 'Cerrar detalles' : 'Editar detalles'}
                  aria-expanded={isOpen}
                  onclick={() => (expanded = isOpen ? null : row.key)}
                  ><span class="caret" class:open={isOpen} aria-hidden="true">▸</span></button
                >
              {:else if freezing}
                {@const fl = freezeLots(row, action === 'freeze', r)}
                <span class="name" class:off={!fl.length}>{r.name}</span>
                {#if !fl.length}
                  <small class="muted"
                    >{!r.lots.some((l) => l.quantity > 0)
                      ? 'no está en casa'
                      : action === 'freeze'
                        ? 'ya está congelado'
                        : 'no está congelado'}</small
                  >
                {:else}
                  <strong
                    >{formatQty(fl.reduce((s, l) => s + l.quantity, 0))}
                    <small>{unitLabel(fl[0].unit)}{fl.length > 1 ? ` · ${pluralLots(fl.length)}` : ''}</small
                    ></strong
                  >
                {/if}
              {:else if removing}
                <span class="name" class:off={!r.entry}>{r.entry?.name ?? r.name}</span>
                {#if !r.entry}<small class="muted">no está en la lista</small>{/if}
              {:else if consuming}
                {@const a = consumeAmount(row, r)}
                <span class="name" class:off={!a}>{r.name}</span>
                {#if !a}
                  <small class="muted">{r.lots.length ? 'unidad distinta' : 'no está en casa'}</small>
                {:else if a.qty >= a.stock}
                  <strong>todo <small>({formatQty(a.stock)} {unitLabel(r.unit)})</small></strong>
                {:else}
                  <strong
                    >−{formatQty(a.qty)} <small>{unitLabel(r.unit)} de {formatQty(a.stock)}</small
                    ></strong
                  >
                {/if}
              {/if}
            </div>

            {#if isOpen}
              {@const pl = plan(row, location, r)}
              {@const stock = r.lots.filter((l) => l.quantity > 0)}
              {@const learnable = (r.product || toInv) && aliasFor(row, r)}
              <div class="panel">
                <ul class="info">
                  {#if row.raw}
                    <li>
                      <Icon name="receipt" /> Ticket: «{row.raw}»{#if row.price != null}
                        · {formatEuros(row.price)}{/if}
                    </li>
                  {/if}
                  {#if r.product}
                    {@const p = r.product}
                    <li>
                      <Icon name="book" /> Catálogo: {p.name} · {formatQty(p.quantity)}
                      {unitLabel(p.unit)} · {locationLabel(p.location)}{#if p.expiry_days != null}
                        · dura {shelfLifeLabel(p.expiry_days)}{/if}{#if p.category}
                        · {p.category}{/if}
                    </li>
                    {#if p.aliases.length}
                      <li class="sub">También se llama: {p.aliases.slice(0, 4).join(', ')}{p.aliases.length > 4 ? '…' : ''}</li>
                    {/if}
                  {:else if !r.lots.length}
                    <li><Icon name="plus" /> Producto nuevo: se guardará en tu catálogo</li>
                  {/if}
                  {#if stock.length}
                    <li>
                      <Icon name="home" /> En casa: {pluralLots(stock.length)} · {formatQty(
                        stock.reduce((s, l) => s + l.quantity, 0),
                      )}
                      {unitLabel(stock[0].unit)} · {locationLabel(stock[stock.length - 1].location)}
                    </li>
                  {/if}
                  {#if r.entry}
                    <li>
                      <Icon name="cart" /> En la lista de la compra{target === 'inventory'
                        ? ': se tachará'
                        : ''}
                    </li>
                  {/if}
                </ul>

                <label>
                  Nombre
                  <input
                    value={r.name}
                    list="ingest-products"
                    autocomplete="off"
                    onchange={(e) => rename(row, e.currentTarget.value)}
                  />
                </label>
                {#if row.source && productKey(row.source) !== productKey(r.name)}
                  <button
                    type="button"
                    class="link"
                    onclick={() => edit(row, { name: row.source!.trim(), learn: false })}
                    >Usar el nombre del ticket «{row.source}»</button
                  >
                {/if}
                {#if learnable}
                  <label class="check-line">
                    <input
                      type="checkbox"
                      checked={row.learn !== false}
                      onchange={(e) => edit(row, { learn: e.currentTarget.checked })}
                    />
                    Recordar «{learnable.alias}» como otro nombre de {r.name}{#if learnable.from}
                      (deja de serlo de {learnable.from.name}){/if}
                  </label>
                {/if}

                <div class="row">
                  <label class="grow">
                    Cantidad
                    <input
                      type="number"
                      inputmode="decimal"
                      min="0"
                      step="any"
                      placeholder={formatQty(r.quantity)}
                      value={row.quantity ?? ''}
                      oninput={(e) =>
                        edit(row, {
                          quantity: e.currentTarget.value === '' ? null : +e.currentTarget.value,
                        })}
                    />
                  </label>
                  <label>
                    Unidad
                    <select
                      value={row.unit ?? ''}
                      onchange={(e) => edit(row, { unit: (e.currentTarget.value || null) as Unit | null })}
                    >
                      {#each UNIT_OPTIONS as u (u.value)}<option value={u.value}>{u.label}</option>{/each}
                    </select>
                  </label>
                </div>

                {#if toInv}
                  <LocationPicker value={pl.location} onchange={(l) => edit(row, { location: l })} />
                  <div class="row">
                    <label class="grow">
                      Caducidad
                      <input
                        type="date"
                        value={pl.expiry ?? ''}
                        onchange={(e) => edit(row, { expiry: e.currentTarget.value || null })}
                      />
                    </label>
                    <label class="grow">
                      Categoría
                      <input
                        value={pl.category ?? ''}
                        list="ingest-categories"
                        autocomplete="off"
                        onchange={(e) => edit(row, { category: e.currentTarget.value.trim() || null })}
                      />
                    </label>
                  </div>
                  <p class="note">
                    {#if row.expiry !== undefined}
                      <button type="button" class="link" onclick={() => edit(row, { expiry: undefined })}
                        >Caducidad automática</button
                      >
                    {:else if pl.location === 'freezer' && pl.base !== 'freezer'}
                      <span><Icon name="snowflake" /> Caducidad ampliada por congelarlo</span>
                    {:else}
                      <span>{pl.expiry ? 'Caducidad habitual del producto' : 'Sin fecha de caducidad'}</span>
                    {/if}
                    {#if pl.expiry}
                      <button type="button" class="link muted" onclick={() => edit(row, { expiry: null })}
                        >Sin fecha</button
                      >
                    {/if}
                  </p>
                {/if}
              </div>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}

    {#if needsLocation}
      <p class="hint">Productos nuevos sin ubicación elegida:</p>
      <LocationPicker bind:value={location} />
    {/if}

    <datalist id="ingest-products">
      {#each catalog.products as p (p.id)}<option value={p.name}></option>{/each}
    </datalist>
    <datalist id="ingest-categories">
      {#each categories as c (c)}<option value={c}></option>{/each}
    </datalist>

    {#if mode === 'ticket' && ocrText}
      <details>
        <summary>Texto leído</summary>
        <pre>{ocrText}</pre>
      </details>
    {/if}

    <footer>
      <span class="spacer"></span>
      <button type="button" class="ghost" onclick={close}>Cancelar</button>
      <button class="primary" disabled={!chosen.length || busy}>
        {#if consuming}{busy ? 'Gastando…' : `Gastar ${chosen.length || ''}`}
        {:else if removing}{busy ? 'Quitando…' : `Quitar ${chosen.length || ''}`}
        {:else if action === 'freeze'}{busy ? 'Congelando…' : `Congelar ${chosen.length || ''}`}
        {:else if action === 'thaw'}{busy ? 'Descongelando…' : `Descongelar ${chosen.length || ''}`}
        {:else}{busy ? 'Añadiendo…' : `Añadir ${chosen.length || ''}`}{/if}
      </button>
    </footer>
  </form>
</dialog>

<style>
  h2 small {
    font-size: 0.8rem;
    font-weight: 500;
    color: var(--text-muted);
  }
  .voice {
    display: flex;
    gap: var(--sp-2);
    align-items: flex-start;
  }
  .mic {
    flex: none;
    width: 56px;
    height: 56px;
    border-radius: 50%;
    border: 1px solid var(--border);
    background: var(--chip);
    font-size: 1.5rem;
  }
  .mic.on {
    color: var(--surface);
    background: var(--danger);
    border-color: var(--danger);
    animation: pulse 1.2s ease-in-out infinite;
  }
  .seg {
    display: flex;
    gap: var(--sp-2);
  }
  .seg .chip {
    flex: 1;
    justify-content: center;
  }
  .name.off {
    color: var(--text-muted);
    text-decoration: line-through;
  }
  .muted {
    color: var(--text-muted);
    font-size: 0.8rem;
  }
  .hint {
    margin: 0 !important;
  }
  .check {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--sp-1);
    margin: 0;
    font-size: 0.875rem;
    color: var(--text-muted);
  }
  .check.warn {
    color: var(--exp-orange);
  }
  .error {
    margin: 0;
    padding: var(--sp-2) var(--sp-3);
    border-radius: var(--radius);
    background: var(--danger-bg);
    color: var(--danger);
    font-size: 0.9rem;
  }
  .rows {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: var(--sp-1);
    max-height: 50dvh;
    overflow-y: auto;
  }
  .rows > li {
    display: grid;
    gap: var(--sp-2);
    padding: var(--sp-2);
    border: 1px solid var(--border);
    border-radius: var(--radius);
  }
  .rows > li.open {
    border-color: var(--accent);
  }
  .rows > li.off {
    opacity: 0.5;
  }
  .head {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    min-width: 0;
  }
  .head input[type='checkbox'],
  .check-line input {
    flex: none;
    width: 22px;
    height: 22px;
    accent-color: var(--accent);
  }
  .summary {
    flex: 1;
    min-width: 0;
    min-height: 40px;
    display: grid;
    gap: 2px;
    padding: 0;
    border: 0;
    background: none;
    color: inherit;
    text-align: left;
    font: inherit;
    cursor: pointer;
  }
  .summary small {
    color: var(--text-muted);
    font-size: 0.75rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .loc.changed {
    color: var(--accent);
    background: var(--chip);
  }
  .caret {
    display: inline-block;
    transition: transform 0.15s;
  }
  .caret.open {
    transform: rotate(90deg);
  }
  .panel {
    display: grid;
    gap: var(--sp-3);
    padding-top: var(--sp-2);
    border-top: 1px solid var(--border);
  }
  .info {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 2px;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .info .sub {
    padding-left: 1.4em;
  }
  .check-line {
    flex-direction: row;
    align-items: center;
    gap: var(--sp-2);
    font-size: 0.85rem;
  }
  .note {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--sp-3);
    margin: calc(-1 * var(--sp-2)) 0 0;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .name {
    flex: 1;
    min-width: 0;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .rows strong small {
    color: var(--text-muted);
    font-weight: 500;
  }
  details {
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  pre {
    white-space: pre-wrap;
    max-height: 30dvh;
    overflow-y: auto;
  }
</style>
