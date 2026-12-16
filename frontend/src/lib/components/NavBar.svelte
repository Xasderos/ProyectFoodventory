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
    gap: var(--sp-2);
    padding: var(--sp-2) 0;
    font-size: 1.05rem;
    font-weight: 500;
    color: var(--text-muted);
    text-decoration: none;
    border-bottom: 2px solid transparent;
    transition: color 0.15s var(--ease);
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
      font-size: 0.75rem;
      font-weight: 500;
    }
    .ico {
      display: block;
      font-size: 1.2rem;
      line-height: 1.3;
    }
    a .pill {
      position: absolute;
      top: 0;
      left: calc(50% + var(--sp-2));
      min-width: 18px;
      line-height: 18px;
      font-size: 0.75rem;
      padding: 0 var(--sp-1);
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
    right: -4px;
  }
  /* Color de la cifra = aviso más grave */
  .bell.lvl-expired .pill,
  .bell.lvl-opened .pill,
  .bell.lvl-red .pill {
    background: var(--exp-red);
    color: var(--surface);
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
    min-width: 20px;
    padding: 0 var(--sp-1);
    border-radius: 999px;
    background: var(--chip);
    color: var(--text);
    font-size: 0.75rem;
    font-weight: 500;
    line-height: 20px;
    text-align: center;
    font-variant-numeric: tabular-nums;
  }
</style>
