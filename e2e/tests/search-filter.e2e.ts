import { test, expect } from 'e2e';

// v1.2.0：搜索框是 role=textbox，placeholder 随引擎动态变化；默认「常用/站内」。
// 用 role=textbox 稳定定位。
async function search(screen: any, kw: string) {
  await screen.getByRole('textbox', '搜索名称、描述或标签').first().fill(kw);
}

test.describe('搜索与筛选', () => {
  test('按工具名搜索 ChatGPT', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', 'AI资源库').tap();
    await search(screen, 'ChatGPT');

    await expect(screen.getByRole('link', '打开 ChatGPT').first()).toBeVisible();
  });

  test('按别名 Anthropic Claude 搜到 Claude', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', 'AI资源库').tap();
    await search(screen, 'Anthropic Claude');

    await expect(screen.getByRole('link', '打开 Claude').first()).toBeVisible();
  });

  test('无匹配关键词显示空态', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', 'AI资源库').tap();
    await search(screen, 'zzz-no-such-tool-xyz');

    await expect(screen.getByText('没有匹配项', { exact: false })).toBeVisible();
  });

  test('清除搜索按钮恢复全部结果', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', 'AI资源库').tap();
    await search(screen, 'ChatGPT');
    await expect(screen.getByRole('link', '打开 ChatGPT').first()).toBeVisible();

    await screen.getByRole('button', '清除搜索').tap();

    const input = screen.getByRole('textbox', '搜索名称、描述或标签').first();
    await expect(input).toHaveValue('');
    await expect(screen.getByRole('link', '打开 ChatGPT')).toBeVisible();
  });

  test('切换栏目保留搜索词（v1.2.0 新行为 #93）', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', 'AI资源库').tap();
    await search(screen, 'ChatGPT');
    // #181/#190: MCP / Skill 已并入 AI资源库，切栏目用技术资源库验证搜索词保留
    await screen.getByRole('tab', '技术资源库').tap();

    // v1.2.0 起切栏不再清空搜索词
    await expect(screen.getByRole('textbox', '搜索名称、描述或标签').first()).toHaveValue('ChatGPT');
  });
});
