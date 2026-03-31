"""
JsonReporter 单元测试
"""

import json
import os
import tempfile
import pytest
from datetime import datetime

from src.models import ConflictRecord, Indicator, IndicatorGroup, DataType
from src.reports.json_reporter import JsonReporter


class TestJsonReporter:
    """JsonReporter 测试类"""

    def setup_method(self):
        """测试前准备"""
        self.reporter = JsonReporter()

        # 创建测试用 ConflictRecord
        self.conflict1 = ConflictRecord(
            indicator_name="床位使用率",
            involved_systems=["HIS", "质控系统", "绩效系统"],
            values={"HIS": 95.5, "质控系统": 94.2, "绩效系统": 93.8},
            definition_diff="HIS按实际占用床位计算，质控系统按出院患者计算",
            difference_rate=1.79,
            risk_level="medium",
            possible_reasons=["计算公式不一致", "数据来源不同"],
            lineage_analysis="床位使用率在三个系统中口径存在差异",
            recommendations=["统一计算公式", "明确数据来源"]
        )

        self.conflict2 = ConflictRecord(
            indicator_name="平均住院日",
            involved_systems=["HIS", "质控系统"],
            values={"HIS": 7.5, "质控系统": 8.2},
            definition_diff="HIS按入院到出院计算",
            difference_rate=9.33,
            risk_level="high",
            possible_reasons=["时间窗口不一致"],
            lineage_analysis="平均住院日计算时间窗口不同",
            recommendations=["统一时间窗口定义"]
        )

        # 创建测试用 IndicatorGroup
        self.group1 = IndicatorGroup(
            standard_name="床位使用率",
            indicators=[
                Indicator(
                    name="床位使用率",
                    value=95.5,
                    source_system="HIS",
                    unit="%",
                    data_type=DataType.PERCENTAGE
                ),
                Indicator(
                    name="床位使用率",
                    value=94.2,
                    source_system="质控系统",
                    unit="%",
                    data_type=DataType.PERCENTAGE
                ),
            ],
            matched_names={"HIS": ["床位使用率"], "质控系统": ["床位使用率"]},
            conflict_record=self.conflict1
        )

        self.group2 = IndicatorGroup(
            standard_name="门诊人次",
            indicators=[
                Indicator(
                    name="门诊人次",
                    value=5000,
                    source_system="HIS",
                    unit="人次",
                    data_type=DataType.COUNT
                ),
            ],
            matched_names={"HIS": ["门诊人次"]},
            conflict_record=None
        )

    def test_reporter_init(self):
        """测试 Reporter 初始化"""
        assert self.reporter is not None
        assert self.reporter._report_data == {}

    def test_generate_json_report(self):
        """测试生成JSON报告"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            result_path = self.reporter.generate(
                conflicts=[self.conflict1, self.conflict2],
                groups=[self.group1, self.group2],
                output_path=output_path
            )

            # 验证文件已生成
            assert os.path.exists(result_path)
            assert result_path == output_path

            # 验证JSON内容
            with open(result_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            # 验证报告结构
            assert "report_info" in report_data
            assert "statistics" in report_data
            assert "conflicts" in report_data
            assert "groups" in report_data
            assert "conflicts_by_level" in report_data

    def test_report_info_fields(self):
        """测试报告信息字段"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1],
                groups=[self.group1],
                output_path=output_path
            )

            with open(output_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            info = report_data["report_info"]
            assert info["title"] == "医院指标口径冲突检测报告"
            assert info["version"] == "1.0.0"
            assert "generated_at" in info

    def test_statistics_calculation(self):
        """测试统计信息计算"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1, self.conflict2],
                groups=[self.group1, self.group2],
                output_path=output_path
            )

            with open(output_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            stats = report_data["statistics"]
            assert stats["total_conflicts"] == 2
            assert stats["total_groups"] == 2
            assert stats["total_indicators"] == 3  # 2 from group1 + 1 from group2
            assert stats["total_systems"] == 2  # HIS, 质控系统 (绩效系统未在指标中)

    def test_conflicts_by_level(self):
        """测试按风险等级分组"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1, self.conflict2],
                groups=[self.group1, self.group2],
                output_path=output_path
            )

            with open(output_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            by_level = report_data["conflicts_by_level"]
            assert len(by_level["high"]) == 1  # 平均住院日
            assert len(by_level["medium"]) == 1  # 床位使用率
            assert len(by_level["low"]) == 0

    def test_conflict_serialization(self):
        """测试冲突记录序列化"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1],
                groups=[self.group1],
                output_path=output_path
            )

            with open(output_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            conflicts = report_data["conflicts"]
            assert len(conflicts) == 1

            c = conflicts[0]
            assert c["indicator_name"] == "床位使用率"
            assert c["involved_systems"] == ["HIS", "质控系统", "绩效系统"]
            assert c["difference_rate"] == 1.79
            assert c["risk_level"] == "medium"
            assert c["possible_reasons"] == ["计算公式不一致", "数据来源不同"]
            assert c["lineage_analysis"] == "床位使用率在三个系统中口径存在差异"
            assert c["recommendations"] == ["统一计算公式", "明确数据来源"]

    def test_group_serialization(self):
        """测试指标组序列化"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1],
                groups=[self.group1, self.group2],
                output_path=output_path
            )

            with open(output_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            groups = report_data["groups"]
            assert len(groups) == 2

            # 检查第一个组
            g1 = groups[0]
            assert g1["standard_name"] == "床位使用率"
            assert g1["indicator_count"] == 2
            assert g1["has_conflict"] is True

            # 检查第二个组
            g2 = groups[1]
            assert g2["standard_name"] == "门诊人次"
            assert g2["indicator_count"] == 1
            assert g2["has_conflict"] is False

    def test_values_serialization(self):
        """测试数值字典序列化"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1],
                groups=[self.group1],
                output_path=output_path
            )

            with open(output_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            c = report_data["conflicts"][0]
            values = c["values"]
            assert values["HIS"] == 95.5
            assert values["质控系统"] == 94.2
            assert values["绩效系统"] == 93.8

    def test_get_report_data(self):
        """测试获取报告数据"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1],
                groups=[self.group1],
                output_path=output_path
            )

            data = self.reporter.get_report_data()
            assert data["report_info"]["title"] == "医院指标口径冲突检测报告"

    def test_to_json_string(self):
        """测试转为JSON字符串"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1],
                groups=[self.group1],
                output_path=output_path
            )

            json_str = self.reporter.to_json_string()
            assert isinstance(json_str, str)
            assert "医院指标口径冲突检测报告" in json_str

    def test_empty_conflicts(self):
        """测试空冲突列表"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "conflict_report.json")

            self.reporter.generate(
                conflicts=[],
                groups=[self.group2],
                output_path=output_path
            )

            with open(output_path, "r", encoding="utf-8") as f:
                report_data = json.load(f)

            assert report_data["statistics"]["total_conflicts"] == 0
            assert len(report_data["conflicts"]) == 0

    def test_nested_output_directory_creation(self):
        """测试嵌套输出目录自动创建"""
        with tempfile.TemporaryDirectory() as tmpdir:
            nested_path = os.path.join(tmpdir, "nested", "deep", "conflict_report.json")

            self.reporter.generate(
                conflicts=[self.conflict1],
                groups=[self.group1],
                output_path=nested_path
            )

            assert os.path.exists(nested_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])