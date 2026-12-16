<!--
  Fila del inventario: toca el cuerpo para editar; +/− ajusta un paso, mantener pulsado = ×10.
  El borde izquierdo y la etiqueta toman el color del aviso de caducidad; abajo, barra de stock.
  Deslizar ← = añadir a la compra · deslizar → = eliminar (pide confirmación en la propia fila; si
  el producto está bajo, la confirmación ofrece también apuntarlo en la compra).
  Si hay varios lotes del mismo producto, cada tarjeta muestra su fecha de compra (calendario).
  Modo grupo (`group` = lotes visibles de un producto): total, caducidad más próxima y aviso del
  producto; tocar despliega los lotes; − gasta primero lo que caduca antes (FEFO); solo desliza ←.
  `nested` = lote dentro de un grupo desplegado: su propio «Agotado», sin repetir el aviso del grupo.
  «Abrir» marca abierto el lote que se gasta primero; luego la etiqueta «abierto» cambia de color con los días.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { freezeTarget, inventory } from '../inventory.svelte';
  import {
    expiryInfo,
    formatQty,
    isLow,
    kindOf,
    LOCATIONS,
    LONG_PRESS_FACTOR,
    frozenInfo,
    openedInfo,
    openLot,
    pluralLots,
    productKey,
    shortDate,
    STEP,
    stockPercent,
    unitLabel,
  } from '../labels';
  import { longPress } from '../longPress';
  import { shopping } from '../shopping.svelte';
  import { swipe } from '../swipe';
  import { toast } from '../toast.svelte';
  import type { Item } from '../types';

  let {
    item,
    showLocation,
    onedit,
    group,
    expanded = false,
    nested = false,
  }: {
    item: Item; // en modo grupo: el lote que se gasta primero (da caducidad y unidad)
    showLocation: boolean;
    onedit: () => void; // en modo grupo: desplegar/plegar
    group?: Item[];
    expanded?: boolean;
    nested?: boolean;
  } = $props();

  // Un lote ya gastado no avisa de caducidad (salvo el aviso «Caducado» del servidor).
  const expiry = $derived(
    item.quantity > 0 || item.expired_qty !== null || group
      ? expiryInfo(item.expiry_date)
      : expiryInfo(null),
  );
  const step = $derived(STEP[item.unit]);
  const lots = $derived(inventory.lotsOf(item));
  const low = $derived(isLow(lots)); // por producto: suma todos sus lotes
  const entry = $derived(shopping.byKey.get(productKey(item.name)));
  const inList = $derived(!!entry);
  // Al eliminar, ofrecer apuntarlo en la compra si es el último lote (salvo entrada manual, que se
  // queda sola) o si los lotes que quedan pasan a estar bajos y aún no está en la lista.
  const others = $derived(lots.filter((l) => l.id !== item.id));
  const offerShop = $derived(
    others.length ? !entry && isLow(others) : !(entry && !entry.auto),
  );
  const big = $derived(step * LONG_PRESS_FACTOR);
  const shown = $derived(group ?? [item]); // lotes que suma esta tarjeta
  const flagged = $derived(shown.some((l) => l.expired_qty !== null)); // aviso «Caducado»
  const qty = $derived(+shown.reduce((s, l) => s + l.quantity, 0).toFixed(3));
  const pct = $derived(
    stockPercent({ quantity: qty, full_quantity: shown.reduce((s, l) => s + l.full_quantity, 0) }),
  );
  // Abierto: el lote de esta tarjeta o, en grupo/suelta, el abierto hace más tiempo.
  const openedLot = $derived(nested ? openLot([item]) : openLot(shown));
  const opened = $derived(openedInfo(openedLot));
  // En el hogar no se marca «abierto» (no caduca al abrirlo).
  const canOpen = $derived(!nested && !openedLot && qty > 0 && kindOf(item.location) === 'food');
  // Congelado: el lote del congelador que lleva más tiempo. Botón de un toque: congela el lote del
  // frigorífico que se gastará el último; si no hay y sí en el congelador, descongela el primero.
  const frozen = $derived(
    frozenInfo(
      shown
        .filter((l) => l.quantity > 0 && l.location === 'freezer' && l.frozen_on)
        .map((l) => l.frozen_on!)
        .sort()[0] ?? null,
    ),
  );
  const freezeLot = $derived(
    nested || qty === 0
      ? undefined
      : freezeTarget(
          shown.filter((l) => l.location === 'fridge'),
          true,
        ),
  );
  const thawLot = $derived(nested || qty === 0 || freezeLot ? undefined : freezeTarget(shown, false));
  const locs = $derived(
    LOCATIONS.filter((l) => shown.some((i) => i.location === l.value)),
  );
  // Aviso: el grupo y las tarjetas sueltas muestran el del producto; un lote desplegado, solo si
  // está agotado (el «Queda poco» ya está en la cabecera del grupo).
  const lowText = $derived(
    nested
      ? item.quantity === 0
        ? 'Agotado'
        : null
      : low
        ? qty === 0
          ? 'Agotado'
          : 'Queda poco'
        : lots.length > 1 && item.quantity === 0
          ? 'Agotado'
          : null,
  );

  function change(delta: number) {
    // + de producto = compra de hoy (lote nuevo); en un lote desplegado, ajuste de ese lote.
    if (group) inventory.consume(group, delta);
    else if (delta > 0 && !nested) inventory.addPurchase(item, delta);
    else inventory.adjust(item, delta);
  }

  // ---- Deslizar ----
  let width = $state(0);
  let dx = $state(0); // desplazamiento actual de la tarjeta
  let dragging = $state(false);
  let confirming = $state(false); // tras deslizar →: "¿Eliminar?" en la propia fila
  const threshold = $derived(Math.min(110, width * 0.33));
  const armed = $derived(Math.abs(dx) >= threshold);
  const dir = $derived(confirming || dx > 0 ? 'del' : dx < 0 ? 'shop' : null);

  function onmove(d: number) {
    const wasArmed = armed;
    dragging = true;
    dx = Math.max(-width, Math.min(group ? 0 : width, d)); // un grupo no se elimina de golpe
    if (armed && !wasArmed) navigator.vibrate?.(15);
  }
  function onend(d: number) {
    dragging = false;
    if (d <= -threshold) toShopping();
    if (d >= threshold && !group) {
      confirming = true;
      dx = width; // la tarjeta sale y deja ver la confirmación
    } else dx = 0;
  }
  async function toShopping() {
    if (inList) return toast.show(`«${item.name}» ya está en la lista de la compra`, null, 2500);
    try {
      await shopping.addItem(item);
    } catch (err) {
      toast.show(`No se pudo añadir: ${(err as Error).message}`);
    }
  }
  function cancelDelete() {
    confirming = false;
    dx = 0;
  }

  // Indicador breve ("+10") para confirmar que la pulsación larga ha hecho efecto.
  let bump = $state<string | null>(null);
  let bumpTimer: ReturnType<typeof setTimeout>;
  function adjustBig(sign: 1 | -1) {
    change(sign * big);
    bump = `${sign > 0 ? '+' : '−'}${formatQty(big)}`;
    clearTimeout(bumpTimer);
    bumpTimer = setTimeout(() => (bump = null), 900);
  }
