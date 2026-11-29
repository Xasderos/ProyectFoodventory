<!--
  Alta semiautomática, con revisión antes de añadir nada:
  - Voz (openVoice): reconocimiento del navegador si existe y la página es segura (HTTPS/localhost);
    si no, un campo de texto donde usar el micrófono del teclado del móvil (o escribir
    «2 l de leche, pan y 6 huevos»). El texto manda: la vista previa se recalcula al editarlo.
  - Ticket (openTicket): foto (OCR en el servidor) o ticket digital PDF (su texto, sin OCR) →
    filas editables (incluir, nombre, cantidad).
  Destino: inventario (lo que esté en la lista de la compra se tacha) o lista de la compra.
  Voz: «Añadir», «Gastar» (FEFO; sin cantidad = todo; se guarda en el historial de consumo) o
  «Quitar» de la lista («ya no necesito…»; el chip solo se ve en la vista Compra o si se dicta).
  Se elige solo por el verbo del dictado («me he comido…», «ya no necesito…») salvo que se toque.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { consumeAmount, ingest, isPdf, resolve } from '../ingest.svelte';
  import {
    formatEuros,
    formatQty,
    plural,
    unitLabel,
    UNITS,
    VOICE_ISSUES,
    type VoiceIssue,
  } from '../labels';
  import { intentOf, matchExact, parseSpoken, type Intent, type ParsedRow } from '../parse';
  import { catalog } from '../catalog.svelte';
  import { ui } from '../ui.svelte';
  import type { Location, Unit } from '../types';
  import LocationPicker from './LocationPicker.svelte';

  type Target = 'inventory' | 'shopping';
  type Row = ParsedRow & { on: boolean; raw?: string; price?: number | null };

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

  const action = $derived<Intent>(
    mode === 'voice' ? (picked ?? intentOf(text, target) ?? 'add') : 'add',
  );
  const consuming = $derived(action === 'consume');
  const removing = $derived(action === 'remove');
  const ACTIONS = $derived(
    [
      { value: 'add' as const, label: 'Añadir', icon: 'plus' as const },
      { value: 'consume' as const, label: 'Gastar', icon: 'minus' as const },
      { value: 'remove' as const, label: 'Quitar', icon: 'x' as const },
    ].filter((a) => a.value !== 'remove' || target === 'shopping' || removing),
  );
  const PLACEHOLDER: Record<Intent, string> = {
    add: '«2 litros de leche, 6 huevos y pan»',
    consume: '«Me he comido 2 yogures y se acabó la leche»',
    remove: '«Ya no necesito pan ni huevos»',
  };

  const rows = $derived<Row[]>(
    mode === 'voice'
      ? parseSpoken(`${text} ${interim}`).map((r) => ({ ...r, on: true }))
      : ticketRows,
  );
  const chosen = $derived(
    rows.filter(
      (r) =>
        r.on &&
        r.name.trim() &&
        (!consuming || consumeAmount(r)) &&
        (!removing || resolve(r).entry),
    ),
  );
  // Ubicación solo hace falta para productos que no están ni en el catálogo ni en casa.
  const needsLocation = $derived(
    target === 'inventory' &&
      action === 'add' &&
      chosen.some((r) => !resolve(r).product && !resolve(r).lots.length),
  );

  function reset(t: Target) {
    target = t;
    location = ui.tab === 'all' ? ui.lastLocation : ui.tab;
    text = interim = ocrText = '';
    check = null;
    ticketRows = [];
    error = null;
    picked = null;
    busy = reading = false;
  }

  // ---- API pública (bind:this) ----
  export function openVoice(t: Target) {
    reset(t);
    mode = 'voice';
    dialog.showModal();
    if (canListen) listen();
    else requestAnimationFrame(() => textArea?.focus()); // teclado con su micrófono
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
      ticketRows = out.rows.map((r) => ({ ...r, on: true }));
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

  // ---- Ticket: edición de filas ----
  function rename(row: Row, name: string) {
    row.name = matchExact(name, catalog.products)?.name ?? name;
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (!chosen.length || busy) return;
    busy = true;
    rec?.stop();
    const list = chosen.map(({ name, quantity, unit, source }) => ({
      name: name.trim(),
      quantity,
      unit,
      source,
    }));
    if (consuming) await ingest.consume(list);
    else if (removing) await ingest.remove(list);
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
        <Icon name={mode === 'voice' ? 'mic' : 'receipt'} />
        {mode === 'voice' ? 'Dictar' : 'Ticket'}
        <small
          >{#if consuming}← gastar del inventario{:else if removing}<Icon name="x" /> quitar de la lista{:else}→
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
        {#if canListen}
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
          rows="2"
          placeholder={PLACEHOLDER[action]}
          aria-label="Productos dictados"
        ></textarea>
      </div>
      <p class="hint">
        {#if listening}Escuchando… {interim}{:else if canListen}Toca el micrófono para seguir dictando o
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
          <li class:off={!row.on}>
            {#if mode === 'ticket'}
              <input
                type="checkbox"
                checked={row.on}
                onchange={(e) => (row.on = e.currentTarget.checked)}
                aria-label="Incluir {row.name}"
              />
              <div class="grow">
                <input
                  value={row.name}
                  onchange={(e) => rename(row, e.currentTarget.value)}
                  aria-label="Nombre"
                />
                <small title={row.raw}>
                  {#if r.product}<Icon name="book" />{/if}
                  {#if r.entry && target === 'inventory'}<Icon name="cart" /> se tacha{/if}
                  → {formatQty(r.quantity)} {unitLabel(r.unit)}
                  {#if row.price != null}· {formatEuros(row.price)}{/if}
                  {#if row.raw}· {row.raw}{/if}
                </small>
              </div>
              <input
                class="qty"
                type="number"
                inputmode="decimal"
                min="0"
                step="any"
                placeholder="—"
                value={row.quantity ?? ''}
                oninput={(e) => (row.quantity = e.currentTarget.value === '' ? null : +e.currentTarget.value)}
                aria-label="Cantidad"
              />
              <select
                class="unit"
                value={row.unit ?? ''}
                onchange={(e) => (row.unit = (e.currentTarget.value || null) as Unit | null)}
                aria-label="Unidad"
              >
                {#each UNIT_OPTIONS as u (u.value)}<option value={u.value}>{u.label}</option>{/each}
              </select>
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
            {:else}
              <span class="name">{r.name}</span>
              <span class="tags">
                {#if r.product}<span title="Datos de tu catálogo"><Icon name="book" /></span>{/if}
                {#if r.entry && target === 'inventory'}<span title="Está en la lista: se tacha"
                    ><Icon name="cart" /></span
                  >{/if}
              </span>
              <strong>{formatQty(r.quantity)} <small>{unitLabel(r.unit)}</small></strong>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}

    {#if needsLocation}
      <LocationPicker bind:value={location} />
    {/if}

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
  .rows li {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    padding: var(--sp-2);
    border: 1px solid var(--border);
    border-radius: var(--radius);
  }
  .rows li.off {
    opacity: 0.5;
  }
  .rows .grow {
    display: grid;
    gap: 2px;
  }
  .rows .grow small {
    color: var(--text-muted);
    font-size: 0.75rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .rows input[type='checkbox'] {
    flex: none;
    width: 22px;
    height: 22px;
    accent-color: var(--accent);
  }
  .rows .qty {
    flex: none;
    width: 4.5em;
    padding-inline: var(--sp-2);
  }
  .rows .unit {
    flex: none;
    width: 4.2em;
    padding-inline: 4px;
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
