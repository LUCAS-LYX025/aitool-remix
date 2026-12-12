import { test, expect } from 'e2e';

async function openDecision(screen: any) {
  await screen.getByRole('tab', '方案中心').tap();
  await screen.getByRole('button', '选型决策器').first().tap();
}

// #204 决策方案命名与对比回放（真实 Chromium）
test.describe('决策方案对比回放', () => {
  test('命名输入框存在，保存两份方案后出现回放表', async ({ app, screen }) => {
    await app.open();
    await openDecision(screen);

    await expect(screen.getByLabel('给这份方案起个名字', { exact: false }).first()).toBeVisible();

    // 保存第一份
    await screen.getByPlaceholder('例如：接口自动化测试').first().fill('接口自动化测试');
    await screen.getByLabel('给这份方案起个名字', { exact: false }).first().fill('优先开源');
    await screen.getByRole('button', '保存决策记录', { exact: false }).first().tap();

    // 保存第二份
    await screen.getByLabel('给这份方案起个名字', { exact: false }).first().fill('优先免费');
    await screen.getByRole('button', '保存决策记录', { exact: false }).first().tap();

    await expect(screen.getByText('方案回放对比', { exact: false }).first()).toBeVisible();
    await expect(screen.getByText('优先开源', { exact: false }).first()).toBeVisible();
    await expect(screen.getByText('优先免费', { exact: false }).first()).toBeVisible();
  });
});
