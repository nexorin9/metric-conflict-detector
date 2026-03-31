"""
HTML格式冲突检测报告生成器

使用Jinja2模板引擎生成可视化HTML报告，包含冲突摘要表格、指标详情卡片、
差异热力图和系统覆盖度概览。
"""

import logging
from datetime import datetime
from typing import List, Dict, Any, Optional
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.models import ConflictRecord, IndicatorGroup

logger = logging.getLogger(__name__)


class HtmlReporter:
    """
    HTML报告生成器

    使用Jinja2模板引擎生成交互式HTML报告，支持Bootstrap 5样式和Plotly.js图表。
    """

    def __init__(self, template_dir: Optional[str] = None):
        """
        初始化HTML报告生成器

        Args:
            template_dir: 模板目录路径，默认为项目根目录下的 templates/
        """
        if template_dir is None:
            # 默认使用项目根目录下的 templates 目录
            # html_reporter.py 在 src/reports/ 下，所以 parent.parent 得到 src/ 的父级即项目根目录
            template_dir = Path(__file__).parent.parent.parent / "templates"

        self.template_dir = Path(template_dir)

        if not self.template_dir.exists():
            logger.warning(f"模板目录不存在: {self.template_dir}，将尝试创建")
            self.template_dir.mkdir(parents=True, exist_ok=True)

        # 初始化Jinja2环境
        self.env = Environment(
            loader=FileSystemLoader(str(self.template_dir)),
            autoescape=select_autoescape(['html', 'xml']),
            trim_blocks=True,
            lstrip_blocks=True
        )

        logger.debug(f"HtmlReporter 初始化完成，模板目录: {self.template_dir}")

    def generate(
        self,
        conflicts: List[ConflictRecord],
        groups: List[IndicatorGroup],
        output_path: str
    ) -> str:
        """
        生成HTML格式冲突检测报告

        Args:
            conflicts: ConflictRecord 列表
            groups: IndicatorGroup 列表
            output_path: 输出文件路径

        Returns:
            输出文件路径
        """
        logger.info(f"生成HTML报告: {output_path}")

        # 构建报告数据
        report_data = self._build_report_data(conflicts, groups)

        # 渲染模板
        template = self.env.get_template("report.html")
        html_content = template.render(**report_data)

        # 确保输出目录存在
        output_dir = Path(output_path).parent
        output_dir.mkdir(parents=True, exist_ok=True)

        # 写入HTML文件
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)

        logger.info(f"HTML报告已生成: {output_path}")

        return output_path

    def _build_report_data(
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

        # 报告基本信息
        report_info = {
            "title": "医院指标口径冲突检测报告",
            "subtitle": "Metric Conflict Detection Report",
            "version": "1.0.0",
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "generator": "metric-conflict-detector",
        }

        # 冲突列表序列化
        conflicts_data = [self._serialize_conflict(c) for c in conflicts]

        # 指标组序列化
        groups_data = [self._serialize_group(g) for g in groups]

        return {
            "report_info": report_info,
            "statistics": stats,
            "conflicts": conflicts_data,
            "groups": groups_data,
        }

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
            "systems_count": len(conflict.involved_systems),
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
        序列化指标对象

        Args:
            indicator: Indicator 对象

        Returns:
            序列化后的字典
        """
        if hasattr(indicator, "to_dict"):
            return indicator.to_dict()

        return {
            "name": indicator.name,
            "value": indicator.value,
            "source_system": indicator.source_system,
            "definition": getattr(indicator, "definition", ""),
            "formula": getattr(indicator, "formula", ""),
            "unit": getattr(indicator, "unit", ""),
        }