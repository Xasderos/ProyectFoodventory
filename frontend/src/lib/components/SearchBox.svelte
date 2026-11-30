<!-- Buscador común: X dentro del cuadro para vaciarlo (y vuelve el foco) · botón opcional para
     restablecer búsqueda y filtros (solo visible si `onreset` y hay algo que restablecer). -->
<script lang="ts">
  import Icon from './Icon.svelte';

  let {
    value = $bindable(''),
    placeholder = 'Buscar…',
    label,
    id,
    resettable = false,
    onreset,
  }: {
    value: string;
    placeholder?: string;
    label: string;
    id?: string;
    resettable?: boolean;
    onreset?: () => void;
  } = $props();

  let input: HTMLInputElement;

  function clear() {
    value = '';
    input.focus();
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === 'Escape' && value) {
      e.preventDefault();
      value = '';
    }
  }
</script>

<div class="searchbox">
  <div class="field">
    <input
      bind:this={input}
      {id}
      type="search"
      {placeholder}
      bind:value
      autocomplete="off"
      aria-label={label}
      onkeydown={onKey}
    />
    {#if value}
      <button type="button" class="clear" aria-label="Borrar búsqueda" title="Borrar búsqueda" onclick={clear}
        ><Icon name="x" /></button
      >
    {/if}
  </div>
  {#if onreset && (resettable || value)}
    <button
      type="button"
      class="icon reset"
      aria-label="Restablecer búsqueda y filtros"
      title="Restablecer búsqueda y filtros"
      onclick={onreset}><Icon name="reset" /></button
    >
  {/if}
</div>

<style>
  .searchbox {
    display: flex;
    gap: var(--sp-2);
    align-items: center;
    flex: 1;
    min-width: 0;
  }
  .field {
    position: relative;
    flex: 1;
    min-width: 0;
  }
  input {
    padding-right: 44px;
  }
  /* La X propia sustituye a la nativa (Chrome/Safari) */
  input::-webkit-search-cancel-button {
    -webkit-appearance: none;
    appearance: none;
  }
  .clear {
    position: absolute;
    top: 50%;
    right: 2px;
    transform: translateY(-50%);
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    border: 0;
    border-radius: 50%;
    background: none;
    color: var(--text-muted);
  }
  .reset {
    flex: none;
    display: grid;
    place-items: center;
  }
</style>
