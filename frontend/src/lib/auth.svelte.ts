// Estado de acceso. Si el servidor no tiene contraseña (FV_PASSWORD), `required` = false.
import { api, setUnauthorizedHandler } from './api';

class Auth {
  checked = $state(false); // ya se consultó /auth/status
  required = $state(false);
  authenticated = $state(false);

  /** true cuando se puede usar la app (sin contraseña o con sesión válida). */
  get ready() {
    return this.checked && (!this.required || this.authenticated);
  }

  async check() {
    try {
      const s = await api.authStatus();
      this.required = s.required;
      this.authenticated = s.authenticated;
    } catch {
      // Servidor caído: dejamos pasar y las vistas mostrarán el error de conexión.
      this.required = false;
    }
    this.checked = true;
  }

  async login(password: string) {
    await api.login(password); // lanza ApiError(401) si es incorrecta
    this.authenticated = true;
  }

  async logout() {
    await api.logout();
    this.authenticated = false;
  }
}

export const auth = new Auth();

// Una petición con 401 (p.ej. sesión caducada) devuelve a la pantalla de login.
setUnauthorizedHandler(() => {
  auth.required = true;
  auth.authenticated = false;
});
