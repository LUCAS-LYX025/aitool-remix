import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

// 被测静态站点的仓库根目录：相对本配置文件推导，避免写死绝对路径（#141）。
// e2e.config.ts 位于 <repo>/e2e/，仓库根即其上一级。
const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const PORT = 8080;
const BASE_URL = `http://127.0.0.1:${PORT}/index.html`;

export default {
  tests: 'tests/**/*.e2e.ts',
  targets: [
    {
      name: 'chromium',
      engine: web(),
      app: {
        url: BASE_URL,
        readyUrl: BASE_URL,
        command: {
          executable: 'python3',
          args: ['-m', 'http.server', String(PORT), '--bind', '127.0.0.1', '--directory', REPO_ROOT],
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
