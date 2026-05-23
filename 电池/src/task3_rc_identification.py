"""
任务 3：一阶 RC 参数识别（基于 step_name 驱动）

步骤：
1. 使用 HPPC step 信息定位每个脉冲和静置段
2. R₀：从工步切换瞬间的电压跳变识别
3. R₁、C₁：从静置段电压恢复曲线指数拟合
4. 输出参数表、参数-SOC 曲线
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit

from config import AGING_STAGES, FIGURES_DIR, TABLES_DIR
from utils import load_csv, save_table, STAGE_STYLE, add_elapsed_time, next_fig_num, next_tab_num


def exp_decay(t, a, b, tau):
    """指数衰减: U(t) = a + b * exp(-t/tau)"""
    return a + b * np.exp(-t / tau)


def identify_r0(v_before: np.ndarray, v_after: np.ndarray,
                i_before: np.ndarray, i_after: np.ndarray) -> float:
    """从电流阶跃前后的电压/电流识别 R₀"""
    v_pre = np.mean(v_before)
    v_post = np.mean(v_after)
    i_pre = np.mean(i_before)
    i_post = np.mean(i_after)
    dv = v_post - v_pre
    di = i_post - i_pre
    return abs(dv / di) if abs(di) > 0.01 else np.nan


def identify_r1c1(time_s: np.ndarray, voltage: np.ndarray, current_before: float) -> dict:
    """从静置段指数拟合识别 R₁、C₁"""
    n = len(time_s)
    if n < 10:
        return {"R1_Ohm": np.nan, "C1_F": np.nan, "tau_s": np.nan, "R2": np.nan}

    # 归一化时间
    t0 = time_s[0]
    t = time_s - t0
    v = voltage

    # 初始猜测
    a0 = v[-1]       # 渐近线 = 末端电压
    b0 = v[0] - v[-1]  # 初始差值
    tau0 = 10.0

    try:
        popt, _ = curve_fit(exp_decay, t, v, p0=[a0, b0, tau0],
                            maxfev=5000, bounds=(0, [5, 5, 200]))
        a_fit, b_fit, tau_fit = popt

        # R²
        residuals = v - exp_decay(t, *popt)
        ss_res = np.sum(residuals ** 2)
        ss_tot = np.sum((v - np.mean(v)) ** 2)
        r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0

        # R₁ = |b| / |I|, C₁ = τ / R₁
        I = abs(current_before) if abs(current_before) > 0.1 else 1.0
        R1 = abs(b_fit) / I
        if R1 > 0 and not np.isnan(R1) and R1 < 0.1:  # 合理范围
            C1 = tau_fit / R1
        else:
            R1 = np.nan
            C1 = np.nan

        return {"R1_Ohm": R1, "C1_F": C1, "tau_s": tau_fit, "R2": r2}
    except Exception:
        return {"R1_Ohm": np.nan, "C1_F": np.nan, "tau_s": np.nan, "R2": np.nan}


def run():
    """执行 RC 参数识别"""
    print("\n" + "=" * 50)
    print("任务 3：一阶 RC 参数识别（修正版）")
    print("=" * 50)

    all_params = []
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    param_config = [
        ("R0_Ohm", "R0 (Ohm)"),
        ("R1_Ohm", "R1 (Ohm)"),
        ("C1_F", "C1 (F)"),
        ("tau_s", "tau (s)"),
    ]

    for stage_name in AGING_STAGES:
        hppc_record = load_csv(stage_name, "HPPC", "record")
        hppc_step = load_csv(stage_name, "HPPC", "step")

        if hppc_record.empty or hppc_step.empty:
            print(f"  [跳过] {stage_name}")
            continue

        # 容量
        cap_cycle = load_csv(stage_name, "Cap", "cycle")
        if not cap_cycle.empty and "discharge_capacity_Ah" in cap_cycle.columns:
            complete = cap_cycle[(cap_cycle["charge_capacity_Ah"] > 0) & (cap_cycle["discharge_capacity_Ah"] > 0)]
            total_cap = complete["discharge_capacity_Ah"].iloc[-1] if not complete.empty else 25.0
        else:
            total_cap = 25.0

        print(f"  识别 {stage_name} (容量: {total_cap:.2f} Ah)...")

        df = hppc_record.copy()
        df = add_elapsed_time(df)
        params_list = []
        soc_current = 1.0
        pulse_count = 0

        # 按 cycle 逐工步处理
        for cycle_num in sorted(df["cycle"].unique()):
            cycle_data = df[df["cycle"] == cycle_num].copy()
            cycle_steps = hppc_step[hppc_step["cycle"] == cycle_num].sort_values("step")
            prev_step_data = None  # (volt, curr) of previous step for R0 calculation

            for step_idx_in_cycle, (_, step_row) in enumerate(cycle_steps.iterrows()):
                step_name = step_row["step_name"]
                step_no = step_row["step"]
                step_records = cycle_data[cycle_data["step"] == step_no]
                if step_records.empty:
                    continue

                step_records = step_records.reset_index(drop=True)
                volt = step_records["voltage_V"].values
                curr = step_records["current_A"].values
                t_vals = step_records.get("elapsed_s", step_records.index).values

                if "充电" in step_name and "搁置" not in step_name:
                    # 充电脉冲开始 -> R0（需要前一步的尾部数据）
                    r0 = np.nan
                    if prev_step_data is not None:
                        prev_v, prev_i = prev_step_data
                        r0 = identify_r0(prev_v[-3:], volt[:3], prev_i[-3:], curr[:3])

                    dq = abs(step_row.get("capacity_Ah", 0)) if pd.notna(
                        step_row.get("capacity_Ah", np.nan)) else 0
                    soc_current = min(1.0, soc_current + dq / total_cap) if total_cap > 0 else soc_current

                    params_list.append({
                        "pulse": pulse_count,
                        "SOC": soc_current * 100,
                        "type": "charge",
                        "R0_Ohm": r0, "R1_Ohm": np.nan, "C1_F": np.nan, "tau_s": np.nan, "fit_R2": np.nan,
                    })
                    pulse_count += 1
                    prev_step_data = (volt, curr)

                elif "放电" in step_name:
                    # 放电脉冲开始 -> R0
                    r0 = np.nan
                    if prev_step_data is not None:
                        prev_v, prev_i = prev_step_data
                        r0 = identify_r0(prev_v[-3:], volt[:3], prev_i[-3:], curr[:3])

                    dq = abs(step_row.get("capacity_Ah", 0)) if pd.notna(
                        step_row.get("capacity_Ah", np.nan)) else 0
                    soc_current = max(0, soc_current - dq / total_cap) if total_cap > 0 else soc_current

                    params_list.append({
                        "pulse": pulse_count,
                        "SOC": soc_current * 100,
                        "type": "discharge",
                        "R0_Ohm": r0, "R1_Ohm": np.nan, "C1_F": np.nan, "tau_s": np.nan, "fit_R2": np.nan,
                    })
                    pulse_count += 1
                    prev_step_data = (volt, curr)

                elif "搁置" in step_name:
                    # 保存 prev_step_data 为当前静置段前的状态（用于下一个工步的 R0）
                    # 静置段 -> R1, C1（使用前一个工步的电流）
                    if len(step_records) >= 10 and prev_step_data is not None:
                        prev_v, prev_i = prev_step_data
                        i_before = abs(prev_i[-1]) if len(prev_i) > 0 else 0
                        rc = identify_r1c1(t_vals, volt, i_before)
                        # 将 R1, C1 赋值给前一步的脉冲
                        if params_list:
                            params_list[-1].update({
                                "R1_Ohm": rc["R1_Ohm"],
                                "C1_F": rc["C1_F"],
                                "tau_s": rc["tau_s"],
                                "fit_R2": rc["R2"],
                            })
                    # 更新 prev_step_data 为静置段（下一个脉冲的 R0 需要静置段尾部）
                    prev_step_data = (volt, curr)

        result_df = pd.DataFrame(params_list)
        result_df["老化阶段"] = stage_name
        result_df["循环数"] = AGING_STAGES[stage_name]["cycles"]

        valid = result_df.dropna(subset=["R0_Ohm"])
        print(f"    识别 {len(result_df)} 个参数点 (R0有效: {len(valid)})")
        all_params.append(result_df)

        # 绘图
        style = STAGE_STYLE[stage_name]
        for col_idx, (pname, plabel) in enumerate(param_config):
            ax = axes[col_idx // 2, col_idx % 2]
            for ptype, marker in [("discharge", "o"), ("charge", "^")]:
                sub = result_df[result_df["type"] == ptype].dropna(subset=[pname])
                if not sub.empty:
                    ax.plot(sub["SOC"], sub[pname], color=style["color"],
                            marker=marker, linestyle="", alpha=0.6, markersize=5,
                            label=f'{style["label"]} ({ptype})')

    # 汇总
    if all_params:
        all_df = pd.concat(all_params, ignore_index=True)
        tab_id = next_tab_num()
        save_table(all_df, "rc_parameters.csv")
        print(f"  📄 {tab_id}: rc_parameters.csv")

        for col_idx, (pname, plabel) in enumerate(param_config):
            ax = axes[col_idx // 2, col_idx % 2]
            ax.set_xlabel("SOC (%)")
            ax.set_ylabel(plabel)
            ax.set_title(f"{plabel} vs SOC")
            ax.legend(fontsize=7, loc="best")
            ax.grid(True, alpha=0.3)

        fig_id = next_fig_num()
        fig.suptitle(f"{fig_id} 一阶 RC 参数随 SOC 的变化", fontsize=13, fontweight="bold")
        plt.tight_layout(rect=[0, 0, 1, 0.96])
        fig_path = FIGURES_DIR / "task3_rc_parameters.png"
        fig.savefig(fig_path, dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  📊 {fig_id} 已保存: {fig_path}")

        # 摘要表
        print(f"\n  ┌── {tab_id} RC 参数统计 (中位值) ─────────────────────────────┐")
        print("  │ 老化阶段     │ R0 中位   │ R1 中位   │ C1 中位   │ tau 中位  │")
        print("  ├──────────────┼──────────┼──────────┼──────────┼──────────┤")
        for stage_name in AGING_STAGES:
            sub = all_df[all_df["老化阶段"] == stage_name]
            if sub.empty:
                continue
            clean = sub[(sub["C1_F"] < 1e6) | sub["C1_F"].isna()]
            r0 = clean["R0_Ohm"].median()
            r1 = clean["R1_Ohm"].median()
            c1 = clean["C1_F"].median()
            tau = clean["tau_s"].median()
            print(f"  │ {stage_name:<12} │ {r0:.4f}   │ {r1:.4f}   │ {c1:>6.0f} │ {tau:>5.1f} │")
        print("  └──────────────┴──────────┴──────────┴──────────┴──────────┘")

    return all_params


if __name__ == "__main__":
    run()
