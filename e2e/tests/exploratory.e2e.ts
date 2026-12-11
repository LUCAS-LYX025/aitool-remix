import { test, expect } from 'e2e';

// 测试专家探索性用例：e2e 盲区（响应式 / 键盘 / 持久化边界）
test.describe('探索性：响应式与可访问性', () => {
  test('320px 移动端首屏可见工具卡片（非筛选栏占满）', async ({ app, browser, screen }) => {
    await browser.setViewport({ width: 320, height: 720 });
    await app.open();

    // 移动端首屏应能看到至少一张卡片链接，而不是被筛选栏完全挤走
    await expect(screen.getByRole('link').first()).toBeVisible();
  });

  test('移动端 nav tab 仍可点击切换', async ({ app, browser, screen }) => {
    await browser.setViewport({ width: 375, height: 812 });
    await app.open();
    await screen.getByRole('tab', '方案中心').tap();
    await expect(screen.getByRole('heading', '场景配方库')).toBeVisible();
  });

  test('键盘 Tab 可达栏目并 Enter 切换', async ({ app, browser, screen }) => {
    await app.open();
    // 用键盘聚焦第一个 tab 并按回车
    await screen.getByRole('tab', 'AI资源库').focus();
    await browser.keyboard.press('Enter');
    await expect(screen.getByText('当前栏目：AI资源库', { exact: false })).toBeVisible();
  });

  test('skip link 键盘可达', async ({ app, screen }) => {
    await app.open();
    const skip = screen.getByRole('link', '跳转到主内容');
    await expect(skip).toBeVisible();
  });
});

test.describe('探索性：持久化边界', () => {
  test('收藏后刷新再切视图仍保留', async ({ app, browser, screen }) => {
    await app.open();
    await screen.getByRole('tab', '方案中心').tap();
    await screen.getByRole('button', '我的工作台').tap();
    await screen.getByPlaceholder('输入工具名或关键词').fill('DeepSeek');
    await screen.getByRole('button', '加入收藏').tap();
    await browser.reload();
    await screen.getByRole('tab', '方案中心').tap();
    await screen.getByRole('button', '我的工作台').tap();
    await expect(screen.getByText('已收藏 1 项', { exact: false })).toBeVisible();
  });

  test('空收藏态显示计数 0', async ({ app, browser, screen }) => {
    await app.open();
    await screen.getByRole('tab', '方案中心').tap();
    await screen.getByRole('button', '我的工作台').tap();
    await expect(screen.getByText('已收藏 0 项', { exact: false })).toBeVisible();
  });
});
