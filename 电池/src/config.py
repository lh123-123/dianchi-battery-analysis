"""
配置文件：路径、常量、全局设置
"""

from pathlib import Path

# 项目根目录
ROOT = Path(__file__).resolve().parent.parent  # dianchi/

# 数据目录
DATA_DIR = ROOT / "测试数据"

# 老化阶段定义
AGING_STAGES = {
    "新电芯": {
        "dir": "新电芯数据",
        "cycles": 0,
        "file_suffix": "0Cyc",
    },
    "老化阶段1_360循环": {
        "dir": "老化阶段1_360循环",
        "cycles": 360,
        "file_suffix": "360Cyc",
    },
    "老化阶段2_900循环": {
        "dir": "老化阶段2_900循环",
        "cycles": 900,
        "file_suffix": "900Cyc",
    },
}

# 测试类型
TEST_TYPES = ["Cap", "FUDS", "HPPC", "NEDC"]

# 列名映射 (中文 -> 英文)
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

# 电流符号约定
# 原始数据中：充电 > 0, 放电 < 0
# 作业建议：放电为正、充电为负
# 代码内部统一使用：放电为正、充电为负
CURRENT_SIGN_CONVENTION = "discharge_positive"

# 输出目录
OUTPUT_DIR = ROOT / "output"
FIGURES_DIR = OUTPUT_DIR / "figures"
TABLES_DIR = OUTPUT_DIR / "tables"
REPORT_DATA_DIR = OUTPUT_DIR / "report_data"

# 绘图设置
PLOT_STYLE = {
    "figure.dpi": 150,
    "font.size": 10,
    "axes.labelsize": 11,
    "axes.titlesize": 12,
    "legend.fontsize": 9,
    "lines.linewidth": 1.0,
}

# RC 模型参数
RC_PARAMS = {
    "dt": 1.0,  # 采样时间 (s) - 默认为 1s
}

# HPPC 脉冲参数
HPPC_PARAMS = {
    "discharge_duration": 30,   # 恒流放电时长 (s)
    "rest_after_discharge": 40, # 放电后搁置时长 (s)
    "charge_duration": 30,      # 恒流充电时长 (s)
    "rest_after_charge": 30,    # 充电后搁置时长 (s)
}
