<!-- Contenedor: comprueba acceso, carga datos y muestra la vista según la URL
     (#/, #/compra, #/recetas, #/consumo, #/productos). -->
<script lang="ts">
  import ConsumptionView from './lib/components/ConsumptionView.svelte';
  import InventoryView from './lib/components/InventoryView.svelte';
  import Login from './lib/components/Login.svelte';
  import ProductsView from './lib/components/ProductsView.svelte';
  import RecipesView from './lib/components/RecipesView.svelte';
  import ShoppingView from './lib/components/ShoppingView.svelte';
  import Toast from './lib/components/Toast.svelte';
  import { auth } from './lib/auth.svelte';
  import { catalog } from './lib/catalog.svelte';
  import { inventory } from './lib/inventory.svelte';
  import { shopping } from './lib/shopping.svelte';
  import { ui } from './lib/ui.svelte';

  auth.check();

  // Carga (o recarga tras iniciar sesión) cuando hay acceso.
  $effect(() => {
    if (auth.ready) {
      inventory.load();
      shopping.load();
      catalog.load();
    }
  });

  // Al volver a la app (pestaña/PWA en segundo plano): datos frescos tras un rato (otros
  // dispositivos; lo caducado desde la última carga pasa a «Caducado»).
  function onVisible() {
    if (document.visibilityState === 'visible' && auth.ready && inventory.refreshIfStale())
      shopping.load();
  }
</script>

<svelte:document onvisibilitychange={onVisible} />

{#if !auth.checked}
  <p class="state">Cargando…</p>
{:else if !auth.ready}
  <Login />
{:else if ui.view === 'shopping'}
  <ShoppingView />
{:else if ui.view === 'recipes'}
  <RecipesView />
{:else if ui.view === 'consumption'}
  <ConsumptionView />
{:else if ui.view === 'products'}
  <ProductsView />
{:else}
  <InventoryView />
{/if}

<Toast />
