<!-- Pantalla de contraseña. Solo aparece si el servidor tiene FV_PASSWORD. La sesión dura meses. -->
<script lang="ts">
  import { auth } from '../auth.svelte';

  let password = $state('');
  let error = $state<string | null>(null);
  let busy = $state(false);

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    busy = true;
    error = null;
    try {
      await auth.login(password);
    } catch (err) {
      error = (err as Error).message;
      password = '';
    } finally {
      busy = false;
    }
  }
</script>

<main class="login">
  <form onsubmit={submit}>
    <img src="/icon.svg" alt="" width="64" height="64" />
    <h1>Foodventory</h1>
    <!-- Usuario oculto: ayuda a los gestores de contraseñas a guardar/rellenar la clave. -->
    <input type="text" name="username" autocomplete="username" value="foodventory" hidden />
    <!-- svelte-ignore a11y_autofocus -->
    <input
      type="password"
      name="password"
      bind:value={password}
      placeholder="Contraseña"
      aria-label="Contraseña"
      autocomplete="current-password"
      autofocus
      required
    />
    {#if error}<p class="error" role="alert">{error}</p>{/if}
    <button class="primary" disabled={busy || !password}>{busy ? 'Entrando…' : 'Entrar'}</button>
  </form>
</main>

<style>
  .login {
    min-height: 100dvh;
    display: grid;
    place-items: center;
    padding: var(--sp-4);
  }
  form {
    width: min(340px, 100%);
    display: grid;
    gap: var(--sp-3);
    justify-items: center;
  }
  h1 {
    margin: 0 0 var(--sp-2);
    color: var(--accent);
  }
  button {
    width: 100%;
  }
  .error {
    margin: 0;
    color: var(--danger);
    font-weight: 600;
  }
</style>
