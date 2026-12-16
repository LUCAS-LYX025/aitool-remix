import { test, expect } from 'e2e';

test.describe('v1.2.0 新特性', () => {
  test('搜索分组可切换且分组标签存在', async ({ app, screen }) => {
    await app.open();
    // hero 区域 5 个搜索分组。#181 起侧栏子树也有「社区」之类的同名按钮，
    // 定位必须收敛到 hero 的分组容器，否则会命中多个节点。
    const heroGroups = screen.getByRole('group', '搜索分组');
    for (const g of ['常用', '搜索', '社区', 'AI', '开发']) {
      await expect(heroGroups.getByRole('button', g)).toBeVisible();
    }
    await heroGroups.getByRole('button', 'AI').tap();
    // 切到 AI 组后仍在当前页，搜索框保留
    await expect(screen.getByRole('heading', 'AI资源库 · Lucas 的网站与工具导航')).toBeVisible();
  });

  test('技术资源库栏目可展开九大分类与子分类', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', '技术资源库').tap();
    // 九大分类两级结构：侧栏列出全部大分类（含计数），不再只是「测试工具 + 学习资源」两块。
    await expect(screen.getByRole('button', '嵌入式与硬件', { exact: false }).first()).toBeVisible();
    await expect(screen.getByRole('button', '安全与网络安全', { exact: false }).first()).toBeVisible();
    // 点父项右侧 caret 就地展开子树，首项「常用XX」代表该分类全量。
    await screen.getByRole('button', '展开测试工具的子分类').tap();
    await expect(screen.getByText('常用测试工具', { exact: false }).first()).toBeVisible();
    await expect(screen.getByText('性能测试工具', { exact: false }).first()).toBeVisible();
  });

  test('方案中心多个视图可互相切换', async ({ app, screen }) => {
    await app.open();
    await screen.getByRole('tab', '方案中心').tap();

    await screen.getByRole('button', '选型决策器').tap();
    await expect(screen.getByRole('heading', '选型决策器')).toBeVisible();

    // #237: 我的工作台已独立成 tab；验证后回到方案中心继续切其它视图。
    await screen.getByRole('tab', '我的工作台').tap();
    await expect(screen.getByRole('heading', '我的工作台')).toBeVisible();

    await screen.getByRole('tab', '方案中心').tap();
    await screen.getByRole('button', '平替雷达', { exact: false }).tap();
    await expect(screen.getByRole('heading', '平替雷达', { exact: false })).toBeVisible();

    await screen.getByRole('button', '场景配方', { exact: false }).tap();
    await expect(screen.getByRole('heading', '场景配方库')).toBeVisible();
  });

  test('首页资源计数文案一致（数据口径）', async ({ app, screen }) => {
    await app.open();
    // hero 动态总数与 promo 静态文案必须一致，否则用户看到两个数
    const heroTotal = await screen.getByText('共收录', { exact: false }).first().textContent();
    const promo = await screen.getByText('每周自动巡检', { exact: false }).last().textContent();
    const heroNum = (heroTotal || '').match(/共收录\s*(\d+)/);
    const promoNum = (promo || '').match(/(\d+)\s*个资源/);
    expect(heroNum, 'hero 应含资源总数').not.toBeNull();
    expect(promoNum, 'promo 应含资源总数').not.toBeNull();
    expect(heroNum![1], 'hero 与 promo 的资源总数必须一致').toBe(promoNum![1]);
  });
});
