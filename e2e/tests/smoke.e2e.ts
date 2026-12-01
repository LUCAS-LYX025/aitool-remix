import { test, expect } from 'e2e';

test.describe('静态版冒烟', () => {
  test('首页渲染标题与栏目按钮', async ({ app, screen }) => {
    await app.open();

    await expect(screen.getByRole('heading', 'Lucas 常用网站与工具导航')).toBeVisible();
    await expect(screen.getByRole('button', 'AI工具')).toBeVisible();
    await expect(screen.getByRole('button', '场景配方')).toBeVisible();
  });
});
