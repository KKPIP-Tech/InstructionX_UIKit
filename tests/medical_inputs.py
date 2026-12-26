# -*- coding: utf-8 -*-
"""医学测试专用的本地样本选择和格式构造。不存在下载、写入原件或修改 Demo 校验的路径。"""

from pathlib import Path
import os

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def sample_root():
    """默认按仓库根目录查找。测试自定义目录采用相同的 data/medical 相对结构。"""
    return Path(os.environ.get("UIKIT_MEDICAL_SAMPLE_ROOT", ROOT)).resolve()


def complete(*paths):
    """只按文件是否齐全选择，绝不能把读取或内容校验失败转成替代输入。"""
    if not paths:
        raise ValueError("需要文件清单")
    for path in paths:
        try:
            path.stat()
        except FileNotFoundError:
            return False
        if not path.is_file() or path.resolve() != path:
            raise ValueError("需要目标目录内的常规文件")
    return True


def ecg_files(root):
    folder = root/"data/medical/ptb-xl/1.0.3"
    return tuple(folder/("00001_hr."+suffix) for suffix in ("hea", "dat"))


def make_ecg(folder):
    """一组十秒整数台阶和独立的逐路初值、校验和。"""
    from InstructionX_UIKit.medical.ecg import LEADS
    values = ((np.arange(5000)[:, None]*17 + 83*np.arange(12)) % 999 - 500).astype("<i2")
    lines = ["00001_hr 12 500 5000"]
    for i, lead in enumerate(LEADS):
        check = int(values[:, i].sum()) % 65536
        lines.append(f"00001_hr.dat 16 1000.0(0)/mV 16 0 {values[0,i]} {check} 0 {lead}")
    path = folder/"00001_hr.hea"
    path.write_bytes(("\n".join(lines)+"\n").encode("ascii"))
    raw = folder/"00001_hr.dat"
    raw.write_bytes(values.tobytes())
    return path, raw


def make_edf(folder):
    """构造 64 路 160 Hz EDF+C，包含 30 个可定位的时间标记。"""
    def field(value, width):
        data = str(value).encode("ascii")
        assert len(data) <= width
        return data.ljust(width)

    rows = [(f"C{i:02d}", "", "uV", -100, 100, -1000, 1000, "", 160, "") for i in range(64)]
    rows.append(("EDF Annotations", "", "", -1, 1, -32768, 32767, "", 48, ""))
    head = b"0       " + b"X".ljust(80)*2 + b"01.01.1200.00.00"
    head += field(256*(1+len(rows)), 8)+field("EDF+C", 44)+field(30, 8)+field(1, 8)+field(len(rows), 4)
    for entries, width in zip(zip(*rows), (16, 80, 8, 8, 8, 8, 8, 80, 8, 32)):
        head += b"".join(field(x, width) for x in entries)
    path = folder/"generated.edf"
    with path.open("wb") as f:
        f.write(head)
        for i in range(30):
            data = ((np.arange(64*160)+i*29)%2001-1000).astype("<i2")
            f.write(data.tobytes())
            f.write(f"+{i}\x14\x14\0+{i}.3\x14M{i}\x14\0".encode("ascii").ljust(96, b"\0"))
    return path
