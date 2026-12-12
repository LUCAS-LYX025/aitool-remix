import { test, expect } from 'e2e';

async function openView(screen: any, label: string) {
  await screen.getByRole('tab', '方案中心').tap();
  await screen.getByRole('button', label).first().tap();
}

// #203 每日发现 + 学习路径（真实 Chromium）
test.describe('每日发现与学习路径', () => {
  test('每日发现按日期渲染可收藏的卡片', async ({ app, screen }) => {
    await app.open();
    await openView(screen, '每日发现');
    await expect(screen.getByText('每日发现', { exact: false }).first()).toBeVisible();
    await expect(screen.getByRole('button', '收藏', { exact: false }).first()).toBeVisible();
  });

  test('学习路径渲染路线节点', async ({ app, screen }) => {
    await app.open();
    await openView(screen, '学习路径');
    await expect(screen.getByText('学习路径', { exact: false }).first()).toBeVisible();
    await expect(screen.getByText('收藏此路径', { exact: false }).first()).toBeVisible();
  });
});
