import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// e2e/ 的父目录就是仓库根，避免把沙箱/本机绝对路径写进配置。
// 特殊目录布局可用 AITOOL_REMIX_ROOT 覆盖。
const E2E_DIR = path.dirname(fileURLToPath(import.meta.url));
const APP_ROOT = process.env.AITOOL_REMIX_ROOT || path.resolve(E2E_DIR, '..');

export default {
  tests: 'tests/**/*.e2e.ts',
  targets: [
    {
      name: 'chromium',
      engine: web(),
      app: {
        url: 'http://127.0.0.1:8080/index.html',
        readyUrl: 'http://127.0.0.1:8080/index.html',
        command: {
          executable: 'python3',
          args: ['-m', 'http.server', '8080', '--bind', '127.0.0.1', '--directory', APP_ROOT],
          startupTimeout: 60_000,
          log: '.e2e/logs/app.log',
        },
      },
    },
  ],
  workers: 1,
  retries: 0,
  timeout: 60_000,
  assertionTimeout: 10_000,
  actionTimeout: 10_000,
} satisfies E2EConfig;
