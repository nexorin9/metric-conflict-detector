"""
数据加载器调度器
根据文件扩展名自动选择合适的加载器，支持统一接口加载多源数据
"""

import os
import logging
from pathlib import Path
from typing import List, Dict, Optional, Any

from src.models import Indicator

logger = logging.getLogger(__name__)


class LoaderDispatcher:
    """数据加载器调度器"""

    # 文件扩展名到加载器的映射
    LOADER_MAPPING: Dict[str, str] = {
        ".csv": "csv",
        ".xlsx": "excel",
        ".xls": "excel",
        ".json": "json",
    }

    def __init__(self):
        """初始化调度器"""
        self._loaders: Dict[str, Any] = {}
        self._registered = False
        self._register_loaders()

    def _register_loaders(self):
        """注册所有内置加载器"""
        if self._registered:
            return

        from src.loaders.csv_loader import CSVLoader
        from src.loaders.excel_loader import ExcelLoader
        from src.loaders.json_loader import JSONLoader

        self._loaders["csv"] = CSVLoader()
        self._loaders["excel"] = ExcelLoader()
        self._loaders["json"] = JSONLoader()

        self._registered = True
        logger.debug(f"已注册加载器: {list(self._loaders.keys())}")

    def _get_loader_type(self, file_path: str) -> Optional[str]:
        """
        根据文件扩展名获取加载器类型

        Args:
            file_path: 文件路径

        Returns:
            加载器类型字符串，如 "csv", "excel", "json"，否则返回 None
        """
        ext = Path(file_path).suffix.lower()
        return self.LOADER_MAPPING.get(ext)

    def _get_loader(self, file_path: str) -> Optional[Any]:
        """
        根据文件路径获取合适的加载器

        Args:
            file_path: 文件路径

        Returns:
            对应的加载器实例，若不支持则返回 None
        """
        loader_type = self._get_loader_type(file_path)
        if loader_type and loader_type in self._loaders:
            return self._loaders[loader_type]
        return None

    def load_file(self, file_path: str, source_system: Optional[str] = None,
                  **kwargs) -> List[Indicator]:
        """
        加载单个文件，自动选择合适的加载器

        Args:
            file_path: 文件路径
            source_system: 指定来源系统名称
            **kwargs: 传递给具体加载器的额外参数

        Returns:
            Indicator列表
        """
        if not os.path.exists(file_path):
            logger.error(f"文件不存在: {file_path}")
            return []

        loader = self._get_loader(file_path)
        if not loader:
            ext = Path(file_path).suffix.lower()
            logger.error(f"不支持的文件类型: {ext}，文件: {file_path}")
            return []

        try:
            # 调用对应加载器的 load_file 方法
            if hasattr(loader, 'load_file'):
                return loader.load_file(file_path, source_system=source_system, **kwargs)
            else:
                logger.error(f"加载器 {loader} 没有 load_file 方法")
                return []
        except Exception as e:
            logger.error(f"加载文件失败 {file_path}: {e}")
            return []

    def load_directory(self, dir_path: str, recursive: bool = True,
                       **kwargs) -> List[Indicator]:
        """
        批量加载目录中的所有支持的文件

        Args:
            dir_path: 目录路径
            recursive: 是否递归搜索子目录
            **kwargs: 传递给具体加载器的额外参数

        Returns:
            所有文件的Indicator列表
        """
        if not os.path.exists(dir_path):
            logger.error(f"目录不存在: {dir_path}")
            return []

        if not os.path.isdir(dir_path):
            logger.error(f"路径不是目录: {dir_path}")
            return []

        path = Path(dir_path)
        all_indicators = []
        file_stats = {"csv": 0, "excel": 0, "json": 0, "skipped": 0}

        # 获取所有支持的文件
        for ext in self.LOADER_MAPPING.keys():
            if recursive:
                files = list(path.rglob(f"*{ext}"))
            else:
                files = list(path.glob(f"*{ext}"))

            for file_path in files:
                indicators = self.load_file(str(file_path), **kwargs)
                if indicators:
                    all_indicators.extend(indicators)
                    file_stats[ext.lstrip(".")] += 1
                else:
                    file_stats["skipped"] += 1

        logger.info(f"从目录 {dir_path} 共加载 {len(all_indicators)} 个指标，"
                    f"文件统计: CSV={file_stats['csv']}, Excel={file_stats['excel']}, "
                    f"JSON={file_stats['json']}, 跳过={file_stats['skipped']}")

        return all_indicators

    def load_all(self, paths: List[str], **kwargs) -> List[Indicator]:
        """
        批量加载多个文件或目录

        Args:
            paths: 文件或目录路径列表
            **kwargs: 传递给具体加载器的额外参数

        Returns:
            所有文件的Indicator列表
        """
        all_indicators = []

        for path in paths:
            if os.path.isdir(path):
                indicators = self.load_directory(path, **kwargs)
            elif os.path.isfile(path):
                indicators = self.load_file(path, **kwargs)
            else:
                logger.warning(f"路径不存在或不是有效路径: {path}")
                continue
            all_indicators.extend(indicators)

        # 按来源系统统计
        system_count: Dict[str, int] = {}
        for ind in all_indicators:
            system_count[ind.source_system] = system_count.get(ind.source_system, 0) + 1

        logger.info(f"共加载 {len(all_indicators)} 个指标，来自 {len(system_count)} 个系统")
        for system, count in system_count.items():
            logger.info(f"  - {system}: {count} 个指标")

        return all_indicators

    def get_supported_extensions(self) -> List[str]:
        """
        获取支持的文件扩展名列表

        Returns:
            支持的扩展名列表，如 [".csv", ".xlsx", ".xls", ".json"]
        """
        return list(self.LOADER_MAPPING.keys())

    def get_loader_info(self) -> Dict[str, Dict[str, Any]]:
        """
        获取已注册加载器的信息

        Returns:
            加载器信息字典
        """
        info = {}
        for name, loader in self._loaders.items():
            info[name] = {
                "class": loader.__class__.__name__,
                "extensions": [ext for ext, t in self.LOADER_MAPPING.items() if t == name]
            }
        return info