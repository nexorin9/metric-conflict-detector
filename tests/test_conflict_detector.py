"""
口径差异检测引擎 - 单元测试
"""

import pytest
from datetime import datetime
from src.models import Indicator, IndicatorGroup, DataType, RefreshFrequency
from src.detection.conflict_detector import (
    ConflictDetector,
    DetectionConfig,
    ComparisonType,
    RiskLevel,
    UnitConverter,
)


class TestConflictDetector:
    """ConflictDetector 单元测试"""

    def test_no_conflict_when_values_within_threshold(self):
        """测试：数值在阈值内时无冲突"""
        config = DetectionConfig(threshold=10.0)
        detector = ConflictDetector(config)

        indicators = [
            Indicator(name="床位使用率", value=95.0, source_system="HIS",
                     data_type=DataType.PERCENTAGE, unit="%"),
            Indicator(name="床位使用率", value=94.5, source_system="QC",
                     data_type=DataType.PERCENTAGE, unit="%"),
        ]

        group = IndicatorGroup(standard_name="床位使用率", indicators=indicators)

        conflicts = detector.detect([group])

        assert len(conflicts) == 0

    def test_conflict_detected_when_values_exceed_threshold(self):
        """测试：数值超出阈值时检测到冲突"""
        config = DetectionConfig(threshold=5.0)
        detector = ConflictDetector(config)

        indicators = [
            Indicator(name="床位使用率", value=95.0, source_system="HIS",
                     data_type=DataType.PERCENTAGE, unit="%"),
            Indicator(name="床位使用率", value=85.0, source_system="QC",
                     data_type=DataType.PERCENTAGE, unit="%"),
        ]

        group = IndicatorGroup(standard_name="床位使用率", indicators=indicators)

        conflicts = detector.detect([group])

        assert len(conflicts) == 1
        assert conflicts[0].indicator_name == "床位使用率"
        assert "HIS" in conflicts[0].involved_systems
        assert "QC" in conflicts[0].involved_systems

    def test_unit_conflict_detection(self):
        """测试：单位不一致时检测到冲突"""
        config = DetectionConfig(threshold=10.0, enable_unit_check=True)
        detector = ConflictDetector(config)

        indicators = [
            Indicator(name="平均住院日", value=8.5, source_system="HIS",
                     data_type=DataType.NUMBER, unit="天"),
            Indicator(name="平均住院日", value=8.5, source_system="QC",
                     data_type=DataType.NUMBER, unit="日"),
        ]

        group = IndicatorGroup(standard_name="平均住院日", indicators=indicators)

        conflicts = detector.detect([group])

        assert len(conflicts) == 1
        assert conflicts[0].risk_level == RiskLevel.HIGH.value

    def test_risk_level_calculation(self):
        """测试：风险等级计算"""
        # 高差异率 -> 高风险
        config = DetectionConfig(threshold=5.0)
        detector = ConflictDetector(config)

        indicators = [
            Indicator(name="药占比", value=45.0, source_system="HIS",
                     data_type=DataType.PERCENTAGE, unit="%"),
            Indicator(name="药占比", value=30.0, source_system="QC",
                     data_type=DataType.PERCENTAGE, unit="%"),
        ]

        group = IndicatorGroup(standard_name="药占比", indicators=indicators)
        conflicts = detector.detect([group])

        assert len(conflicts) == 1
        assert conflicts[0].risk_level == RiskLevel.HIGH.value

    def test_single_system_no_conflict(self):
        """测试：仅来自单个系统的指标不产生冲突"""
        config = DetectionConfig(threshold=5.0)
        detector = ConflictDetector(config)

        indicators = [
            Indicator(name="床位使用率", value=95.0, source_system="HIS",
                     data_type=DataType.PERCENTAGE, unit="%"),
        ]

        group = IndicatorGroup(standard_name="床位使用率", indicators=indicators)

        conflicts = detector.detect([group])

        assert len(conflicts) == 0

    def test_non_numeric_values_handled(self):
        """测试：非数值型值被正确处理"""
        config = DetectionConfig(threshold=5.0)
        detector = ConflictDetector(config)

        indicators = [
            Indicator(name="状态", value="正常", source_system="HIS",
                     data_type=DataType.TEXT),
            Indicator(name="状态", value="异常", source_system="QC",
                     data_type=DataType.TEXT),
        ]

        group = IndicatorGroup(standard_name="状态", indicators=indicators)

        conflicts = detector.detect([group])

        # 文本类型不参与数值比对，应无冲突
        assert len(conflicts) == 0

    def test_conflict_record_has_recommendations(self):
        """测试：冲突记录包含处理建议"""
        config = DetectionConfig(threshold=5.0)
        detector = ConflictDetector(config)

        indicators = [
            Indicator(name="床位使用率", value=95.0, source_system="HIS",
                     data_type=DataType.PERCENTAGE, unit="%"),
            Indicator(name="床位使用率", value=80.0, source_system="QC",
                     data_type=DataType.PERCENTAGE, unit="%"),
        ]

        group = IndicatorGroup(standard_name="床位使用率", indicators=indicators)

        conflicts = detector.detect([group])

        assert len(conflicts) == 1
        assert len(conflicts[0].recommendations) > 0

    def test_conflict_statistics(self):
        """测试：检测统计信息"""
        config = DetectionConfig(threshold=5.0)
        detector = ConflictDetector(config)

        indicators1 = [
            Indicator(name="床位使用率", value=95.0, source_system="HIS",
                     data_type=DataType.PERCENTAGE, unit="%"),
            Indicator(name="床位使用率", value=80.0, source_system="QC",
                     data_type=DataType.PERCENTAGE, unit="%"),
        ]

        indicators2 = [
            Indicator(name="平均住院日", value=8.0, source_system="HIS",
                     data_type=DataType.NUMBER, unit="天"),
            Indicator(name="平均住院日", value=7.0, source_system="QC",
                     data_type=DataType.NUMBER, unit="天"),
        ]

        group1 = IndicatorGroup(standard_name="床位使用率", indicators=indicators1)
        group2 = IndicatorGroup(standard_name="平均住院日", indicators=indicators2)

        conflicts = detector.detect([group1, group2])

        stats = detector.get_statistics()

        assert stats["total_conflicts"] >= 1
        assert "by_risk_level" in stats


