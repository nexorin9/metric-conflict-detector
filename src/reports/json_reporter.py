"""
JSON格式冲突检测报告生成器

将冲突检测结果序列化为JSON格式，包含冲突指标列表、详情、溯源分析等。
"""

import json
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path

from src.models import ConflictRecord, IndicatorGroup

logger = logging.getLogger(__name__)


class JsonReporter:
    """
    JSON报告生成器

    将冲突检测结果生成为结构化的JSON报告，便于程序处理和二次分析。
    """

    def __init__(self):
        """初始化JSON报告生成器"""
        self._report_data: Dict[str, Any] = {}
        logger.debug("JsonReporter 初始化完成")

    def generate(
        self,
        conflicts: List[ConflictRecord],
        groups: List[IndicatorGroup],
        output_path: str
    ) -> str:
        """
        生成JSON格式冲突检测报告

        Args:
            conflicts: ConflictRecord 列表
            groups: IndicatorGroup 列表
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        logger.info(f"生成JSON报告: {output_path}")

        # 构建报告数据
        self._report_data = self._build_report(conflicts, groups)

        # 确保输出目录存在
        output_dir = Path(output_path).parent
        output_dir.mkdir(parents=True, exist_ok=True)

        # 写入JSON文件
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(self._report_data, f, ensure_ascii=False, indent=2)

        logger.info(f"JSON报告已生成: {output_path}")

        return output_path

    def _build_report(
        self,
        conflicts: List[ConflictRecord],
        groups: List[IndicatorGroup]
    ) -> Dict[str, Any]:
        """
        构建报告数据

        Args:
            conflicts: ConflictRecord 列表
            groups: IndicatorGroup 列表

        Returns:
            报告数据字典
        """
        # 统计信息
        stats = self._calculate_statistics(conflicts, groups)

        # 按风险等级分组
        conflicts_by_level = self._group_by_risk_level(conflicts)

        # 报告主体结构
        report = {
            "report_info": {
                "title": "医院指标口径冲突检测报告",
                "subtitle": "Metric Conflict Detection Report",
                "version": "1.0.0",
                "generated_at": datetime.now().isoformat(),
                "generator": "metric-conflict-detector",
            },
            "statistics": stats,
            "conflicts_by_level": conflicts_by_level,
            "conflicts": [self._serialize_conflict(c) for c in conflicts],
            "groups": [self._serialize_group(g) for g in groups],
        }

        return report

    def _calculate_statistics(
        self,
        conflicts: List[ConflictRecord],
        groups: List[IndicatorGroup]
    ) -> Dict[str, Any]:
        """
        计算统计信息

        Args:
            conflicts: ConflictRecord 列表
            groups: IndicatorGroup 列表

        Returns:
            统计信息字典
        """
        # 汇总各系统
        all_systems = set()
        for g in groups:
            for ind in g.indicators:
                all_systems.add(ind.source_system)

        # 冲突风险分布
        risk_distribution = {"high": 0, "medium": 0, "low": 0}
        for c in conflicts:
            risk_distribution[c.risk_level] = risk_distribution.get(c.risk_level, 0) + 1

        # 差异率统计
        difference_rates = [c.difference_rate for c in conflicts]
        avg_diff_rate = sum(difference_rates) / len(difference_rates) if difference_rates else 0.0
        max_diff_rate = max(difference_rates) if difference_rates else 0.0
        min_diff_rate = min(difference_rates) if difference_rates else 0.0

        # 跨系统指标统计
        cross_system_groups = [g for g in groups if len(set(ind.source_system for ind in g.indicators)) > 1]
        single_system_groups = [g for g in groups if len(set(ind.source_system for ind in g.indicators)) == 1]

        return {
            "total_indicators": sum(len(g.indicators) for g in groups),
            "total_groups": len(groups),
            "total_conflicts": len(conflicts),
            "total_systems": len(all_systems),
            "systems": sorted(list(all_systems)),
            "risk_distribution": risk_distribution,
            "difference_rate": {
                "average": round(avg_diff_rate, 2),
                "max": round(max_diff_rate, 2),
                "min": round(min_diff_rate, 2),
            },
            "cross_system_groups": len(cross_system_groups),
            "single_system_groups": len(single_system_groups),
        }

    def _group_by_risk_level(
        self,
        conflicts: List[ConflictRecord]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        按风险等级分组冲突

        Args:
            conflicts: ConflictRecord 列表

        Returns:
            {风险等级: [冲突记录]} 字典
        """
        grouped: Dict[str, List[Dict[str, Any]]] = {
            "high": [],
            "medium": [],
            "low": [],
        }

        for c in conflicts:
            if c.risk_level in grouped:
                grouped[c.risk_level].append({
                    "indicator_name": c.indicator_name,
                    "difference_rate": round(c.difference_rate, 2),
                    "involved_systems": c.involved_systems,
                })

        # 每个等级内按差异率降序排列
        for level in grouped:
            grouped[level].sort(key=lambda x: x["difference_rate"], reverse=True)

        return grouped

    def _serialize_conflict(self, conflict: ConflictRecord) -> Dict[str, Any]:
        """
        序列化冲突记录

        Args:
            conflict: ConflictRecord 对象

        Returns:
            序列化后的字典
        """
        return {
            "indicator_name": conflict.indicator_name,
            "involved_systems": conflict.involved_systems,
            "values": self._serialize_values(conflict.values),
            "definition_diff": conflict.definition_diff,
            "difference_rate": round(conflict.difference_rate, 2),
            "risk_level": conflict.risk_level,
            "possible_reasons": conflict.possible_reasons,
            "lineage_analysis": conflict.lineage_analysis,
            "recommendations": conflict.recommendations,
        }

    def _serialize_values(self, values: Dict[str, Any]) -> Dict[str, Any]:
        """
        序列化数值字典，处理特殊类型

        Args:
            values: {系统名: 数值} 字典

        Returns:
            序列化后的字典
        """
        serialized = {}
        for system, value in values.items():
            if isinstance(value, float):
                serialized[system] = round(value, 4)
            elif isinstance(value, (int, str)):
                serialized[system] = value
            else:
                serialized[system] = str(value)
        return serialized

    def _serialize_group(self, group: IndicatorGroup) -> Dict[str, Any]:
        """
        序列化指标组

        Args:
            group: IndicatorGroup 对象

        Returns:
            序列化后的字典
        """
        return {
            "standard_name": group.standard_name,
            "indicator_count": len(group.indicators),
            "systems": list(set(ind.source_system for ind in group.indicators)),
            "indicators": [self._serialize_indicator(ind) for ind in group.indicators],
            "matched_names": group.matched_names,
            "has_conflict": group.conflict_record is not None,
        }

    def _serialize_indicator(self, indicator: Any) -> Dict[str, Any]:
        """
        序列化指标对象（支持 to_dict 方法或手动序列化）

        Args:
            indicator: Indicator 对象

        Returns:
            序列化后的字典
        """
        if hasattr(indicator, "to_dict"):
            return indicator.to_dict()

        # 手动序列化（兜底）
        return {
            "name": indicator.name,
            "value": indicator.value,
            "source_system": indicator.source_system,
            "definition": getattr(indicator, "definition", ""),
            "formula": getattr(indicator, "formula", ""),
            "unit": getattr(indicator, "unit", ""),
        }

    def get_report_data(self) -> Dict[str, Any]:
        """
        获取已生成的报告数据

        Returns:
            报告数据字典
        """
        return self._report_data.copy()

    def to_json_string(self) -> str:
        """
        将报告数据转为JSON字符串

        Returns:
            JSON字符串
        """
        return json.dumps(self._report_data, ensure_ascii=False, indent=2)