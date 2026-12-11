import { test, expect } from 'e2e';

test.describe('静态版冒烟', () => {
  test('首页渲染标题与栏目 tab', async ({ app, screen }) => {
    await app.open();

    await expect(screen.getByRole('heading', 'AI资源库 · Lucas 的网站与工具导航')).toBeVisible();
    // v1.2.0 改版：栏目从 button 改为 role=tab，现收敛为 4 个静态栏目
    await expect(screen.getByRole('tab', 'AI资源库')).toBeVisible();
    await expect(screen.getByRole('tab', '方案中心')).toBeVisible();
    await expect(screen.getByRole('tab', '关于我们')).toBeVisible();
  });
});
