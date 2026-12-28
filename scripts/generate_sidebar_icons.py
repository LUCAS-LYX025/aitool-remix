#!/usr/bin/env python3
"""Generate the shared sidebar icon CSS for the static and Streamlit builds.

One source of truth for both frontends: static cards use
`.side-item[data-icon=...] .side-icon`, Streamlit's radio options get a
masked `::before` keyed by their option index. Run after category changes:

    python scripts/generate_sidebar_icons.py
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 24x24 stroke icons. They are rendered as CSS masks, so black strokes become
# currentColor in both builds and automatically follow the dark-mode tokens.
_ICONS: dict[str, str] = {
    "all": '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.5"/>',
    "card": '<rect x="2.5" y="5" width="19" height="14" rx="2.5"/><path d="M2.5 10.5h19M6.5 15h4"/>',
    "sparkle": '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z"/><path d="M18.5 15.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7.7-1.8Z"/>',
    "image": '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><circle cx="8.5" cy="9" r="1.5"/><path d="M4 17l4.5-4.5 3.5 3.5 3-3 5 5"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2.5"/><path d="M16 10.5l5-3v9l-5-3z"/>',
    "pen": '<path d="M20.5 3.5c-8.5.5-14 5.5-15 14L4 20l2.5-1c8.5-1 13.5-6.5 14-15.5Z"/><path d="M8.5 15.5l7-7"/>',
    "code": '<path d="M9 7l-5 5 5 5M15 7l5 5-5 5"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5v1a6.5 6.5 0 0 0 13 0v-1M12 19v2M8.5 21h7"/>',
    "file": '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    "server": '<rect x="3.5" y="4" width="17" height="6" rx="1.5"/><rect x="3.5" y="14" width="17" height="6" rx="1.5"/><circle cx="7" cy="7" r=".8" fill="#000" stroke="none"/><circle cx="7" cy="17" r=".8" fill="#000" stroke="none"/>',
    "brain": '<path d="M12 6a3 3 0 0 0-6 0 3 3 0 0 0-2 5 3 3 0 0 0 2 5 3 3 0 0 0 6 0z"/><path d="M12 6a3 3 0 0 1 6 0 3 3 0 0 1 2 5 3 3 0 0 1-2 5 3 3 0 0 1-6 0z"/><path d="M12 6v12"/>',
    "bolt": '<path d="M13 2 5 13h6l-1 9 9-12h-6l1-8Z"/>',
    "shield": '<path d="M12 3l8 3v5.5c0 5-3.4 8.4-8 9.5-4.6-1.1-8-4.5-8-9.5V6l8-3Z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    "terminal": '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M7 9l3 3-3 3M13 15h4"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18h1.5a2 2 0 0 0 0-4H12a2 2 0 0 1 0-4h4a4 4 0 0 0 4-4 6 6 0 0 0-8-6Z"/><circle cx="7.5" cy="10" r=".8" fill="#000" stroke="none"/><circle cx="10" cy="7" r=".8" fill="#000" stroke="none"/><circle cx="14.5" cy="7.5" r=".8" fill="#000" stroke="none"/>',
    "cube": '<path d="M12 3 4 7.5v9L12 21l8-4.5v-9L12 3Z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/>',
    "network": '<circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="12" cy="18" r="2.5"/><path d="M8 7l2.5 9M16 7l-2.5 9M8.5 6h7"/>',
    "folder": '<path d="M3.5 6.5A2 2 0 0 1 5.5 4.5h3.8l2 2.5h7.2a2 2 0 0 1 2 2v8.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2v-11Z"/>',
    "film": '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M7.5 4.5v15M16.5 4.5v15M3 9.5h4.5M3 14.5h4.5M16.5 9.5H21M16.5 14.5H21"/>',
    "book": '<path d="M12 6c-2.5-1.6-5.5-2-9-1.5v13c3.5-.5 6.5-.1 9 1.5 2.5-1.6 5.5-2 9-1.5v-13c-3.5-.5-6.5-.1-9 1.5Z"/><path d="M12 6v13"/>',
    "users": '<circle cx="9" cy="8" r="3"/><path d="M3.5 20c0-3.3 2.5-5.5 5.5-5.5s5.5 2.2 5.5 5.5"/><path d="M16 5.5a3 3 0 0 1 0 5.8M17.5 14.8c2 .7 3 2.6 3 5.2"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3.5 12h17M12 3c2.5 2.5 3.7 5.5 3.7 9S14.5 18.5 12 21c-2.5-2.5-3.7-5.5-3.7-9S9.5 5.5 12 3Z"/>',
    "gear": '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/>',
    "cap": '<path d="M2.5 9 12 5l9.5 4L12 13 2.5 9Z"/><path d="M6.5 11v4.5c0 1.9 2.5 3.3 5.5 3.3s5.5-1.4 5.5-3.3V11M21.5 9v6"/>',
    "chat": '<path d="M20 13.5a3 3 0 0 1-3 3H9l-4.5 3v-3.4A3 3 0 0 1 3 13.5V7a3 3 0 0 1 3-3h11a3 3 0 0 1 3 3v6.5Z"/><path d="M7.5 9h8M7.5 12h5"/>',
    "bug": '<rect x="8" y="7" width="8" height="12" rx="4"/><path d="M9 7 7.5 4.5M15 7l1.5-2.5M4.5 11H8M16 11h3.5M4.5 16H8M16 16h3.5M12 7V4.5"/>',
    "store": '<path d="M4 9.5V20h16V9.5M3.2 9.5 5 4.5h14l1.8 5a2.4 2.4 0 0 1-4.3 1.6 2.4 2.4 0 0 1-4.2 0 2.4 2.4 0 0 1-4.2 0A2.4 2.4 0 0 1 3.2 9.5Z"/><path d="M9.5 20v-5.5h5V20"/>',
    "star": '<path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8L12 3.5Z"/>',
    "puzzle": '<path d="M9.5 3.5h5v2.2a2 2 0 1 0 4 0V7h2v5h-2.2a2 2 0 1 0 0 4H20v4.5h-5V18.5a2 2 0 1 0-4 0v2H4.5V16h2.2a2 2 0 1 0 0-4H4.5V7h5V3.5Z"/>',
    "plug": '<path d="M9 3v5M15 3v5M6.5 8h11v3a5.5 5.5 0 0 1-11 0V8ZM12 16.5V21"/>',
    "gauge": '<path d="M4 17a9 9 0 1 1 16 0"/><path d="M12 13l4-4"/><circle cx="12" cy="13" r="1" fill="#000" stroke="none"/>',
    "phone": '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M10.5 5.5h3M11 18.5h2"/>',
    "flask": '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/><path d="M7 15h10"/>',
    "layers": '<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="M3 13l9 5 9-5"/>',
    "list": '<path d="M8 6h12M8 12h12M8 18h12"/><circle cx="4.5" cy="6" r=".8" fill="#000" stroke="none"/><circle cx="4.5" cy="12" r=".8" fill="#000" stroke="none"/><circle cx="4.5" cy="18" r=".8" fill="#000" stroke="none"/>',
    "monitor": '<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M9 21h6M12 17v4"/>',
    "news": '<path d="M4 5.5h13v14H5.5A1.5 1.5 0 0 1 4 18V5.5Z"/><path d="M17 9h3v9.5a2.5 2.5 0 0 1-2.5 2.5H17M7 9h7M7 12h7M7 15h4"/>',
    "badge": '<circle cx="12" cy="9" r="5.5"/><path d="M8.5 13.5 7 21l5-2.5L17 21l-1.5-7.5"/>',
    "clipboard": '<rect x="5" y="4.5" width="14" height="16" rx="2"/><path d="M9 4.5V3h6v1.5M8.5 12l2.5 2.5 4.5-5"/>',
}

# Category -> icon slug. Kept in sync with SIDE_ICONS in app.js by a guard test.
CATEGORY_ICONS: dict[str, str] = {
    "全部": "all",
    # #160 栏目级图标：次级栏目 L2 聚焦头复用同一套线性图标（bot 不在图标集内，
    # OpenClaw 用 users 表生态/社区）。这些 key 不会出现在任何栏目的分类列表里，
    # 因此不影响 build_css() 生成的 Streamlit ::before 规则。
    "Prompt": "sparkle",
    "Skill": "brain",
    "MCP": "plug",
    "OpenClaw": "users",
    "技术资源库": "flask",
    "开源项目探索": "code",
    "方案中心": "layers",
    "我的工作台": "folder",
    "AI资源库": "sparkle",
    # #222: 技术资源库五大分类（大分类 -> 子分类两级导航）
    "测试工具": "flask",
    "开发资源": "code",
    "架构设计": "layers",
    "运维部署": "server",
    "学习资源": "book",
    # #224: 技术资源库新增四大分类及子分类
    "嵌入式与硬件": "cube",
    "安全与网络安全": "shield",
    "数据与AI工程": "network",
    "移动端与网络通信": "globe",
    "单片机与开发板": "cube",
    "EDA与电路设计": "layers",
    "RTOS实时系统": "gear",
    "硬件调试与工具链": "terminal",
    "物联网平台": "network",
    "渗透测试": "shield",
    "密码学": "badge",
    "漏洞情报": "bug",
    "安全加固": "gear",
    "合规标准": "file",
    "数据管道与编排": "network",
    "数据仓库与湖仓": "server",
    "BI与可视化": "monitor",
    "MLOps": "gear",
    "LLM应用开发": "sparkle",
    "Android开发": "phone",
    "iOS开发": "phone",
    "跨平台开发": "layers",
    "网络协议与标准": "globe",
    "抓包与诊断": "plug",
    "CDN与内容分发": "globe",
    "AI聊天助手": "chat",
    "AI智能体": "brain",
    "AI设计": "palette",
    "AI音频": "mic",
    "AI搜索": "globe",
    "AI内容检测": "shield",
    "AI提示指令": "sparkle",
    "AI图像": "image",
    "AI视频": "video",
    "AI写作": "pen",
    "AI编程": "code",
    "AI语音": "mic",
    "数据文档": "file",
    "本地部署": "server",
    "智能体": "brain",
    "效率工具": "bolt",
    "安全合规": "shield",
    "开发工具": "terminal",
    "设计工具": "palette",
    "AI3D": "cube",
    "AI训练模型": "network",
    "AI开发平台": "network",
    "模型社区": "network",
    "AI办公": "folder",
    "AI影音编辑": "film",
    "接口/自动化测试工具": "plug",
    "性能测试工具": "gauge",
    "安全测试工具": "shield",
    "缺陷/用例管理工具": "clipboard",
    "移动端测试工具": "phone",
    "AI测试专属工具": "flask",
    "国际化测试工具": "globe",
    "官方权威": "badge",
    "中文精选": "book",
    "技能开发与进阶": "gear",
    "英文进阶": "globe",
    "生态与社区": "users",
    "社区": "users",
    "市场": "store",
    "教程指南": "book",
    "提示词生成": "sparkle",
    "评测与管理": "clipboard",
    "官方资源": "badge",
    "中文资源": "book",
    "文档教程": "book",
    "社区精选": "star",
    "市场聚合": "store",
    "插件目录": "puzzle",
    "开发框架": "layers",
    "官方服务器": "server",
    "注册表导航": "list",
    "调试工具": "bug",
    "客户端生态": "monitor",
    "支付与卡": "card",
    "社区交流": "chat",
    "官方文档": "file",
    "课程平台": "cap",
    "资讯知识库": "news",
    # #OSS-SIDEBAR: 开源项目探索侧栏分类（14 类 + 全部），避免侧栏项退化成纯色方块。
    "写代码 / AI 编程助手": "code",
    "搭 AI Agent / 多智能体编排": "brain",
    "记忆 / 上下文 / 知识库(RAG)": "book",
    "语音 / 配音 / TTS / 播客": "mic",
    "视频 / 图像 / 海报 / PPT": "video",
    "文档 / PDF / 笔记整理": "file",
    "浏览器 / 手机 / 电脑 自动化(RPA)": "monitor",
    "自托管 / 部署 / 运维 / 文件服务": "server",
    "内容分发 / 多平台发布": "globe",
    "代理网络 / 内网穿透 / 网络工具": "network",
    "办公 / 协作 / 效率": "bolt",
    "模型训练 / 微调 / 本地推理": "cube",
    "Agent Skill / 提示词 / 代码审计": "shield",
    "硬件 / 创意 DIY": "puzzle",
}

DEFAULT_ICON = "sparkle"


def _data_uri(slug: str) -> str:
    body = _ICONS[slug]
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="#000" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        + body
        + "</svg>"
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def build_css() -> str:
    data = json.loads((ROOT / "data.json").read_text(encoding="utf-8"))
    lines = [
        "/* Generated by scripts/generate_sidebar_icons.py — do not edit by hand. */",
        "/* Static build: <span class=\"side-icon\" data-icon=\"...\"> */",
    ]
    for slug in _ICONS:
        lines.append(f'.side-icon[data-icon="{slug}"] {{ --side-icon: url("{_data_uri(slug)}"); }}')

    lines.append("")
    lines.append("/* Streamlit build: masked ::before keyed by the radio option index. */")
    for tab, source in (data.get("tabSources") or {}).items():
        categories = list(data.get(source.get("categories") or "") or [])
        # #148: 合并栏目会额外吃一份数据源（软件测试 = 测试工具 + 学习网站），
        # 这些分类同样要按索引出图标，否则侧栏显示成色块。
        for extra in source.get("extra") or []:
            for cat in data.get(extra.get("categories") or "") or []:
                if cat not in categories:
                    categories.append(cat)
        lines.append(f'/* {tab} */')
        for index, category in enumerate(["全部", *categories]):
            slug = CATEGORY_ICONS.get(str(category), DEFAULT_ICON)
            lines.append(
                f'[data-testid="stSidebar"] [data-testid="stRadioGroup"][aria-label="{tab} 子标签"] '
                f'label:has(input[value="{index}"])::before {{ --side-icon: url("{_data_uri(slug)}"); }}'
            )
    # #OSS-SIDEBAR: 开源分类 radio 的 aria-label 是「开源分类」（不是 "<tab> 子标签"），
    # 分类来自 data.json 的 ossCategories；同样按索引注入图标，避免侧栏退化成色块。
    oss_categories = list(data.get("ossCategories") or [])
    if oss_categories:
        lines.append("/* 开源项目探索 · 开源分类 */")
        for index, category in enumerate(["全部", *oss_categories]):
            slug = CATEGORY_ICONS.get(str(category), DEFAULT_ICON)
            lines.append(
                '[data-testid="stSidebar"] [data-testid="stRadioGroup"][aria-label="开源分类"] '
                f'label:has(input[value="{index}"])::before {{ --side-icon: url("{_data_uri(slug)}"); }}'
            )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    target = ROOT / "assets" / "sidebar-icons.css"
    target.write_text(build_css(), encoding="utf-8")
    print(f"wrote {target.relative_to(ROOT)} ({target.stat().st_size} bytes)")
