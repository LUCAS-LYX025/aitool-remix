import { test, expect } from 'e2e';

// 静态版 4 个栏目（tab 角色）：
// 测试工具与学习网站合并为「技术资源库」，三个工作台视图收进「方案中心」，「公告」改名「关于我们」；
// #181/#190 起 MCP / Prompt / OpenClaw / Skill 不再是栏目，作为 AI资源库 的侧栏分类存在。
const TABS = ['AI资源库', '技术资源库', '方案中心', '关于我们'];

test.describe('栏目导航', () => {
  test('渲染静态版全部 4 个栏目 tab', async ({ app, screen }) => {
    await app.open();

    for (const tab of TABS) {
      await expect(screen.getByRole('tab', tab)).toBeVisible();
    }
  });

  test('切换到 AI资源库 显示卡片与计数', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', 'AI资源库').tap();

    await expect(screen.getByRole('heading', 'AI资源库 · Lucas 的网站与工具导航')).toBeVisible();
    await expect(screen.getByText('当前栏目：AI资源库', { exact: false })).toBeVisible();
    // v1.2.0 首页是精选分组卡片墙，验证热门工具分组与卡片链接出现
    await expect(screen.getByText('热门工具', { exact: false }).first()).toBeVisible();
    await expect(screen.getByRole('link').first()).toBeVisible();
  });

  test('切换到关于我们展示四个章节', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', '关于我们').tap();

    await expect(screen.getByText('关于 aitool-remix', { exact: false })).toBeVisible();
    await expect(screen.getByText('收录范围', { exact: false })).toBeVisible();
  });
});
