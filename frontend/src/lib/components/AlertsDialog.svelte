<!-- Resumen de avisos (campana de la navegación), agrupado por prioridad. Tocar uno lleva a su
     tarjeta del inventario y la resalta. -->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { ALERT_ORDER, alerts, type Alert, type AlertLevel } from '../alerts.svelte';
  import { KINDS } from '../labels';
  import type { Kind } from '../types';
  import { ui } from '../ui.svelte';

  let dialog: HTMLDialogElement;

  const HEADINGS: Record<AlertLevel, string> = {
    expired: 'Caducados',
    opened: 'Abiertos hace demasiado',
    red: 'Caducan hoy o mañana',
    orange: 'Caducan en 3 días',
    empty: 'Agotados',
    yellow: 'Caducan esta semana',
    low: 'Queda poco',
  };
  const BADGE: Record<AlertLevel, string> = {
    expired: 'expired',
    opened: 'expired',
    red: 'red',
    orange: 'orange',
    empty: 'low',
    yellow: 'yellow',
    low: 'low',
  };

  let kind = $state<Kind | null>(null); // null = todos
  // El filtro solo se ofrece si hay avisos de los dos inventarios.
  const mixed = $derived(new Set(alerts.list.map((a) => a.kind)).size > 1);
  const shown = $derived(
    mixed && kind ? alerts.list.filter((a) => a.kind === kind) : alerts.list,
  );
  const sections = $derived(
    ALERT_ORDER.map((level) => ({
      level,
      items: shown.filter((a) => a.level === level),
    })).filter((s) => s.items.length),
  );

  export function open() {
    dialog.showModal();
  }
  function close() {
    dialog.close();
  }
  function go(a: Alert) {
    close();
    ui.goTo(
      a.expiredLot ? `#expired-${a.expiredLot.id}` : `[data-key="${CSS.escape(a.key)}"]`,
      a.kind,
    );
  }
</script>

<dialog
  class="sheet"
  bind:this={dialog}
  onclick={(e) => e.target === dialog && close()}
  aria-labelledby="alerts-title"
>
  <div class="wrap">
    <header>
      <h2 id="alerts-title">Avisos</h2>
      <button type="button" class="icon" aria-label="Cerrar" onclick={close}><Icon name="x" /></button>
    </header>
    {#if mixed}
      <div class="kinds" role="radiogroup" aria-label="Inventario">
        {#each [{ value: null, label: 'Todos', icon: null }, ...KINDS] as k (k.value)}
          {@const n = k.value ? alerts.list.filter((a) => a.kind === k.value).length : alerts.list.length}
          <button
            type="button"
            role="radio"
            class="chip"
            class:active={kind === k.value}
            aria-checked={kind === k.value}
            onclick={() => (kind = k.value)}
            >{#if k.icon}<Icon name={k.icon} />{/if}{k.label} <small>{n}</small></button
          >
        {/each}
      </div>
    {/if}
    {#if !sections.length}
      <p class="state">Todo en orden</p>
    {:else}
      {#each sections as s (s.level)}
        <section>
          <h3 class="lvl-{s.level}">{HEADINGS[s.level]} <span>{s.items.length}</span></h3>
          <ul>
            {#each s.items as a (a.key)}
              <li>
                <button class="row" onclick={() => go(a)}>
                  <span class="txt">
                    <b>{a.name}</b>
                    {#if a.more.length}<small>{a.more.join(' · ')}</small>{/if}
                  </span>
                  {#if a.inList}<span title="En la lista de la compra"><Icon name="cart" /></span>{/if}
                  <span class="badge {BADGE[a.level]}">{a.text}</span>
                </button>
              </li>
            {/each}
          </ul>
        </section>
      {/each}
    {/if}
  </div>
</dialog>

<style>
  .kinds {
    display: flex;
    gap: var(--sp-1);
  }
  .kinds .chip {
    flex: 1;
    justify-content: center;
  }
  .wrap,
  section,
  ul {
    grid-template-columns: minmax(0, 1fr); /* textos largos se recortan, no desbordan */
  }
  .wrap {
    display: grid;
    gap: var(--sp-3);
    padding: var(--sp-4);
  }
  section {
    display: grid;
    gap: var(--sp-1);
  }
  h3 {
    margin: 0;
    font-size: 0.9rem;
    font-weight: 500;
    color: var(--text-muted);
  }
  h3.lvl-expired,
  h3.lvl-opened {
    color: var(--exp-red);
  }
  h3 span {
    font-weight: 400;
    font-variant-numeric: tabular-nums;
  }
  ul {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: var(--sp-1);
  }
  .row {
    width: 100%;
    min-height: 48px;
    display: flex;
    align-items: center;
    gap: var(--sp-2);
    padding: var(--sp-2) var(--sp-3);
    border: 1px solid var(--border);
    border-radius: var(--radius);
    background: var(--surface);
    text-align: left;
  }
  .txt {
    flex: 1;
    min-width: 0;
    display: flex;
    flex-direction: column;
  }
  .txt b,
  .txt small {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .txt small {
    color: var(--text-muted);
  }
  .badge {
    flex: none;
    font-size: 0.8rem;
    max-width: 55%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
