<!-- Icono SVG de línea (ver lib/icons.ts). Hereda color y tamaño del texto; decorativo salvo `label`. -->
<script lang="ts">
  import { ICONS, type IconName } from '../icons';

  let {
    name,
    size = '1.15em',
    filled = false,
    label,
  }: { name: IconName; size?: string; filled?: boolean; label?: string } = $props();
</script>

<svg
  class="icon-svg"
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill={filled ? 'currentColor' : 'none'}
  stroke="currentColor"
  stroke-width="2"
  stroke-linecap="round"
  stroke-linejoin="round"
  role={label ? 'img' : undefined}
  aria-label={label}
  aria-hidden={label ? undefined : 'true'}>{@html ICONS[name]}</svg
>

<style>
  .icon-svg {
    flex: none;
    display: inline-block;
    vertical-align: -0.18em;
  }
</style>
