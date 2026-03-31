"""
口径差异检测引擎
核心逻辑：对于每个指标组，比较各系统数值是否在容忍阈值内，检测数值异常、类型不匹配、单位不一致
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from src.models import Indicator, IndicatorGroup, ConflictRecord, DataType

logger = logging.getLogger(__name__)


class ComparisonType(Enum):
    """数值比对类型"""
    PERCENTAGE = "percentage"  # 百分比差异（默认）
    ABSOLUTE = "absolute"  # 绝对值差异
    RATIO = "ratio"  # 比率差异


class RiskLevel(Enum):
    """风险等级"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class DetectionConfig:
    """检测配置"""
    threshold: float = 5.0  # 默认容忍阈值（百分比）
    comparison_type: ComparisonType = ComparisonType.PERCENTAGE
    absolute_threshold: float = 0.01  # 绝对值阈值（用于百分比类型数据）
    enable_unit_check: bool = True  # 是否启用单位不一致检测
    min_systems_for_conflict: int = 2  # 检测冲突的最少系统数


class ConflictDetector:
    """
    口径差异检测器

    对每个指标组，比较来自不同系统的指标数值，检测口径冲突。

    支持：
    - 可配置容忍阈值（百分比、绝对值、比率）
    - 多类型数值比对
    - 单位不一致检测
    - 风险等级评估
    """

    def __init__(self, config: Optional[DetectionConfig] = None):
        """
        初始化冲突检测器

        Args:
            config: 检测配置，若不提供则使用默认配置
        """
        self.config = config or DetectionConfig()
        self._detection_results: List[ConflictRecord] = []
        logger.debug(f"ConflictDetector 初始化完成: threshold={self.config.threshold}, "
                    f"comparison_type={self.config.comparison_type.value}")

    def detect(self, groups: List[IndicatorGroup]) -> List[ConflictRecord]:
        """
        对指标组列表进行冲突检测

        Args:
            groups: IndicatorGroup 列表

        Returns:
            ConflictRecord 列表
        """
        self._detection_results = []

        logger.info(f"开始冲突检测: {len(groups)} 个指标组")

        for group in groups:
            conflict_record = self._detect_group_conflict(group)
            if conflict_record:
                self._detection_results.append(conflict_record)
                group.conflict_record = conflict_record
                logger.debug(f"检测到冲突: {group.standard_name}")

        logger.info(f"冲突检测完成: {len(self._detection_results)} 个冲突")

        return self._detection_results

    def _detect_group_conflict(self, group: IndicatorGroup) -> Optional[ConflictRecord]:
        """
        检测单个指标组的冲突

        Args:
            group: 指标组

        Returns:
            ConflictRecord，若无冲突则返回 None
        """
        if len(group.indicators) < self.config.min_systems_for_conflict:
            return None

        # 按来源系统收集指标
        system_indicators: Dict[str, Indicator] = {}
        for ind in group.indicators:
            system_indicators[ind.source_system] = ind

        if len(system_indicators) < self.config.min_systems_for_conflict:
            return None

        # 检测单位不一致
        units = set(ind.unit for ind in group.indicators if ind.unit)
        unit_conflict = len(units) > 1 if self.config.enable_unit_check else False

        # 收集有效数值
        valid_indicators = [ind for ind in group.indicators
                            if ind.value is not None and self._is_numeric(ind.value)]

        if len(valid_indicators) < self.config.min_systems_for_conflict:
            return None

        # 计算数值差异
        values: Dict[str, Any] = {ind.source_system: ind.value for ind in valid_indicators}
        difference_rate = self._calculate_difference_rate(valid_indicators)

        # 判断是否有冲突
        has_conflict = self._is_conflict(difference_rate, unit_conflict)

        if not has_conflict:
            return None

        # 生成冲突记录
        definition_diff = self._generate_definition_diff(group)
        risk_level = self._calculate_risk_level(difference_rate, unit_conflict)
        possible_reasons = self._analyze_possible_reasons(group, difference_rate, unit_conflict)
        recommendations = self._generate_recommendations(group, difference_rate, unit_conflict)

        conflict_record = ConflictRecord(
            indicator_name=group.standard_name,
            involved_systems=list(system_indicators.keys()),
            values=values,
            definition_diff=definition_diff,
            difference_rate=difference_rate,
            risk_level=risk_level,
            possible_reasons=possible_reasons,
            lineage_analysis="",  # 由 LineageAnalyzer 补充
            recommendations=recommendations
        )

        return conflict_record

    def _is_numeric(self, value: Any) -> bool:
        """判断值是否为数值类型"""
        try:
            float(value)
            return True
        except (TypeError, ValueError):
            return False

    def _calculate_difference_rate(self, indicators: List[Indicator]) -> float:
        """
        计算指标间的差异率

        Args:
            indicators: 指标列表

        Returns:
            差异率（百分比）
        """
        if not indicators:
            return 0.0

        numeric_values = []
        for ind in indicators:
            try:
                numeric_values.append(float(ind.value))
            except (TypeError, ValueError):
                continue

        if len(numeric_values) < 2:
            return 0.0

        max_val = max(numeric_values)
        min_val = min(numeric_values)

        if max_val == min_val:
            return 0.0

        # 根据数据类型选择比对方式
        data_types = set(ind.data_type for ind in indicators)

        if DataType.PERCENTAGE in data_types or DataType.RATIO in data_types:
            # 百分比或比率类型：计算相对于最大值的百分比差异
            # 例如 95.0 和 94.5，差异为 0.5/95.0 * 100 ≈ 0.53%
            return abs(max_val - min_val) / max_val * 100
        else:
            # 数值类型：计算相对于均值的百分比差异
            mean_val = sum(numeric_values) / len(numeric_values)
            if mean_val == 0:
                return 100.0 if max_val != min_val else 0.0

            max_diff = max(abs(v - mean_val) for v in numeric_values)
            return (max_diff / abs(mean_val)) * 100

    def _is_conflict(self, difference_rate: float, unit_conflict: bool) -> bool:
        """
        判断是否存在冲突

        Args:
            difference_rate: 差异率
            unit_conflict: 单位是否不一致

        Returns:
            是否存在冲突
        """
        if unit_conflict:
            return True

        if self.config.comparison_type == ComparisonType.PERCENTAGE:
            return difference_rate > self.config.threshold
        elif self.config.comparison_type == ComparisonType.ABSOLUTE:
            return difference_rate > self.config.absolute_threshold * 100
        else:
            # RATIO 类型
            return difference_rate > self.config.threshold

    def _generate_definition_diff(self, group: IndicatorGroup) -> str:
        """
        生成口径差异描述

        Args:
            group: 指标组

        Returns:
            差异描述文本
        """
        descriptions = []
        for ind in group.indicators:
            if ind.definition:
                desc = f"[{ind.source_system}] {ind.definition}"
                if ind.formula:
                    desc += f" (公式: {ind.formula})"
                descriptions.append(desc)

        if descriptions:
            return " | ".join(descriptions)
        return f"同一指标'{group.standard_name}'在多个系统中数值存在差异"

    def _calculate_risk_level(self, difference_rate: float, unit_conflict: bool) -> str:
        """
        计算风险等级

        Args:
            difference_rate: 差异率
            unit_conflict: 单位是否不一致

        Returns:
            风险等级 (high/medium/low)
        """
        if unit_conflict:
            return RiskLevel.HIGH.value

        # 根据差异率评估风险
        if difference_rate > self.config.threshold * 2:
            return RiskLevel.HIGH.value
        elif difference_rate > self.config.threshold:
            return RiskLevel.MEDIUM.value
        else:
            return RiskLevel.LOW.value

    def _analyze_possible_reasons(self, group: IndicatorGroup,
                                   difference_rate: float,
                                   unit_conflict: bool) -> List[str]:
        """
        分析可能的冲突原因

        Args:
            group: 指标组
            difference_rate: 差异率
            unit_conflict: 单位是否不一致

        Returns:
            可能原因列表
        """
        reasons = []

        if unit_conflict:
            units = set(ind.unit for ind in group.indicators if ind.unit)
            reasons.append(f"单位定义不一致: {', '.join(units)}")

        # 分析计算公式差异
        formulas = set(ind.formula for ind in group.indicators if ind.formula)
        if len(formulas) > 1:
            reasons.append("计算公式存在差异")

        # 分析数据来源差异
        sources = set(ind.source_system for ind in group.indicators)
        if len(sources) > 1:
            reasons.append(f"数据来源不同: {', '.join(sources)}")

        # 分析刷新频率差异
        frequencies = set(ind.refresh_frequency for ind in group.indicators)
        if len(frequencies) > 1:
            reasons.append("数据刷新频率不一致")

        # 分析时间窗口差异
        timestamps = [ind.timestamp for ind in group.indicators if ind.timestamp]
        if len(timestamps) >= 2:
            time_diffs = []
            for i in range(len(timestamps) - 1):
                if timestamps[i] and timestamps[i + 1]:
                    diff = abs((timestamps[i] - timestamps[i + 1]).total_seconds())
                    time_diffs.append(diff)
            if time_diffs and max(time_diffs) > 86400:  # 超过1天
                reasons.append("数据时间窗口不一致")

        if not reasons:
            reasons.append("口径定义存在差异，需进一步核实")

        return reasons

    def _generate_recommendations(self, group: IndicatorGroup,
                                   difference_rate: float,
                                   unit_conflict: bool) -> List[str]:
        """
        生成处理建议

        Args:
            group: 指标组
            difference_rate: 差异率
            unit_conflict: 单位是否不一致

        Returns:
            建议列表
        """
        recommendations = []

        if unit_conflict:
            recommendations.append("统一各系统间的指标单位定义")

        recommendations.append(f"核实'{group.standard_name}'在各系统中的计算口径")

        if difference_rate > self.config.threshold * 2:
            recommendations.append("差异率过高，建议优先核查数据来源的准确性")
            recommendations.append("联系各系统负责人确认指标定义是否一致")

        recommendations.append("建立指标口径台账，明确各系统的统计口径")
        recommendations.append("定期进行跨系统数据对账，确保数据一致性")

        return recommendations

    def get_conflicts_by_level(self, level: str) -> List[ConflictRecord]:
        """
        按风险等级获取冲突记录

        Args:
            level: 风险等级 (high/medium/low)

        Returns:
            对应等级的冲突记录列表
        """
        return [c for c in self._detection_results if c.risk_level == level]

    def get_statistics(self) -> Dict[str, Any]:
        """
        获取检测统计信息

        Returns:
            统计信息字典
        """
        total = len(self._detection_results)
        by_level = {
            RiskLevel.HIGH.value: len(self.get_conflicts_by_level(RiskLevel.HIGH.value)),
            RiskLevel.MEDIUM.value: len(self.get_conflicts_by_level(RiskLevel.MEDIUM.value)),
            RiskLevel.LOW.value: len(self.get_conflicts_by_level(RiskLevel.LOW.value)),
        }

        avg_difference = 0.0
        if total > 0:
            avg_difference = sum(c.difference_rate for c in self._detection_results) / total

        return {
            "total_conflicts": total,
            "by_risk_level": by_level,
            "average_difference_rate": avg_difference,
            "max_difference_rate": max((c.difference_rate for c in self._detection_results), default=0.0),
            "min_difference_rate": min((c.difference_rate for c in self._detection_results), default=0.0),
        }