</script>

<li
  class="swipe"
  class:nested
  data-key={nested ? undefined : productKey(item.name)}
  bind:clientWidth={width}
>
  {#if dir}
    <div class="under {dir}" class:armed={armed || confirming}>
      {#if confirming}
        <!-- svelte-ignore a11y_no_static_element_interactions -->
        <div class="confirm" onkeydown={(e) => e.key === 'Escape' && cancelDelete()}>
          {#if offerShop}
            <span class="ask two"><span>Eliminar «{item.name}»</span><b>¿Añadir a la compra?</b></span>
            <button class="ghost icon" aria-label="Cancelar" title="Cancelar" onclick={cancelDelete}
              ><Icon name="x" /></button
            >
            <button class="danger" aria-label="Eliminar sin añadir a la compra" onclick={() => inventory.remove(item)}
              >No</button
            >
            <button
              class="primary"
              aria-label="Eliminar y añadir a la compra"
              onclick={() => inventory.remove(item, { toShopping: true })}>Sí <Icon name="cart" /></button
            >
          {:else}
            <span class="ask">¿Eliminar «{item.name}»?</span>
            <button class="ghost" onclick={cancelDelete}>No</button>
            <button class="danger" onclick={() => inventory.remove(item)}>Eliminar</button>
          {/if}
        </div>
      {:else if dir === 'del'}
        <span><Icon name="trash" /> Eliminar</span>
      {:else}
        <span><Icon name="cart" /> {inList ? 'Ya en la lista' : 'A la compra'}</span>
      {/if}
    </div>
  {/if}

  <div
    class="card exp-{expiry.state}"
    class:empty={qty === 0}
    class:group
    class:dragging
    style:transform={dx ? `translateX(${dx}px)` : undefined}
    inert={confirming}
    use:swipe={{ onmove, onend, disabled: confirming }}
  >
    <button
      class="body"
      onclick={onedit}
      aria-label={group
        ? `${item.name}: ${pluralLots(group.length)}, ${expanded ? 'plegar' : 'desplegar'}`
        : `Editar ${item.name}`}
      aria-expanded={group ? expanded : undefined}
    >
      <span class="name"
        >{#if nested}<Icon name="calendar" /> Lote del {shortDate(item.added_on)}{:else}{item.name}{/if}</span
      >
      <span class="meta">
        {#if group}<span class="badge lot toggle"
            ><span class="caret" class:open={expanded} aria-hidden="true">▸</span>
            {pluralLots(group.length)}</span
          >{/if}
        {#if showLocation && !nested}
          {#each locs as l (l.value)}<span title={l.label}
              ><Icon name={l.icon} />{locs.length === 1 ? ` ${l.label}` : ''}</span
            >{/each}
        {/if}
        {#if item.category && !nested}<span>{item.category}</span>{/if}
        {#if lots.length > 1 && !group && !nested}<span
            class="badge lot"
            title="Lote comprado o añadido el {shortDate(item.added_on)}"><Icon name="calendar" /> {shortDate(item.added_on)}</span
          >{/if}
        {#if flagged}<span class="badge expired"><Icon name="alert" /> Caducado</span>{/if}
        {#if expiry.text && item.expired_qty === null}<span class="badge {expiry.state}"
            >{expiry.text}</span
          >{/if}
        {#if frozen}<span class="badge frozen"><Icon name="snowflake" /> {frozen}</span>{/if}
        {#if opened}<span class="badge open-{opened.state}"><Icon name="opened" /> {opened.text}</span>{/if}
        {#if lowText}<span class="badge low">{lowText}</span>{/if}
        {#if inList && !nested}<span title="En la lista de la compra"><Icon name="cart" /></span>{/if}
      </span>
    </button>

    {#if canOpen}
      <button
        class="open-btn"
        data-noswipe
        aria-label="Abrir {item.name}"
        title="Marcar como abierto (el lote que se gasta primero)"
        onclick={() => inventory.open(shown)}>Abrir</button
      >
    {/if}

    {#if freezeLot || thawLot}
      <button
        class="open-btn freeze-btn"
        data-noswipe
        aria-label="{freezeLot ? 'Congelar' : 'Descongelar'} {item.name}"
        title={freezeLot
          ? 'Congelar (el lote que se gastará el último; alarga la caducidad)'
          : 'Descongelar (al frigorífico; gástalo en 1–2 días)'}
        onclick={() => inventory.freeze([(freezeLot ?? thawLot)!], !!freezeLot)}
        ><Icon name={freezeLot ? 'snowflake' : 'fridge'} /></button
      >
    {/if}

    <div class="qty" data-noswipe>
      <button
        class="round"
        aria-label="Quitar {formatQty(step)} {unitLabel(item.unit)}"
        title="Mantén pulsado para quitar {formatQty(big)}"
        disabled={qty === 0}
        use:longPress={() => adjustBig(-1)}
        onclick={() => change(-step)}>−</button
      >
      <span class="value"
        ><strong>{formatQty(qty)}</strong> <small>{unitLabel(item.unit)}</small>
        {#if bump}<span class="bump" aria-live="polite">{bump}</span>{/if}</span
      >
      <button
        class="round"
        aria-label="Añadir {formatQty(step)} {unitLabel(item.unit)}"
        title="Mantén pulsado para añadir {formatQty(big)}"
        use:longPress={() => adjustBig(1)}
        onclick={() => change(step)}>+</button
      >
    </div>

    <!-- Barra de stock: % que queda respecto al 100 % (full_quantity). -->
    <span
      class="stock"
      class:low
      style:--pct="{pct}%"
      role="img"
      aria-label="Queda un {pct} %"
      title="Queda un {pct} %"
    ></span>
  </div>
</li>

<style>
  .confirm {
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    width: 100%;
  }
  .ask {
    flex: 1;
    font-size: 0.9rem;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .confirm button {
    flex: none;
    min-height: 40px;
    padding: 0 var(--sp-3);
  }
  .confirm .ghost {
    background: var(--surface);
  }
  .confirm .icon {
    width: 40px;
    padding: 0;
  }
  .ask.two {
    display: flex;
    flex-direction: column;
    line-height: 1.25;
    font-weight: 500;
  }
  .ask.two > * {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  /* Identificador de lote: neutro, para no competir con los avisos de color. */
  .badge.lot {
    background: transparent;
    border: 1px solid var(--border);
    color: var(--text);
  }
  .card {
    position: relative;
    overflow: hidden;
    touch-action: pan-y; /* scroll vertical nativo; el horizontal es el gesto de deslizar */
    transition: transform 0.2s var(--ease);
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: var(--sp-2) var(--sp-2) var(--sp-2) 0;
  }
  /* Lotes desplegados: sangrados bajo la cabecera del grupo. */
  .nested {
    margin-left: var(--sp-4);
  }
  .nested .name {
    font-size: 0.95rem;
    font-weight: 500;
  }
  .toggle {
    display: inline-flex;
    align-items: center;
    gap: var(--sp-1);
  }
  .caret {
    display: inline-block;
    transition: transform 0.15s;
  }
  .caret.open {
    transform: rotate(90deg);
  }
  .open-btn {
    flex: none;
    min-height: 40px;
    padding: 0 var(--sp-3);
    border: 1px solid var(--border);
    border-radius: var(--radius-ctl);
    background: none;
    color: var(--text-muted);
    font-size: 0.85rem;
    transition: background-color 0.15s var(--ease);
  }
  .open-btn:hover {
    background: var(--chip);
  }
  .freeze-btn {
    width: 40px;
    padding: 0;
    font-size: 1rem;
  }
  .badge.frozen {
    color: var(--accent);
  }
  .card.dragging {
    transition: none;
  }
  .stock {
    position: absolute;
    left: 0;
    right: 0;
    bottom: 0;
    height: 3px;
    background: linear-gradient(to right, var(--bar) var(--pct), transparent var(--pct));
    /* Neutra: el color de la lista es para la caducidad; solo «queda poco» se tiñe. */
    --bar: color-mix(in srgb, var(--text-muted) 30%, transparent);
    pointer-events: none;
  }
  .stock.low {
    --bar: var(--info);
  }
  .card.empty {
    opacity: 0.65;
  }
  .card.empty .name {
    color: var(--text-muted);
    text-decoration: line-through;
  }
  .body {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--sp-1);
    padding: var(--sp-1) var(--sp-3);
    text-align: left;
    background: none;
    border: 0;
    border-radius: var(--radius);
  }
  .name {
    font-weight: 600;
    font-size: 1.02rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 100%;
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    gap: var(--sp-1) var(--sp-2);
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  /* Móvil estrecho: nombre y avisos a lo ancho; los controles bajan a una segunda línea a la
     derecha (si no, el nombre se corta a 3–4 letras). */
  @media (max-width: 480px) {
    .card {
      flex-wrap: wrap;
      row-gap: 0;
    }
    .body {
      flex-basis: 100%;
    }
    .card > :nth-child(2) {
      margin-left: auto;
    }
  }
  /* Franja lateral con el color del aviso: se ve de un vistazo al recorrer la lista. */
  .card.exp-yellow {
    box-shadow: inset 4px 0 0 var(--exp-yellow);
  }
  .card.exp-orange {
    box-shadow: inset 4px 0 0 var(--exp-orange);
  }
  .card.exp-red,
  .card.exp-expired {
    box-shadow: inset 4px 0 0 var(--exp-red);
  }
  .qty {
    display: flex;
    align-items: center;
    gap: var(--sp-1);
  }
  .round {
    touch-action: manipulation;
    user-select: none;
    -webkit-user-select: none;
    -webkit-touch-callout: none;
  }
  .value {
    position: relative;
    min-width: 3.6em;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
  .value small {
    color: var(--text-muted);
  }
  .bump {
    position: absolute;
    left: 50%;
    top: -1.1em;
    transform: translateX(-50%);
    font-size: 0.75rem;
    font-weight: 600;
    color: var(--accent);
    pointer-events: none;
    animation: rise 0.9s ease-out forwards;
  }
  @keyframes rise {
    from {
      opacity: 1;
      translate: 0 4px;
    }
    to {
      opacity: 0;
      translate: 0 -6px;
    }
  }
</style>
