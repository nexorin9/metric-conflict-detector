"""
指标名模糊匹配引擎
使用 rapidfuzz 库计算字符串相似度，支持精确匹配、模糊匹配和同义词识别
"""

import logging
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass

from rapidfuzz import fuzz, process

logger = logging.getLogger(__name__)


@dataclass
class MatchResult:
    """匹配结果"""
    name1: str  # 原始名称1
    name2: str  # 原始名称2
    normalized_name1: str  # 标准化后的名称1
    normalized_name2: str  # 标准化后的名称2
    similarity: float  # 相似度 0-100
    match_type: str  # 匹配类型: exact, fuzzy, synonym

    def __repr__(self) -> str:
        return f"MatchResult({self.name1} <-> {self.name2}: {self.similarity:.1f}%, type={self.match_type})"


class FuzzyMatcher:
    """
    指标名模糊匹配引擎

    支持:
    - 精确匹配
    - 模糊匹配（阈值可配置）
    - 同义词识别
    - 匹配结果排序和去重
    """

    # 常用同义词映射（医院指标场景）
    SYNONYMS: Dict[str, List[str]] = {
        "床位使用率": ["病床使用率", "床位利用率", "病床利用率"],
        "床位利用率": ["床位使用率", "病床使用率", "病床利用率"],
        "平均住院日": ["平均住院天数", "住院平均天数"],
        "门诊人次": ["门诊量", "日门诊量", "月门诊人次"],
        "药占比": ["药品占比", "药品收入占比"],
        "耗占比": ["耗材占比", "耗材收入占比"],
        "手术量": ["手术人次", "手术例数"],
        "入院人数": ["入院人次数", "入院患者数"],
        "出院人数": ["出院人次数", "出院患者数"],
        "危重病人比例": ["危重患者比例", "危重比例"],
        "死亡率": ["死亡比例", "病死率"],
        "周转率": ["周转次数"],
        "床位周转率": ["病床周转率", "床位周转次数"],
    }

    def __init__(self, threshold: float = 80.0, use_synonyms: bool = True):
        """
        初始化模糊匹配器

        Args:
            threshold: 相似度阈值（0-100），低于此值的不视为匹配
            use_synonyms: 是否启用同义词识别
        """
        self.threshold = threshold
        self.use_synonyms = use_synonyms

        # 构建同义词反向索引（别名 -> 标准名）
        self._synonym_index: Dict[str, str] = {}
        if self.use_synonyms:
            for standard, aliases in self.SYNONYMS.items():
                self._synonym_index[standard] = standard
                for alias in aliases:
                    self._synonym_index[alias] = standard

        logger.debug(f"FuzzyMatcher 初始化完成: threshold={threshold}, use_synonyms={use_synonyms}")

    def normalize(self, name: str) -> str:
        """
        标准化指标名称

        处理:
        - 全角转半角
        - 大小写统一（小写）
        - 去除多余空格
        - 去除常见后缀

        Args:
            name: 原始指标名称

        Returns:
            标准化后的名称
        """
        if not name:
            return ""

        # 全角转半角
        result = self._fullwidth_to_halfwidth(name)

        # 小写统一
        result = result.lower()

        # 去除多余空格
        result = " ".join(result.split())

        return result

    def _fullwidth_to_halfwidth(self, text: str) -> str:
        """
        全角转半角

        Args:
            text: 含全角的文本

        Returns:
            转换后的半角文本
        """
        result = []
        for char in text:
            code = ord(char)
            # 全角空格转半角
            if code == 0x3000:
                result.append(' ')
            # 全角数字、字母、符号转半角
            elif 0xFF01 <= code <= 0xFF5E:
                result.append(chr(code - 0xFEE0))
            else:
                result.append(char)
        return ''.join(result)

    def _expand_with_synonyms(self, names: List[str]) -> List[Tuple[str, str]]:
        """
        展开名称列表，添加同义词的映射关系

        Args:
            names: 原始名称列表

        Returns:
            [(原始名, 标准名), ...] 列表
        """
        expanded = []
        for name in names:
            normalized = self.normalize(name)
            # 查找标准名
            standard = self._synonym_index.get(normalized, normalized)
            expanded.append((name, standard))
        return expanded

    def match_exact(self, name1: str, name2: str) -> Optional[MatchResult]:
        """
        精确匹配（标准化后完全相同）或同义词匹配

        Args:
            name1: 名称1
            name2: 名称2

        Returns:
            MatchResult 或 None（不匹配时）
        """
        if not name1 or not name2:
            return None

        n1 = self.normalize(name1)
        n2 = self.normalize(name2)

        # 标准化后完全相同
        if n1 == n2:
            match_type = "exact"
            return MatchResult(
                name1=name1,
                name2=name2,
                normalized_name1=n1,
                normalized_name2=n2,
                similarity=100.0,
                match_type=match_type
            )

        # 检查是否是同义词（标准化后不同，但映射到相同标准名）
        if self.use_synonyms:
            standard1 = self._synonym_index.get(n1, n1)
            standard2 = self._synonym_index.get(n2, n2)

            if standard1 == standard2 and name1 != name2:
                return MatchResult(
                    name1=name1,
                    name2=name2,
                    normalized_name1=n1,
                    normalized_name2=n2,
                    similarity=100.0,
                    match_type="synonym"
                )

        return None

    def match_fuzzy(self, name: str, candidates: List[str],
                    limit: int = 10) -> List[MatchResult]:
        """
        模糊匹配：找出一个名称与候选列表中最相似的

        Args:
            name: 待匹配名称
            candidates: 候选名称列表
            limit: 返回的最大结果数

        Returns:
            按相似度排序的 MatchResult 列表
        """
        if not name or not candidates:
            return []

        n_name = self.normalize(name)

        # 计算与每个候选的相似度
        results = []
        for candidate in candidates:
            n_candidate = self.normalize(candidate)

            # 使用 rapidfuzz 的 token_sort_ratio（考虑词序）
            similarity = fuzz.token_sort_ratio(n_name, n_candidate)

            if similarity >= self.threshold:
                results.append(MatchResult(
                    name1=name,
                    name2=candidate,
                    normalized_name1=n_name,
                    normalized_name2=n_candidate,
                    similarity=similarity,
                    match_type="fuzzy"
                ))

        # 按相似度降序排序
        results.sort(key=lambda x: x.similarity, reverse=True)

        return results[:limit]

    def match_all_pairs(self, names1: List[str], names2: List[str]) -> List[MatchResult]:
        """
        匹配两个名称列表之间的所有可能配对

        用于跨系统指标匹配

        Args:
            names1: 名称列表1
            names2: 名称列表2

        Returns:
            所有匹配的 MatchResult 列表
        """
        all_matches = []

        # 先展开同义词
        expanded1 = self._expand_with_synonyms(names1)
        expanded2 = self._expand_with_synonyms(names2)

        # 检查精确匹配和同义词匹配
        matched_in_set2 = set()
        for (name1, standard1) in expanded1:
            for (name2, standard2) in expanded2:
                n1 = self.normalize(name1)
                n2 = self.normalize(name2)
                if n1 == n2:
                    # 检查是否是同义词
                    if standard1 == standard2 and name1 != name2:
                        match_type = "synonym"
                    else:
                        match_type = "exact"
                    all_matches.append(MatchResult(
                        name1=name1,
                        name2=name2,
                        normalized_name1=n1,
                        normalized_name2=n2,
                        similarity=100.0,
                        match_type=match_type
                    ))
                    matched_in_set2.add(name2)

        # 对未匹配的进行模糊匹配
        unmatched1 = [n for (n, _) in expanded1 if n not in [m.name1 for m in all_matches]]
        unmatched2 = [n for (n, _) in expanded2 if n not in matched_in_set2]

        for name1 in unmatched1:
            fuzzy_matches = self.match_fuzzy(name1, unmatched2, limit=3)
            for fm in fuzzy_matches:
                # 避免重复匹配
                if fm.name2 not in matched_in_set2:
                    all_matches.append(fm)
                    matched_in_set2.add(fm.name2)

        # 按相似度降序排序并去重
        all_matches.sort(key=lambda x: x.similarity, reverse=True)
        return self._deduplicate_matches(all_matches)

    def _deduplicate_matches(self, matches: List[MatchResult]) -> List[MatchResult]:
        """
        对匹配结果去重

        优先保留相似度高的匹配，同一名称只保留一个匹配结果

        Args:
            matches: 原始匹配列表

        Returns:
            去重后的匹配列表
        """
        seen_names = set()
        result = []

        for match in matches:
            key1 = (match.name1, match.name2)
            key2 = (match.name2, match.name1)  # 双向去重

            if key1 not in seen_names and key2 not in seen_names:
                result.append(match)
                seen_names.add(key1)
                seen_names.add(key2)

        return result

    def find_groups(self, all_names: List[str]) -> Dict[str, List[str]]:
        """
        将相似的指标名归为一组

        Args:
            all_names: 所有指标名称列表

        Returns:
            {标准名: [匹配到的名称列表]} 字典
        """
        groups: Dict[str, List[str]] = {}
        processed = set()

        for name in all_names:
            if name in processed:
                continue

            n_name = self.normalize(name)

            # 查找同义词标准名
            standard = self._synonym_index.get(n_name, n_name)

            # 如果已有标准名对应的组
            if standard in groups:
                groups[standard].append(name)
            else:
                # 新建组
                groups[standard] = [name]

            processed.add(name)

        # 对每个组内的名称进行模糊匹配扩展
        final_groups: Dict[str, List[str]] = {}
        for standard, names in groups.items():
            # 检查组内是否还有未归类的相似名称
            remaining = [n for n in all_names if n not in processed]
            if not remaining:
                final_groups[standard] = names
                continue

            # 对组内每个名称，找其他相似的
            group_set = set(names)
            for n1 in names:
                n1_norm = self.normalize(n1)
                for candidate in remaining:
                    if candidate in processed:
                        continue
                    cand_norm = self.normalize(candidate)
                    similarity = fuzz.token_sort_ratio(n1_norm, cand_norm)
                    if similarity >= self.threshold:
                        group_set.add(candidate)
                        processed.add(candidate)

            final_groups[standard] = list(group_set)

        return final_groups

    def get_similarity(self, name1: str, name2: str) -> float:
        """
        获取两个名称之间的相似度

        Args:
            name1: 名称1
            name2: 名称2

        Returns:
            相似度分数（0-100）
        """
        n1 = self.normalize(name1)
        n2 = self.normalize(name2)
        return fuzz.token_sort_ratio(n1, n2)

    def is_match(self, name1: str, name2: str) -> bool:
        """
        判断两个名称是否匹配

        Args:
            name1: 名称1
            name2: 名称2

        Returns:
            True 如果匹配（精确/同义词/模糊相似度>=阈值）
        """
        # 精确或同义词匹配
        exact_result = self.match_exact(name1, name2)
        if exact_result:
            return True

        # 模糊匹配
        similarity = self.get_similarity(name1, name2)
        return similarity >= self.threshold