class TestUnitConverter:
    """UnitConverter 单元测试"""

    def test_identical_units_compatible(self):
        """测试：相同单位兼容"""
        assert UnitConverter.are_compatible("%", "%") is True
        assert UnitConverter.are_compatible("天", "天") is True

    def test_empty_units_compatible(self):
        """测试：空单位视为兼容"""
        assert UnitConverter.are_compatible("", "%") is True
        assert UnitConverter.are_compatible("天", "") is True
        assert UnitConverter.are_compatible("", "") is True

    def test_conversion_ratio(self):
        """测试：单位转换比率"""
        assert UnitConverter.are_compatible("万元", "元") is True
        assert UnitConverter.are_compatible("元", "万元") is True

    def test_convert_between_units(self):
        """测试：单位转换"""
        result = UnitConverter.convert(1.0, "万元", "元")
        assert result == 10000.0

        result = UnitConverter.convert(10000.0, "元", "万元")
        assert result == 1.0

    def test_convert_same_unit(self):
        """测试：相同单位转换"""
        result = UnitConverter.convert(5.0, "%", "%")
        assert result == 5.0

    def test_convert_incompatible_returns_none(self):
        """测试：不相容单位返回 None"""
        result = UnitConverter.convert(5.0, "天", "%")
        assert result is None


class TestDetectionConfig:
    """DetectionConfig 单元测试"""

    def test_default_config(self):
        """测试：默认配置"""
        config = DetectionConfig()

        assert config.threshold == 5.0
        assert config.comparison_type == ComparisonType.PERCENTAGE
        assert config.enable_unit_check is True
        assert config.min_systems_for_conflict == 2

    def test_custom_config(self):
        """测试：自定义配置"""
        config = DetectionConfig(
            threshold=10.0,
            comparison_type=ComparisonType.ABSOLUTE,
            absolute_threshold=0.5,
            enable_unit_check=False
        )

        assert config.threshold == 10.0
        assert config.comparison_type == ComparisonType.ABSOLUTE
        assert config.absolute_threshold == 0.5
        assert config.enable_unit_check is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
