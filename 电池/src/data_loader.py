"""
数据加载模块：读取 .xls 文件，拼接多个 record sheet，统一列名和单位
"""

import xlrd
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from config import DATA_DIR, AGING_STAGES, CURRENT_SIGN_CONVENTION

# 标准列名映射 (中文 -> 英文)
COLUMN_MAP = {
    "循环序号": "cycle",
    "工步序号": "step",
    "工步名称": "step_name",
    "记录序号": "record_no",
    "记录时间(h:min:s.ms)": "time_str",
    "电压(V)": "voltage_V",
    "电流(A)": "current_A",
    "容量(Ah)": "capacity_Ah",
    "能量(Wh)": "energy_Wh",
    "绝对时间": "abs_time",
    # cycle sheet 列名
    "充电容量(Ah)": "charge_capacity_Ah",
    "放电容量(Ah)": "discharge_capacity_Ah",
    "充放电效率(%)": "efficiency_pct",
    "充电能量(Wh)": "charge_energy_Wh",
    "放电能量(Wh)": "discharge_energy_Wh",
}


def parse_time_to_seconds(time_str: str) -> float:
    """
    将 'h:min:s.ms' 格式的时间字符串转换为总秒数
    例如 '1:30:34.900' -> 5434.9
    """
    if not time_str or time_str == "":
        return np.nan
    parts = time_str.split(":")
    if len(parts) == 3:
        h = float(parts[0])
        m = float(parts[1])
        s = float(parts[2])
        return h * 3600 + m * 60 + s
    return np.nan


def load_record_data(filepath: Path) -> pd.DataFrame:
    """
    加载一个 .xls 文件的所有 record sheet，拼接为一个完整的时间序列表

    Parameters
    ----------
    filepath : Path
        .xls 文件路径

    Returns
    -------
    pd.DataFrame
        拼接后的完整时间序列数据
    """
    wb = xlrd.open_workbook(str(filepath))
    sheet_names = wb.sheet_names()

    # 找出所有 record sheet
    record_sheets = [s for s in sheet_names if s.startswith("record")]

    if not record_sheets:
        # 如果没有 record sheet，尝试用 'record'
        if "record" in sheet_names:
            record_sheets = ["record"]
        else:
            raise ValueError(f"文件 {filepath} 中未找到 record sheet，可用 sheets: {sheet_names}")

    frames = []
    for sheet_name in record_sheets:
        ws = wb.sheet_by_name(sheet_name)
        # 第一行是表头
        headers = [COLUMN_MAP.get(h, h) for h in ws.row_values(0)]
        rows = []
        for r in range(1, ws.nrows):
            rows.append(ws.row_values(r))

        df = pd.DataFrame(rows, columns=headers)

        # 转换时间列
        if "time_str" in df.columns:
            df["time_s"] = df["time_str"].apply(parse_time_to_seconds)
            # 对于拆分的 sheet，序号是连续的，时间也是连续的
            # 但不同 sheet 之间需要加上偏移
            # 用绝对时间来判断连续性
            pass
        frames.append(df)

    # 拼接所有 record sheet
    df_all = pd.concat(frames, ignore_index=True)

    # 如果有多列，去重（避免 sheet 边界重复）
    if "record_no" in df_all.columns:
        df_all = df_all.drop_duplicates(subset=["record_no"])

    # 数值类型转换
    numeric_cols = ["voltage_V", "current_A", "capacity_Ah", "energy_Wh", "cycle", "step"]
    for col in numeric_cols:
        if col in df_all.columns:
            df_all[col] = pd.to_numeric(df_all[col], errors="coerce")

    # 按记录序号排序
    if "record_no" in df_all.columns:
        df_all["record_no"] = pd.to_numeric(df_all["record_no"], errors="coerce")
        df_all = df_all.sort_values("record_no").reset_index(drop=True)

    # 转换电流符号约定（如需要）
    # 原始数据：充电为正 (+), 放电为负 (-)
    # 根据 config 决定是否翻转
    if CURRENT_SIGN_CONVENTION == "discharge_positive" and "current_A" in df_all.columns:
        # 原始充电为正，需要翻转为充电为负
        # 但注意：我们保留原始数据，在需要时使用 current_signed 列
        pass

    return df_all


def load_cycle_data(filepath: Path) -> pd.DataFrame:
    """
    加载 .xls 文件的 cycle sheet（容量摘要数据）

    Parameters
    ----------
    filepath : Path
        .xls 文件路径

    Returns
    -------
    pd.DataFrame
        循环级摘要数据
    """
    wb = xlrd.open_workbook(str(filepath))

    if "cycle" not in wb.sheet_names():
        return pd.DataFrame()

    ws = wb.sheet_by_name("cycle")
    headers = [COLUMN_MAP.get(h, h) for h in ws.row_values(0)]
    rows = []
    for r in range(1, ws.nrows):
        rows.append(ws.row_values(r))

    df = pd.DataFrame(rows, columns=headers)
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_step_data(filepath: Path) -> pd.DataFrame:
    """
    加载 .xls 文件的 step sheet（工步摘要数据）
    """
    wb = xlrd.open_workbook(str(filepath))

    if "step" not in wb.sheet_names():
        return pd.DataFrame()

    ws = wb.sheet_by_name("step")
    headers = [COLUMN_MAP.get(h, h) for h in ws.row_values(0)]
    rows = []
    for r in range(1, ws.nrows):
        rows.append(ws.row_values(r))

    df = pd.DataFrame(rows, columns=headers)
    for col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_all_test_data() -> Dict[str, Dict[str, Dict[str, pd.DataFrame]]]:
    """
    加载所有老化阶段的所有测试数据

    Returns
    -------
    Dict[aging_stage][test_type] = {
        "record": DataFrame,
        "cycle": DataFrame,
        "step": DataFrame
    }
    """
    all_data = {}

    for stage_name, stage_info in AGING_STAGES.items():
        stage_dir = DATA_DIR / stage_info["dir"]
        all_data[stage_name] = {}

        for test_type in ["Cap", "HPPC", "FUDS", "NEDC"]:
            filename = f"HRCYC_{stage_info['file_suffix']}_{test_type}.xls"
            filepath = stage_dir / filename

            if not filepath.exists():
                print(f"  [警告] 文件不存在: {filepath}")
                all_data[stage_name][test_type] = {}
                continue

            record_df = load_record_data(filepath)
            cycle_df = load_cycle_data(filepath)
            step_df = load_step_data(filepath)

            all_data[stage_name][test_type] = {
                "record": record_df,
                "cycle": cycle_df,
                "step": step_df,
            }
            print(f"  ✓ {stage_name} / {test_type}: record={len(record_df)}行, cycle={len(cycle_df)}行")

    return all_data


def convert_current_sign(df: pd.DataFrame) -> pd.DataFrame:
    """
    将电流符号转换为统一的约定：放电为正、充电为负
    原始数据中：充电为正 (+), 放电为负 (-)
    """
    if "current_A" in df.columns:
        df = df.copy()
        df["current_A_raw"] = df["current_A"]  # 保存原始值
        df["current_A"] = -df["current_A"]  # 翻转符号
    return df


if __name__ == "__main__":
    # 测试数据加载
    data = load_all_test_data()
    print("\n数据加载完成!")
