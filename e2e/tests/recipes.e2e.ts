import { test, expect } from 'e2e';

test.describe('场景配方库', () => {
  test('展示 10 套配方并可搜索', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', '场景配方').tap();

    await expect(screen.getByText('结果：10 / 10', { exact: false })).toBeVisible();
    await expect(screen.getByRole('heading', '接口自动化测试')).toBeVisible();

    await screen.getByPlaceholder('搜索场景、痛点、标签或工具名').fill('性能');
    await expect(screen.getByRole('heading', '性能压测与容量评估')).toBeVisible();
    await expect(screen.getByRole('heading', '接口自动化测试')).toHaveCount(0);
  });

  test('收藏配方到工作台并持久化', async ({ app, browser, screen }) => {
    await app.open();
    await screen.getByRole('button', '场景配方').tap();
    await screen.getByRole('button', '收藏到工作台').first().tap();
    await screen.getByRole('button', '我的工作台').tap();

    await expect(screen.getByText('已收藏 1 项', { exact: false })).toBeVisible();
    await browser.reload();
    await screen.getByRole('button', '我的工作台').tap();
    await expect(screen.getByText('已收藏 1 项', { exact: false })).toBeVisible();
  });
});
