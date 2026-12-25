# -*- coding: utf-8 -*-
"""在审计和测试前核对已安装的 Qt 包与运行时，版本以仓库的 uv.lock 为准。"""

from importlib.metadata import version
from pathlib import Path
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]
QT_PACKAGES = ("pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6")


def check_versions(packages, installed, binding_version, qt_version):
    """拒绝缺项、多版本或被其他 Python 环境覆盖的 Qt 包。"""
    for name in QT_PACKAGES:
        locked = [pkg["version"] for pkg in packages if pkg["name"] == name]
        if len(locked) != 1:
            raise ValueError(f"uv.lock 必须为 {name} 指定唯一版本，读到 {locked}")
        if installed[name] != locked[0]:
            raise ValueError(f"{name} 已安装 {installed[name]}，uv.lock 要求 {locked[0]}")
    expected = installed["pyside6"]
    if binding_version != expected or qt_version != expected:
        raise ValueError(f"实际加载 PySide6 {binding_version}、Qt {qt_version}，uv.lock 要求 {expected}")


def main() -> int:
    with (ROOT / "uv.lock").open("rb") as stream:
        packages = tomllib.load(stream)["package"]
    installed = {name: version(name) for name in QT_PACKAGES}
    import PySide6
    from PySide6 import QtCore

    qt_version = QtCore.qVersion()
    try:
        check_versions(packages, installed, PySide6.__version__, qt_version)
    except ValueError as error:
        print(f"[失败] {error}")
        return 1
    print(f"[通过] PySide6 {PySide6.__version__}、Qt {qt_version} 与 uv.lock 一致")
    return 0


if __name__ == "__main__":
    # Windows 执行器把输出重定向到日志管道时可能使用西文代码页。
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
