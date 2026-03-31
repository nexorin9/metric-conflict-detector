"""
配置文件加载器
支持YAML/JSON格式的批量数据导入配置
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

import yaml

logger = logging.getLogger(__name__)


class DataSourceConfig:
    """数据源配置"""

    def __init__(
        self,
        name: str,
        path: str,
        source_type: str,
        description: str = "",
        definition: str = "",
        formula: str = "",
        refresh_frequency: str = "daily",
        unit: str = "",
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.name = name
        self.path = path
        self.source_type = source_type
        self.description = description
        self.definition = definition
        self.formula = formula
        self.refresh_frequency = refresh_frequency
        self.unit = unit
        self.metadata = metadata or {}

    def __repr__(self) -> str:
        return f"DataSourceConfig(name={self.name}, path={self.path}, type={self.source_type})"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DataSourceConfig":
        """从字典创建配置对象"""
        return cls(
            name=data.get("name", ""),
            path=data.get("path", ""),
            source_type=data.get("type", "file"),
            description=data.get("description", ""),
            definition=data.get("definition", ""),
            formula=data.get("formula", ""),
            refresh_frequency=data.get("refresh_frequency", "daily"),
            unit=data.get("unit", ""),
            metadata=data.get("metadata", {})
        )

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "name": self.name,
            "path": self.path,
            "type": self.source_type,
            "description": self.description,
            "definition": self.definition,
            "formula": self.formula,
            "refresh_frequency": self.refresh_frequency,
            "unit": self.unit,
            "metadata": self.metadata
        }


class ConfigLoader:
    """配置文件加载器"""

    def __init__(self):
        self.sources: List[DataSourceConfig] = []
        self.global_config: Dict[str, Any] = {}

    def load(self, config_path: str) -> bool:
        """
        加载配置文件

        Args:
            config_path: 配置文件路径

        Returns:
            是否加载成功
        """
        path = Path(config_path)

        if not path.exists():
            logger.error(f"配置文件不存在: {config_path}")
            return False

        try:
            if path.suffix.lower() in [".yaml", ".yml"]:
                return self._load_yaml(config_path)
            elif path.suffix.lower() == ".json":
                return self._load_json(config_path)
            else:
                logger.error(f"不支持的配置文件格式: {path.suffix}")
                return False
        except Exception as e:
            logger.exception(f"加载配置文件失败: {e}")
            return False

    def _load_yaml(self, config_path: str) -> bool:
        """加载YAML格式配置"""
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)

            return self._parse_config_data(data)
        except yaml.YAMLError as e:
            logger.error(f"YAML解析错误: {e}")
            return False

    def _load_json(self, config_path: str) -> bool:
        """加载JSON格式配置"""
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            return self._parse_config_data(data)
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析错误: {e}")
            return False

    def _parse_config_data(self, data: Dict[str, Any]) -> bool:
        """解析配置数据"""
        if not data:
            logger.error("配置文件为空")
            return False

        # 解析全局配置
        self.global_config = {
            "threshold": data.get("threshold", 0.05),
            "match_threshold": data.get("match_threshold", 0.8),
            "output_format": data.get("output_format", "all"),
            "output_dir": data.get("output_dir", "output"),
        }

        # 解析数据源列表
        sources_data = data.get("sources", [])
        if not sources_data:
            logger.warning("配置文件中未找到数据源定义")
            return False

        self.sources = []
        for src in sources_data:
            try:
                source_config = DataSourceConfig.from_dict(src)
                self.sources.append(source_config)
            except Exception as e:
                logger.warning(f"数据源配置解析失败: {src}, 错误: {e}")
                continue

        logger.info(f"成功加载 {len(self.sources)} 个数据源配置")
        return True

    def get_sources(self) -> List[DataSourceConfig]:
        """获取所有数据源配置"""
        return self.sources

    def get_source_by_name(self, name: str) -> Optional[DataSourceConfig]:
        """根据名称获取数据源配置"""
        for source in self.sources:
            if source.name == name:
                return source
        return None

    def validate(self) -> tuple[bool, List[str]]:
        """
        验证配置有效性

        Returns:
            (是否有效, 错误信息列表)
        """
        errors = []

        # 验证数据源
        for source in self.sources:
            if not source.path:
                errors.append(f"数据源 '{source.name}' 缺少路径配置")
                continue

            path = Path(source.path)
            # 如果是相对路径，基于配置文件所在目录
            if not path.is_absolute():
                continue

            if not path.exists():
                errors.append(f"数据源 '{source.name}' 路径不存在: {source.path}")

        # 检查重名数据源
        names = [s.name for s in self.sources]
        if len(names) != len(set(names)):
            errors.append("存在重名的数据源配置")

        return len(errors) == 0, errors

    def get_global_config(self) -> Dict[str, Any]:
        """获取全局配置"""
        return self.global_config