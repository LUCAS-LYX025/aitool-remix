import { test, expect } from 'e2e';

// #175: 右下角悬浮操作——回到顶部 + 深浅色切换（零侵入版）。
// 这里只断言按钮存在与主题切换的可访问名变化；颜色细节由 jsdom 单测与
// 本地 8530 审计覆盖。
test.describe('悬浮操作', () => {
  test('深浅色按钮可切换并保持可访问名同步', async ({ app, screen }) => {
    await app.open();

    const toDark = screen.getByRole('button', '切换到深色模式');
    await expect(toDark).toBeVisible();
    await toDark.tap();
    await expect(screen.getByRole('button', '切换到浅色模式')).toBeVisible();

    await screen.getByRole('button', '切换到浅色模式').tap();
    await expect(screen.getByRole('button', '切换到深色模式')).toBeVisible();
  });
});
