import { test, expect } from 'e2e';

test.describe('搜索与筛选', () => {
  test('按工具名搜索 ChatGPT', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', 'AI工具').tap();
    await screen.getByPlaceholder('搜索名称、描述或标签').fill('ChatGPT');

    await expect(screen.getByRole('heading', 'ChatGPT').first()).toBeVisible();
  });

  test('按别名 Anthropic Claude 搜到 Claude', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', 'AI工具').tap();
    await screen.getByPlaceholder('搜索名称、描述或标签').fill('Anthropic Claude');

    await expect(screen.getByRole('heading', 'Claude').first()).toBeVisible();
  });

  test('无匹配关键词显示空态', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', 'AI工具').tap();
    await screen.getByPlaceholder('搜索名称、描述或标签').fill('zzz-no-such-tool-xyz');

    await expect(screen.getByText('没有匹配项', { exact: false })).toBeVisible();
  });

  test('清除搜索按钮恢复全部结果', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', 'AI工具').tap();
    await screen.getByPlaceholder('搜索名称、描述或标签').fill('ChatGPT');

    await screen.getByRole('button', '清除搜索').tap();

    await expect(screen.getByPlaceholder('搜索名称、描述或标签')).toHaveValue('');
    await expect(screen.getByRole('heading', 'ChatGPT')).toBeVisible();
  });

  test('切换栏目清空搜索词', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', 'AI工具').tap();
    await screen.getByPlaceholder('搜索名称、描述或标签').fill('ChatGPT');
    await screen.getByRole('button', 'MCP').tap();

    await expect(screen.getByPlaceholder('搜索名称、描述或标签')).toHaveValue('');
  });
});
