<!-- Selector de ubicación segmentado (radios accesibles). Uso: <LocationPicker bind:value /> o
  value + onchange (filas derivadas que no se pueden enlazar). -->
<script lang="ts">
  import Icon from './Icon.svelte';
  import { LOCATIONS } from '../labels';
  import type { Location } from '../types';

  let {
    value = $bindable(),
    onchange,
  }: { value: Location; onchange?: (l: Location) => void } = $props();
  const name = `loc-${Math.random().toString(36).slice(2, 8)}`; // grupo único por instancia
</script>

<fieldset>
  <legend>Ubicación</legend>
  <div class="segmented">
    {#each LOCATIONS as l (l.value)}
      <label class:active={value === l.value}>
        <input
          type="radio"
          {name}
          value={l.value}
          bind:group={value}
          onchange={() => onchange?.(l.value)}
        />
        <Icon name={l.icon} /> {l.label}
      </label>
    {/each}
  </div>
</fieldset>

<style>
  .segmented {
    display: flex;
    gap: 4px;
    background: var(--chip);
    padding: 4px;
    border-radius: var(--radius);
  }
  .segmented label {
    position: relative; /* contiene el radio oculto: si no, al enfocarlo se hace scroll hasta él */
    flex: 1;
    flex-direction: row;
    justify-content: center;
    padding: var(--sp-2) 4px;
    border-radius: calc(var(--radius) - 4px);
    color: var(--text);
    cursor: pointer;
    white-space: nowrap;
    font-size: 0.85rem;
  }
  @media (max-width: 480px) {
    .segmented label {
      flex-direction: column;
      align-items: center;
      gap: 0;
      font-size: 0.75rem;
    }
  }
  .segmented label.active {
    background: var(--surface);
    box-shadow: 0 1px 3px rgb(0 0 0 / 0.15);
  }
  .segmented input {
    position: absolute;
    inset: 0;
    margin: 0;
    opacity: 0;
    pointer-events: none;
  }
  .segmented label:has(input:focus-visible) {
    outline: 2px solid var(--accent);
  }
</style>
