"""
任务 4：动态工况仿真

步骤：
1. 对每个老化状态，使用对应的容量、OCV-SOC 和 RC 参数
2. 以 FUDS/NEDC 电流为输入，一阶 RC 模型逐步仿真
3. 计算端电压并与实测电压对比
4. 输出 6 组对比图 (3 老化 × 2 工况)
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.interpolate import interp1d
from pathlib import Path

from config import AGING_STAGES, FIGURES_DIR, TABLES_DIR
from utils import (
    load_csv, load_all_records, save_table, STAGE_STYLE,
    add_elapsed_time, next_fig_num, next_tab_num
)


def build_ocv_interpolator(ocv_df: pd.DataFrame) -> interp1d:
    """
    从 OCV-SOC 数据构建插值函数
    """
    soc = ocv_df["SOC"].values
    ocv = ocv_df["OCV_V"].values
    # 排序
    idx = np.argsort(soc)
    soc_sorted = soc[idx]
    ocv_sorted = ocv[idx]

    # 去重
    _, unique_idx = np.unique(soc_sorted, return_index=True)
    soc_unique = soc_sorted[unique_idx]
    ocv_unique = ocv_sorted[unique_idx]

    if len(soc_unique) < 3:
        # 使用默认 OCV-SOC (三元锂近似)
        soc_default = np.array([0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
        ocv_default = np.array([3.0, 3.3, 3.45, 3.55, 3.62, 3.68, 3.74, 3.82, 3.92, 4.05, 4.2])
        return interp1d(soc_default, ocv_default, kind="linear", bounds_error=False,
                        fill_value=(ocv_default[0], ocv_default[-1]))

    return interp1d(soc_unique, ocv_unique, kind="linear", bounds_error=False,
                    fill_value=(ocv_sorted[0], ocv_sorted[-1]))


def build_param_interpolators(params_df: pd.DataFrame) -> dict:
    """
    构建 RC 参数随 SOC 变化的插值函数

    Returns
    -------
    dict with keys 'R0', 'R1', 'C1' each being an interp1d
    """
    interpolators = {}

    for param_name in ["R0_Ohm", "R1_Ohm", "C1_F"]:
        sub = params_df.dropna(subset=[param_name, "SOC"])
        if sub.empty:
            interpolators[param_name] = None
            continue

        soc = sub["SOC"].values
        val = sub[param_name].values
        idx = np.argsort(soc)
        soc_sorted = soc[idx]
        val_sorted = val[idx]

        if len(soc_sorted) < 2:
            interpolators[param_name] = None
            continue

        interpolators[param_name] = interp1d(
            soc_sorted, val_sorted, kind="linear",
            bounds_error=False,
            fill_value=(val_sorted[0], val_sorted[-1])
        )

    return interpolators


def simulate_first_order_rc(
    current_profile: np.ndarray,
    dt: float,
    total_capacity_Ah: float,
    ocv_interp: interp1d,
    r0_interp, r1_interp, c1_interp,
    initial_soc: float = 1.0,
    initial_u1: float = 0.0,
) -> dict:
    """
    一阶 RC 模型离散仿真

    Parameters
    ----------
    current_profile : 电流序列 (放电为正)
    dt : 采样时间 (s)
    total_capacity_Ah : 总容量 (Ah)
    ocv_interp : OCV(SOC) 插值函数
    r0_interp, r1_interp, c1_interp : RC 参数插值函数 (或 None)
    initial_soc : 初始 SOC
    initial_u1 : 初始极化电压

    Returns
    -------
    dict with 'soc', 'u1', 'vt_sim', 'vt_meas'
    """
    n = len(current_profile)
    soc = np.zeros(n)
    u1 = np.zeros(n)
    vt = np.zeros(n)

    soc[0] = initial_soc
    u1[0] = initial_u1

    # 库仑积分常数
    Q = total_capacity_Ah * 3600  # Ah -> As (库仑)

    for k in range(n):
        soc_pct = soc[k] * 100  # 转为 %

        # 当前参数 (插值)
        R0 = r0_interp(soc_pct) if r0_interp is not None else 0.005
        R1 = r1_interp(soc_pct) if r1_interp is not None else 0.002
        C1 = c1_interp(soc_pct) if c1_interp is not None else 2000

        # OCV
        ocv = ocv_interp(soc_pct)

        # 当前端电压
        vt[k] = ocv - current_profile[k] * R0 - u1[k]

        # 更新 SOC (库仑积分)
        if k < n - 1:
            # SOC(k+1) = SOC(k) - I*dt/Q (放电为正)
            soc[k + 1] = soc[k] - current_profile[k] * dt / Q
            soc[k + 1] = max(0, min(1, soc[k + 1]))

        # 更新极化电压
        if k < n - 1:
            tau = R1 * C1 if R1 > 0 and C1 > 0 else 10
            alpha = np.exp(-dt / tau)
            u1[k + 1] = alpha * u1[k] + R1 * (1 - alpha) * current_profile[k]

    return {"soc": soc, "u1": u1, "vt_sim": vt}


def run():
    """
    执行动态工况仿真
    """
    print("\n" + "=" * 50)
    print("任务 4：动态工况仿真")
    print("=" * 50)

    all_data = load_all_records()

    # 加载 OCV 和 RC 参数（从之前保存的 CSV）
    ocv_all = {}
    try:
        ocv_csv = pd.read_csv(TABLES_DIR / "ocv_soc_points.csv")
        for stage_name in AGING_STAGES:
            sub = ocv_csv[ocv_csv["老化阶段"] == stage_name]
            if not sub.empty:
                ocv_all[stage_name] = sub
    except FileNotFoundError:
        print("  [警告] 未找到 OCV-SOC 数据，使用默认曲线")
        ocv_all = {}

    params_all = {}
    try:
        params_csv = pd.read_csv(TABLES_DIR / "rc_parameters.csv")
        for stage_name in AGING_STAGES:
            sub = params_csv[params_csv["老化阶段"] == stage_name]
            if not sub.empty:
                params_all[stage_name] = sub
    except FileNotFoundError:
        print("  [警告] 未找到 RC 参数数据")
        params_all = {}

    # 仿真配置
    test_cycles = ["FUDS", "NEDC"]

    for stage_name in AGING_STAGES:
        stage_data = all_data[stage_name]

        for test_cycle in test_cycles:
            record_df = stage_data.get(test_cycle, pd.DataFrame())
            if record_df.empty:
                print(f"  跳过 {stage_name}/{test_cycle} (无数据)")
                continue

            # 获取容量（从 Cap 文件）
            cap_cycle = load_csv(stage_name, "Cap", "cycle")
            if not cap_cycle.empty and "discharge_capacity_Ah" in cap_cycle.columns:
                complete = cap_cycle[(cap_cycle["charge_capacity_Ah"] > 0) & (cap_cycle["discharge_capacity_Ah"] > 0)]
                if not complete.empty:
                    discharge_cap = complete["discharge_capacity_Ah"].iloc[-1]
                    charge_cap = complete["charge_capacity_Ah"].iloc[-1]
                else:
                    discharge_cap = cap_cycle["discharge_capacity_Ah"].max()
                    charge_cap = cap_cycle["charge_capacity_Ah"].max()
            else:
                discharge_cap = 25.0
                charge_cap = 25.0

            total_cap = max(discharge_cap, charge_cap)
            print(f"\n  仿真: {stage_name} / {test_cycle}")
            print(f"    容量: {total_cap:.2f} Ah, 数据长度: {len(record_df)} 行")

            # 构建插值器
            ocv_df = ocv_all.get(stage_name)
            if ocv_df is not None and not ocv_df.empty:
                ocv_interp = build_ocv_interpolator(ocv_df)
            else:
                ocv_interp = build_ocv_interpolator(pd.DataFrame())

            params_df = params_all.get(stage_name)
            if params_df is not None and not params_df.empty:
                # 使用放电参数
                params_dch = params_df[params_df["type"] == "discharge"]
                if params_dch.empty:
                    params_dch = params_df
                interp = build_param_interpolators(params_dch)
            else:
                interp = {p: None for p in ["R0_Ohm", "R1_Ohm", "C1_F"]}

            # 获取电流和电压测量
            record_df = add_elapsed_time(record_df)
            current = record_df["current_A"].values  # 放电为正
            voltage_meas = record_df["voltage_V"].values
            dt = 1.0  # 采样间隔 1s

            # 估算初始 SOC: 查找充电后静置段，用 OCV 反推
            initial_soc = 1.0
            # 先尝试从 step 信息找充电后的长静置
            step_df = load_csv(stage_name, test_cycle, "step")
            if not step_df.empty:
                # 找充电后的搁置步骤
                for _, srow in step_df.iterrows():
                    sname = str(srow.get("step_name", ""))
                    if "搁置" in sname:
                        prev_steps = step_df[step_df.index < srow.name]
                        if not prev_steps.empty and "充电" in str(prev_steps.iloc[-1].get("step_name", "")):
                            # 找到充电后的静置，取该静置段对应数据
                            cycle_no = srow["cycle"]
                            step_no = srow["step"]
                            rest_data = record_df[(record_df["cycle"] == cycle_no) & (record_df["step"] == step_no)]
                            if len(rest_data) > 5:
                                v_rest = rest_data["voltage_V"].iloc[-5:].mean()
                                # 用 OCV 反推
                                if ocv_df is not None and not ocv_df.empty:
                                    ocv_dch = ocv_df[ocv_df["方向"] == "放电"].sort_values("OCV_V")
                                    if not ocv_dch.empty:
                                        soc_vals = ocv_dch["SOC"].values / 100
                                        ocv_vals = ocv_dch["OCV_V"].values
                                        if v_rest <= ocv_vals[0]:
                                            initial_soc = soc_vals[0]
                                        elif v_rest >= ocv_vals[-1]:
                                            initial_soc = soc_vals[-1]
                                        else:
                                            initial_soc = np.interp(v_rest, ocv_vals, soc_vals)
                                break
            if initial_soc < 0.01:
                initial_soc = 1.0  # 保底：从满电开始
            print(f"    初始 SOC: {initial_soc * 100:.1f}%")

            # 执行仿真
            result = simulate_first_order_rc(
                current_profile=current,
                dt=dt,
                total_capacity_Ah=total_cap,
                ocv_interp=ocv_interp,
                r0_interp=interp.get("R0_Ohm"),
                r1_interp=interp.get("R1_Ohm"),
                c1_interp=interp.get("C1_F"),
                initial_soc=initial_soc,
            )

            # 绘图
            fig_id = next_fig_num()
            fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
            fig.suptitle(f"{fig_id} {STAGE_STYLE[stage_name]['label']} {test_cycle} 工况仿真", fontsize=13, fontweight="bold")

            time_axis = np.arange(len(current)) * dt / 60  # 分钟

            # 子图(a)：电压对比
            ax = axes[0]
            ax.plot(time_axis, voltage_meas, "b-", linewidth=0.5, label="实测电压", alpha=0.7)
            ax.plot(time_axis, result["vt_sim"], "r-", linewidth=0.5, label="仿真电压", alpha=0.7)
            ax.set_ylabel("电压 (V)")
            ax.set_title("(a) 端电压对比")
            ax.legend(fontsize=9)
            ax.grid(True, alpha=0.3)

            # 子图(b)：误差
            ax = axes[1]
            error = result["vt_sim"] - voltage_meas
            ax.plot(time_axis, error, "g-", linewidth=0.5, alpha=0.7)
            ax.axhline(y=0, color="k", linestyle="--", linewidth=0.5)
            ax.set_ylabel("电压误差 (V)")
            ax.grid(True, alpha=0.3)
            rmse = np.sqrt(np.mean(error ** 2))
            mae = np.mean(np.abs(error))
            ax.set_title(f"(b) 仿真误差 (RMSE={rmse:.4f}V, MAE={mae:.4f}V)")

            # 子图(c)：电流
            ax = axes[2]
            ax.plot(time_axis, current, "k-", linewidth=0.5, alpha=0.7)
            ax.set_ylabel("电流 (A)")
            ax.set_xlabel("时间 (min)")
            ax.set_title("(c) 电流输入曲线")
            ax.grid(True, alpha=0.3)

            plt.tight_layout(rect=[0, 0, 1, 0.96])
            fig_path = FIGURES_DIR / f"task4_{stage_name}_{test_cycle}_simulation.png"
            fig.savefig(fig_path, dpi=150, bbox_inches="tight")
            plt.close(fig)
            print(f"  📊 {fig_id} 已保存: {fig_path}")

            # 保存仿真结果供 task5 使用
            sim_df = pd.DataFrame({
                "time_s": record_df["elapsed_s"].values if "elapsed_s" in record_df.columns else np.arange(len(current)),
                "current_A": current,
                "voltage_meas_V": voltage_meas,
                "vt_sim_V": result["vt_sim"],
                "soc": result["soc"],
                "u1_V": result["u1"],
            })
            sim_path = TABLES_DIR / f"sim_{stage_name}_{test_cycle}.csv"
            sim_df.to_csv(sim_path, index=False, float_format="%.6f")
            sim_tab_id = next_tab_num()
            print(f"  📄 {sim_tab_id}: sim_{stage_name}_{test_cycle}.csv")

    print("\n  仿真完成!")


if __name__ == "__main__":
    run()
