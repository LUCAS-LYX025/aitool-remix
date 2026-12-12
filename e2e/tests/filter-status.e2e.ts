import { test, expect } from 'e2e';

// #205 筛选态常驻提示与引导式空状态（真实 Chromium）
test.describe('筛选态与空状态', () => {
  test('搜索后显示当前筛选标签，清除后消失', async ({ app, screen }) => {
    await app.open();
    await screen.getByPlaceholder('站内工具搜索').first().fill('ChatGPT');
    await expect(screen.getByText('当前筛选', { exact: false }).first()).toBeVisible();
    await expect(screen.getByText('关键词：ChatGPT', { exact: false }).first()).toBeVisible();

    await screen.getByRole('button', '清除筛选').first().tap();
    await expect(screen.getByText('当前筛选', { exact: false }).first()).toHaveCount(0);
  });

  test('无结果时给出可操作的空状态提示', async ({ app, screen }) => {
    await app.open();
    await screen.getByPlaceholder('站内工具搜索').first().fill('zzzz不存在的关键词xyzzy');
    await expect(screen.getByText('更短的关键词', { exact: false }).first()).toBeVisible();
    await expect(screen.getByRole('button', '清除筛选条件，看全部', { exact: false }).first()).toBeVisible();
  });
});
