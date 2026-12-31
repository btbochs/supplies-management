"""T5d 第 6 条：物资搜索（所有搜索入口统一调用这里）。

匹配字段：物资编码、品名、现场别名、规格型号、材质、压力等级、标准号。
关键词和字段值都用 normalize_for_lineage 规范化（全角转半角、去空白、统一小写、
×/x/* 等价、Φ/φ/Ø 等价），所以搜 "PN16"、"PN 16"、"pn16" 都能找到压力等级 PN 16 的物资。
空格分隔的多个关键词是 AND 关系，单个关键词命中任一字段即算命中。

规范化（NFKC）在 SQL 里做不了，而一个系统的物资是千级数量，
所以先取回候选（带 select_related）再在 Python 里比较，规范化结果做缓存。
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from apps.core.models import MaterialAlias, MaterialMaster, MaterialStatus, MaterialVarietyAlias
from apps.core.services.material import normalize_for_lineage
from apps.core.utils import format_material_display

DEFAULT_LIMIT = 50

_normalize_cached = lru_cache(maxsize=16384)(normalize_for_lineage)


@dataclass(frozen=True)
class MaterialSearchMatch:
    """一条搜索命中结果。"""

    material: MaterialMaster
    alias_hint: str = ""

    @property
    def material_id(self) -> int:
        return self.material.pk


def pressure_grade_text(material: MaterialMaster) -> str:
    """压力等级文本，与共用显示函数一致（如 "PN 16"）。"""
    return str(material.pressure_grade) if material.pressure_grade_id else ""


def _alias_index() -> tuple[dict[int, list[str]], dict[str, list[str]]]:
    """现场别名索引：按品种 id（MaterialAlias）和按规范化品名（MaterialVarietyAlias）。"""
    by_variety_id: dict[int, list[str]] = {}
    for variety_id, alias_name in MaterialAlias.objects.filter(is_active=True).values_list("variety_id", "alias_name"):
        by_variety_id.setdefault(variety_id, []).append(alias_name)

    by_name: dict[str, list[str]] = {}
    for name, alias_name in MaterialVarietyAlias.objects.filter(is_active=True).values_list("name", "alias_name"):
        by_name.setdefault(_normalize_cached(name), []).append(alias_name)

    return by_variety_id, by_name


def _aliases_of(material: MaterialMaster, by_variety_id, by_name) -> list[str]:
    aliases = list(by_variety_id.get(material.variety_id, ()))
    aliases.extend(by_name.get(_normalize_cached(material.variety.name), ()))
    return aliases


def _searchable_texts(material: MaterialMaster, aliases: list[str]) -> tuple[str, ...]:
    """该物资所有可搜索字段的规范化文本。"""
    variety = material.variety
    texture = material.material_texture
    standard = material.standard_reference
    raw_texts = [
        material.material_code,
        variety.name,
        variety.spec_model,
        texture.texture_name if texture else "",
        pressure_grade_text(material),
        standard.standard_no if standard else "",
        standard.standard_family_code if standard else "",
        *aliases,
    ]
    return tuple(_normalize_cached(text) for text in raw_texts if text)


def _base_queryset(include_disabled: bool):
    qs = MaterialMaster.objects.select_related(
        "variety", "material_texture", "pressure_grade", "standard_reference"
    ).order_by("material_code")
    if not include_disabled:
        qs = qs.filter(status=MaterialStatus.ACTIVE)
    return qs


def search_materials(
    query: str,
    *,
    limit: int | None = DEFAULT_LIMIT,
    include_disabled: bool = False,
) -> list[MaterialSearchMatch]:
    """按关键词搜索具体物资，结果按物资编码升序。

    limit 为 None 表示不限制条数（列表筛选、后台搜索用）。
    """
    keywords = [kw for kw in (_normalize_cached(part) for part in str(query or "").split()) if kw]
    if not keywords:
        return []

    by_variety_id, by_name = _alias_index()

    matches: list[MaterialSearchMatch] = []
    for material in _base_queryset(include_disabled).iterator():
        aliases = _aliases_of(material, by_variety_id, by_name)
        texts = _searchable_texts(material, aliases)
        if not all(any(keyword in text for text in texts) for keyword in keywords):
            continue

        matched_alias = next(
            (alias for alias in aliases if any(keyword in _normalize_cached(alias) for keyword in keywords)),
            "",
        )
        matches.append(
            MaterialSearchMatch(
                material=material,
                alias_hint=f"别名：{matched_alias}" if matched_alias else "",
            )
        )
        if limit is not None and len(matches) >= limit:
            break

    return matches


def search_material_ids(query: str, *, include_disabled: bool = False) -> list[int]:
    """搜索并只返回物资 id（列表筛选、后台搜索用）。"""
    return [match.material_id for match in search_materials(query, limit=None, include_disabled=include_disabled)]


def search_varieties(query: str, *, limit: int = DEFAULT_LIMIT) -> list:
    """T5d 第 6 条："从品种生成"弹窗的品种搜索。

    匹配品种编码、品名、规格型号、现场别名（MaterialVarietyAlias 按规范化品名挂）。
    只返回启用品种，按品种编码升序。
    """
    from apps.core.models import MaterialVariety

    keywords = [kw for kw in (_normalize_cached(part) for part in str(query or "").split()) if kw]
    if not keywords:
        return []

    alias_by_name: dict[str, list[str]] = {}
    for name, alias_name in MaterialVarietyAlias.objects.filter(is_active=True).values_list("name", "alias_name"):
        alias_by_name.setdefault(_normalize_cached(name), []).append(alias_name)

    matches = []
    for variety in MaterialVariety.objects.filter(status=MaterialStatus.ACTIVE).order_by("variety_code").iterator():
        aliases = alias_by_name.get(_normalize_cached(variety.name), [])
        texts = [_normalize_cached(t) for t in (variety.variety_code, variety.name, variety.spec_model, *aliases) if t]
        if not all(any(keyword in text for text in texts) for keyword in keywords):
            continue
        matches.append(variety)
        if len(matches) >= limit:
            break
    return matches


def variety_search_result_dict(variety) -> dict:
    """品种搜索结果的 JSON 结构。"""
    return {
        "id": variety.pk,
        "variety_code": variety.variety_code,
        "name": variety.name,
        "spec_model": variety.spec_model,
        "unit": variety.base_unit,
        "display": f"{variety.variety_code} {variety.name} {variety.spec_model}".strip(),
    }


def material_search_result_dict(match: MaterialSearchMatch) -> dict:
    """搜索结果的 JSON 结构，需求计划和合同两个接口共用。

    同一份数据给了两套键名（code/material_code、spec/spec_model……），
    因为两个页面的前端各自取用，不能少。
    """
    material = match.material
    variety = material.variety
    texture = material.material_texture.texture_name if material.material_texture else ""
    pressure = pressure_grade_text(material)
    standard_no = material.standard_reference.standard_no if material.standard_reference else ""
    return {
        "id": material.pk,
        "code": material.material_code,
        "material_code": material.material_code,
        "name": variety.name,
        "spec": variety.spec_model,
        "spec_model": variety.spec_model,
        "texture": texture,
        "material_texture": texture,
        "pressure": pressure,
        "standard": standard_no,
        "standard_no": standard_no,
        "unit": variety.base_unit,
        "siteUnit": variety.site_unit or "",
        "site_unit": variety.site_unit or "",
        "display": format_material_display(material),
        "alias_hint": match.alias_hint,
    }
