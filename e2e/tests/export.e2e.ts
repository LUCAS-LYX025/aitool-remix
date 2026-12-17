import { test, expect } from 'e2e';
import { readFile } from 'node:fs/promises';

async function openCompare(screen: any) {
  await screen.getByRole('tab', '技术资源库').tap();
  await expect(screen.getByText('资源对比', { exact: false }).first()).toBeVisible();
}

test.describe('对比表导出与数据新鲜度', () => {
  test('选满 2 项后导出 Markdown，内容含 GFM 表格与来源脚注', async ({ app, browser, screen }) => {
    await app.open();
    await openCompare(screen);

    const opts = browser.locator('[data-compare-option]');
    await opts.nth(0).tap();
    await opts.nth(1).tap();

    await expect(screen.getByText('已选 2/3', { exact: false })).toBeVisible();
    const exportBtn = browser.locator('[data-compare-export]');
    await expect(exportBtn).toBeVisible();

    const file = await browser.waitForDownload(() => exportBtn.tap());
    expect(file.suggestedFilename).toBe('aitool-remix-comparison.md');
    const md = await readFile(file.absolutePath, 'utf8');
    expect(md.startsWith('# ')).toBe(true);
    expect(md).toContain('| 对比维度 |');
    expect(md).toContain('数据来源');
    expect(md.endsWith('\n')).toBe(true);

    // 导出不应让页面崩溃：对比表仍在
    await expect(browser.locator('.compare-table')).toBeVisible();
  });

  test('少于 2 项时不显示导出按钮', async ({ app, browser, screen }) => {
    await app.open();
    await openCompare(screen);
    const exportBtn = browser.locator('[data-compare-export]');
    await expect(exportBtn).toHaveCount(0);
  });

  test('#247: 首页不再展示链接核验日期 / 每周巡检统计行', async ({ app, screen }) => {
    await app.open();
    await expect(screen.getByText('共收录', { exact: false })).toHaveCount(0);
    await expect(screen.getByText('每周自动巡检', { exact: false })).toHaveCount(0);
  });
});
