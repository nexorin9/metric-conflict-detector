"""
口径溯源分析模块

对每个冲突指标，分析其可能的口径差异原因，输出溯源分析报告文本。
"""

import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import re

from src.models import Indicator, IndicatorGroup, ConflictRecord, DataType, RefreshFrequency

logger = logging.getLogger(__name__)


@dataclass
class LineageAnalysisResult:
    """溯源分析结果"""
    indicator_name: str
    root_cause: str  # 根本原因
    formula_analysis: str  # 计算公式分析
    time_window_analysis: str  # 时间窗口分析
    denominator_analysis: str  # 分母定义分析
    data_source_analysis: str  # 数据来源分析
    summary: str  # 汇总描述
    confidence: float  # 分析置信度 (0-1)


class LineageAnalyzer:
    """
    口径溯源分析器

    对冲突指标进行溯源分析，识别口径差异的根本原因。

    分析维度：
    - 计算公式差异
    - 时间窗口差异
    - 分母定义差异
    - 数据来源差异
    """

    def __init__(self):
        """初始化溯源分析器"""
        self._analysis_results: Dict[str, LineageAnalysisResult] = {}
        logger.debug("LineageAnalyzer 初始化完成")

    def analyze(self, conflict_record: ConflictRecord) -> str:
        """
        对冲突记录进行溯源分析

        Args:
            conflict_record: 冲突记录

        Returns:
            溯源分析文本
        """
        result = self._analyze_conflict(conflict_record)
        self._analysis_results[conflict_record.indicator_name] = result

        # 更新 conflict_record 的 lineage_analysis 字段
        conflict_record.lineage_analysis = result.summary

        logger.debug(f"溯源分析完成: {conflict_record.indicator_name}, confidence={result.confidence:.2f}")

        return result.summary

    def analyze_batch(self, conflict_records: List[ConflictRecord]) -> Dict[str, str]:
        """
        批量分析冲突记录

        Args:
            conflict_records: 冲突记录列表

        Returns:
            {指标名: 溯源分析文本} 字典
        """
        results = {}
        for record in conflict_records:
            results[record.indicator_name] = self.analyze(record)
        return results

    def _analyze_conflict(self, record: ConflictRecord) -> LineageAnalysisResult:
        """
        执行溯源分析

        Args:
            record: 冲突记录

        Returns:
            溯源分析结果
        """
        # 获取指标组信息
        indicators = self._get_indicators_from_values(record)

        # 各维度分析
        formula_analysis = self._analyze_formula_differences(indicators)
        time_window_analysis = self._analyze_time_window_differences(indicators)
        denominator_analysis = self._analyze_denominator_differences(indicators)
        data_source_analysis = self._analyze_data_source_differences(indicators)

        # 确定根本原因
        root_cause = self._determine_root_cause(
            formula_analysis,
            time_window_analysis,
            denominator_analysis,
            data_source_analysis
        )

        # 计算置信度
        confidence = self._calculate_confidence(
            formula_analysis,
            time_window_analysis,
            denominator_analysis,
            data_source_analysis
        )

        # 生成汇总
        summary = self._generate_summary(
            record.indicator_name,
            root_cause,
            formula_analysis,
            time_window_analysis,
            denominator_analysis,
            data_source_analysis
        )

        return LineageAnalysisResult(
            indicator_name=record.indicator_name,
            root_cause=root_cause,
            formula_analysis=formula_analysis,
            time_window_analysis=time_window_analysis,
            denominator_analysis=denominator_analysis,
            data_source_analysis=data_source_analysis,
            summary=summary,
            confidence=confidence
        )

    def _get_indicators_from_values(self, record: ConflictRecord) -> List[Indicator]:
        """
        从 ConflictRecord 中提取 Indicator 列表

        由于 ConflictRecord 只有值信息，需要通过 involved_systems 推断
        这里返回一个简化的 Indicator 列表
        """
        # 从 possible_reasons 中提取系统信息
        indicators = []
        for system in record.involved_systems:
            value = record.values.get(system)
            ind = Indicator(
                name=record.indicator_name,
                value=value,
                source_system=system
            )
            indicators.append(ind)
        return indicators

    def _analyze_formula_differences(self, indicators: List[Indicator]) -> str:
        """
        分析计算公式差异

        Args:
            indicators: 指标列表

        Returns:
            公式差异分析文本
        """
        formulas = {}
        for ind in indicators:
            if ind.formula:
                formulas[ind.source_system] = ind.formula

        if len(formulas) <= 1:
            return "各系统计算公式一致或未提供公式信息"

        # 分析不同公式
        unique_formulas = list(set(formulas.values()))
        if len(unique_formulas) == 1:
            return "各系统使用相同公式，但参数定义可能不同"

        # 提取公式特征
        formula_features = []
        for system, formula in formulas.items():
            # 尝试提取关键参数
            params = self._extract_formula_params(formula)
            if params:
                formula_features.append(f"{system}: {formula} (含参数: {', '.join(params)})")
            else:
                formula_features.append(f"{system}: {formula}")

        return "计算公式存在差异:\n" + "\n".join(formula_features)

    def _extract_formula_params(self, formula: str) -> List[str]:
        """
        从公式中提取参数

        Args:
            formula: 计算公式字符串

        Returns:
            参数列表
        """
        # 匹配常见参数模式
        patterns = [
            r'([A-Z_]+(?:\[\d+\])?)',  # 大写变量如 SUM[], AVG[], COUNT[]
            r'([a-z_]+(?:\d+)?)',  # 小写变量如 value1, value2
            r'\(([^)]+)\)',  # 括号内内容
        ]

        params = []
        for pattern in patterns:
            matches = re.findall(pattern, formula)
            params.extend([m for m in matches if len(m) > 1])

        # 过滤常见关键词
        keywords = {'SUM', 'AVG', 'COUNT', 'MAX', 'MIN', 'IF', 'AND', 'OR', 'NOT', 'TRUE', 'FALSE'}
        params = [p for p in params if p.upper() not in keywords and p not in ['+', '-', '*', '/', '(', ')']]

        return list(set(params))[:5]  # 最多返回5个参数

    def _analyze_time_window_differences(self, indicators: List[Indicator]) -> str:
        """
        分析时间窗口差异

        Args:
            indicators: 指标列表

        Returns:
            时间窗口差异分析文本
        """
        timestamps = {}
        frequencies = {}

        for ind in indicators:
            if ind.timestamp:
                timestamps[ind.source_system] = ind.timestamp
            if ind.refresh_frequency:
                frequencies[ind.source_system] = ind.refresh_frequency.value

        issues = []

        # 检查时间戳差异
        if len(timestamps) >= 2:
            time_diffs = []
            systems = list(timestamps.keys())
            for i in range(len(systems) - 1):
                for j in range(i + 1, len(systems)):
                    t1, t2 = timestamps[systems[i]], timestamps[systems[j]]
                    if t1 and t2:
                        diff_hours = abs((t1 - t2).total_seconds()) / 3600
                        time_diffs.append((systems[i], systems[j], diff_hours))

            if time_diffs:
                max_diff = max(time_diffs, key=lambda x: x[2])
                if max_diff[2] > 24:
                    issues.append(f"数据时间戳差异显著: {max_diff[0]}与{max_diff[1]}相差{max_diff[2]:.1f}小时")

        # 检查刷新频率差异
        unique_freqs = set(frequencies.values())
        if len(unique_freqs) > 1:
            freq_systems = [f"{sys}({freq})" for sys, freq in frequencies.items()]
            issues.append(f"数据刷新频率不一致: {'; '.join(freq_systems)}")

        if not issues:
            return "时间窗口定义一致"

        return "时间窗口存在差异:\n" + "\n".join(issues)

    def _analyze_denominator_differences(self, indicators: List[Indicator]) -> str:
        """
        分析分母定义差异

        Args:
            indicators: 指标列表

        Returns:
            分母定义差异分析文本
        """
        # 从 definition 和 metadata 中提取分母信息
        denominator_info = {}

        for ind in indicators:
            denom = []
            if ind.definition:
                # 查找"分母"、"除以"、"分子分母"等关键词
                text = ind.definition.lower()
                if '分母' in text or '除以' in text or '/' in text:
                    # 尝试提取分母定义
                    parts = re.split(r'[,，;；]', ind.definition)
                    for part in parts:
                        if '分母' in part or '除以' in part:
                            denom.append(part.strip())

            if ind.metadata and 'denominator' in ind.metadata:
                denom.append(str(ind.metadata['denominator']))

            if denom:
                denominator_info[ind.source_system] = denom

        if len(denominator_info) <= 1:
            return "未检测到明显的分母定义差异"

        # 对比分母
        unique_denoms = []
        for denoms in denominator_info.values():
            unique_denoms.extend(denoms)

        if len(set(unique_denoms)) <= 1:
            return "各系统分母定义一致"

        issues = []
        for system, denoms in denominator_info.items():
            issues.append(f"{system}: {'; '.join(denoms)}")

        return "分母定义存在差异:\n" + "\n".join(issues)

    def _analyze_data_source_differences(self, indicators: List[Indicator]) -> str:
        """
        分析数据来源差异

        Args:
            indicators: 指标列表

        Returns:
            数据来源差异分析文本
        """
        systems = [ind.source_system for ind in indicators]
        unique_systems = set(systems)

        if len(unique_systems) <= 1:
            return "数据来源单一"

        # 分析不同系统的数据采集特点
        source_analysis = []

        # 常见医院系统类型
        system_types = {
            'HIS': ['门诊', '住院', '挂号', '收费', '药房'],
            'EMR': ['病历', '文书', '诊断', '医嘱'],
            '质控': ['质控', '病案', '临床路径'],
            '绩效': ['绩效', '奖金', '考核'],
            '财务': ['财务', '收支', '成本'],
            '医保': ['医保', 'DRG', 'DIP', '结算']
        }

        for system in unique_systems:
            system_type = '其他'
            for stype, keywords in system_types.items():
                if any(kw in system for kw in keywords):
                    system_type = stype
                    break
            source_analysis.append(f"{system}({system_type})")

        return f"数据来源多样: {', '.join(source_analysis)}。不同系统数据采集口径可能存在固有差异。"

    def _determine_root_cause(
        self,
        formula_analysis: str,
        time_window_analysis: str,
        denominator_analysis: str,
        data_source_analysis: str
    ) -> str:
        """
        确定根本原因

        Args:
            formula_analysis: 公式分析结果
            time_window_analysis: 时间窗口分析结果
            denominator_analysis: 分母分析结果
            data_source_analysis: 数据来源分析结果

        Returns:
            根本原因描述
        """
        # 评分各维度问题严重程度
        scores = {
            'formula': 0,
            'time_window': 0,
            'denominator': 0,
            'data_source': 0
        }

        if "差异" in formula_analysis and "一致" not in formula_analysis:
            scores['formula'] = 3
        if "差异" in time_window_analysis and "一致" not in time_window_analysis:
            scores['time_window'] = 2
        if "差异" in denominator_analysis and "一致" not in denominator_analysis:
            scores['denominator'] = 3
        if "多样" in data_source_analysis:
            scores['data_source'] = 1

        # 找出最高分的原因
        max_score = max(scores.values())
        if max_score == 0:
            return "口径定义本身存在差异，具体原因需进一步核实"

        causes = []
        if scores['formula'] == max_score:
            causes.append("计算公式定义不同")
        if scores['time_window'] == max_score:
            causes.append("时间窗口统计口径不同")
        if scores['denominator'] == max_score:
            causes.append("分母统计范围不同")
        if scores['data_source'] == max_score:
            causes.append("数据来源系统间的固有差异")

        return "、".join(causes) if causes else "口径定义存在差异"

    def _calculate_confidence(
        self,
        formula_analysis: str,
        time_window_analysis: str,
        denominator_analysis: str,
        data_source_analysis: str
    ) -> float:
        """
        计算分析置信度

        Args:
            各维度分析结果

        Returns:
            置信度 (0-1)
        """
        confidence = 0.5  # 基础置信度

        # 有明确的公式差异证据
        if "差异" in formula_analysis and "一致" not in formula_analysis:
            confidence += 0.15

        # 有明确的时间窗口差异证据
        if "差异" in time_window_analysis and "一致" not in time_window_analysis:
            confidence += 0.1

        # 有明确的分母差异证据
        if "差异" in denominator_analysis and "一致" not in denominator_analysis:
            confidence += 0.15

        # 有数据来源多样性证据
        if "多样" in data_source_analysis:
            confidence += 0.1

        return min(confidence, 1.0)

    def _generate_summary(
        self,
        indicator_name: str,
        root_cause: str,
        formula_analysis: str,
        time_window_analysis: str,
        denominator_analysis: str,
        data_source_analysis: str
    ) -> str:
        """
        生成溯源分析汇总文本

        Args:
            indicator_name: 指标名
            root_cause: 根本原因
            各维度分析结果

        Returns:
            汇总文本
        """
        lines = [
            f"【{indicator_name}】口径溯源分析",
            f"",
            f"根本原因: {root_cause}",
            f"",
            f"--- 详细分析 ---",
            f"",
        ]

        # 添加各维度分析
        if formula_analysis:
            lines.append(f"1. 计算公式分析:")
            lines.append(f"   {formula_analysis}")
            lines.append(f"")

        if time_window_analysis:
            lines.append(f"2. 时间窗口分析:")
            lines.append(f"   {time_window_analysis}")
            lines.append(f"")

        if denominator_analysis:
            lines.append(f"3. 分母定义分析:")
            lines.append(f"   {denominator_analysis}")
            lines.append(f"")

        if data_source_analysis:
            lines.append(f"4. 数据来源分析:")
            lines.append(f"   {data_source_analysis}")
            lines.append(f"")

        lines.append(f"--- 建议 ---")
        lines.append(f"建议联系各系统负责人，确认指标定义是否一致，")
        lines.append(f"并建立统一的指标口径台账进行管理。")

        return "\n".join(lines)

    def get_analysis_result(self, indicator_name: str) -> Optional[LineageAnalysisResult]:
        """
        获取指定指标的溯源分析结果

        Args:
            indicator_name: 指标名

        Returns:
            溯源分析结果，若不存在则返回 None
        """
        return self._analysis_results.get(indicator_name)

    def get_all_results(self) -> Dict[str, LineageAnalysisResult]:
        """
        获取所有溯源分析结果

        Returns:
            {指标名: 溯源分析结果} 字典
        """
        return self._analysis_results.copy()