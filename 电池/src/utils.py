"""
公用工具模块：绘图辅助、CSV 数据加载、电流符号转换
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")  # 非交互后端
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# 设置中文字体（Windows 环境用 Microsoft YaHei）
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["axes.unicode_minus"] = False

# 图表通用编号计数器
FIGURE_COUNTER = {"cap": 0}
TABLE_COUNTER = {"cap": 0}

def next_fig_num(prefix: str = "Fig") -> str:
    """生成图表编号，如 Fig.1, Fig.2..."""
    FIGURE_COUNTER["cap"] = FIGURE_COUNTER.get("cap", 0) + 1
    return f"{prefix}{FIGURE_COUNTER['cap']}"

def next_tab_num(prefix: str = "Table") -> str:
    """生成表格编号，如 Table 1, Table 2..."""
    TABLE_COUNTER["cap"] = TABLE_COUNTER.get("cap", 0) + 1
    return f"{prefix} {TABLE_COUNTER['cap']}"
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from config import (
    AGING_STAGES, OUTPUT_DIR, FIGURES_DIR, TABLES_DIR, REPORT_DATA_DIR,
    PLOT_STYLE, CURRENT_SIGN_CONVENTION, HPPC_PARAMS
)

# 应用绘图样式
plt.rcParams.update(PLOT_STYLE)

# 老化阶段显示名称和颜色
STAGE_STYLE = {
    "新电芯": {"color": "#2ecc71", "marker": "o", "label": "0 循环 (新电芯)"},
    "老化阶段1_360循环": {"color": "#f39c12", "marker": "s", "label": "360 循环"},
    "老化阶段2_900循环": {"color": "#e74c3c", "marker": "^", "label": "900 循环"},
}


def load_csv(stage_name: str, test_type: str, data_type: str = "record") -> pd.DataFrame:
    """
    从预处理 CSV 加载数据
    data_type: 'record' | 'cycle' | 'step'
    """
    path = REPORT_DATA_DIR / f"{stage_name}_{test_type}_{data_type}.csv"
    if not path.exists():
        return pd.DataFrame()
    df = pd.read_csv(path)
    return df


def load_all_records() -> Dict[str, Dict[str, pd.DataFrame]]:
    """加载所有老化阶段和测试类型的 record 数据"""
    data = {}
    for stage in AGING_STAGES:
        data[stage] = {}
        for test_type in ["Cap", "HPPC", "FUDS", "NEDC"]:
            df = load_csv(stage, test_type, "record")
            if not df.empty and CURRENT_SIGN_CONVENTION == "discharge_positive":
                # 翻转电流符号：原始充电为正 -> 放电为正
                df = df.copy()
                df["current_A"] = -df["current_A"]
            data[stage][test_type] = df
    return data


def convert_to_discharge_positive(df: pd.DataFrame) -> pd.DataFrame:
    """
    将电流转换为 放电为正、充电为负 的约定
    如果已经是此约定则不变
    """
    if CURRENT_SIGN_CONVENTION == "discharge_positive":
        return df
    df = df.copy()
    df["current_A"] = -df["current_A"]
    return df


def save_table(df: pd.DataFrame, filename: str):
    """保存 DataFrame 为 CSV"""
    path = TABLES_DIR / filename
    df.to_csv(path, index=False, float_format="%.6f")
    print(f"  📄 已保存: {path}")


def setup_output_dirs():
    """创建输出目录"""
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DATA_DIR.mkdir(parents=True, exist_ok=True)


def find_step_transitions(df: pd.DataFrame) -> Dict[str, List[int]]:
    """
    从 record 数据中找出各工步的起止索引
    返回 {step_name: [start_idx, end_idx, ...]}
    """
    if "step_name" not in df.columns:
        return {}

    transitions = {}
    current_step = None
    start_idx = None

    for i, row in df.iterrows():
        step_name = row["step_name"]
        if step_name != current_step:
            if current_step is not None and start_idx is not None:
                if current_step not in transitions:
                    transitions[current_step] = []
                transitions[current_step].append((start_idx, i - 1))
            current_step = step_name
            start_idx = i

    # 最后一个
    if current_step is not None and start_idx is not None:
        if current_step not in transitions:
            transitions[current_step] = []
        transitions[current_step].append((start_idx, len(df) - 1))

    return transitions


def detect_current_step(df: pd.DataFrame, current_col: str = "current_A",
                         threshold: float = 0.01) -> np.ndarray:
    """
    检测电流状态：0=静置, 1=放电, -1=充电
    基于电流符号约定：放电为正, 充电为负
    """
    current = df[current_col].values
    state = np.zeros_like(current, dtype=int)
    state[current > threshold] = 1     # 放电
    state[current < -threshold] = -1    # 充电
    return state


def add_elapsed_time(df: pd.DataFrame) -> pd.DataFrame:
    """
    确保时间列从 0 开始
    """
    if "time_s" in df.columns:
        df = df.copy()
        t0 = df["time_s"].iloc[0]
        if pd.notna(t0):
            df["elapsed_s"] = df["time_s"] - t0
        else:
            df["elapsed_s"] = df.index.astype(float)
    else:
        df = df.copy()
        df["elapsed_s"] = df.index.astype(float)
    return df
