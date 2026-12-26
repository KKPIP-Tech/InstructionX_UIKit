# -*- coding: utf-8 -*-
"""验证开发、测试和发布环境使用同一组精确锁定的 Qt 包。"""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys
import tomllib


ROOT = Path(__file__).resolve().parents[1]
QT_VERSION = "6.12.0"
QT_PACKAGES = ("pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6",
               "pyside6-pdf", "pyside6-webengine")


def check_pins(project, requirements):
    """两个安装入口均要求精确版本，不能让 pip 或重新解锁时自动选取更高版本。"""
    for entries, filename, names in (
        (project["project"]["dependencies"], "pyproject.toml", ("pyside6",)),
        (requirements.splitlines(), "requirements.txt", ("pyside6", "pyside6-addons")),
    ):
        entries = [s.partition("#")[0].strip().lower().replace("_", "-") for s in entries]
        for name in names:
            pins = [s for s in entries if s.startswith(name) and
                    (s == name or s[len(name)] in " \t<>=!~@;[")]
            if pins != [f"{name}=={QT_VERSION}"]:
                raise ValueError(f"{filename} 必须唯一指定 {name}=={QT_VERSION}，读到 {pins}")


def check_versions(packages, installed, binding_version, qt_version):
    """拒绝缺项、多版本或被其他 Python 环境覆盖的 Qt 包。"""
    for name in QT_PACKAGES:
        locked = [pkg["version"] for pkg in packages if pkg["name"] == name]
        if len(locked) != 1:
            raise ValueError(f"uv.lock 必须为 {name} 指定唯一版本，读到 {locked}")
        # 6.12 将 PDF 和 WebEngine 分包，构建号随官方发行版单独锁定。
        if name not in ("pyside6-pdf", "pyside6-webengine") and locked[0] != QT_VERSION:
            raise ValueError(f"uv.lock 必须固定 {name}=={QT_VERSION}，读到 {locked[0]}")
        if installed[name] != locked[0]:
            raise ValueError(f"{name} 已安装 {installed[name]}，uv.lock 要求 {locked[0]}")
    if binding_version != QT_VERSION or qt_version != QT_VERSION:
        raise ValueError(f"实际加载 PySide6 {binding_version}、Qt {qt_version}，需要 {QT_VERSION}")


def verify_environment():
    """命令行核对和独立测试入口共用检查，避免解释器或 DLL 来源错位。"""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    check_pins(project, (ROOT / "requirements.txt").read_text(encoding="utf-8"))
    with (ROOT / "uv.lock").open("rb") as stream:
        packages = tomllib.load(stream)["package"]
    try:
        installed = {name: version(name) for name in QT_PACKAGES}
        import PySide6
        from PySide6 import QtCore
    except (PackageNotFoundError, ImportError, OSError) as error:
        raise ValueError(f"无法加载锁定的 Qt 环境，请执行 uv sync --locked。{error}") from error
    qt_version = QtCore.qVersion()
    check_versions(packages, installed, PySide6.__version__, qt_version)
    return f"PySide6 {PySide6.__version__}、Qt {qt_version} 与项目配置及 uv.lock 一致"


def main() -> int:
    try:
        result = verify_environment()
    except ValueError as error:
        print(f"[失败] {error}")
        return 1
    print(f"[通过] {result}")
    return 0


if __name__ == "__main__":
    # Windows 执行器把输出重定向到日志管道时可能使用西文代码页。
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
