"""
任务 5：误差分析

步骤：
1. 加载仿真结果，计算 RMSE、MAE、MaxAE
2. 按 SOC 区间和电流区间分区统计误差
3. 绘制误差分布图
4. 分析老化对仿真精度的影响
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

from config import AGING_STAGES, FIGURES_DIR, TABLES_DIR
from utils import (
    load_csv, load_all_records, save_table, STAGE_STYLE,
    add_elapsed_time, next_fig_num, next_tab_num
)


def compute_error_metrics(vt_sim: np.ndarray, vt_meas: np.ndarray) -> dict:
    """
    计算误差指标
    """
    error = vt_sim - vt_meas
    n = len(error)
    return {
        "RMSE_V": float(np.sqrt(np.mean(error ** 2))),
        "MAE_V": float(np.mean(np.abs(error))),
        "MaxAE_V": float(np.max(np.abs(error))),
        "MaxAE_pos_V": float(np.max(error)),
        "MaxAE_neg_V": float(np.min(error)),
        "Std_V": float(np.std(error)),
        "N_points": n,
    }


def bin_statistics(
    error: np.ndarray, values: np.ndarray, bins: np.ndarray, labels: list
) -> pd.DataFrame:
    """
    按某变量分箱统计误差
    """
    results = []
    for i in range(len(bins) - 1):
        lo, hi = bins[i], bins[i + 1]
        mask = (values >= lo) & (values < hi)
        if mask.sum() == 0:
            continue
        e_bin = error[mask]
        results.append({
            "区间": labels[i] if i < len(labels) else f"{lo:.0f}-{hi:.0f}",
            "点数": int(mask.sum()),
            "RMSE_V": float(np.sqrt(np.mean(e_bin ** 2))),
            "MAE_V": float(np.mean(np.abs(e_bin))),
            "MaxAE_V": float(np.max(np.abs(e_bin))),
        })
    return pd.DataFrame(results)


def run():
    """
    执行误差分析
    """
    print("\n" + "=" * 50)
    print("任务 5：误差分析")
    print("=" * 50)

    test_cycles = ["FUDS", "NEDC"]

    # 收集所有结果
    all_metrics = []
    all_bin_stats = []

    fig, axes = plt.subplots(2, 3, figsize=(16, 10))

    for test_cycle in test_cycles:
        for stage_name in AGING_STAGES:
            # 加载仿真结果
            sim_path = TABLES_DIR / f"sim_{stage_name}_{test_cycle}.csv"
            if not sim_path.exists():
                print(f"  [跳过] {stage_name}/{test_cycle} 无仿真数据")
                continue

            sim_df = pd.read_csv(sim_path)
            vt_sim = sim_df["vt_sim_V"].values
            vt_meas = sim_df["voltage_meas_V"].values
            current = sim_df["current_A"].values
            soc = sim_df["soc"].values
            error = vt_sim - vt_meas

            # 整体指标
            metrics = compute_error_metrics(vt_sim, vt_meas)
            metrics["老化阶段"] = stage_name
            metrics["工况"] = test_cycle
            all_metrics.append(metrics)

            print(f"  {stage_name} / {test_cycle}: "
                  f"RMSE={metrics['RMSE_V']:.4f}V, MAE={metrics['MAE_V']:.4f}V, "
                  f"MaxAE={metrics['MaxAE_V']:.4f}V")

            # SOC 分区统计
            soc_bins = np.array([0, 0.2, 0.4, 0.6, 0.8, 1.0])
            soc_labels = ["0-20%", "20-40%", "40-60%", "60-80%", "80-100%"]
            soc_stats = bin_statistics(error, soc, soc_bins, soc_labels)
            soc_stats["老化阶段"] = stage_name
            soc_stats["工况"] = test_cycle
            all_bin_stats.append(soc_stats)

            # 电流幅值分区统计
            current_abs = np.abs(current)
            i_bins = np.array([0, 1, 3, 5, 10, 100])
            i_labels = ["0-1A", "1-3A", "3-5A", "5-10A", ">10A"]
            i_stats = bin_statistics(error, current_abs, i_bins, i_labels)
            i_stats["老化阶段"] = stage_name
            i_stats["工况"] = test_cycle
            all_bin_stats.append(i_stats)

    # 保存误差统计表
    if all_metrics:
        metrics_df = pd.DataFrame(all_metrics)
        tab_id1 = next_tab_num()
        save_table(metrics_df, "error_metrics.csv")
        print(f"  📄 {tab_id1}: error_metrics.csv")

        bin_df = pd.concat(all_bin_stats, ignore_index=True)
        tab_id2 = next_tab_num()
        save_table(bin_df, "error_binned.csv")
        print(f"  📄 {tab_id2}: error_binned.csv")

        # 绘图 1：RMSE 随老化变化
        ax = axes[0, 0]
        for test_cycle in test_cycles:
            sub = metrics_df[metrics_df["工况"] == test_cycle]
            stages_cycles = [AGING_STAGES[s]["cycles"] for s in sub["老化阶段"]]
            ax.plot(stages_cycles, sub["RMSE_V"], "-o", label=f"{test_cycle}")
        ax.set_xlabel("循环次数 (cycle)")
        ax.set_ylabel("RMSE (V)")
        ax.set_title("(a) RMSE 随老化变化")
        ax.legend()
        ax.grid(True, alpha=0.3)

        # 绘图 2：MaxAE 随老化变化
        ax = axes[0, 1]
        for test_cycle in test_cycles:
            sub = metrics_df[metrics_df["工况"] == test_cycle]
            stages_cycles = [AGING_STAGES[s]["cycles"] for s in sub["老化阶段"]]
            ax.plot(stages_cycles, sub["MaxAE_V"], "-s", label=f"{test_cycle}")
        ax.set_xlabel("循环次数 (cycle)")
        ax.set_ylabel("MaxAE (V)")
        ax.set_title("(b) MaxAE 随老化变化")
        ax.legend()
        ax.grid(True, alpha=0.3)

        # 绘图 3：MAE 随老化变化
        ax = axes[0, 2]
        for test_cycle in test_cycles:
            sub = metrics_df[metrics_df["工况"] == test_cycle]
            stages_cycles = [AGING_STAGES[s]["cycles"] for s in sub["老化阶段"]]
            ax.plot(stages_cycles, sub["MAE_V"], "-^", label=f"{test_cycle}")
        ax.set_xlabel("循环次数 (cycle)")
        ax.set_ylabel("MAE (V)")
        ax.set_title("(c) MAE 随老化变化")
        ax.legend()
        ax.grid(True, alpha=0.3)

        # 绘图 4：SOC 分区 RMSE 热力图 (以新电芯 FUDS 为例)
        ax = axes[1, 0]
        soc_pivot = bin_df[bin_df["区间"].notna()].pivot_table(
            index="老化阶段", columns="区间", values="RMSE_V", aggfunc="mean"
        )
        if not soc_pivot.empty:
            im = ax.imshow(soc_pivot.values, cmap="YlOrRd", aspect="auto")
            ax.set_xticks(range(len(soc_pivot.columns)))
            ax.set_xticklabels(soc_pivot.columns, fontsize=8)
            ax.set_yticks(range(len(soc_pivot.index)))
            ax.set_yticklabels([AGING_STAGES[s]["cycles"] for s in soc_pivot.index], fontsize=8)
            ax.set_xlabel("SOC 区间")
            ax.set_ylabel("老化阶段 (循环次数)")
            ax.set_title("(d) SOC 分区 RMSE (V)")
            plt.colorbar(im, ax=ax, shrink=0.8)

        # 绘图 5：电流分区 RMSE
        ax = axes[1, 1]
        i_pivot = bin_df[bin_df["区间"].notna()].pivot_table(
            index="老化阶段", columns="区间", values="RMSE_V", aggfunc="mean"
        )
        if not i_pivot.empty:
            im = ax.imshow(i_pivot.values, cmap="YlOrRd", aspect="auto")
            ax.set_xticks(range(len(i_pivot.columns)))
            ax.set_xticklabels(i_pivot.columns, fontsize=8)
            ax.set_yticks(range(len(i_pivot.index)))
            ax.set_yticklabels([AGING_STAGES[s]["cycles"] for s in i_pivot.index], fontsize=8)
            ax.set_xlabel("电流区间")
            ax.set_ylabel("老化阶段 (循环次数)")
            ax.set_title("(e) 电流分区 RMSE (V)")
            plt.colorbar(im, ax=ax, shrink=0.8)

        # 绘图 6：误差分布直方图
        ax = axes[1, 2]
        for stage_name in AGING_STAGES:
            for test_cycle in test_cycles:
                sim_path = TABLES_DIR / f"sim_{stage_name}_{test_cycle}.csv"
                if not sim_path.exists():
                    continue
                sim_df = pd.read_csv(sim_path)
                error = sim_df["vt_sim_V"].values - sim_df["voltage_meas_V"].values
                # 只使用第一个工况的数据避免重叠
                if test_cycle == test_cycles[0]:
                    ax.hist(error, bins=50, alpha=0.3,
                            color=STAGE_STYLE[stage_name]["color"],
                            label=f'{STAGE_STYLE[stage_name]["label"]} {test_cycle}',
                            density=True)
        ax.set_xlabel("电压误差 (V)")
        ax.set_ylabel("概率密度")
        ax.set_title("(f) 误差分布")
        ax.legend(fontsize=7)
        ax.grid(True, alpha=0.3)

        fig_id = next_fig_num()
        fig.suptitle(f"{fig_id} 误差分析综合图", fontsize=13, fontweight="bold")
        plt.tight_layout(rect=[0, 0, 1, 0.96])
        fig_path = FIGURES_DIR / "task5_error_analysis.png"
        fig.savefig(fig_path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  📊 {fig_id} 已保存: {fig_path}")

    return metrics_df if all_metrics else pd.DataFrame()


if __name__ == "__main__":
    run()
