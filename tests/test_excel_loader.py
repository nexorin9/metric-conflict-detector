"""
Excel数据加载器单元测试
"""

import os
import sys
import tempfile
import shutil
from pathlib import Path

import pytest
import pandas as pd
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.loaders.excel_loader import ExcelLoader
from src.models import Indicator


class TestExcelLoader:
    """ExcelLoader测试类"""

    @pytest.fixture
    def temp_dir(self):
        """创建临时目录"""
        temp = tempfile.mkdtemp()
        yield temp
        shutil.rmtree(temp)

    @pytest.fixture
    def sample_excel_file(self, temp_dir):
        """创建示例Excel文件"""
        file_path = os.path.join(temp_dir, "test_indicators.xlsx")

        # 创建测试数据
        data = {
            "指标名称": ["床位使用率", "平均住院日", "门诊人次", "手术量"],
            "数值": [85.5, 6.2, 12500, 320],
            "单位": ["%", "天", "人次", "台"],
            "时间": ["2024-01", "2024-01", "2024-01", "2024-01"]
        }
        df = pd.DataFrame(data)

        with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="指标数据", index=False)

        return file_path

    @pytest.fixture
    def sample_excel_with_merged(self, temp_dir):
        """创建包含合并单元格的Excel文件"""
        file_path = os.path.join(temp_dir, "test_merged.xlsx")

        wb = Workbook()
        ws = wb.active
        ws.title = "合并单元格测试"

        # 写入数据，部分单元格合并
        ws["A1"] = "指标名称"
        ws["B1"] = "数值"
        ws["C1"] = "单位"
        ws["D1"] = "时间"

        # 合并A2:A3（床位使用率）
        ws.merge_cells("A2:A3")
        ws["A2"] = "床位使用率"
        ws["B2"] = 85.5
        ws["B3"] = 86.2
        ws["C2"] = "%"
        ws["C3"] = "%"
        ws["D2"] = "2024-01"
        ws["D3"] = "2024-02"

        ws["A4"] = "平均住院日"
        ws["B4"] = 6.2
        ws["C4"] = "天"
        ws["D4"] = "2024-01"

        wb.save(file_path)
        return file_path

    @pytest.fixture
    def sample_multi_sheet_excel(self, temp_dir):
        """创建多sheet页的Excel文件"""
        file_path = os.path.join(temp_dir, "test_multi_sheet.xlsx")

        data1 = {
            "指标名称": ["床位使用率", "平均住院日"],
            "数值": [85.5, 6.2],
            "单位": ["%", "天"]
        }
        data2 = {
            "指标名称": ["门诊人次", "手术量"],
            "数值": [12500, 320],
            "单位": ["人次", "台"]
        }

        with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
            pd.DataFrame(data1).to_excel(writer, sheet_name="HIS数据", index=False)
            pd.DataFrame(data2).to_excel(writer, sheet_name="手术数据", index=False)

        return file_path

    def test_load_simple_excel(self, sample_excel_file):
        """测试加载简单Excel文件"""
        loader = ExcelLoader()
        indicators = loader.load_file(sample_excel_file)

        assert len(indicators) == 4
        assert all(isinstance(ind, Indicator) for ind in indicators)

        names = [ind.name for ind in indicators]
        assert "床位使用率" in names
        assert "平均住院日" in names

        # 检查数值解析
        bed_usage = next(ind for ind in indicators if ind.name == "床位使用率")
        assert bed_usage.value == 85.5

    def test_load_with_source_system(self, sample_excel_file):
        """测试指定来源系统"""
        loader = ExcelLoader()
        indicators = loader.load_file(sample_excel_file, source_system="测试系统")

        assert all(ind.source_system == "测试系统" for ind in indicators)

    def test_load_merged_cells(self, sample_excel_with_merged):
        """测试处理合并单元格"""
        loader = ExcelLoader()
        indicators = loader.load_file(sample_excel_with_merged)

        # 合并单元格应该被正确处理
        assert len(indicators) >= 3

    def test_load_multi_sheet(self, sample_multi_sheet_excel):
        """测试多sheet页读取"""
        loader = ExcelLoader()
        indicators = loader.load_file(sample_multi_sheet_excel)

        # 应该读取所有sheet的数据
        assert len(indicators) == 4

    def test_load_specific_sheet(self, sample_multi_sheet_excel):
        """测试读取指定sheet"""
        loader = ExcelLoader()
        indicators = loader.load_file(sample_multi_sheet_excel, sheet_name="HIS数据")

        assert len(indicators) == 2
        names = [ind.name for ind in indicators]
        assert "床位使用率" in names
        assert "平均住院日" in names

    def test_load_directory(self, temp_dir, sample_excel_file, sample_multi_sheet_excel):
        """测试批量加载目录"""
        loader = ExcelLoader()
        indicators = loader.load_directory(temp_dir)

        # 应该加载目录下所有Excel文件
        assert len(indicators) >= 4

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = ExcelLoader()
        indicators = loader.load_file("/nonexistent/path/file.xlsx")

        assert len(indicators) == 0

    def test_load_unsupported_format(self, temp_dir):
        """测试不支持的文件格式"""
        file_path = os.path.join(temp_dir, "test.txt")
        with open(file_path, "w") as f:
            f.write("test")

        loader = ExcelLoader()
        indicators = loader.load_file(file_path)

        assert len(indicators) == 0

    def test_normalize_column_name(self):
        """测试列名标准化"""
        loader = ExcelLoader()

        assert loader._normalize_column_name("指标名称") == "indicator_name"
        assert loader._normalize_column_name("数值") == "value"
        assert loader._normalize_column_name("value") == "value"
        assert loader._normalize_column_name("未知列名") == "未知列名"

    def test_parse_value(self):
        """测试数值解析"""
        loader = ExcelLoader()

        assert loader._parse_value(85.5) == 85.5
        assert loader._parse_value("85.5") == 85.5
        assert loader._parse_value("85.5%") == 85.5
        assert loader._parse_value("1,000") == 1000.0
        assert loader._parse_value(None) is None
        assert loader._parse_value("") is None

    def test_find_column(self):
        """测试列查找"""
        loader = ExcelLoader()
        columns = ["指标名称", "数值", "单位", "时间"]

        assert loader._find_column(columns, "indicator_name") == "指标名称"
        assert loader._find_column(columns, "value") == "数值"
        assert loader._find_column(columns, "nonexistent") is None

    def test_detect_source_system_from_filename(self, temp_dir):
        """测试从文件名推断来源系统"""
        loader = ExcelLoader()

        # 创建临时DataFrame用于测试
        import pandas as pd
        df = pd.DataFrame()

        # 测试不同文件名
        his_file = os.path.join(temp_dir, "his_indicators.xlsx")
        assert loader._detect_source_system(his_file, df, None) == "HIS系统"

        qc_file = os.path.join(temp_dir, "qc_indicators.xlsx")
        assert loader._detect_source_system(qc_file, df, None) == "质控系统"

        perf_file = os.path.join(temp_dir, "perf_indicators.xlsx")
        assert loader._detect_source_system(perf_file, df, None) == "绩效系统"

        unknown_file = os.path.join(temp_dir, "data.xlsx")
        assert loader._detect_source_system(unknown_file, df, None) == "未知系统"

    def test_load_xls_format(self, temp_dir):
        """测试xls格式支持"""
        file_path = os.path.join(temp_dir, "test.xls")

        data = {
            "指标名称": ["测试指标"],
            "数值": [100],
            "单位": ["个"]
        }
        df = pd.DataFrame(data)
        # 保存为xls格式
        df.to_excel(file_path, sheet_name="数据", index=False, engine="xlwt")

        loader = ExcelLoader()
        indicators = loader.load_file(file_path)

        assert len(indicators) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])