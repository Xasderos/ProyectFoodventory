<!-- Navegación principal (enlaces hash → el botón "atrás" funciona). Va dentro del .top de cada vista. -->
<script lang="ts">
  import { alerts } from '../alerts.svelte';
  import { auth } from '../auth.svelte';
  import { shopping } from '../shopping.svelte';
  import { ui } from '../ui.svelte';
  import AlertsDialog from './AlertsDialog.svelte';

  let alertsDialog: AlertsDialog;
  const n = $derived(alerts.list.length);
</script>

<div class="bar">
  <img src="/icon.svg" alt="" width="28" height="28" />
  <nav aria-label="Secciones">
    <a href="#/" aria-current={ui.view === 'inventory' ? 'page' : undefined}>Inventario</a>
    <a href="#/compra" aria-current={ui.view === 'shopping' ? 'page' : undefined}>
      Compra
      {#if shopping.entries.length}<span class="pill">{shopping.entries.length}</span>{/if}
    </a>
    <a href="#/productos" aria-current={ui.view === 'products' ? 'page' : undefined}>Productos</a>
  </nav>
  <button
    class="bell lvl-{alerts.top}"
    aria-label={n ? `${n} avisos` : 'Sin avisos'}
    title="Avisos"
    onclick={() => alertsDialog.open()}
  >
    <span aria-hidden="true">🔔</span>
    {#if n}<span class="pill">{n}</span>{/if}
  </button>
  {#if auth.required}
    <button class="logout" aria-label="Cerrar sesión" onclick={() => auth.logout()}>Salir</button>
  {/if}
</div>

<AlertsDialog bind:this={alertsDialog} />

<style>
  .bar {
    display: flex;
    align-items: center;
    gap: var(--sp-3);
  }
  nav {
    flex: 1;
    display: flex;
    gap: var(--sp-4);
  }
  a {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 0;
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--text-muted);
    text-decoration: none;
    border-bottom: 3px solid transparent;
  }
  a[aria-current='page'] {
    color: var(--accent);
    border-bottom-color: var(--accent);
  }
  /* Móvil estrecho: tres secciones + logo + salir caben en 360px */
  @media (max-width: 420px) {
    .bar {
      gap: var(--sp-2);
    }
    nav {
      gap: var(--sp-3);
    }
    a {
      font-size: 1rem;
    }
    img {
      display: none; /* deja sitio a la campana */
    }
  }
  .bell {
    position: relative;
    flex: none;
    width: 40px;
    height: 40px;
    border: 0;
    border-radius: 50%;
    background: none;
    font-size: 1.2rem;
  }
  .bell .pill {
    position: absolute;
    top: -2px;
    right: -6px;
  }
  /* Color de la cifra = aviso más grave */
  .bell.lvl-expired .pill,
  .bell.lvl-red .pill {
    background: var(--exp-red);
    color: var(--surface);
  }
  .bell.lvl-expired .pill {
    animation: pulse 1.6s ease-in-out infinite;
  }
  .bell.lvl-orange .pill {
    background: var(--exp-orange);
    color: var(--surface);
  }
  .bell.lvl-yellow .pill {
    background: var(--exp-yellow-bg);
    color: var(--exp-yellow);
  }
  .bell.lvl-empty .pill,
  .bell.lvl-low .pill {
    background: var(--info);
    color: var(--surface);
  }
  .logout {
    border: 0;
    background: none;
    color: var(--text-muted);
    font-size: 0.85rem;
    padding: var(--sp-2);
  }
  .pill {
    min-width: 22px;
    padding: 0 6px;
    border-radius: 999px;
    background: var(--accent);
    color: var(--on-accent);
    font-size: 0.8rem;
    line-height: 22px;
    text-align: center;
  }
</style>
