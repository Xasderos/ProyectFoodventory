<!-- Navegación principal (enlaces hash → el botón "atrás" funciona). Va dentro del .top de cada vista. -->
<script lang="ts">
  import { auth } from '../auth.svelte';
  import { shopping } from '../shopping.svelte';
  import { ui } from '../ui.svelte';
</script>

<div class="bar">
  <img src="/icon.svg" alt="" width="28" height="28" />
  <nav aria-label="Secciones">
    <a href="#/" aria-current={ui.view === 'inventory' ? 'page' : undefined}>Inventario</a>
    <a href="#/compra" aria-current={ui.view === 'shopping' ? 'page' : undefined}>
      Compra
      {#if shopping.entries.length}<span class="pill">{shopping.entries.length}</span>{/if}
    </a>
  </nav>
  {#if auth.required}
    <button class="logout" aria-label="Cerrar sesión" onclick={() => auth.logout()}>Salir</button>
  {/if}
</div>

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
