import { test, expect } from 'e2e';

async function openWorkbench(screen: any) {
  await screen.getByRole('tab', '方案中心').tap();
  await screen.getByRole('button', '我的工作台').tap();
}

test.describe('我的工作台', () => {
  test('全站搜索并收藏条目', async ({ app, screen }) => {
    await app.open();
    await openWorkbench(screen);
    await screen.getByPlaceholder('输入工具名或关键词').fill('DeepSeek');
    await expect(screen.getByRole('combobox', '选择条目')).toHaveValue('aiTools · DeepSeek');
    await screen.getByRole('button', '加入收藏').tap();

    await expect(screen.getByText('已收藏 1 项', { exact: false })).toBeVisible();
    await expect(screen.getByRole('link', 'DeepSeek')).toBeVisible();
  });

  test('移除收藏后计数归零', async ({ app, screen }) => {
    await app.open();
    await openWorkbench(screen);
    await screen.getByPlaceholder('输入工具名或关键词').fill('DeepSeek');
    await screen.getByRole('button', '加入收藏').tap();
    await screen.getByRole('button', '移除').tap();

    await expect(screen.getByText('已收藏 0 项', { exact: false })).toBeVisible();
  });

  test('添加自定义标签后展示', async ({ app, screen }) => {
    await app.open();
    await openWorkbench(screen);
    await screen.getByPlaceholder('例如：本季度选型').fill('本季度选型');
    await screen.getByRole('button', '添加标签').tap();

    await expect(screen.getByText('可选标签：本季度选型', { exact: false })).toBeVisible();
  });
});
