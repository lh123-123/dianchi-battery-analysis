# 锂离子电池建模与老化分析

> 车用动力电池系统课程作业

## 运行环境

| 项目 | 版本/说明 |
|------|----------|
| **Python** | 3.13 |
| **xlrd** | 2.0.2 |
| **pandas** | 2.3.3 |
| **numpy** | 2.2.6 |
| **scipy** | 1.17.1 |
| **matplotlib** | 3.10.7 |

安装依赖：
```bash
pip install -r requirements.txt
```

## 文件路径组织

```
dianchi/
├── requirements.txt          # Python 依赖清单
├── 作业要求分析.md             # 作业需求文档
├── 新建 DOCX 文档.docx        # 原始作业要求
├── 测试数据/                  # 原始测试数据（.xls）
│   ├── 新电芯数据/            # 0 循环
│   ├── 老化阶段1_360循环/     # 360 循环
│   └── 老化阶段2_900循环/     # 900 循环
├── src/                       # Python 源码
│   ├── config.py              # 路径、常量配置
│   ├── preprocess.py          # .xls → CSV 预处理
│   ├── data_loader.py         # 数据加载模块
│   ├── utils.py               # 公用工具（绘图/加载/符号转换）
│   ├── task1_capacity.py      # 任务1：容量分析
│   ├── task2_ocv_soc.py       # 任务2：OCV-SOC 曲线
│   ├── task3_rc_identification.py  # 任务3：RC 参数识别
│   ├── task4_simulation.py    # 任务4：动态工况仿真
│   ├── task5_error_analysis.py # 任务5：误差分析
│   └── main.py                # 主流程入口
└── output/                    # 输出结果（运行后自动生成）
    ├── figures/               # 图表（Fig1–Fig10）
    ├── tables/                # 数据表（Table 1–11）
    └── report_data/           # 预处理中间数据（CSV）
```

## 运行方式

```bash
# 完整流程（首次运行：预处理 → 全部任务）
python src/main.py

# 跳过预处理（已有 CSV 时）
python src/main.py --skip-preprocess

# 单独运行某个任务
python src/main.py --task 1    # 容量分析
python src/main.py --task 2    # OCV-SOC 曲线
python src/main.py --task 3    # RC 参数识别
python src/main.py --task 4    # 动态工况仿真
python src/main.py --task 5    # 误差分析
```

## 关键参数设置

### 电流符号约定
- 代码统一采用 **放电为正、充电为负**（`config.py` 中 `CURRENT_SIGN_CONVENTION = "discharge_positive"`）
- 原始数据中充电为正、放电为负，在 `load_all_records()` 中自动翻转

### RC 参数识别
- **R₀ 识别**：取电流阶跃前后各 3 点平均电压/电流，`R₀ = |ΔV / ΔI|`
- **R₁/C₁ 识别**：对静置段电压做指数衰减拟合 `U(t) = a + b·exp(-t/τ)`（`scipy.optimize.curve_fit`）
  - 初值：`a₀ = V_end`（末端电压），`b₀ = V_start - V_end`，`τ₀ = 10s`
  - 约束：`a ∈ [0,5]`，`b ∈ [0,5]`，`τ ∈ [0,200]`
- **拟合方法**：逐段最小二乘，必要时可改用全局优化

### 仿真参数
- 采样间隔 `dt = 1s`（与原始数据采样率一致）
- SOC 初值：从动态工况数据的充电后静置段电压反推 OCV，再映射至 SOC
- 库仑积分常数 `Q = 总容量(Ah) × 3600 (A·s)`

### 数据读取
- 多个 `record` sheet 按 `record_no` 升序拼接（等价于时间顺序）
- 边界重复行自动去重
- 缺失值由后续分析步骤按需处理
