"""
任务 2：OCV-SOC 曲线构建（基于 step_name 驱动）

步骤：
1. 使用 HPPC step 信息直接定位脉冲单元
2. 提取静置末端电压作为 OCV
3. 通过容量积分计算 SOC
4. 绘制 3 个老化状态的 OCV-SOC 曲线
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.interpolate import interp1d

from config import AGING_STAGES, FIGURES_DIR, TABLES_DIR
from utils import load_csv, load_all_records, save_table, STAGE_STYLE, add_elapsed_time, next_fig_num, next_tab_num


def extract_ocv_from_hppc(hppc_record: pd.DataFrame, hppc_step: pd.DataFrame, total_capacity: float) -> pd.DataFrame:
    """
    从 HPPC 数据中提取 OCV 点
    使用 step 信息逐工步处理，精确确定每个脉冲和静置段
    """
    df = hppc_record.copy()
    df = add_elapsed_time(df)

    ocv_points = []
    soc_current = 1.0  # 从 100% SOC 开始

    # 按 cycle 分组处理
    for cycle_num in sorted(df["cycle"].unique()):
        cycle_data = df[df["cycle"] == cycle_num].copy()
        cycle_steps = hppc_step[hppc_step["cycle"] == cycle_num].sort_values("step")

        for _, step_row in cycle_steps.iterrows():
            step_name = step_row["step_name"]
            step_no = step_row["step"]

            # 找到该工步在 record 数据中的范围
            step_records = cycle_data[cycle_data["step"] == step_no]
            if step_records.empty:
                continue

            # 处理不同类型的工步
            if "充电" in step_name and "搁置" not in step_name:
                # 充电脉冲：更新 SOC（充电增加SOC）
                dq = abs(step_row.get("capacity_Ah", 0) if pd.notna(step_row.get("capacity_Ah")) else 0)
                soc_current = min(1.0, soc_current + dq / total_capacity) if total_capacity > 0 else soc_current

            elif "放电" in step_name:
                # 放电脉冲：更新 SOC
                dq = abs(step_row.get("capacity_Ah", 0) if pd.notna(step_row.get("capacity_Ah")) else 0)
                soc_current = max(0, soc_current - dq / total_capacity) if total_capacity > 0 else soc_current

            elif "搁置" in step_name:
                # 搁置段末端 = OCV 点
                if len(step_records) > 5:
                    # 取最后 5 个点的电压平均
                    ocv = step_records["voltage_V"].iloc[-5:].mean()
                else:
                    ocv = step_records["voltage_V"].iloc[-1]

                # 判断前一个工步是充电还是放电
                prev_step_idx = list(cycle_steps["step"]).index(step_no) - 1
                if prev_step_idx >= 0:
                    prev_step_name = cycle_steps.iloc[prev_step_idx]["step_name"]
                    if "充电" in prev_step_name:
                        direction = "充电"
                    elif "放电" in prev_step_name:
                        direction = "放电"
                    else:
                        continue  # 静置前还是静置，跳过
                else:
                    continue  # 第一个静置（测试开始前），跳过

                ocv_points.append({
                    "cycle": cycle_num,
                    "SOC": max(0, soc_current) * 100,
                    "OCV_V": ocv,
                    "方向": direction,
                })

    return pd.DataFrame(ocv_points)


def build_ocv_interpolator(ocv_df: pd.DataFrame) -> interp1d:
    """
    构建 OCV(SOC) 插值函数（使用放电支路）
    """
    sub = ocv_df[ocv_df["方向"] == "放电"].sort_values("SOC").dropna(subset=["SOC", "OCV_V"])
    if len(sub) < 3:
        # 使用充电支路
        sub = ocv_df.sort_values("SOC").dropna(subset=["SOC", "OCV_V"])
    if len(sub) < 3:
        return interp1d([0, 100], [3.0, 4.2], kind="linear", bounds_error=False,
                        fill_value=(3.0, 4.2))

    soc = sub["SOC"].values
    ocv = sub["OCV_V"].values
    # 去重
    _, idx = np.unique(soc, return_index=True)
    return interp1d(soc[idx], ocv[idx], kind="linear", bounds_error=False,
                    fill_value=(ocv[idx[0]], ocv[idx[-1]]))


def run():
    """执行 OCV-SOC 曲线构建"""
    print("\n" + "=" * 50)
    print("任务 2：OCV-SOC 曲线构建（修正版）")
    print("=" * 50)

    all_ocv_list = []
    fig, ax = plt.subplots(figsize=(10, 7))

    for stage_name in AGING_STAGES:
        hppc_record = load_csv(stage_name, "HPPC", "record")
        hppc_step = load_csv(stage_name, "HPPC", "step")

        if hppc_record.empty or hppc_step.empty:
            print(f"  [跳过] {stage_name} 数据不完整")
            continue

        # 获取总容量
        cap_cycle = load_csv(stage_name, "Cap", "cycle")
        if not cap_cycle.empty and "discharge_capacity_Ah" in cap_cycle.columns:
            complete = cap_cycle[(cap_cycle["charge_capacity_Ah"] > 0) & (cap_cycle["discharge_capacity_Ah"] > 0)]
            total_cap = complete["discharge_capacity_Ah"].iloc[-1] if not complete.empty else 25.0
        else:
            total_cap = 25.0

        print(f"  处理 {stage_name} (容量: {total_cap:.2f} Ah)...")

        # 使用 step 信息辅助判断
        ocv_df = extract_ocv_from_hppc(hppc_record, hppc_step, total_cap)
        ocv_df["老化阶段"] = stage_name
        all_ocv_list.append(ocv_df)

        print(f"    提取 {len(ocv_df)} 个 OCV 点, SOC 范围: "
              f"{ocv_df['SOC'].min():.1f}% ~ {ocv_df['SOC'].max():.1f}%")

        # 绘图
        style = STAGE_STYLE[stage_name]
        for direction, marker in [("放电", "o"), ("充电", "^")]:
            sub = ocv_df[ocv_df["方向"] == direction]
            if not sub.empty:
                ax.plot(sub["SOC"], sub["OCV_V"],
                        color=style["color"], marker=marker,
                        linestyle="--" if direction == "充电" else "-",
                        markersize=5, alpha=0.7,
                        label=f'{style["label"]} ({direction})')

    if all_ocv_list:
        all_ocv = pd.concat(all_ocv_list, ignore_index=True)
        tab_id = next_tab_num()
        save_table(all_ocv, "ocv_soc_points.csv")
        print(f"  📄 {tab_id}: ocv_soc_points.csv")

        fig_id = next_fig_num()
        ax.set_xlabel("SOC (%)")
        ax.set_ylabel("OCV (V)")
        ax.set_title(f"{fig_id} OCV-SOC 曲线 (不同老化阶段)")
        ax.legend(fontsize=8, loc="best")
        ax.grid(True, alpha=0.3)
        ax.set_xlim(0, 105)

        fig_path = FIGURES_DIR / "task2_ocv_soc_curves.png"
        fig.savefig(fig_path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  📊 {fig_id} 已保存: {fig_path}")
    else:
        print("  [警告] 未生成 OCV 数据")
        all_ocv = pd.DataFrame()

    return all_ocv


if __name__ == "__main__":
    run()
