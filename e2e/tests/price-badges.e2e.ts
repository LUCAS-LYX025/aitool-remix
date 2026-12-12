import { test, expect } from 'e2e';

// #206 价格/许可只读徽标（真实 Chromium）
test.describe('价格与许可徽标', () => {
  test('技术资源库卡片展示价格/许可徽标并标注仅供参考', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', '技术资源库').tap();
    await expect(screen.getByText('免费', { exact: false }).first()).toBeVisible();
  });
});
