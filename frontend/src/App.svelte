<!-- Contenedor: comprueba acceso, carga datos y muestra la vista según la URL (#/ o #/compra). -->
<script lang="ts">
  import InventoryView from './lib/components/InventoryView.svelte';
  import Login from './lib/components/Login.svelte';
  import ShoppingView from './lib/components/ShoppingView.svelte';
  import Toast from './lib/components/Toast.svelte';
  import { auth } from './lib/auth.svelte';
  import { inventory } from './lib/inventory.svelte';
  import { shopping } from './lib/shopping.svelte';
  import { ui } from './lib/ui.svelte';

  auth.check();

  // Carga (o recarga tras iniciar sesión) cuando hay acceso.
  $effect(() => {
    if (auth.ready) {
      inventory.load();
      shopping.load();
    }
  });
</script>

{#if !auth.checked}
  <p class="state">Cargando…</p>
{:else if !auth.ready}
  <Login />
{:else if ui.view === 'shopping'}
  <ShoppingView />
{:else}
  <InventoryView />
{/if}

<Toast />
