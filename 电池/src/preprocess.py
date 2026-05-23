"""
预处理：将 .xls 文件转存为 CSV，以便后续快速读取
运行一次即可，后续各任务直接从 CSV 加载
"""

import xlrd
import pandas as pd
import numpy as np
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).parent))
from config import DATA_DIR, AGING_STAGES, OUTPUT_DIR, COLUMN_MAP

REPORT_DATA_DIR = OUTPUT_DIR / "report_data"
REPORT_DATA_DIR.mkdir(parents=True, exist_ok=True)


def parse_time_to_seconds(time_str: str) -> float:
    """将 'h:min:s.ms' 转为秒数"""
    if not time_str or not isinstance(time_str, str) or time_str.strip() == "":
        return np.nan
    parts = time_str.split(":")
    if len(parts) == 3:
        try:
            h, m, s = float(parts[0]), float(parts[1]), float(parts[2])
            return h * 3600 + m * 60 + s
        except ValueError:
            return np.nan
    return np.nan


def preprocess_file(stage_name: str, test_type: str, filepath: Path) -> bool:
    """
    预处理单个 .xls 文件，保存为 CSV
    输出文件命名：{stage_short}_{test_type}_record.csv
    """
    print(f"  处理 {stage_name}/{test_type} ...", end=" ", flush=True)
    t0 = time.time()

    try:
        wb = xlrd.open_workbook(str(filepath))
    except Exception as e:
        print(f"❌ 打开文件失败: {e}")
        return False

    # 1. 处理 record sheets (时序数据)
    record_sheets = [s for s in wb.sheet_names() if s.startswith("record")]
    if not record_sheets and "record" in wb.sheet_names():
        record_sheets = ["record"]

    if record_sheets:
        frames = []
        for sheet_name in record_sheets:
            ws = wb.sheet_by_name(sheet_name)
            headers_raw = ws.row_values(0)
            headers = [COLUMN_MAP.get(h, h) for h in headers_raw]
            rows = []
            for r in range(1, ws.nrows):
                rows.append(ws.row_values(r))
            df = pd.DataFrame(rows, columns=headers)
            # 转换时间
            if "time_str" in df.columns:
                df["time_s"] = df["time_str"].apply(parse_time_to_seconds)
            frames.append(df)

        df_record = pd.concat(frames, ignore_index=True)
        # 去重
        if "record_no" in df_record.columns:
            df_record["record_no"] = pd.to_numeric(df_record["record_no"], errors="coerce")
            df_record = df_record.drop_duplicates(subset=["record_no"]).sort_values("record_no")

        # 数值类型
        for col in ["voltage_V", "current_A", "capacity_Ah", "energy_Wh", "cycle", "step"]:
            if col in df_record.columns:
                df_record[col] = pd.to_numeric(df_record[col], errors="coerce")

        # 保存
        out_path = REPORT_DATA_DIR / f"{stage_name}_{test_type}_record.csv"
        df_record.to_csv(out_path, index=False)
        print(f"record {len(df_record)}行", end=" ")
    else:
        print("(无record)", end=" ")

    # 2. 处理 cycle sheet (容量摘要)
    if "cycle" in wb.sheet_names():
        ws = wb.sheet_by_name("cycle")
        headers = [COLUMN_MAP.get(h, h) for h in ws.row_values(0)]
        rows = [ws.row_values(r) for r in range(1, ws.nrows)]
        df_cycle = pd.DataFrame(rows, columns=headers)
        for c in df_cycle.columns:
            df_cycle[c] = pd.to_numeric(df_cycle[c], errors="coerce")
        out_path = REPORT_DATA_DIR / f"{stage_name}_{test_type}_cycle.csv"
        df_cycle.to_csv(out_path, index=False)
        print(f"cycle {len(df_cycle)}行", end=" ")

    # 3. 处理 step sheet (工步摘要)
    if "step" in wb.sheet_names():
        ws = wb.sheet_by_name("step")
        headers = [COLUMN_MAP.get(h, h) for h in ws.row_values(0)]
        rows = [ws.row_values(r) for r in range(1, ws.nrows)]
        df_step = pd.DataFrame(rows, columns=headers)
        for c in ["cycle", "step"]:
            if c in df_step.columns:
                df_step[c] = pd.to_numeric(df_step[c], errors="coerce")
        # 工步时间也解析
        if "工步时间(h:min:s.ms)" in df_step.columns or \
           any("时间" in c for c in df_step.columns if c in ws.row_values(0)):
            pass  # 暂不处理
        out_path = REPORT_DATA_DIR / f"{stage_name}_{test_type}_step.csv"
        df_step.to_csv(out_path, index=False)
        print(f"step {len(df_step)}行", end=" ")

    elapsed = time.time() - t0
    print(f"({elapsed:.1f}s)")
    return True


def main():
    print("=" * 50)
    print("数据预处理：.xls -> CSV")
    print("=" * 50)

    total_files = 0
    success = 0

    for stage_name, stage_info in AGING_STAGES.items():
        stage_dir = DATA_DIR / stage_info["dir"]
        for test_type in ["Cap", "HPPC", "FUDS", "NEDC"]:
            filename = f"HRCYC_{stage_info['file_suffix']}_{test_type}.xls"
            filepath = stage_dir / filename
            if not filepath.exists():
                print(f"  跳过 {stage_name}/{test_type} (文件不存在)")
                continue
            total_files += 1
            ok = preprocess_file(stage_name, test_type, filepath)
            if ok:
                success += 1

    print(f"\n完成: {success}/{total_files} 文件处理成功")
    print(f"输出目录: {REPORT_DATA_DIR}")


if __name__ == "__main__":
    main()
