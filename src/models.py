"""
医院指标口径冲突检测与溯源系统 - 核心数据模型
"""

from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class DataType(Enum):
    """数据类型枚举"""
    NUMBER = "number"
    PERCENTAGE = "percentage"
    RATIO = "ratio"
    CURRENCY = "currency"
    DURATION = "duration"
    COUNT = "count"
    TEXT = "text"


class RefreshFrequency(Enum):
    """刷新频率枚举"""
    REAL_TIME = "real_time"
    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    YEARLY = "yearly"


class ConnectionType(Enum):
    """连接类型枚举"""
    FILE = "file"
    API = "api"
    DATABASE = "database"
    MANUAL = "manual"


@dataclass
class SystemSource:
    """系统数据源"""
    system_name: str  # 系统名
    data_path: str  # 数据路径
    connection_type: ConnectionType  # 连接类型
    description: Optional[str] = None  # 系统描述
    metadata: Dict[str, Any] = field(default_factory=dict)  # 其他元数据

    def __repr__(self) -> str:
        return f"SystemSource(system={self.system_name}, path={self.data_path}, type={self.connection_type.value})"


@dataclass
class Indicator:
    """指标定义"""
    name: str  # 指标名
    value: Any  # 当前值
    source_system: str  # 来源系统
    definition: str = ""  # 口径说明
    formula: str = ""  # 计算公式
    data_type: DataType = DataType.NUMBER  # 数据类型
    refresh_frequency: RefreshFrequency = RefreshFrequency.DAILY  # 刷新频率
    unit: str = ""  # 单位
    timestamp: Optional[datetime] = None  # 数据时间戳
    metadata: Dict[str, Any] = field(default_factory=dict)  # 其他元数据

    def __repr__(self) -> str:
        return f"Indicator(name={self.name}, value={self.value}, system={self.source_system}, unit={self.unit})"

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "name": self.name,
            "value": self.value,
            "source_system": self.source_system,
            "definition": self.definition,
            "formula": self.formula,
            "data_type": self.data_type.value,
            "refresh_frequency": self.refresh_frequency.value,
            "unit": self.unit,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "metadata": self.metadata,
        }


@dataclass
class ConflictRecord:
    """冲突记录"""
    indicator_name: str  # 指标名
    involved_systems: List[str] = field(default_factory=list)  # 涉及系统
    values: Dict[str, Any] = field(default_factory=dict)  # 数值列表 {系统名: 数值}
    definition_diff: str = ""  # 口径差异描述
    difference_rate: float = 0.0  # 差异程度（百分比）
    risk_level: str = "low"  # 风险等级 high/medium/low
    possible_reasons: List[str] = field(default_factory=list)  # 可能原因列表
    lineage_analysis: str = ""  # 溯源分析文本
    recommendations: List[str] = field(default_factory=list)  # 建议列表

    def __repr__(self) -> str:
        return f"ConflictRecord(name={self.indicator_name}, systems={self.involved_systems}, diff={self.difference_rate:.2%})"

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "indicator_name": self.indicator_name,
            "involved_systems": self.involved_systems,
            "values": self.values,
            "definition_diff": self.definition_diff,
            "difference_rate": self.difference_rate,
            "risk_level": self.risk_level,
            "possible_reasons": self.possible_reasons,
            "lineage_analysis": self.lineage_analysis,
            "recommendations": self.recommendations,
        }


@dataclass
class IndicatorGroup:
    """指标分组（包含来自不同系统的同名/近似指标）"""
    standard_name: str  # 标准指标名
    indicators: List[Indicator] = field(default_factory=list)  # 指标列表
    matched_names: Dict[str, List[str]] = field(default_factory=dict)  # {系统名: [匹配到的指标名列表]}
    conflict_record: Optional[ConflictRecord] = None  # 冲突记录

    def __repr__(self) -> str:
        return f"IndicatorGroup(name={self.standard_name}, count={len(self.indicators)})"

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "standard_name": self.standard_name,
            "indicators": [ind.to_dict() for ind in self.indicators],
            "matched_names": self.matched_names,
            "conflict_record": self.conflict_record.to_dict() if self.conflict_record else None,
        }
