<!--
  Vista Consumo: lo gastado (− de las tarjetas, voz) y lo tirado (caducado) del periodo elegido.
  Por producto: total, media semanal, semanas con consumo y mini-barras por semana.
  Por semana: tabla de cada semana. Se recarga al entrar.
-->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { onMount } from 'svelte';
  import { catalog } from '../catalog.svelte';
  import { consumption, formatAmount, PERIODS, weekLabel } from '../consumption.svelte';
  import { inventory } from '../inventory.svelte';
  import { shopping } from '../shopping.svelte';
  import NavBar from './NavBar.svelte';

  onMount(() => consumption.load());

  const max = (xs: number[]) => Math.max(...xs, 0) || 1;
  // Se puede añadir al inventario si hay lotes en casa o está en el catálogo.
  const known = (name: string) => inventory.lotsOf({ name }).length > 0 || !!catalog.find(name);
</script>

<header class="top">
  <NavBar />
  <div class="controls">
    <div class="seg" role="group" aria-label="Agrupar">
      <button
        class="chip"
        class:active={consumption.mode === 'product'}
        aria-pressed={consumption.mode === 'product'}
        onclick={() => (consumption.mode = 'product')}>Por producto</button
      >
      <button
        class="chip"
        class:active={consumption.mode === 'week'}
        aria-pressed={consumption.mode === 'week'}
        onclick={() => (consumption.mode = 'week')}>Por semana</button
      >
    </div>
    <select
      aria-label="Periodo"
      value={consumption.weeks}
      onchange={(e) => consumption.setWeeks(Number(e.currentTarget.value))}
    >
      {#each PERIODS as p (p.weeks)}<option value={p.weeks}>{p.label}</option>{/each}
    </select>
  </div>
</header>

<main>
  {#if !consumption.loaded}
    <p class="state">Cargando…</p>
  {:else if consumption.error}
    <div class="state">
      <p>No se pudo cargar: {consumption.error}</p>
      <button onclick={() => consumption.load()}>Reintentar</button>
    </div>
  {:else if !consumption.entries.length}
    <div class="state">
      <p>Aún no hay consumo en este periodo.</p>
      <p>Se apunta solo al gastar con <b>−</b> en el inventario, al dictar «me he comido…» y al
        marcar algo caducado como <b>Tirado</b>.</p>
    </div>
  {:else if consumption.mode === 'product'}
    <ul class="list">
      {#each consumption.byProduct as p (p.key)}
        {@const top = max(p.perWeek)}
        {@const listed = shopping.has(p.name)}
        <li class="row">
          <div class="body">
            <span class="name">{p.name}</span>
            <span class="meta">
              {#if p.used}<span><b>{formatAmount(p.used, p.family)}</b></span>
                <span>≈ {formatAmount(p.avg, p.family)}/sem</span>
                <span>{p.activeWeeks} de {consumption.weeks} sem.</span>{/if}
              {#if p.wasted}<span class="badge red"><Icon name="trash" /> {formatAmount(p.wasted, p.family)} tirado</span
                >{/if}
            </span>
          </div>
          {#if p.used}
            <span class="spark" role="img" aria-label="Gastado por semana">
              {#each p.perWeek as q, i (i)}<i
                  style:--h="{(q / top) * 100}%"
                  class:zero={!q}
                  title="{weekLabel(consumption.weeks - 1 - i)}: {formatAmount(q, p.family)}"
                ></i>{/each}
            </span>
          {/if}
          <button
            class="round cart"
            class:listed
            aria-label={listed ? `${p.name} ya está en la compra` : `Añadir ${p.name} a la compra`}
            title={listed ? 'Ya está en la lista de la compra' : 'Añadir a la lista de la compra'}
            onclick={() => shopping.addProduct(p.name)}><Icon name="cart" /></button
          >
          <button
            class="round"
            aria-label="Añadir {p.name} al inventario (comprado hoy)"
            title="Añadir al inventario (comprado hoy)"
            disabled={!known(p.name)}
            onclick={() => inventory.addByName(p.name)}><Icon name="plus" /></button
          >
        </li>
      {/each}
    </ul>
  {:else}
    {#each consumption.byWeek as w (w.index)}
      <section>
        <h2>{weekLabel(w.index)}</h2>
        <ul class="list">
          {#each w.rows as r (r.key)}
            <li class="row">
              <span class="name">{r.name}</span>
              <span class="qty">
                {#if r.used}{formatAmount(r.used, r.family)}{/if}
                {#if r.wasted}<span class="badge red"><Icon name="trash" /> {formatAmount(r.wasted, r.family)}</span
                  >{/if}
              </span>
            </li>
          {/each}
        </ul>
      </section>
    {/each}
  {/if}
</main>

<style>
  .controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--sp-2);
  }
  .seg {
    flex: 1;
    display: flex;
    gap: var(--sp-2);
  }
  select {
    flex: none;
    width: auto;
  }
  .row {
    display: flex;
    align-items: center;
    gap: var(--sp-3);
    min-height: 48px;
    padding: var(--sp-2) var(--sp-3);
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: var(--radius);
  }
  .body {
    flex: 1;
    min-width: 0;
    display: grid;
    gap: 2px;
  }
  .name {
    flex: 1;
    min-width: 0;
    font-weight: 600;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    gap: 2px 10px;
    font-size: 0.8rem;
    color: var(--text-muted);
  }
  .meta b {
    color: var(--text);
  }
  .qty {
    display: flex;
    gap: var(--sp-2);
    align-items: center;
    font-variant-numeric: tabular-nums;
  }
  .cart.listed {
    color: var(--on-accent);
    background: var(--accent);
    border-color: var(--accent);
  }
  /* Mini-barras: una por semana (la actual a la derecha), una sola serie → color de acento. */
  .spark {
    flex: none;
    display: flex;
    align-items: flex-end;
    gap: 2px;
    width: clamp(48px, 20vw, 160px);
    height: 32px;
  }
  .spark i {
    flex: 1;
    min-width: 2px;
    height: max(var(--h), 2px);
    background: var(--accent);
    border-radius: 2px 2px 0 0;
  }
  .spark i.zero {
    background: var(--chip);
  }
  section + section {
    margin-top: var(--sp-4);
  }
  h2 {
    margin: 0 0 var(--sp-2);
    font-size: 0.9rem;
    color: var(--text-muted);
  }
</style>
