import { test, expect } from 'e2e';

async function openRecipes(screen: any) {
  await screen.getByRole('tab', '方案中心').tap();
  // 场景配方是方案中心默认视图；显式点一次以稳定定位。
  await screen.getByRole('button', '场景配方', { exact: false }).first().tap();
}

// #202 场景配方：角色筛选与验收清单进度（真实 Chromium）
test.describe('场景配方执行进度', () => {
  test('渲染角色筛选与验收清单勾选框', async ({ app, screen }) => {
    await app.open();
    await openRecipes(screen);

    // 角色 chip 的可访问名含计数（如「测试工程师 10」），用模糊匹配。
    await expect(screen.getByRole('button', '测试工程师', { exact: false }).first()).toBeVisible();
    await expect(screen.getByRole('checkbox').first()).toBeVisible();
    await expect(screen.getByText('验收清单', { exact: false }).first()).toBeVisible();
  });

  test('勾选验收项后显示进度并出现筛选态', async ({ app, screen }) => {
    await app.open();
    await openRecipes(screen);

    await screen.getByRole('checkbox').first().tap();
    await expect(screen.getByText('已完成', { exact: false }).first()).toBeVisible();

    // 点角色 chip 后出现筛选态提示
    await screen.getByRole('button', '产品经理', { exact: false }).first().tap();
    await expect(screen.getByText('当前筛选', { exact: false }).first()).toBeVisible();
  });
});
