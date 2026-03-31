"""
指标分组与归类模块 - 单元测试
"""

import pytest
from src.models import Indicator, DataType, RefreshFrequency, IndicatorGroup
from src.matching.indicator_grouper import IndicatorGrouper
from src.matching.fuzzy_matcher import FuzzyMatcher


class TestIndicatorGrouper:
    """IndicatorGrouper 单元测试"""

    @pytest.fixture
    def grouper(self):
        """创建默认分组器实例"""
        return IndicatorGrouper(similarity_threshold=80.0)

    @pytest.fixture
    def sample_indicators(self):
        """创建示例指标列表"""
        return [
            Indicator(
                name="床位使用率",
                value=85.5,
                source_system="HIS",
                unit="%",
                data_type=DataType.PERCENTAGE,
            ),
            Indicator(
                name="床位利用率",
                value=82.3,
                source_system="质控系统",
                unit="%",
                data_type=DataType.PERCENTAGE,
            ),
            Indicator(
                name="平均住院日",
                value=7.5,
                source_system="HIS",
                unit="天",
                data_type=DataType.NUMBER,
            ),
            Indicator(
                name="平均住院天数",
                value=7.8,
                source_system="质控系统",
                unit="天",
                data_type=DataType.NUMBER,
            ),
            Indicator(
                name="门诊人次",
                value=50000,
                source_system="HIS",
                unit="人次",
                data_type=DataType.COUNT,
            ),
            Indicator(
                name="手术量",
                value=1200,
                source_system="手术室",
                unit="例",
                data_type=DataType.COUNT,
            ),
        ]

    @pytest.fixture
    def single_system_indicators(self):
        """创建来自同一系统的指标列表"""
        return [
            Indicator(name="床位使用率", value=85.5, source_system="HIS"),
            Indicator(name="平均住院日", value=7.5, source_system="HIS"),
            Indicator(name="门诊人次", value=50000, source_system="HIS"),
        ]

    # ===== group_indicators() 测试 =====

    def test_group_indicators_basic(self, grouper, sample_indicators):
        """测试基本分组功能"""
        groups = grouper.group_indicators(sample_indicators)

        assert len(groups) > 0
        assert len(groups) <= len(sample_indicators)

    def test_group_indicators_synonym(self, grouper, sample_indicators):
        """测试同义词分组（床位使用率 vs 床位利用率）"""
        groups = grouper.group_indicators(sample_indicators)

        # 找到包含床位使用率和床位利用率的组
        bed_groups = [g for g in groups
                      if any("床位" in ind.name for ind in g.indicators)]

        assert len(bed_groups) >= 1
        # 该组应该包含至少2个指标
        bed_group = bed_groups[0]
        assert len(bed_group.indicators) >= 2

    def test_group_indicators_empty(self, grouper):
        """测试空列表"""
        groups = grouper.group_indicators([])
        assert len(groups) == 0

    def test_group_indicators_single_system(self, grouper, single_system_indicators):
        """测试单系统指标分组"""
        groups = grouper.group_indicators(single_system_indicators)

        # 单系统指标应该各自成一组
        assert len(groups) == len(single_system_indicators)

    def test_group_indicators_no_overlap(self, grouper, sample_indicators):
        """测试分组无重叠"""
        groups = grouper.group_indicators(sample_indicators)

        # 统计所有分组中的指标总数
        total_in_groups = sum(len(g.indicators) for g in groups)
        assert total_in_groups == len(sample_indicators)

    # ===== get_cross_system_groups() 测试 =====

    def test_cross_system_groups(self, grouper, sample_indicators):
        """测试跨系统分组"""
        grouper.group_indicators(sample_indicators)
        cross_groups = grouper.get_cross_system_groups()

        # 床位使用率/利用率应该在一起
        assert len(cross_groups) >= 1
        # 检查是否包含跨系统的组
        has_cross_system = any(
            len(set(ind.source_system for ind in g.indicators)) >= 2
            for g in cross_groups
        )
        assert has_cross_system

    # ===== get_single_system_groups() 测试 =====

    def test_single_system_groups(self, grouper, sample_indicators):
        """测试单系统分组"""
        grouper.group_indicators(sample_indicators)
        single_groups = grouper.get_single_system_groups()

        # 手术量来自单一系统，应该在单系统组中
        surgery_groups = [g for g in single_groups
                         if any("手术" in ind.name for ind in g.indicators)]
        assert len(surgery_groups) >= 1

    # ===== get_group_by_indicator() 测试 =====

    def test_get_group_by_indicator(self, grouper, sample_indicators):
        """测试根据指标获取分组"""
        grouper.group_indicators(sample_indicators)

        # 找一个指标
        target = sample_indicators[0]
        group = grouper.get_group_by_indicator(target)

        assert group is not None
        assert target in group.indicators

    def test_get_group_by_indicator_not_found(self, grouper, sample_indicators):
        """测试根据不存在的指标查找"""
        grouper.group_indicators(sample_indicators)

        fake_indicator = Indicator(name="不存在的指标", value=0, source_system="未知系统")
        group = grouper.get_group_by_indicator(fake_indicator)

        # 可能返回None或某个组（如果名称相似）
        # 取决于匹配逻辑

    # ===== get_group_by_name() 测试 =====

    def test_get_group_by_name(self, grouper, sample_indicators):
        """测试根据标准名获取分组"""
        grouper.group_indicators(sample_indicators)

        # 找一个存在的标准名
        group = grouper.get_group_by_name("床位使用率")

        # 应该找到组，或者找到同义词的组
        assert group is not None or grouper.get_group_by_name("床位利用率") is not None

    # ===== merge_groups() 测试 =====

    def test_merge_groups(self, grouper):
        """测试分组合并"""
        # 创建两个独立的组
        ind1 = Indicator(name="指标A", value=1, source_system="系统1")
        ind2 = Indicator(name="指标B", value=2, source_system="系统2")

        group1 = IndicatorGroup(standard_name="指标A", indicators=[ind1], matched_names={"系统1": ["指标A"]})
        group2 = IndicatorGroup(standard_name="指标B", indicators=[ind2], matched_names={"系统2": ["指标B"]})

        merged = grouper.merge_groups(group1, group2)

        assert len(merged.indicators) == 2
        assert ind1 in merged.indicators
        assert ind2 in merged.indicators
        assert len(merged.matched_names) == 2

    # ===== filter_groups() 测试 =====

    def test_filter_groups_min_indicators(self, grouper, sample_indicators):
        """测试按最小指标数过滤"""
        grouper.group_indicators(sample_indicators)

        # 过滤出至少2个指标的组
        filtered = grouper.filter_groups(min_indicators=2)

        for group in filtered:
            assert len(group.indicators) >= 2

    def test_filter_groups_systems(self, grouper, sample_indicators):
        """测试按系统过滤"""
        grouper.group_indicators(sample_indicators)

        # 过滤出包含HIS系统的组
        filtered = grouper.filter_groups(systems=["HIS"])

        for group in filtered:
            systems = set(ind.source_system for ind in group.indicators)
            assert "HIS" in systems

    # ===== get_statistics() 测试 =====

    def test_get_statistics(self, grouper, sample_indicators):
        """测试统计信息"""
        grouper.group_indicators(sample_indicators)
        stats = grouper.get_statistics()

        assert "total_groups" in stats
        assert "cross_system_groups" in stats
        assert "single_system_groups" in stats
        assert "system_statistics" in stats
        assert "total_indicators" in stats

        assert stats["total_indicators"] == len(sample_indicators)

    # ===== IndicatorGroup.to_dict() 测试 =====

    def test_indicator_group_to_dict(self, grouper, sample_indicators):
        """测试 IndicatorGroup 序列化"""
        groups = grouper.group_indicators(sample_indicators)

        if groups:
            group = groups[0]
            d = group.to_dict()

            assert "standard_name" in d
            assert "indicators" in d
            assert "matched_names" in d
            assert d["standard_name"] == group.standard_name
            assert len(d["indicators"]) == len(group.indicators)

    # ===== 边界情况测试 =====

    def test_duplicate_names_same_system(self, grouper):
        """测试同名指标来自同一系统"""
        indicators = [
            Indicator(name="床位使用率", value=85.5, source_system="HIS"),
            Indicator(name="床位使用率", value=86.0, source_system="HIS"),
        ]
        groups = grouper.group_indicators(indicators)

        # 同名同系统的指标应该在一起
        assert len(groups) == 1
        assert len(groups[0].indicators) == 2

    def test_indicator_grouper_with_custom_matcher(self, sample_indicators):
        """测试使用自定义 FuzzyMatcher"""
        custom_matcher = FuzzyMatcher(threshold=90.0, use_synonyms=False)
        grouper = IndicatorGrouper(fuzzy_matcher=custom_matcher)

        groups = grouper.group_indicators(sample_indicators)

        assert len(groups) > 0

    # ===== 初始化测试 =====

    def test_init_default_values(self):
        """测试默认初始化"""
        grouper = IndicatorGrouper()

        assert grouper.fuzzy_matcher is not None
        assert grouper.similarity_threshold == 80.0

    def test_init_with_custom_threshold(self):
        """测试自定义阈值初始化"""
        grouper = IndicatorGrouper(similarity_threshold=95.0)

        assert grouper.similarity_threshold == 95.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])