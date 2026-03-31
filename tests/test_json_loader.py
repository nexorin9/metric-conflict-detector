"""
JSON加载器单元测试
"""

import os
import json
import tempfile
from pathlib import Path

import pytest

from src.loaders.json_loader import JSONLoader


class TestJSONLoader:
    """JSONLoader测试类"""

    def setup_method(self):
        """每个测试方法前的准备工作"""
        self.loader = JSONLoader()
        self.temp_dir = tempfile.mkdtemp()

    def teardown_method(self):
        """每个测试方法后的清理工作"""
        import shutil
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _create_json_file(self, filename: str, data: dict) -> str:
        """创建临时JSON文件"""
        file_path = os.path.join(self.temp_dir, filename)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return file_path

    def test_load_simple_indicators(self):
        """测试加载简单指标列表"""
        data = {
            "indicators": [
                {"name": "床位使用率", "value": 95.5, "system": "HIS系统"},
                {"name": "平均住院日", "value": 7.2, "system": "HIS系统"},
                {"name": "门诊人次", "value": 1234, "system": "HIS系统"},
            ]
        }
        file_path = self._create_json_file("test_indicators.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 3
        assert indicators[0].name == "床位使用率"
        assert indicators[0].value == 95.5
        assert indicators[0].source_system == "HIS系统"

    def test_load_nested_json(self):
        """测试加载嵌套JSON结构"""
        data = {
            "result": {
                "data": [
                    {"指标名称": "床位使用率", "数值": 95.5, "来源系统": "质控系统"},
                    {"指标名称": "药占比", "数值": 30.2, "来源系统": "质控系统"},
                ]
            }
        }
        file_path = self._create_json_file("nested.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 2
        assert indicators[0].name == "床位使用率"
        assert indicators[1].name == "药占比"

    def test_load_api_response_format(self):
        """测试API响应格式JSON"""
        data = {
            "code": 200,
            "message": "success",
            "data": [
                {"indicator_name": "bed_occupancy_rate", "value": 95.5, "unit": "%"},
                {"indicator_name": "avg_stay_days", "value": 7.2, "unit": "天"},
            ]
        }
        file_path = self._create_json_file("api_response.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 2
        assert indicators[0].name == "bed_occupancy_rate"
        assert indicators[1].name == "avg_stay_days"

    def test_load_with_timestamp(self):
        """测试带时间戳的JSON"""
        data = {
            "items": [
                {
                    "指标名": "手术量",
                    "值": 156,
                    "时间": "2024-01",
                    "系统": "手术室系统"
                }
            ]
        }
        file_path = self._create_json_file("with_time.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 1
        assert indicators[0].name == "手术量"
        assert indicators[0].value == 156
        assert indicators[0].timestamp is not None

    def test_load_with_unit_and_formula(self):
        """测试带单位和计算公式的JSON"""
        data = {
            "data": [
                {
                    "name": "床位使用率",
                    "value": 95.5,
                    "unit": "%",
                    "formula": "实际占用床日数/开放床日数×100%",
                    "definition": "反映床位使用情况的指标"
                }
            ]
        }
        file_path = self._create_json_file("with_meta.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 1
        assert indicators[0].unit == "%"
        assert indicators[0].formula == "实际占用床日数/开放床日数×100%"
        assert indicators[0].definition == "反映床位使用情况的指标"

    def test_load_directory(self):
        """测试批量加载目录"""
        data1 = {"indicators": [{"name": "指标A", "value": 100}]}
        data2 = {"indicators": [{"name": "指标B", "value": 200}]}

        self._create_json_file("file1.json", data1)
        self._create_json_file("file2.json", data2)

        indicators = self.loader.load_directory(self.temp_dir)

        assert len(indicators) == 2
        names = [ind.name for ind in indicators]
        assert "指标A" in names
        assert "指标B" in names

    def test_load_empty_list(self):
        """测试空列表"""
        data = {"indicators": []}
        file_path = self._create_json_file("empty.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 0

    def test_load_invalid_json(self):
        """测试无效JSON"""
        file_path = os.path.join(self.temp_dir, "invalid.json")
        with open(file_path, "w", encoding="utf-8") as f:
            f.write("{ invalid json }")

        indicators = self.loader.load_file(file_path)
        assert len(indicators) == 0

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        indicators = self.loader.load_file("/nonexistent/path.json")
        assert len(indicators) == 0

    def test_detect_source_system_from_filename(self):
        """测试从文件名推断来源系统"""
        data = {"indicators": [{"name": "test", "value": 100}]}

        his_path = self._create_json_file("his_indicators.json", data)
        indicators = self.loader.load_file(his_path)
        assert indicators[0].source_system == "HIS系统"

        qc_path = self._create_json_file("qc_indicators.json", data)
        indicators = self.loader.load_file(qc_path)
        assert indicators[0].source_system == "质控系统"

        perf_path = self._create_json_file("perf_indicators.json", data)
        indicators = self.loader.load_file(perf_path)
        assert indicators[0].source_system == "绩效系统"

    def test_percentage_value_parsing(self):
        """测试百分比值解析"""
        data = {"indicators": [{"name": "占比", "value": "45.6%"}]}
        file_path = self._create_json_file("percent.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 1
        assert indicators[0].value == 45.6

    def test_flatten_nested_dict(self):
        """测试嵌套字典展平"""
        data = {
            "data": {
                "items": [
                    {"name": "指标1", "value": 100},
                    {"name": "指标2", "value": 200}
                ]
            }
        }
        file_path = self._create_json_file("flatten.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 2

    def test_load_with_source_system_field(self):
        """测试从字段中获取来源系统"""
        data = {
            "items": [
                {
                    "指标名称": "门诊人次",
                    "数值": 5000,
                    "系统": "门诊系统",
                    "单位": "人次"
                }
            ]
        }
        file_path = self._create_json_file("with_source.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) == 1
        assert indicators[0].source_system == "门诊系统"

    def test_auto_detect_system_from_nested_data(self):
        """测试从嵌套数据中自动检测系统"""
        data = {
            "data": {
                "source": "绩效管理系统",
                "records": [
                    {"name": "手术量", "value": 500}
                ]
            }
        }
        file_path = self._create_json_file("nested_source.json", data)
        indicators = self.loader.load_file(file_path)

        assert len(indicators) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
