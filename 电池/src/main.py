"""
主流程：按顺序执行所有任务

用法：
    python main.py              # 执行所有任务
    python main.py --task 1     # 只执行任务 1
    python main.py --skip-preprocess  # 跳过预处理
"""

import sys
import argparse
from pathlib import Path

# 确保当前目录在搜索路径中
sys.path.insert(0, str(Path(__file__).parent))

from config import OUTPUT_DIR, FIGURES_DIR, TABLES_DIR
from utils import setup_output_dirs


def run_preprocess():
    """运行数据预处理 (.xls -> CSV)"""
    print("\n" + "=" * 60)
    print("【预处理】.xls -> CSV 转换")
    print("=" * 60)
    import preprocess
    preprocess.main()


def run_task1():
    """任务 1：容量分析"""
    import task1_capacity
    return task1_capacity.run()


def run_task2():
    """任务 2：OCV-SOC 曲线"""
    import task2_ocv_soc
    return task2_ocv_soc.run()


def run_task3():
    """任务 3：RC 参数识别"""
    import task3_rc_identification
    return task3_rc_identification.run()


def run_task4():
    """任务 4：动态工况仿真"""
    import task4_simulation
    task4_simulation.run()


def run_task5():
    """任务 5：误差分析"""
    import task5_error_analysis
    return task5_error_analysis.run()


def run_all():
    """执行完整流程"""
    print("=" * 60)
    print("锂离子电池建模与老化分析 — 完整流程")
    print("=" * 60)

    setup_output_dirs()
    run_preprocess()

    print("\n" + "=" * 60)
    print("开始执行分析任务")
    print("=" * 60)

    run_task1()
    run_task2()
    run_task3()
    run_task4()
    run_task5()

    print("\n" + "=" * 60)
    print("所有任务完成!")
    print(f"  图表输出: {FIGURES_DIR}")
    print(f"  数据表输出: {TABLES_DIR}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="锂离子电池建模与老化分析")
    parser.add_argument("--task", type=int, choices=[1, 2, 3, 4, 5],
                        help="只运行指定任务")
    parser.add_argument("--skip-preprocess", action="store_true",
                        help="跳过预处理步骤")
    args = parser.parse_args()

    setup_output_dirs()

    if args.task == 1:
        run_task1()
    elif args.task == 2:
        run_task2()
    elif args.task == 3:
        run_task3()
    elif args.task == 4:
        run_task4()
    elif args.task == 5:
        run_task5()
    else:
        if not args.skip_preprocess:
            run_preprocess()
        run_task1()
        run_task2()
        run_task3()
        run_task4()
        run_task5()
