"""
Excel数据加载器
支持.xlsx/.xls文件、多sheet页、合并单元格处理
"""

import os
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any

import pandas as pd
from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

from src.models import Indicator, SystemSource, ConnectionType, DataType, RefreshFrequency

logger = logging.getLogger(__name__)


class ExcelLoader:
    """Excel格式指标数据加载器"""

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

    def __init__(self, threshold: float = 0.6):
        """
        初始化Excel加载器

        Args:
            threshold: 列名匹配阈值
        """
        self.threshold = threshold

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

    def _parse_datetime(self, value: Any):
        """解析时间"""
        from datetime import datetime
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

    def _get_all_sheets(self, file_path: str) -> List[str]:
        """获取所有sheet页名称"""
        try:
            xl_file = pd.ExcelFile(file_path)
            return xl_file.sheet_names
        except Exception as e:
            logger.error(f"读取Excel sheet列表失败 {file_path}: {e}")
            return []

    def _read_sheet_with_merged_cells(self, file_path: str, sheet_name: str) -> pd.DataFrame:
        """
        读取sheet并处理合并单元格
        合并单元格的值会向下填充
        """
        try:
            # 先读取，不处理合并单元格
            df = pd.read_excel(file_path, sheet_name=sheet_name, header=0)

            # 使用openpyxl处理合并单元格
            wb = load_workbook(file_path, data_only=True)
            ws = wb[sheet_name]

            # 获取合并单元格范围
            merged_ranges = list(ws.merged_cells.ranges)

            # 对每个合并单元格进行处理
            for merged_range in merged_ranges:
                # 获取合并范围的起始行、起始列
                min_row = merged_range.min_row
                min_col = merged_range.min_col
                max_row = merged_range.max_row
                max_col = merged_range.max_col

                # 获取合并单元格的值（通常在左上角）
                cell_value = ws.cell(row=min_row, column=min_col).value

                if cell_value is not None:
                    # 将值填充到所有合并单元格
                    for row in range(min_row, max_row + 1):
                        for col in range(min_col, max_col + 1):
                            df.iloc[row - 2, col - 1] = cell_value  # -2 因为header在第1行，数据从第2行开始

            wb.close()
            return df

        except Exception as e:
            logger.error(f"读取sheet失败 {file_path} [{sheet_name}]: {e}")
            return pd.DataFrame()

    def _load_single_sheet(self, file_path: str, sheet_name: str,
                           source_system: Optional[str] = None) -> List[Indicator]:
        """
        加载单个sheet页

        Args:
            file_path: Excel文件路径
            sheet_name: sheet页名称
            source_system: 指定来源系统名称

        Returns:
            Indicator列表
        """
        df = self._read_sheet_with_merged_cells(file_path, sheet_name)

        if df.empty:
            logger.warning(f"Sheet为空: {file_path} [{sheet_name}]")
            return []

        # 标准化列名
        df.columns = [str(col).strip() if pd.notna(col) else f"col_{i}"
                      for i, col in enumerate(df.columns)]

        # 查找关键列
        indicator_col = self._find_column(df.columns, "indicator_name")
        value_col = self._find_column(df.columns, "value")
        source_col = self._find_column(df.columns, "source_system")
        time_col = self._find_column(df.columns, "timestamp")
        unit_col = self._find_column(df.columns, "unit")
        formula_col = self._find_column(df.columns, "formula")
        definition_col = self._find_column(df.columns, "definition")

        if not indicator_col:
            logger.warning(f"无法找到指标名列: {file_path} [{sheet_name}], 列: {df.columns.tolist()}")
            # 假设第一列为指标名
            indicator_col = df.columns[0]

        if not value_col:
            logger.warning(f"无法找到数值列: {file_path} [{sheet_name}]")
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
            logger.error(f"无法确定数值列: {file_path} [{sheet_name}]")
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
                metadata={"source_file": file_path, "sheet_name": sheet_name}
            )
            indicators.append(indicator)

        logger.info(f"从 {file_path} [{sheet_name}] 加载了 {len(indicators)} 个指标")
        return indicators

    def load_file(self, file_path: str, source_system: Optional[str] = None,
                  sheet_name: Optional[str] = None) -> List[Indicator]:
        """
        加载单个Excel文件

        Args:
            file_path: Excel文件路径
            source_system: 指定来源系统名称
            sheet_name: 指定要读取的sheet页名称，None则读取所有sheet

        Returns:
            Indicator列表
        """
        if not os.path.exists(file_path):
            logger.error(f"文件不存在: {file_path}")
            return []

        # 检查文件扩展名
        ext = Path(file_path).suffix.lower()
        if ext not in [".xlsx", ".xls"]:
            logger.error(f"不支持的文件类型: {ext}")
            return []

        try:
            all_sheets = self._get_all_sheets(file_path)
            if not all_sheets:
                return []

            indicators = []
            if sheet_name:
                # 只读取指定sheet
                if sheet_name in all_sheets:
                    indicators = self._load_single_sheet(file_path, sheet_name, source_system)
                else:
                    logger.warning(f"sheet不存在: {sheet_name}")
            else:
                # 读取所有sheet
                for sname in all_sheets:
                    inds = self._load_single_sheet(file_path, sname, source_system)
                    indicators.extend(inds)

            logger.info(f"从 {file_path} 共加载 {len(indicators)} 个指标")
            return indicators

        except Exception as e:
            logger.error(f"读取Excel失败 {file_path}: {e}")
            return []

    def load_directory(self, dir_path: str, pattern: str = "*.xlsx",
                       recursive: bool = True) -> List[Indicator]:
        """
        批量加载文件夹中的Excel文件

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

        # 同时支持xlsx和xls
        patterns = [pattern]
        if pattern == "*.xlsx":
            patterns.append("*.xls")
        elif pattern == "*.xls":
            patterns.append("*.xlsx")

        path = Path(dir_path)
        all_indicators = []

        for pat in patterns:
            if recursive:
                files = list(path.rglob(pat))
            else:
                files = list(path.glob(pat))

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