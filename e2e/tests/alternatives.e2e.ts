import { test, expect } from 'e2e';

async function openAlternatives(screen: any) {
  await screen.getByRole('tab', '方案中心').tap();
  await screen.getByRole('button', '平替雷达').tap();
}

test.describe('平替雷达', () => {
  test('渲染平替卡片、替代品与收藏入口', async ({ app, screen }) => {
    await app.open();
    await openAlternatives(screen);

    await expect(screen.getByText('平替雷达', { exact: false }).first()).toBeVisible();
    await expect(screen.getByText('ChatGPT', { exact: false }).first()).toBeVisible();
    await expect(screen.getByRole('button', '收藏这组平替').first()).toBeVisible();
  });

  test('关键词过滤只留命中的平替组', async ({ app, screen }) => {
    await app.open();
    await openAlternatives(screen);
    await screen.getByPlaceholder('搜工具名 / 场景，例如 ChatGPT、图像、编程').fill('ChatGPT');
    await expect(screen.getByText('匹配 1 /', { exact: false })).toBeVisible();
  });

  test('场景分类过滤只留 AI图像 组', async ({ app, screen }) => {
    await app.open();
    await openAlternatives(screen);
    await screen.getByRole('button', 'AI图像').tap();
    await expect(screen.getByText('Midjourney', { exact: false }).first()).toBeVisible();
    await expect(screen.getByText('匹配 1 /', { exact: false })).toBeVisible();
  });
});
