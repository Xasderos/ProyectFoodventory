<!-- Navegación principal (enlaces hash → el botón "atrás" funciona). Va dentro del .top de cada vista. -->
<script lang="ts">
  import Icon from './Icon.svelte';
  import type { IconName } from '../icons';
  import { alerts } from '../alerts.svelte';
  import { auth } from '../auth.svelte';
  import { shopping } from '../shopping.svelte';
  import { ui, type View } from '../ui.svelte';
  import AlertsDialog from './AlertsDialog.svelte';

  let alertsDialog: AlertsDialog;

  const SECTIONS: { view: View; href: string; icon: IconName; label: string }[] = [
    { view: 'inventory', href: '#/', icon: 'basket', label: 'Inventario' },
    { view: 'shopping', href: '#/compra', icon: 'cart', label: 'Compra' },
    { view: 'recipes', href: '#/recetas', icon: 'pot', label: 'Recetas' },
    { view: 'consumption', href: '#/consumo', icon: 'chart', label: 'Consumo' },
    { view: 'products', href: '#/productos', icon: 'tag', label: 'Productos' },
  ];
  const n = $derived(alerts.list.length);
</script>

<div class="bar">
  <img src="/icon.svg" alt="" width="28" height="28" />
  <nav aria-label="Secciones">
    {#each SECTIONS as sec (sec.view)}
      <a href={sec.href} aria-current={ui.view === sec.view ? 'page' : undefined}>
        <span class="ico"><Icon name={sec.icon} /></span>
        <span class="lbl">{sec.label}</span>
        {#if sec.view === 'shopping' && shopping.entries.length}<span class="pill"
            >{shopping.entries.length}</span
          >{/if}
      </a>
    {/each}
  </nav>
  <button
    class="bell lvl-{alerts.top}"
    aria-label={n ? `${n} avisos` : 'Sin avisos'}
    title="Avisos"
    onclick={() => alertsDialog.open()}
  >
    <Icon name="bell" size="22px" />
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
    min-width: 0;
  }
  a {
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 0;
    font-size: 1.05rem;
    font-weight: 700;
    color: var(--text-muted);
    text-decoration: none;
    border-bottom: 3px solid transparent;
  }
  a[aria-current='page'] {
    color: var(--accent);
    border-bottom-color: var(--accent);
  }
  .ico {
    font-size: 1rem;
  }
  /* Escritorio estrecho: solo etiqueta */
  @media (max-width: 760px) {
    nav {
      gap: var(--sp-3);
    }
    .ico {
      display: none;
    }
  }
  /* Móvil: cinco secciones repartidas, icono arriba y etiqueta pequeña debajo */
  @media (max-width: 560px) {
    .bar {
      gap: var(--sp-1);
    }
    img {
      display: none; /* deja sitio a la campana */
    }
    nav {
      justify-content: space-between;
      gap: 0;
    }
    a {
      flex: 1;
      flex-direction: column;
      gap: 0;
      min-height: 44px;
      padding: 2px 0;
      font-size: 0.68rem;
      font-weight: 600;
      border-bottom-width: 2px;
    }
    .ico {
      display: block;
      font-size: 1.2rem;
      line-height: 1.3;
    }
    a .pill {
      position: absolute;
      top: -2px;
      left: calc(50% + 6px);
      min-width: 18px;
      line-height: 18px;
      font-size: 0.7rem;
      padding: 0 4px;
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
  .bell.lvl-opened .pill,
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
