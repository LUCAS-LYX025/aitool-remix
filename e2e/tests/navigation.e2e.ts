import { test, expect } from 'e2e';

// 静态版有意只保留 11 个栏目：前线快报、测试工程师常用工具集仅 Streamlit 版提供。
const TABS = [
  'AI工具', 'Prompt', 'Skill', 'MCP', 'OpenClaw',
  '软件测试工具', '软件测试学习网站', '场景配方', '选型决策器', '我的工作台', '公告'
];

test.describe('栏目导航', () => {
  test('渲染静态版全部 11 个栏目按钮', async ({ app, screen }) => {
    await app.open();

    for (const tab of TABS) {
      await expect(screen.getByRole('button', tab)).toBeVisible();
    }
  });

  test('切换到 AI工具 显示卡片与计数', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', 'AI工具').tap();

    await expect(screen.getByRole('heading', 'Lucas 常用网站与工具导航')).toBeVisible();
    await expect(screen.getByText('当前栏目：AI工具', { exact: false })).toBeVisible();
    await expect(screen.getByRole('heading', 'ChatGPT')).toBeVisible();
  });

  test('切换到公告展示网站导览并可切换', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('button', '公告').tap();

    await expect(screen.getByText('网站导览', { exact: false })).toBeVisible();
    await screen.getByRole('button', '关于Lucas').tap();
    await expect(screen.getByText('关于Lucas', { exact: false })).toBeVisible();
  });
});
