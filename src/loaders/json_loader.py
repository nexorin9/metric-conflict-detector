"""
JSON数据加载器
支持JSON文件/目录加载、处理嵌套结构、API响应格式
"""

import os
import json
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any

from src.models import Indicator, DataType, RefreshFrequency

logger = logging.getLogger(__name__)


class JSONLoader:
    """JSON格式指标数据加载器"""

    # 字段名映射：常见字段名模式 -> 标准字段
    FIELD_PATTERNS = {
        "indicator_name": [
            "指标名称", "指标名", "指标", "name", "indicator", "indicator_name",
            "metric_name", "metric", "item_name", "item", "项目名称", "项目名",
            "title", "label"
        ],
        "value": [
            "数值", "值", "value", "当前值", "指标值", "数据值", "count", "amount"
        ],
        "source_system": [
            "系统", "来源系统", "系统来源", "source", "source_system", "系统名称",
            "data_source", "系统名", "department", "科室", "system"
        ],
        "timestamp": [
            "时间", "日期", "datetime", "date", "timestamp", "数据时间",
            "统计时间", "期间", "period", "月份", "年度", "year", "month", "created_at"
        ],
        "unit": [
            "单位", "unit", "计量单位"
        ],
        "formula": [
            "计算公式", "公式", "formula", "计算方法", "method"
        ],
        "definition": [
            "口径", "口径说明", "definition", "说明", "描述", "definition_text", "desc"
        ]
    }

    # API响应中的列表字段名
    LIST_FIELD_NAMES = ["data", "result", "items", "records", "list", "data_list", "indicators", "metrics"]

    def __init__(self, threshold: float = 0.6):
        """
        初始化JSON加载器

        Args:
            threshold: 字段名匹配阈值
        """
        self.threshold = threshold

    def _normalize_field_name(self, field: str) -> str:
        """标准化字段名"""
        field_lower = field.lower().strip()
        for std_name, patterns in self.FIELD_PATTERNS.items():
            for pattern in patterns:
                if pattern.lower() == field_lower:
                    return std_name
        return field

    def _find_field(self, fields: List[str], target: str) -> Optional[str]:
        """查找匹配的字段名"""
        for field in fields:
            normalized = self._normalize_field_name(field)
            if normalized == target:
                return field
        return None

    def _parse_value(self, value: Any) -> Any:
        """解析数值"""
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return value
        val_str = str(value).strip()
        if not val_str:
            return None
        # 尝试转换为数值
        try:
            if "%" in val_str:
                return float(val_str.replace("%", "").strip())
            return float(val_str.replace(",", ""))
        except ValueError:
            return val_str

    def _parse_datetime(self, value: Any):
        """解析时间"""
        from datetime import datetime
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, (int, float)):
            # 可能是时间戳
            try:
                return datetime.fromtimestamp(value)
            except:
                return None
        val_str = str(value).strip()
        if not val_str:
            return None
        formats = [
            "%Y-%m-%d",
            "%Y/%m/%d",
            "%Y-%m",
            "%Y/%m",
            "%Y年%m月",
            "%Y年%m月%d日",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(val_str, fmt)
            except ValueError:
                continue
        return None

    def _detect_source_system_from_filename(self, file_path: str) -> str:
        """从文件名推断来源系统"""
        filename = Path(file_path).stem.lower()
        if "his" in filename:
            return "HIS系统"
        elif "qc" in filename or "quality" in filename or "质控" in filename:
            return "质控系统"
        elif "perf" in filename or "performance" in filename or "绩效" in filename:
            return "绩效系统"
        elif "emr" in filename or "病历" in filename:
            return "电子病历系统"
        elif "finance" in filename or "财务" in filename:
            return "财务系统"
        elif "nurse" in filename or "护理" in filename:
            return "护理系统"
        return "未知系统"

    def _extract_from_dict(self, data: Dict, default_source_system: str,
                          file_path: str) -> List[Indicator]:
        """
        从单个字典中提取指标

        Args:
            data: 字典数据
            default_source_system: 默认来源系统
            file_path: 来源文件路径

        Returns:
            Indicator列表
        """
        indicators = []

        # 查找关键字段
        fields = list(data.keys())
        name_field = self._find_field(fields, "indicator_name")
        value_field = self._find_field(fields, "value")
        source_field = self._find_field(fields, "source_system")
        time_field = self._find_field(fields, "timestamp")
        unit_field = self._find_field(fields, "unit")
        formula_field = self._find_field(fields, "formula")
        definition_field = self._find_field(fields, "definition")

        # 如果找到指标名和数值，创建一个Indicator
        if name_field and value_field:
            name = data.get(name_field)
            value = self._parse_value(data.get(value_field))

            if name and value is not None:
                # 确定来源系统：优先使用字段中的值
                if source_field:
                    source_system = str(data.get(source_field, "")).strip()
                    if not source_system:
                        source_system = default_source_system
                else:
                    source_system = default_source_system

                timestamp = self._parse_datetime(data.get(time_field)) if time_field else None
                unit = str(data.get(unit_field, "")).strip() if unit_field else ""
                formula = str(data.get(formula_field, "")).strip() if formula_field else ""
                definition = str(data.get(definition_field, "")).strip() if definition_field else ""

                indicator = Indicator(
                    name=str(name).strip(),
                    value=value,
                    source_system=source_system,
                    definition=definition,
                    formula=formula,
                    unit=unit,
                    timestamp=timestamp,
                    metadata={"source_file": file_path}
                )
                indicators.append(indicator)

        return indicators

    def _find_indicators_in_data(self, data: Any, default_source_system: str,
                                 file_path: str) -> List[Indicator]:
        """
        从数据中递归查找指标

        Args:
            data: JSON数据（可能是dict、list或基本类型）
            default_source_system: 默认来源系统
            file_path: 来源文件路径

        Returns:
            Indicator列表
        """
        indicators = []

        # 如果是列表，遍历每个元素
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    # 先尝试从字典中直接提取
                    extracted = self._extract_from_dict(item, default_source_system, file_path)
                    if extracted:
                        indicators.extend(extracted)
                    else:
                        # 递归处理嵌套
                        indicators.extend(self._find_indicators_in_data(item, default_source_system, file_path))
                elif isinstance(item, list):
                    indicators.extend(self._find_indicators_in_data(item, default_source_system, file_path))
            return indicators

        # 如果是字典
        if isinstance(data, dict):
            # 先尝试从当前字典中直接提取
            extracted = self._extract_from_dict(data, default_source_system, file_path)
            if extracted:
                indicators.extend(extracted)
                return indicators

            # 查找常见的API响应列表字段
            for key in self.LIST_FIELD_NAMES:
                if key in data and isinstance(data[key], list):
                    indicators.extend(self._find_indicators_in_data(data[key], default_source_system, file_path))
                    if indicators:
                        break

            # 如果还没找到，递归处理所有嵌套值
            if not indicators:
                for key, value in data.items():
                    if isinstance(value, dict):
                        indicators.extend(self._find_indicators_in_data(value, default_source_system, file_path))
                    elif isinstance(value, list):
                        indicators.extend(self._find_indicators_in_data(value, default_source_system, file_path))

        return indicators

    def load_file(self, file_path: str, source_system: Optional[str] = None) -> List[Indicator]:
        """
        加载单个JSON文件

        Args:
            file_path: JSON文件路径
            source_system: 指定来源系统名称

        Returns:
            Indicator列表
        """
        if not os.path.exists(file_path):
            logger.error(f"文件不存在: {file_path}")
            return []

        # 检查文件扩展名
        ext = Path(file_path).suffix.lower()
        if ext not in [".json"]:
            logger.error(f"不支持的文件类型: {ext}")
            return []

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败 {file_path}: {e}")
            return []
        except Exception as e:
            logger.error(f"读取JSON失败 {file_path}: {e}")
            return []

        # 检测来源系统
        if not source_system:
            source_system = self._detect_source_system_from_filename(file_path)

        # 递归查找指标
        indicators = self._find_indicators_in_data(data, source_system, file_path)

        logger.info(f"从 {file_path} 加载了 {len(indicators)} 个指标")
        return indicators

    def load_directory(self, dir_path: str, pattern: str = "*.json",
                       recursive: bool = True) -> List[Indicator]:
        """
        批量加载文件夹中的JSON文件

        Args:
            dir_path: 目录路径
            pattern: 文件匹配模式
            recursive: 是否递归搜索子目录

        Returns:
            所有文件的Indicator列表
        """
        if not os.path.exists(dir_path):
            logger.error(f"目录不存在: {dir_path}")
            return []

        path = Path(dir_path)
        if recursive:
            files = list(path.rglob(pattern))
        else:
            files = list(path.glob(pattern))

        all_indicators = []
        for file_path in files:
            indicators = self.load_file(str(file_path))
            all_indicators.extend(indicators)

        logger.info(f"从目录 {dir_path} 共加载 {len(all_indicators)} 个指标")
        return all_indicators

    def load(self, path: str) -> List[Indicator]:
        """
        统一加载接口，自动判断是文件还是目录

        Args:
            path: 文件或目录路径

        Returns:
            Indicator列表
        """
        if os.path.isdir(path):
            return self.load_directory(path)
        elif os.path.isfile(path):
            return self.load_file(path)
        else:
            logger.error(f"路径不存在: {path}")
            return []
