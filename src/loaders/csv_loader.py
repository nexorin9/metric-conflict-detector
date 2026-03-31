"""
CSV数据加载器
支持自动识别列名、处理多种编码、批量文件夹加载
"""

import os
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any
from datetime import datetime

import pandas as pd

from src.models import Indicator, SystemSource, ConnectionType, DataType, RefreshFrequency

logger = logging.getLogger(__name__)


class CSVLoader:
    """CSV格式指标数据加载器"""

    # 列名映射：常见列名模式 -> 标准字段
    COLUMN_PATTERNS = {
        "indicator_name": [
            "指标名称", "指标名", "指标", "name", "indicator", "indicator_name",
            "metric_name", "metric", "item_name", "item", "项目名称", "项目名"
        ],
        "value": [
            "数值", "值", "value", "当前值", "指标值", "数据值", "count", "amount"
        ],
        "source_system": [
            "系统", "来源系统", "系统来源", "source", "source_system", "系统名称",
            "data_source", "系统名", "department", "科室"
        ],
        "timestamp": [
            "时间", "日期", "datetime", "date", "timestamp", "数据时间",
            "统计时间", "期间", "period", "月份", "年度", "year", "month"
        ],
        "unit": [
            "单位", "unit", "计量单位"
        ],
        "formula": [
            "计算公式", "公式", "formula", "计算方法", "method"
        ],
        "definition": [
            "口径", "口径说明", "definition", "说明", "描述", "definition_text"
        ]
    }

    def __init__(self, encoding: Optional[str] = None, threshold: float = 0.6):
        """
        初始化CSV加载器

        Args:
            encoding: 编码格式，默认自动检测
            threshold: 列名匹配阈值
        """
        self.encoding = encoding
        self.threshold = threshold

    def _detect_encoding(self, file_path: str) -> str:
        """自动检测文件编码"""
        if self.encoding:
            return self.encoding

        encodings = ["utf-8", "gbk", "gb2312", "gb18030", "utf-8-sig"]
        for enc in encodings:
            try:
                with open(file_path, "r", encoding=enc) as f:
                    f.read(1024)
                return enc
            except (UnicodeDecodeError, LookupError):
                continue

        logger.warning(f"无法检测编码，使用默认utf-8: {file_path}")
        return "utf-8"

    def _normalize_column_name(self, col: str) -> str:
        """标准化列名"""
        col_lower = col.lower().strip()
        for std_name, patterns in self.COLUMN_PATTERNS.items():
            for pattern in patterns:
                if pattern.lower() in col_lower or col_lower in pattern.lower():
                    return std_name
        return col

    def _find_column(self, columns: List[str], target: str) -> Optional[str]:
        """查找匹配的列名"""
        for col in columns:
            normalized = self._normalize_column_name(col)
            if normalized == target:
                return col
        return None

    def _parse_value(self, value: Any) -> Any:
        """解析数值"""
        if pd.isna(value):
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

    def _parse_datetime(self, value: Any) -> Optional[datetime]:
        """解析时间"""
        if pd.isna(value):
            return None
        if isinstance(value, datetime):
            return value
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

    def _detect_source_system(self, file_path: str, df: pd.DataFrame,
                             source_col: Optional[str]) -> str:
        """检测来源系统"""
        if source_col and source_col in df.columns:
            val = df[source_col].dropna().iloc[0] if len(df) > 0 else None
            if val:
                return str(val)

        # 从文件名推断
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

    def load_file(self, file_path: str, source_system: Optional[str] = None) -> List[Indicator]:
        """
        加载单个CSV文件

        Args:
            file_path: CSV文件路径
            source_system: 指定来源系统名称

        Returns:
            Indicator列表
        """
        if not os.path.exists(file_path):
            logger.error(f"文件不存在: {file_path}")
            return []

        encoding = self._detect_encoding(file_path)
        try:
            # 尝试读取CSV
            df = pd.read_csv(file_path, encoding=encoding, comment="#")
        except Exception as e:
            logger.error(f"读取CSV失败 {file_path}: {e}")
            return []

        if df.empty:
            logger.warning(f"CSV文件为空: {file_path}")
            return []

        # 标准化列名
        df.columns = [col.strip() for col in df.columns]

        # 查找关键列
        indicator_col = self._find_column(df.columns, "indicator_name")
        value_col = self._find_column(df.columns, "value")
        source_col = self._find_column(df.columns, "source_system")
        time_col = self._find_column(df.columns, "timestamp")
        unit_col = self._find_column(df.columns, "unit")
        formula_col = self._find_column(df.columns, "formula")
        definition_col = self._find_column(df.columns, "definition")

        if not indicator_col:
            logger.warning(f"无法找到指标名列: {file_path}, 列: {df.columns.tolist()}")
            # 假设第一列为指标名
            indicator_col = df.columns[0]

        if not value_col:
            logger.warning(f"无法找到数值列: {file_path}")
            # 尝试找数值列
            for col in df.columns:
                if col != indicator_col:
                    try:
                        pd.to_numeric(df[col], errors="coerce")
                        value_col = col
                        break
                    except:
                        continue

        if not value_col:
            logger.error(f"无法确定数值列: {file_path}")
            return []

        # 检测来源系统
        if not source_system:
            source_system = self._detect_source_system(file_path, df, source_col)

        indicators = []
        for idx, row in df.iterrows():
            name = row.get(indicator_col, None) if indicator_col else row.iloc[0]
            if pd.isna(name) or not str(name).strip():
                continue

            value = self._parse_value(row.get(value_col) if value_col else row.iloc[1])
            if value is None:
                continue

            timestamp = self._parse_datetime(row.get(time_col) if time_col else None)
            unit = str(row.get(unit_col, "").strip()) if unit_col and pd.notna(row.get(unit_col)) else ""
            formula = str(row.get(formula_col, "").strip()) if formula_col and pd.notna(row.get(formula_col)) else ""
            definition = str(row.get(definition_col, "").strip()) if definition_col and pd.notna(row.get(definition_col)) else ""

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

        logger.info(f"从 {file_path} 加载了 {len(indicators)} 个指标")
        return indicators

    def load_directory(self, dir_path: str, pattern: str = "*.csv",
                       recursive: bool = True) -> List[Indicator]:
        """
        批量加载文件夹中的CSV文件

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
