"""Validate the navigation data contract.

Run directly for a human-readable report, or import `validate()` from tests.

    python3 scripts/validate_data.py
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA_JSON = ROOT / "data.json"
DATA_JS = ROOT / "data.js"

# 5 unique data sources. prompts / skills / mcps / openClaw are folded into
# aiResources (each entry carries a `category` of MCP / Prompt / OpenClaw / Skill),
# so counting them again would double the site total.
ITEM_KEYS = ["aiTools", "aiResources", "techResources", "testTools", "learningSites",
             "devResources", "archResources", "opsResources",
             "embeddedResources", "securityResources", "dataAiResources", "mobileNetworkResources"]
CATEGORY_MAP = {
    "aiTools": "aiCategories",
    "aiResources": "resourceCategories",
    "techResources": "techCategories",
    "testTools": "testCategories",
    "learningSites": "learningSitesCategories",
    "devResources": "devCategories",
    "archResources": "archCategories",
    "opsResources": "opsCategories",
    "embeddedResources": "embCategories",
    "securityResources": "secCategories",
    "dataAiResources": "daiCategories",
    "mobileNetworkResources": "mnCategories",
}
COMPARE_FIELDS = ("price", "openSource", "api", "chinese", "scenarios")
RECIPE_REQUIRED = ("id", "scene", "category", "roles", "pain", "tools", "steps", "prompt", "checklist", "tags")
ALT_REQUIRED = ("target", "substitutes", "reason")


def _parse_event_time(raw: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat((raw or "").replace("Z", "+00:00"))
    except Exception:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=8)))
    return dt.astimezone(timezone.utc)


def load_data(path: Path | None = None) -> dict:
    return json.loads((path or DATA_JSON).read_text(encoding="utf-8"))


def load_static_data(path: Path | None = None) -> dict:
    text = (path or DATA_JS).read_text(encoding="utf-8")
    text = re.sub(r"^\s*window\.APP_DATA\s*=\s*", "", text.strip()).rstrip(";").strip()
    return json.loads(text)


def validate(data: dict, static: dict | None = None, now: datetime | None = None) -> list[str]:
    """Return a list of contract violations (empty list == healthy)."""
    errors: list[str] = []
    now = now or datetime.now(timezone.utc)

    for key in ITEM_KEYS:
        items = data.get(key, [])
        if not isinstance(items, list) or not items:
            errors.append(f"{key}: missing or empty")
            continue
        seen: set[str] = set()
        for i, item in enumerate(items):
            where = f"{key}[{i}]"
            name = str(item.get("name") or where)
            ident = str(item.get("id") or "")
            if not ident:
                errors.append(f"{where}: missing id")
            elif ident in seen:
                errors.append(f"{where}: duplicate id {ident!r}")
            seen.add(ident)
            for field in ("name", "url", "description"):
                if not str(item.get(field) or "").strip():
                    errors.append(f"{where} ({name}): missing {field}")
            url = str(item.get("url") or "")
            parsed = urlparse(url)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                errors.append(f"{where} ({name}): url must be http(s), got {url!r}")
            tags = item.get("tags")
            if not isinstance(tags, list) or not 3 <= len(tags) <= 6:
                errors.append(f"{where} ({name}): tags should be 3-6, got {len(tags) if isinstance(tags, list) else tags!r}")
            aliases = item.get("aliases")
            if aliases is not None:
                if not isinstance(aliases, list) or not 1 <= len(aliases) <= 4:
                    errors.append(f"{where} ({name}): aliases should be a list of 1-4 strings, got {aliases!r}")
                elif any(not str(a).strip() for a in aliases):
                    errors.append(f"{where} ({name}): aliases must be non-empty strings")
            compare = item.get("compare")
            if not isinstance(compare, dict):
                errors.append(f"{where} ({name}): missing compare")
            else:
                missing = [f for f in COMPARE_FIELDS if f not in compare]
                if missing:
                    errors.append(f"{where} ({name}): compare missing {missing}")
                if not isinstance(compare.get("scenarios"), list) or not compare.get("scenarios"):
                    errors.append(f"{where} ({name}): compare.scenarios must be a non-empty list")
            cat_key = CATEGORY_MAP.get(key)
            if cat_key:
                allowed = set(data.get(cat_key, []))
                if item.get("category") not in allowed:
                    errors.append(f"{where} ({name}): category {item.get('category')!r} not in {cat_key}")

    # #181: 有的分类不在本份 items 里，而是由 tabSources.extra.as_category 从
    # 另一份数据并进来（MCP 并入 AI工具），它们是有内容的，不能算空分类。
    borrowed: dict[str, set[str]] = {}
    for src in (data.get("tabSources") or {}).values():
        base = (src or {}).get("categories")
        for extra in (src or {}).get("extra") or []:
            group = str((extra or {}).get("as_category") or "").strip()
            if group and base:
                borrowed.setdefault(str(base), set()).add(group)

    for cat_key in CATEGORY_MAP.values():
        cats = data.get(cat_key, [])
        if not isinstance(cats, list) or not cats:
            errors.append(f"{cat_key}: missing or empty")
            continue
        # A category nobody belongs to renders a dead filter option that only
        # ever shows "没有匹配项" (issue #16) — keep the selector healthy.
        section = next(k for k, v in CATEGORY_MAP.items() if v == cat_key)
        used = {str(x.get("category")) for x in data.get(section, [])}
        used |= borrowed.get(cat_key, set())
        empty = [c for c in cats if str(c) not in used]
        if empty:
            errors.append(f"{cat_key}: categories with no entries: {empty}")

    tabs = data.get("tabs", [])
    if not tabs or len(set(tabs)) != len(tabs):
        errors.append("tabs: missing or duplicated")

    # #118: tabSources is the single tab->data-key map shared by both renderers.
    sources = data.get("tabSources", {})
    if not isinstance(sources, dict) or not sources:
        errors.append("tabSources: missing or empty")
    else:
        for tab, mapping in sources.items():
            if not isinstance(mapping, dict):
                errors.append(f"tabSources.{tab}: must be an object")
                continue
            for role in ("items", "categories"):
                key = mapping.get(role)
                if not key or not isinstance(data.get(key), list) or not data[key]:
                    errors.append(f"tabSources.{tab}.{role}: '{key}' missing/empty in data.json")

    known_names = {str(x.get("name")) for key in ITEM_KEYS for x in data.get(key, [])}
    recipes = data.get("recipes", [])
    if not isinstance(recipes, list) or not recipes:
        errors.append("recipes: missing or empty")
    else:
        seen_recipe_ids: set[str] = set()
        for i, recipe in enumerate(recipes):
            where = f"recipes[{i}]"
            missing = [f for f in RECIPE_REQUIRED if f not in recipe]
            if missing:
                errors.append(f"{where}: missing {missing}")
                continue
            ident = str(recipe["id"]).strip()
            if not ident or ident in seen_recipe_ids:
                errors.append(f"{where}: missing or duplicate id {ident!r}")
            seen_recipe_ids.add(ident)
            if not str(recipe["scene"]).strip() or not str(recipe["pain"]).strip():
                errors.append(f"{where}: scene and pain must be non-empty")
            for list_key in ("roles", "tools", "steps", "checklist", "tags"):
                values = recipe.get(list_key)
                if not isinstance(values, list) or not values:
                    errors.append(f"{where}: {list_key} must be a non-empty list")
                    continue
                minimum = 2 if list_key in {"roles", "tools", "steps", "checklist"} else 1
                if len(values) < minimum:
                    errors.append(f"{where}: {list_key} needs at least {minimum} items")
            unknown_tools = [t for t in recipe["tools"] if str(t) not in known_names]
            if unknown_tools:
                errors.append(f"{where}: tools not found in data: {unknown_tools}")

    # #200: 平替雷达契约——target 与每个 substitute 都必须引用真实条目，
    # 关系不重复，reason 非空。防止 curated 数据写错 id 变成死链/空卡片。
    known_ids = {str(x.get("id")) for key in ITEM_KEYS for x in data.get(key, [])}
    alternatives = data.get("alternatives", [])
    if not isinstance(alternatives, list) or not alternatives:
        errors.append("alternatives: missing or empty")
    else:
        seen_alt_targets: set[str] = set()
        for i, alt in enumerate(alternatives):
            where = f"alternatives[{i}]"
            missing = [f for f in ALT_REQUIRED if f not in alt]
            if missing:
                errors.append(f"{where}: missing {missing}")
                continue
            target = alt.get("target")
            if not isinstance(target, dict) or not str(target.get("name") or "").strip():
                errors.append(f"{where}: target must have a name")
                continue
            tid = str(target.get("id") or "")
            if not tid or tid not in known_ids:
                errors.append(f"{where}: target id {tid!r} not found in items")
            if tid in seen_alt_targets:
                errors.append(f"{where}: duplicate target id {tid!r}")
            seen_alt_targets.add(tid)
            subs = alt.get("substitutes")
            if not isinstance(subs, list) or not subs:
                errors.append(f"{where}: substitutes must be a non-empty list")
                continue
            for s in subs:
                if not isinstance(s, dict) or not str(s.get("name") or "").strip():
                    errors.append(f"{where}: substitute must have a name")
                    continue
                sid = str(s.get("id") or "")
                if not sid or sid not in known_ids:
                    errors.append(f"{where}: substitute id {sid!r} not found in items")
            if not str(alt.get("reason") or "").strip():
                errors.append(f"{where}: reason must be non-empty")

    # #203: 学习路径节点必须引用真实条目或配方 id，kind 合法，label 非空。
    paths = data.get("learningPaths", [])
    if not isinstance(paths, list) or not paths:
        errors.append("learningPaths: missing or empty")
    else:
        recipe_ids = {str(r.get("id")) for r in data.get("recipes", [])}
        valid_step_ids = known_ids | recipe_ids
        valid_kinds = {"tool", "learning", "recipe", "site"}
        seen_path_ids: set[str] = set()
        for i, path in enumerate(paths):
            where = f"learningPaths[{i}]"
            if not isinstance(path, dict):
                errors.append(f"{where}: must be an object")
                continue
            if not str(path.get("title") or "").strip():
                errors.append(f"{where}: missing title")
            pid = str(path.get("id") or "")
            if not pid or pid in seen_path_ids:
                errors.append(f"{where}: missing/duplicate id {pid!r}")
            seen_path_ids.add(pid)
            steps = path.get("steps")
            if not isinstance(steps, list) or not steps:
                errors.append(f"{where}: steps must be a non-empty list")
                continue
            for j, step in enumerate(steps):
                sw = f"{where}.steps[{j}]"
                if not isinstance(step, dict):
                    errors.append(f"{sw}: must be an object")
                    continue
                if not str(step.get("label") or "").strip():
                    errors.append(f"{sw}: missing label")
                kind = str(step.get("kind") or "")
                if kind not in valid_kinds:
                    errors.append(f"{sw}: invalid kind {kind!r}")
                sid = str(step.get("id") or "")
                if sid and sid not in valid_step_ids:
                    errors.append(f"{sw}: id {sid!r} not found in items/recipes")

    for i, ev in enumerate(data.get("aiUpcomingEvents", [])):
        raw = str(ev.get("target_at") or "")
        dt = _parse_event_time(raw)
        if dt is None:
            errors.append(f"aiUpcomingEvents[{i}]: invalid target_at {raw!r}")
        elif dt < now:
            errors.append(f"aiUpcomingEvents[{i}] ({ev.get('title')}): target_at {raw} is in the past")
        if not str(ev.get("title") or "").strip():
            errors.append(f"aiUpcomingEvents[{i}]: missing title")

    if static is not None:
        for key in ITEM_KEYS:
            src = data.get(key, [])
            dst = static.get(key, [])
            src_ids = [str(x.get("id")) for x in src]
            dst_ids = [str(x.get("id")) for x in dst]
            if src_ids != dst_ids:
                errors.append(f"data.js out of sync for {key}: {len(src_ids)} vs {len(dst_ids)} ids")
        src_recipes = [str(x.get("id")) for x in data.get("recipes", [])]
        dst_recipes = [str(x.get("id")) for x in static.get("recipes", [])]
        if src_recipes != dst_recipes:
            errors.append(f"data.js out of sync for recipes: {len(src_recipes)} vs {len(dst_recipes)} ids")
        src_alts = [str((x.get("target") or {}).get("id")) for x in data.get("alternatives", [])]
        dst_alts = [str((x.get("target") or {}).get("id")) for x in static.get("alternatives", [])]
        if src_alts != dst_alts:
            errors.append(f"data.js out of sync for alternatives: {len(src_alts)} vs {len(dst_alts)} groups")
        src_paths = [str(x.get("id")) for x in data.get("learningPaths", [])]
        dst_paths = [str(x.get("id")) for x in static.get("learningPaths", [])]
        if src_paths != dst_paths:
            errors.append(f"data.js out of sync for learningPaths: {len(src_paths)} vs {len(dst_paths)} paths")

    return errors


def main() -> int:
    errors = validate(load_data(), load_static_data())
    if errors:
        print(f"FAILED: {len(errors)} contract violation(s):")
        for e in errors:
            print("  -", e)
        return 1
    data = load_data()
    total = sum(len(data[k]) for k in ITEM_KEYS)
    covered = sum(1 for k in ITEM_KEYS for x in data[k] if x.get("compare"))
    print(f"OK: {total} entries, compare coverage {covered}/{total}, "
          f"{len(data.get('aiUpcomingEvents', []))} upcoming events, data.js in sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
