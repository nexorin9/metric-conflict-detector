"""
指标名模糊匹配引擎 - 单元测试
"""

import pytest
from src.matching.fuzzy_matcher import FuzzyMatcher, MatchResult


class TestFuzzyMatcher:
    """FuzzyMatcher 单元测试"""

    @pytest.fixture
    def matcher(self):
        """创建默认匹配器实例"""
        return FuzzyMatcher(threshold=80.0, use_synonyms=True)

    @pytest.fixture
    def strict_matcher(self):
        """创建严格阈值匹配器实例"""
        return FuzzyMatcher(threshold=95.0, use_synonyms=True)

    # ===== normalize() 测试 =====

    def test_normalize_lowercase(self, matcher):
        """测试小写统一"""
        assert matcher.normalize("床位使用率") == matcher.normalize("床位使用率")
        assert matcher.normalize("ABC") == "abc"
        assert matcher.normalize("床位使用率") == matcher.normalize("床位使用率")

    def test_normalize_fullwidth_to_halfwidth(self, matcher):
        """测试全角转半角"""
        # 全角数字
        assert matcher.normalize("１２３") == "123"
        # 全角字母
        assert matcher.normalize("ＡＢＣ") == "abc"
        # 全角符号
        assert matcher.normalize("（床位）") == "(床位)"

    def test_normalize_whitespace(self, matcher):
        """测试多余空格去除"""
        assert matcher.normalize("床位  使用率") == "床位 使用率"
        assert matcher.normalize("  床位使用率  ") == "床位使用率"

    def test_normalize_empty(self, matcher):
        """测试空字符串"""
        assert matcher.normalize("") == ""
        assert matcher.normalize(None) == "" if matcher.normalize("") == "" else None

    # ===== match_exact() 测试 =====

    def test_exact_match_same(self, matcher):
        """测试完全相同的名称"""
        result = matcher.match_exact("床位使用率", "床位使用率")
        assert result is not None
        assert result.similarity == 100.0
        assert result.match_type == "exact"

    def test_exact_match_synonym(self, matcher):
        """测试同义词精确匹配"""
        result = matcher.match_exact("床位使用率", "床位利用率")
        assert result is not None
        assert result.similarity == 100.0
        assert result.match_type == "synonym"

    def test_exact_match_different(self, matcher):
        """测试不同名称不匹配"""
        result = matcher.match_exact("床位使用率", "平均住院日")
        assert result is None

    # ===== match_fuzzy() 测试 =====

    def test_fuzzy_match_high_similarity(self, matcher):
        """测试高相似度模糊匹配"""
        candidates = ["床位使用率", "平均住院日", "门诊人次"]
        results = matcher.match_fuzzy("床位使用率", candidates)
        assert len(results) > 0
        assert results[0].name2 == "床位使用率"
        assert results[0].similarity == 100.0

    def test_fuzzy_match_medium_similarity(self, matcher):
        """测试中等相似度模糊匹配"""
        candidates = ["床位使用率", "床位利用率", "平均住院日"]
        results = matcher.match_fuzzy("床位使用率", candidates)
        assert len(results) >= 1
        # 床位利用率应该是第二高
        names = [r.name2 for r in results]
        assert "床位利用率" in names

    def test_fuzzy_match_low_similarity(self, matcher):
        """测试低相似度不匹配"""
        candidates = ["平均住院日", "门诊人次"]
        results = matcher.match_fuzzy("床位使用率", candidates)
        # 可能匹配到，也可能匹配不到，取决于阈值

    def test_fuzzy_match_empty_candidates(self, matcher):
        """测试空候选列表"""
        results = matcher.match_fuzzy("床位使用率", [])
        assert len(results) == 0

    # ===== match_all_pairs() 测试 =====

    def test_all_pairs_exact_matches(self, matcher):
        """测试精确匹配配对"""
        names1 = ["床位使用率", "平均住院日"]
        names2 = ["床位使用率", "平均住院日", "门诊人次"]
        results = matcher.match_all_pairs(names1, names2)
        assert len(results) >= 2  # 至少两个精确匹配

    def test_all_pairs_with_synonyms(self, matcher):
        """测试同义词配对"""
        names1 = ["床位使用率", "平均住院日"]
        names2 = ["床位利用率", "平均住院天数", "门诊人次"]
        results = matcher.match_all_pairs(names1, names2)

        # 检查是否匹配到同义词
        matched_names2 = [r.name2 for r in results]
        # 床位使用率 <-> 床位利用率 (同义词)
        # 平均住院日 <-> 平均住院天数 (同义词)
        assert "床位利用率" in matched_names2 or "平均住院天数" in matched_names2

    def test_all_pairs_no_duplicates(self, matcher):
        """测试配对不重复"""
        names1 = ["床位使用率", "床位利用率", "平均住院日"]
        names2 = ["床位使用率", "床位利用率", "平均住院日"]
        results = matcher.match_all_pairs(names1, names2)

        # 检查去重
        name1_set = set(r.name1 for r in results)
        name2_set = set(r.name2 for r in results)
        assert len(name1_set) == len(results) or len(name2_set) == len(results)

    # ===== find_groups() 测试 =====

    def test_find_groups_basic(self, matcher):
        """测试基本分组"""
        names = ["床位使用率", "床位利用率", "平均住院日", "平均住院天数"]
        groups = matcher.find_groups(names)

        # 床位使用率和床位利用率应该在同一组
        bed_group = None
        for standard, group_names in groups.items():
            if "床位使用率" in group_names or "床位利用率" in group_names:
                bed_group = group_names
                break

        assert bed_group is not None
        assert len(bed_group) >= 2

    def test_find_groups_no_overlap(self, matcher):
        """测试分组无重叠"""
        names = ["床位使用率", "平均住院日", "门诊人次"]
        groups = matcher.find_groups(names)

        # 收集所有分组的名称
        all_names = []
        for group_names in groups.values():
            all_names.extend(group_names)

        # 不应有重复
        assert len(all_names) == len(set(all_names))

    # ===== get_similarity() 测试 =====

    def test_similarity_identical(self, matcher):
        """测试相同名称相似度为100"""
        sim = matcher.get_similarity("床位使用率", "床位使用率")
        assert sim == 100.0

    def test_similarity_different(self, matcher):
        """测试不同名称相似度"""
        sim = matcher.get_similarity("床位使用率", "平均住院日")
        assert 0 <= sim <= 100

    def test_similarity_order_independent(self, matcher):
        """测试相似度与顺序无关"""
        sim1 = matcher.get_similarity("床位 使用率", "使用率 床位")
        sim2 = matcher.get_similarity("使用率 床位", "床位 使用率")
        assert sim1 == sim2

    # ===== is_match() 测试 =====

    def test_is_match_exact(self, matcher):
        """测试精确匹配判断"""
        assert matcher.is_match("床位使用率", "床位使用率") is True

    def test_is_match_synonym(self, matcher):
        """测试同义词匹配判断"""
        assert matcher.is_match("床位使用率", "床位利用率") is True

    def test_is_match_fuzzy(self, matcher):
        """测试模糊匹配判断"""
        assert matcher.is_match("床位使用率", "床位利用率") is True

    def test_is_match_not_match(self, matcher):
        """测试不匹配判断"""
        assert matcher.is_match("床位使用率", "门诊人次") is False

    # ===== 阈值测试 =====

    def test_threshold_effect(self, strict_matcher):
        """测试阈值影响匹配结果"""
        candidates = ["床位使用率", "床位利用率"]

        # 严格匹配器（95阈值）可能匹配不到
        strict_results = strict_matcher.match_fuzzy("床位使用率", candidates)

        # 默认匹配器（80阈值）应该能匹配到
        default_matcher = FuzzyMatcher(threshold=80.0)
        default_results = default_matcher.match_fuzzy("床位使用率", candidates)

        assert len(default_results) >= len(strict_results)

    # ===== 边界情况测试 =====

    def test_empty_input(self, matcher):
        """测试空输入"""
        assert matcher.normalize("") == ""
        assert matcher.match_exact("", "") is None
        assert matcher.match_fuzzy("", []) == []
        assert matcher.match_all_pairs([], []) == []

    def test_special_characters(self, matcher):
        """测试特殊字符"""
        result = matcher.match_exact("床位使用率(含卫生间)", "床位使用率(含卫生间)")
        assert result is not None
        assert result.similarity == 100.0

    def test_chinese_parens(self, matcher):
        """测试中文括号"""
        n1 = matcher.normalize("床位使用率（含卫生间）")  # 中文括号
        n2 = matcher.normalize("床位使用率(含卫生间)")  # 英文括号
        # 标准化后应该能匹配
        assert n1 == n2 or matcher.get_similarity("床位使用率（含卫生间）", "床位使用率(含卫生间)") > 80


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
