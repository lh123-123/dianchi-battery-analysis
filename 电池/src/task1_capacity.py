"""
任务 1：数据预处理与容量分析

步骤：
1. 从 Cap 文件的 cycle sheet 提取充放电容量
2. 计算库仑效率
3. 绘制容量随循环次数的变化
4. 分析充放电容量差异原因
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

from config import AGING_STAGES, FIGURES_DIR, TABLES_DIR
from utils import load_csv, save_table, STAGE_STYLE, next_fig_num, next_tab_num


def extract_capacity_data() -> pd.DataFrame:
    """
    提取所有老化阶段的容量数据
    """
    records = []
    for stage_name in AGING_STAGES:
        df = load_csv(stage_name, "Cap", "cycle")
        if df.empty:
            print(f"  [警告] {stage_name} 无 cycle 数据")
            continue
        df = df.copy()
        df["老化阶段"] = stage_name
        df["循环数"] = AGING_STAGES[stage_name]["cycles"]
        records.append(df)

    if not records:
        raise ValueError("未找到任何容量数据")
    return pd.concat(records, ignore_index=True)


def capacity_to_long_format(df: pd.DataFrame) -> pd.DataFrame:
    """将宽格式容量数据转为长格式，便于绘图"""
    rows = []
    for _, row in df.iterrows():
        rows.append({
            "老化阶段": row["老化阶段"],
            "循环数": row["循环数"],
            "循环序号": row["cycle"],
            "类型": "充电容量",
            "容量_Ah": row["charge_capacity_Ah"],
        })
        rows.append({
            "老化阶段": row["老化阶段"],
            "循环数": row["循环数"],
            "循环序号": row["cycle"],
            "类型": "放电容量",
            "容量_Ah": row["discharge_capacity_Ah"],
        })
        rows.append({
            "老化阶段": row["老化阶段"],
            "循环数": row["循环数"],
            "循环序号": row["cycle"],
            "类型": "库仑效率",
            "容量_Ah": row["efficiency_pct"],
        })
    return pd.DataFrame(rows)


def run():
    """
    执行容量分析
    """
    print("=" * 50)
    print("任务 1：数据预处理与容量分析")
    print("=" * 50)

    # 提取容量数据
    cap_df = extract_capacity_data()
    print(f"  提取了 {len(cap_df)} 行容量数据")

    # 保存容量表（Table 1）
    tab_id = next_tab_num()
    save_table(cap_df, "capacity_summary.csv")
    print(f"  📄 {tab_id}: capacity_summary.csv")

    # 绘制容量衰减曲线（Fig.1）
    fig_id = next_fig_num()
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    fig.suptitle(f"{fig_id} 容量随循环次数的变化", fontsize=13, fontweight="bold")

    # 左图：充放电容量 vs 循环序号
    ax = axes[0]
    for stage_name, style in STAGE_STYLE.items():
        sub = cap_df[cap_df["老化阶段"] == stage_name]
        if sub.empty:
            continue
        ax.plot(sub["cycle"], sub["charge_capacity_Ah"],
                color=style["color"], marker=style["marker"],
                linestyle="--", alpha=0.7, label=f'{style["label"]} 充电')
        ax.plot(sub["cycle"], sub["discharge_capacity_Ah"],
                color=style["color"], marker=style["marker"],
                linestyle="-", label=f'{style["label"]} 放电')
    ax.set_xlabel("循环序号 (cycle)")
    ax.set_ylabel("容量 (Ah)")
    ax.set_title("(a) 充放电容量 vs 循环次数")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    # 右图：库仑效率
    ax = axes[1]
    for stage_name, style in STAGE_STYLE.items():
        sub = cap_df[cap_df["老化阶段"] == stage_name]
        if sub.empty:
            continue
        ax.plot(sub["cycle"], sub["efficiency_pct"],
                color=style["color"], marker=style["marker"],
                label=style["label"])
    ax.set_xlabel("循环序号 (cycle)")
    ax.set_ylabel("库仑效率 (%)")
    ax.set_title("(b) 库仑效率 vs 循环次数")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    ax.set_ylim(95, 101)

    plt.tight_layout()
    fig_path = FIGURES_DIR / "task1_capacity_analysis.png"
    fig.savefig(fig_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  📊 {fig_id} 已保存: {fig_path}")

    # 输出关键数据摘要
    print(f"\n  ┌── {tab_id} 容量数据摘要 ──────────────────────────────────────┐")
    print("  ├──────────────┬──────────┬──────────┬──────────┬──────────┤")
    print("  │ 老化阶段     │ 循环数   │ 充电容量 │ 放电容量 │ 效率     │")
    print("  ├──────────────┼──────────┼──────────┼──────────┼──────────┤")

    for stage_name in AGING_STAGES:
        sub = cap_df[cap_df["老化阶段"] == stage_name]
        if sub.empty:
            continue
        # 取最后一个充放电都非零的完整循环
        complete = sub[(sub["charge_capacity_Ah"] > 0) & (sub["discharge_capacity_Ah"] > 0)]
        if not complete.empty:
            last = complete.iloc[-1]
            chg = last["charge_capacity_Ah"]
            dch = last["discharge_capacity_Ah"]
            eff = last["efficiency_pct"]
        else:
            last = sub.iloc[-1]
            chg = last["charge_capacity_Ah"]
            dch = last["discharge_capacity_Ah"]
            eff = last["efficiency_pct"]
        print(f"  │ {stage_name:<12} │ {AGING_STAGES[stage_name]['cycles']:>8} │ "
              f"{chg:>8.3f} │ {dch:>8.3f} │ {eff:>6.1f}% │")

    print("  └──────────────┴──────────┴──────────┴──────────┴──────────┘")

    return cap_df


if __name__ == "__main__":
    run()
