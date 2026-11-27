<script lang="ts">
  import { toast } from '../toast.svelte';

  async function runAction() {
    const action = toast.action;
    toast.hide();
    try {
      await action?.run();
    } catch (e) {
      toast.show(`Error: ${(e as Error).message}`);
    }
  }
</script>

{#if toast.message}
  <div class="toast" role="status" aria-live="polite">
    <span>{toast.message}</span>
    {#if toast.action}<button onclick={runAction}>{toast.action.label}</button>{/if}
  </div>
{/if}

<style>
  .toast {
    position: fixed;
    left: 50%;
    bottom: calc(var(--sp-4) + 72px + env(safe-area-inset-bottom));
    transform: translateX(-50%);
    z-index: 20;
    display: flex;
    align-items: center;
    gap: var(--sp-3);
    max-width: calc(100% - 2 * var(--sp-4));
    padding: var(--sp-3) var(--sp-4);
    border-radius: var(--radius);
    background: var(--toast-bg);
    color: var(--toast-text);
    box-shadow: var(--shadow);
  }
  button {
    background: none;
    border: 0;
    color: var(--toast-action);
    font-weight: 700;
    padding: 0;
  }
</style>
