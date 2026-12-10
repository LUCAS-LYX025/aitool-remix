import { test, expect } from 'e2e';

// v1.2.0：方案中心的默认视图就是「场景配方」，侧栏按钮名带箭头（如「场景配方 ›」）。
async function openRecipes(screen: any) {
  await screen.getByRole('tab', '方案中心').tap();
}

test.describe('场景配方库', () => {
  test('展示配方并可搜索', async ({ app, screen }) => {
    await app.open();
    await openRecipes(screen);

    await expect(screen.getByText('结果：', { exact: false }).first()).toBeVisible();
    await expect(screen.getByRole('heading', '场景配方库')).toBeVisible();

    await screen.getByPlaceholder('搜索场景、痛点、标签或工具名').fill('性能');
    await expect(screen.getByRole('heading', '性能压测与容量评估')).toBeVisible();
    await expect(screen.getByRole('heading', '接口自动化测试')).toHaveCount(0);
  });

  test('收藏配方到工作台并持久化', async ({ app, browser, screen }) => {
    await app.open();
    await openRecipes(screen);
    await screen.getByRole('button', '收藏配方本身').first().tap();
    // 切到「我的工作台」视图（按钮名无箭头）
    await screen.getByRole('button', '我的工作台').tap();

    await expect(screen.getByText('已收藏 1 项', { exact: false })).toBeVisible();
    await browser.reload();
    await screen.getByRole('tab', '方案中心').tap();
    await screen.getByRole('button', '我的工作台').tap();
    await expect(screen.getByText('已收藏 1 项', { exact: false })).toBeVisible();
  });
});
