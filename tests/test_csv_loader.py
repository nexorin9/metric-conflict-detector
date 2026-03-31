"""
CSV加载器单元测试
"""

import os
import tempfile
import pytest
from pathlib import Path

import pandas as pd

from src.loaders.csv_loader import CSVLoader
from src.models import Indicator


class TestCSVLoader:
    """CSVLoader测试类"""

    @pytest.fixture
    def temp_csv_file(self):
        """创建临时CSV测试文件"""
        content = """指标名称,数值,单位,时间
床位使用率,85.5,%,2024-01
平均住院日,7.2,天,2024-01
门诊人次,12500,人次,2024-01
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv",
                                        delete=False, encoding="utf-8") as f:
            f.write(content)
            f.flush()
            yield f.name
        os.unlink(f.name)

    @pytest.fixture
    def temp_csv_gbk(self):
        """创建GBK编码的临时CSV测试文件"""
        content = """指标名称,数值,单位
床位使用率,90.5,%
平均住院日,6.8,天
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv",
                                        delete=False, encoding="gbk") as f:
            f.write(content)
            f.flush()
            yield f.name
        os.unlink(f.name)

    @pytest.fixture
    def temp_csv_with_comments(self):
        """创建带注释行的临时CSV文件"""
        content = """# 这是一个注释行
# 另一行注释
指标名称,数值,来源系统
床位使用率,85.5,HIS系统
平均住院日,7.2,HIS系统
"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv",
                                        delete=False, encoding="utf-8") as f:
            f.write(content)
            f.flush()
            yield f.name
        os.unlink(f.name)

    @pytest.fixture
    def temp_csv_directory(self):
        """创建包含多个CSV文件的临时目录"""
        temp_dir = tempfile.mkdtemp()

        # 文件1
        df1 = pd.DataFrame({
            "指标名称": ["床位使用率", "平均住院日"],
            "数值": [85.5, 7.2],
            "单位": ["%", "天"],
            "时间": ["2024-01", "2024-01"]
        })
        df1.to_csv(os.path.join(temp_dir, "his_indicators.csv"),
                   index=False, encoding="utf-8")

        # 文件2
        df2 = pd.DataFrame({
            "指标名称": ["床位使用率", "药占比"],
            "数值": [88.0, 30.5],
            "单位": ["%", "%"],
            "时间": ["2024-01", "2024-01"]
        })
        df2.to_csv(os.path.join(temp_dir, "qc_indicators.csv"),
                   index=False, encoding="utf-8")

        yield temp_dir

        # 清理
        for f in Path(temp_dir).glob("*.csv"):
            os.unlink(f)
        os.rmdir(temp_dir)

    def test_load_file(self, temp_csv_file):
        """测试加载单个CSV文件"""
        loader = CSVLoader()
        indicators = loader.load_file(temp_csv_file)

        assert len(indicators) == 3
        assert all(isinstance(ind, Indicator) for ind in indicators)
        assert indicators[0].name == "床位使用率"
        assert indicators[0].value == 85.5
        assert indicators[0].unit == "%"

    def test_load_file_gbk_encoding(self, temp_csv_gbk):
        """测试GBK编码文件加载"""
        loader = CSVLoader()
        indicators = loader.load_file(temp_csv_gbk)

        assert len(indicators) == 2
        assert indicators[0].name == "床位使用率"
        assert indicators[0].value == 90.5

    def test_load_file_with_comments(self, temp_csv_with_comments):
        """测试加载带注释行的CSV文件"""
        loader = CSVLoader()
        indicators = loader.load_file(temp_csv_with_comments)

        assert len(indicators) == 2
        assert all(ind.name in ["床位使用率", "平均住院日"] for ind in indicators)

    def test_load_directory(self, temp_csv_directory):
        """测试批量加载目录"""
        loader = CSVLoader()
        indicators = loader.load_directory(temp_csv_directory)

        assert len(indicators) == 4
        # 检查来自不同系统的指标
        systems = set(ind.source_system for ind in indicators)
        assert len(systems) >= 1

    def test_load_unified_interface(self, temp_csv_file):
        """测试统一加载接口"""
        loader = CSVLoader()
        indicators = loader.load(temp_csv_file)

        assert len(indicators) == 3
        assert indicators[0].name == "床位使用率"

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        loader = CSVLoader()
        indicators = loader.load_file("/nonexistent/path/file.csv")

        assert len(indicators) == 0

    def test_load_directory_nonexistent(self):
        """测试加载不存在的目录"""
        loader = CSVLoader()
        indicators = loader.load_directory("/nonexistent/directory")

        assert len(indicators) == 0

    def test_indicator_values_parsing(self, temp_csv_file):
        """测试数值解析"""
        loader = CSVLoader()
        indicators = loader.load_file(temp_csv_file)

        # 检查数值类型
        assert isinstance(indicators[0].value, float)
        assert indicators[0].value == 85.5

        # 检查整数值
        assert isinstance(indicators[2].value, float) or isinstance(indicators[2].value, int)
        assert indicators[2].value == 12500.0

    def test_source_system_detection(self, temp_csv_file):
        """测试来源系统自动检测"""
        loader = CSVLoader()
        indicators = loader.load_file(temp_csv_file)

        # 默认应检测为未知系统（文件名无特征）
        assert all(ind.source_system == "未知系统" for ind in indicators)

    def test_explicit_source_system(self, temp_csv_file):
        """测试显式指定来源系统"""
        loader = CSVLoader()
        indicators = loader.load_file(temp_csv_file, source_system="HIS系统")

        assert all(ind.source_system == "HIS系统" for ind in indicators)

    def test_empty_csv(self):
        """测试空CSV文件"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv",
                                        delete=False, encoding="utf-8") as f:
            f.write("指标名称,数值\n")
            f.flush()
            file_path = f.name

        loader = CSVLoader()
        indicators = loader.load_file(file_path)

        os.unlink(file_path)
        assert len(indicators) == 0
