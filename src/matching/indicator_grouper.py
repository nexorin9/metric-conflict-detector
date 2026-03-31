"""
指标分组与归类模块
根据匹配结果将来自不同系统的同名/近似指标归为一组
"""

import logging
from typing import List, Dict, Set, Optional, Any
from collections import defaultdict

from src.models import Indicator, IndicatorGroup, SystemSource
from src.matching.fuzzy_matcher import FuzzyMatcher, MatchResult

logger = logging.getLogger(__name__)


class IndicatorGrouper:
    """
    指标分组器

    根据模糊匹配结果，将来自不同系统的同名或近似指标归为一组。
    支持：
    - 基于 FuzzyMatcher 的自动分组
    - 多对一匹配处理（多个指标名匹配到同一标准名）
    - 分组去重和合并
    - 按系统来源统计分组结果
    """

    def __init__(self, fuzzy_matcher: Optional[FuzzyMatcher] = None,
                 similarity_threshold: float = 80.0):
        """
        初始化指标分组器

        Args:
            fuzzy_matcher: 模糊匹配器实例，若不提供则创建默认实例
            similarity_threshold: 相似度阈值（0-100），低于此值的不视为匹配
        """
        self.fuzzy_matcher = fuzzy_matcher or FuzzyMatcher(threshold=similarity_threshold)
        self.similarity_threshold = similarity_threshold

        # 分组结果缓存
        self._groups: List[IndicatorGroup] = []
        self._indicator_to_group: Dict[str, IndicatorGroup] = {}

        logger.debug(f"IndicatorGrouper 初始化完成: threshold={similarity_threshold}")

    def group_indicators(self, indicators: List[Indicator]) -> List[IndicatorGroup]:
        """
        将指标列表按名称相似度分组

        Args:
            indicators: 待分组的指标列表

        Returns:
            IndicatorGroup 列表
        """
        if not indicators:
            logger.warning("输入指标列表为空")
            return []

        # 按来源系统分组指标名
        system_indicator_names: Dict[str, List[str]] = defaultdict(list)
        # 使用 list 存储所有指标，处理同名指标情况
        indicator_map: Dict[str, List[Indicator]] = defaultdict(list)

        for ind in indicators:
            system_indicator_names[ind.source_system].append(ind.name)
            # 处理同名指标来自不同系统的情况，使用 (name, source_system) 作为 key
            key = self._make_indicator_key(ind)
            indicator_map[key].append(ind)

        # 获取所有唯一指标名
        all_names = list(set(ind.name for ind in indicators))
        logger.info(f"待分组指标数: {len(indicators)}, 唯一指标名数: {len(all_names)}")

        # 使用 FuzzyMatcher 找分组
        name_groups = self.fuzzy_matcher.find_groups(all_names)

        # 构建 IndicatorGroup 列表
        groups: List[IndicatorGroup] = []
        processed_indicators: Set[str] = set()

        for standard_name, matched_names in name_groups.items():
            group_indicators: List[Indicator] = []
            matched_names_map: Dict[str, List[str]] = defaultdict(list)

            for name in matched_names:
                # 找出该名称来自哪些系统
                for system, names_in_system in system_indicator_names.items():
                    if name in names_in_system:
                        key = self._make_indicator_key_by_name(name, system)
                        if key in indicator_map:
                            # indicator_map[key] is now a list of indicators
                            for ind in indicator_map[key]:
                                if ind not in group_indicators:
                                    group_indicators.append(ind)
                                matched_names_map[system].append(name)
                                processed_indicators.add(self._make_indicator_key(ind))

            if group_indicators:
                # 选择最具代表性的名称作为标准名
                # 优先选择本身是标准名的，否则选择最短的名称
                final_standard = self._select_standard_name(matched_names)

                group = IndicatorGroup(
                    standard_name=final_standard,
                    indicators=group_indicators,
                    matched_names=dict(matched_names_map)
                )
                groups.append(group)
                logger.debug(f"创建分组: {final_standard}, 包含 {len(group_indicators)} 个指标, "
                            f"系统: {list(matched_names_map.keys())}")

        # 处理未匹配的指标（没有任何相似匹配）
        ungrouped_indicators = [ind for ind in indicators
                                if self._make_indicator_key(ind) not in processed_indicators]

        for ind in ungrouped_indicators:
            # 每个未匹配指标单独成一组
            group = IndicatorGroup(
                standard_name=ind.name,
                indicators=[ind],
                matched_names={ind.source_system: [ind.name]}
            )
            groups.append(group)
            logger.debug(f"未匹配指标单独成组: {ind.name} (来自 {ind.source_system})")

        # 按指标数量降序排序
        groups.sort(key=lambda g: len(g.indicators), reverse=True)

        self._groups = groups
        self._build_indicator_to_group_map()

        logger.info(f"分组完成: 共 {len(groups)} 个组, "
                    f"其中多指标组 {sum(1 for g in groups if len(g.indicators) > 1)} 个, "
                    f"单指标组 {sum(1 for g in groups if len(g.indicators) == 1)} 个")

        return groups

    def get_groups_by_system(self) -> Dict[str, List[IndicatorGroup]]:
        """
        按系统统计分组情况

        Returns:
            {系统名: [IndicatorGroup列表]} 字典
        """
        result: Dict[str, List[IndicatorGroup]] = defaultdict(list)

        for group in self._groups:
            for ind in group.indicators:
                if ind.source_system not in result:
                    result[ind.source_system] = []
                if group not in result[ind.source_system]:
                    result[ind.source_system].append(group)

        return dict(result)

    def get_cross_system_groups(self) -> List[IndicatorGroup]:
        """
        获取跨系统分组（来自2个及以上系统的指标组）

        Returns:
            跨系统 IndicatorGroup 列表
        """
        return [g for g in self._groups if len(set(ind.source_system for ind in g.indicators)) >= 2]

    def get_single_system_groups(self) -> List[IndicatorGroup]:
        """
        获取单系统分组（仅来自单一系统的指标组）

        Returns:
            单系统 IndicatorGroup 列表
        """
        return [g for g in self._groups if len(set(ind.source_system for ind in g.indicators)) == 1]

    def get_group_by_indicator(self, indicator: Indicator) -> Optional[IndicatorGroup]:
        """
        根据指标获取其所在分组

        Args:
            indicator: 指标对象

        Returns:
            所在的 IndicatorGroup，若不存在返回 None
        """
        key = self._make_indicator_key(indicator)
        return self._indicator_to_group.get(key)

    def get_group_by_name(self, standard_name: str) -> Optional[IndicatorGroup]:
        """
        根据标准名获取分组

        Args:
            standard_name: 标准指标名

        Returns:
            对应的 IndicatorGroup，若不存在返回 None
        """
        for group in self._groups:
            if group.standard_name == standard_name:
                return group
        return None

    def merge_groups(self, group1: IndicatorGroup, group2: IndicatorGroup) -> IndicatorGroup:
        """
        合并两个指标组

        Args:
            group1: 第一个组
            group2: 第二个组

        Returns:
            合并后的新 IndicatorGroup
        """
        # 合并指标列表（去重）
        all_indicators = list(group1.indicators)
        for ind in group2.indicators:
            if ind not in all_indicators:
                all_indicators.append(ind)

        # 合并 matched_names
        merged_matched_names = dict(group1.matched_names)
        for system, names in group2.matched_names.items():
            if system in merged_matched_names:
                # 合并名称列表（去重）
                for name in names:
                    if name not in merged_matched_names[system]:
                        merged_matched_names[system].append(name)
            else:
                merged_matched_names[system] = names

        # 选择标准名（优先选择更短的，更可能是标准名）
        standard_name = group1.standard_name if len(group1.standard_name) <= len(group2.standard_name) else group2.standard_name

        merged_group = IndicatorGroup(
            standard_name=standard_name,
            indicators=all_indicators,
            matched_names=merged_matched_names
        )

        logger.debug(f"合并分组: {group1.standard_name} + {group2.standard_name} -> {standard_name}")

        return merged_group

    def _make_indicator_key(self, indicator: Indicator) -> str:
        """生成指标唯一标识键"""
        return f"{indicator.name}|{indicator.source_system}"

    def _make_indicator_key_by_name(self, name: str, source_system: str) -> str:
        """根据名称和系统生成指标唯一标识键"""
        return f"{name}|{source_system}"

    def _select_standard_name(self, names: List[str]) -> str:
        """
        从名称列表中选择最具代表性的作为标准名

        策略：
        1. 如果有同义词典中的标准名，优先使用
        2. 否则选择最短的名称

        Args:
            names: 名称列表

        Returns:
            标准名
        """
        # 检查同义词标准名
        synonym_index = self.fuzzy_matcher._synonym_index
        for name in names:
            normalized = self.fuzzy_matcher.normalize(name)
            if synonym_index.get(normalized) == normalized:
                return name

        # 选择最短的名称
        return min(names, key=len)

    def _build_indicator_to_group_map(self):
        """构建指标到分组的映射"""
        self._indicator_to_group.clear()
        for group in self._groups:
            for ind in group.indicators:
                key = self._make_indicator_key(ind)
                self._indicator_to_group[key] = group

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取分组统计信息

        Returns:
            统计信息字典
        """
        total_groups = len(self._groups)
        cross_system = len(self.get_cross_system_groups())
        single_system = len(self.get_single_system_groups())

        # 按系统统计
        system_stats: Dict[str, int] = defaultdict(int)
        for group in self._groups:
            for ind in group.indicators:
                system_stats[ind.source_system] += 1

        # 组大小分布
        group_sizes: Dict[int, int] = defaultdict(int)
        for group in self._groups:
            group_sizes[len(group.indicators)] += 1

        return {
            "total_groups": total_groups,
            "cross_system_groups": cross_system,
            "single_system_groups": single_system,
            "system_statistics": dict(system_stats),
            "group_size_distribution": dict(group_sizes),
            "total_indicators": sum(len(g.indicators) for g in self._groups)
        }

    def filter_groups(self, min_indicators: int = 1,
                      max_indicators: Optional[int] = None,
                      systems: Optional[List[str]] = None) -> List[IndicatorGroup]:
        """
        按条件过滤分组

        Args:
            min_indicators: 最少指标数
            max_indicators: 最多指标数
            systems: 必须包含的系统列表

        Returns:
            符合条件的 IndicatorGroup 列表
        """
        filtered = []

        for group in self._groups:
            # 检查指标数量
            if len(group.indicators) < min_indicators:
                continue
            if max_indicators is not None and len(group.indicators) > max_indicators:
                continue

            # 检查系统
            if systems:
                group_systems = set(ind.source_system for ind in group.indicators)
                if not all(s in group_systems for s in systems):
                    continue

            filtered.append(group)

        return filtered