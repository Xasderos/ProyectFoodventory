// Aviso breve en pantalla, con acción opcional (p.ej. "Deshacer"). Uno a la vez.
type Action = { label: string; run: () => unknown };

class Toast {
  message = $state<string | null>(null);
  action = $state<Action | null>(null);
  private timer: ReturnType<typeof setTimeout> | undefined;

  show(message: string, action: Action | null = null, ms = 5000) {
    clearTimeout(this.timer);
    this.message = message;
    this.action = action;
    this.timer = setTimeout(() => this.hide(), ms);
  }

  hide() {
    clearTimeout(this.timer);
    this.message = null;
    this.action = null;
  }
}

export const toast = new Toast();