class UnitConverter:
    """
    单位转换器

    提供常用单位转换功能，辅助检测单位不一致
    """

    # 常用单位转换关系
    CONVERSION_RATIOS = {
        # 百分比类
        ("%", "percent"): 1.0,
        ("percent", "%"): 1.0,
        # 天数类
        ("day", "days"): 1.0,
        ("天", "日"): 1.0,
        # 货币类（人民币）
        ("元", "¥"): 1.0,
        ("¥", "元"): 1.0,
        ("万元", "元"): 10000.0,
        # 数量级
        ("K", "k"): 1000.0,
        ("千", "k"): 1000.0,
        ("万", "w"): 10000.0,
    }

    @classmethod
    def are_compatible(cls, unit1: str, unit2: str) -> bool:
        """
        判断两个单位是否兼容

        Args:
            unit1: 单位1
            unit2: 单位2

        Returns:
            是否兼容
        """
        if not unit1 or not unit2:
            return True  # 空单位视为兼容

        # 精确匹配
        if unit1 == unit2:
            return True

        # 标准化后匹配
        norm1 = unit1.lower().strip()
        norm2 = unit2.lower().strip()
        if norm1 == norm2:
            return True

        # 转换关系匹配
        key = (norm1, norm2)
        if key in cls.CONVERSION_RATIOS:
            return True

        reverse_key = (norm2, norm1)
        if reverse_key in cls.CONVERSION_RATIOS:
            return True

        return False

    @classmethod
    def convert(cls, value: float, from_unit: str, to_unit: str) -> Optional[float]:
        """
        单位转换

        Args:
            value: 数值
            from_unit: 源单位
            to_unit: 目标单位

        Returns:
            转换后的数值，若无法转换则返回 None
        """
        if from_unit == to_unit:
            return value

        key = (from_unit.lower(), to_unit.lower())
        if key in cls.CONVERSION_RATIOS:
            return value * cls.CONVERSION_RATIOS[key]

        reverse_key = (to_unit.lower(), from_unit.lower())
        if reverse_key in cls.CONVERSION_RATIOS:
            return value / cls.CONVERSION_RATIOS[reverse_key]

        return None
