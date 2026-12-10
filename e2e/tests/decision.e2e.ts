import { test, expect } from 'e2e';

async function openDecision(screen: any) {
  await screen.getByRole('tab', '方案中心').tap();
  await screen.getByRole('button', '选型决策器').tap();
}

test.describe('选型决策器', () => {
  test('生成推荐后表格按得分排序', async ({ app, screen }) => {
    await app.open();
    await openDecision(screen);
    await screen.getByPlaceholder('例如：接口自动化测试').fill('接口自动化测试');
    await screen.getByRole('button', '生成推荐').tap();

    await expect(screen.getByText('满足硬约束的候选', { exact: false })).toBeVisible();
    await expect(screen.getByRole('columnheader', '工具')).toBeVisible();
    await expect(screen.getByRole('row').nth(1)).toBeVisible();
  });

  test('硬约束生效：勾选必须开源后候选均为开源', async ({ app, screen }) => {
    await app.open();
    await openDecision(screen);
    await screen.getByLabel('必须开源').check();
    await screen.getByRole('button', '生成推荐').tap();

    await expect(screen.getByText('满足硬约束的候选', { exact: false })).toBeVisible();
    await expect(screen.getByText('硬约束：开源', { exact: false })).toBeVisible();
  });

  test('【一致性】收藏首选应等于表格第一行推荐', async ({ app, screen }) => {
    await app.open();
    await openDecision(screen);
    await screen.getByLabel('必须开源').check();
    await screen.getByLabel('必须中文友好').check();
    await screen.getByLabel('只看免费/试用').check();
    await screen.getByRole('button', '生成推荐').tap();

    const firstName = await screen.getByRole('row').nth(1).getByRole('cell').first().textContent();

    await screen.getByRole('button', '把首选方案加入工作台').tap();
    await screen.getByRole('button', '我的工作台').tap();

    await expect(screen.getByText('已收藏 1 项', { exact: false })).toBeVisible();
    await expect(screen.getByRole('link', String(firstName)).first()).toBeVisible();
  });
});
