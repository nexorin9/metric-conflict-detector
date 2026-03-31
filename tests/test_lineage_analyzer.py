"""
口径溯源分析模块单元测试
"""

import pytest
from datetime import datetime
from src.models import ConflictRecord, Indicator, IndicatorGroup, DataType, RefreshFrequency
from src.detection.lineage_analyzer import LineageAnalyzer, LineageAnalysisResult


class TestLineageAnalyzer:
    """LineageAnalyzer 单元测试"""

    def setup_method(self):
        """测试前置设置"""
        self.analyzer = LineageAnalyzer()

    def test_analyze_basic(self):
        """测试基本溯源分析"""
        record = ConflictRecord(
            indicator_name="床位使用率",
            involved_systems=["HIS", "质控系统"],
            values={"HIS": 95.5, "质控系统": 94.2},
            definition_diff="HIS系统: 实际占用床位数/开放床位数; 质控系统: 占用床位日数/开放床位日数",
            difference_rate=1.37,
            risk_level="medium",
            possible_reasons=["数据来源不同: HIS, 质控系统"],
            lineage_analysis="",
            recommendations=["核实各系统计算口径"]
        )

        result = self.analyzer.analyze(record)

        # 验证返回了分析文本
        assert result is not None
        assert isinstance(result, str)
        assert len(result) > 0
        assert "床位使用率" in result

    def test_analyze_batch(self):
        """测试批量溯源分析"""
        records = [
            ConflictRecord(
                indicator_name="平均住院日",
                involved_systems=["HIS", "绩效系统"],
                values={"HIS": 7.5, "绩效系统": 7.8},
                definition_diff="",
                difference_rate=3.85,
                risk_level="low",
                possible_reasons=[],
                lineage_analysis="",
                recommendations=[]
            ),
            ConflictRecord(
                indicator_name="药占比",
                involved_systems=["HIS", "质控系统", "绩效系统"],
                values={"HIS": 32.5, "质控系统": 33.1, "绩效系统": 31.8},
                definition_diff="",
                difference_rate=3.95,
                risk_level="medium",
                possible_reasons=[],
                lineage_analysis="",
                recommendations=[]
            )
        ]

        results = self.analyzer.analyze_batch(records)

        assert len(results) == 2
        assert "平均住院日" in results
        assert "药占比" in results

    def test_confidence_calculation(self):
        """测试置信度计算"""
        record = ConflictRecord(
            indicator_name="手术量",
            involved_systems=["HIS", "麻醉系统"],
            values={"HIS": 1200, "麻醉系统": 1150},
            definition_diff="",
            difference_rate=4.35,
            risk_level="medium",
            possible_reasons=[],
            lineage_analysis="",
            recommendations=[]
        )

        self.analyzer.analyze(record)
        analysis_result = self.analyzer.get_analysis_result("手术量")

        assert analysis_result is not None
        assert 0 <= analysis_result.confidence <= 1

    def test_get_analysis_result(self):
        """测试获取单个分析结果"""
        record = ConflictRecord(
            indicator_name="门诊人次",
            involved_systems=["HIS"],
            values={"HIS": 50000},
            definition_diff="",
            difference_rate=0,
            risk_level="low",
            possible_reasons=[],
            lineage_analysis="",
            recommendations=[]
        )

        self.analyzer.analyze(record)
        result = self.analyzer.get_analysis_result("门诊人次")

        assert result is not None
        assert result.indicator_name == "门诊人次"

    def test_get_all_results(self):
        """测试获取所有分析结果"""
        record = ConflictRecord(
            indicator_name="床位使用率",
            involved_systems=["HIS", "质控"],
            values={"HIS": 95.0, "质控": 93.0},
            definition_diff="",
            difference_rate=2.1,
            risk_level="medium",
            possible_reasons=[],
            lineage_analysis="",
            recommendations=[]
        )

        self.analyzer.analyze(record)
        all_results = self.analyzer.get_all_results()

        assert len(all_results) == 1
        assert "床位使用率" in all_results

    def test_root_cause_determination(self):
        """测试根本原因判定"""
        record = ConflictRecord(
            indicator_name="耗占比",
            involved_systems=["财务", "绩效"],
            values={"财务": 25.5, "绩效": 24.8},
            definition_diff="财务: 耗材支出/医疗收入; 绩效: 耗材成本/总收入",
            difference_rate=2.8,
            risk_level="low",
            possible_reasons=["计算公式存在差异"],
            lineage_analysis="",
            recommendations=[]
        )

        self.analyzer.analyze(record)
        result = self.analyzer.get_analysis_result("耗占比")

        assert result is not None
        assert result.root_cause is not None
        assert len(result.root_cause) > 0


class TestLineageAnalysisResult:
    """LineageAnalysisResult 数据类测试"""

    def test_result_creation(self):
        """测试结果数据类创建"""
        result = LineageAnalysisResult(
            indicator_name="测试指标",
            root_cause="计算公式不同",
            formula_analysis="公式存在差异",
            time_window_analysis="时间窗口一致",
            denominator_analysis="分母定义一致",
            data_source_analysis="数据来源多样",
            summary="测试汇总",
            confidence=0.75
        )

        assert result.indicator_name == "测试指标"
        assert result.root_cause == "计算公式不同"
        assert result.confidence == 0.75


if __name__ == "__main__":
    pytest.main([__file__, "-v"])