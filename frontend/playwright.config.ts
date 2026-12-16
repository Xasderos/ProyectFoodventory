// E2E: compila el frontend y lo sirve el backend real (BD SQLite temporal, sin contraseña).
// `npm run e2e` (requiere `make setup` y `npx playwright install chromium` una vez).
import { defineConfig, devices } from '@playwright/test';

const PORT = 8765;

export default defineConfig({
  testDir: 'e2e',
  fullyParallel: false,
  workers: 1,
  reporter: 'list',
  use: { baseURL: `http://127.0.0.1:${PORT}`, ...devices['Pixel 7'] },
  webServer: {
    command: `sh e2e/server.sh ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
});
