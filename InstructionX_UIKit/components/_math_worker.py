# -*- coding: utf-8 -*-
"""公式渲染进程。仅处理本地管道内的公式数据，不创建 Qt 应用或加载宿主界面。"""

import base64
from contextlib import redirect_stdout
from functools import lru_cache
import io
import json
import logging
import sys

#: PNG 像素倍率，与界面设置的图片 DPR 保持一致。
SCALE = 2

#: CSS generic 族：matplotlib 的 findfont 认不出，必须剔除
_GENERIC_FAMILIES = {"sans-serif", "serif", "monospace", "cursive", "fantasy"}


def _families(qss_family: str):
    """把 QSS ``font-family`` 字符串拆成字族列表（剔除 generic 族）。

    与 ``theme.py`` / ``markdown_view.py`` 的同名实现保持一致：整串直接
    传给 ``FontProperties(family=...)`` 会被当作**单一**字族名而匹配失败，
    必须拆成列表。
    """
    result = []
    for item in str(qss_family).split(","):
        name = item.strip().strip('"').strip("'")
        if name and name.lower() not in _GENERIC_FAMILIES:
            result.append(name)
    return result


#: custom 字体集下 sqrt 的尺寸探测会去查 cmex10 伪符号（``\__radicalbig__``
#: 等）的 TeX→Unicode 映射——该映射只存在于 Bakoma 字体集路径，UnicodeFonts
#: 查不到就逐次告警（``No TeX to Unicode mapping``）。探测失败后 mathtext 会
#: 自动回退到未放大的根号字形，**渲染结果正确**（已逐像素比对默认字体集），
#: 告警纯属噪声。过滤器只拦截 ``__radical`` 伪符号这一族，其余缺字形告警
#: （如真正的缺字）不受影响。
class _RadicalProbeFilter(logging.Filter):
    def filter(self, record):  # noqa: D102
        return "__radical" not in record.getMessage()


def _family_supports_cjk(family: str) -> bool:
    """检测字族是否含 CJK 字形（mathtext 对多字族列表只取第一个可用项，
    不做逐字形回退，所以 CJK 覆盖必须由 ``rm`` 命中的那个字体自身承担）。"""
    try:
        from matplotlib.font_manager import FontProperties, findfont
        from matplotlib.ft2font import FT2Font
        path = findfont(FontProperties(family=family), fallback_to_default=False)
        return FT2Font(path).get_char_index(ord("中")) != 0
    except Exception:
        return False


@lru_cache(maxsize=1)
def _ensure_math_font(family: str) -> None:
    """把 mathtext 正文字族指向主题字族（必要时选含 CJK 字形的那个）。

    只改 ``rm`` / ``default``：数学符号由 ``it`` / ``bf`` / ``cal``
    （默认 DejaVu）承担，不动它们即可保证纯数学公式的观感不变。
    主题字族一个都解析不到时保持 matplotlib 默认配置（静默降级）。
    """
    import matplotlib
    from matplotlib.font_manager import FontProperties, findfont

    usable = []
    for name in _families(family):
        try:
            findfont(FontProperties(family=name), fallback_to_default=False)
        except Exception:
            continue  # 本机没装这个字族
        usable.append(name)
    if not usable:
        return
    # mathtext 的 UnicodeFonts 对字族列表只 findfont 出第一个可用项，
    # 不存在逐字形回退：rm 若命中的字体不含 CJK（如 Segoe UI），
    # 中文 \mathrm 会渲染成哑符号并打缺字告警。优先选自身覆盖 CJK 的
    # 字族；都没有则用首个可用族（纯西文公式观感不受影响）。
    rm = next((n for n in usable if _family_supports_cjk(n)), usable[0])
    try:
        # custom 字体集下 matplotlib 的默认项是 'italic' / 'bold' /
        # 'cursive' 这类通用名，每次渲染都会打 findfont 告警；一并钉死
        # 到 DejaVu 系列，让字体解析完全确定、stderr 干净。
        matplotlib.rcParams["mathtext.fontset"] = "custom"
        matplotlib.rcParams["mathtext.default"] = "regular"
        matplotlib.rcParams["mathtext.rm"] = rm
        matplotlib.rcParams["mathtext.cal"] = "DejaVu Sans"
        matplotlib.rcParams["mathtext.sf"] = "DejaVu Sans"
        matplotlib.rcParams["mathtext.tt"] = "DejaVu Sans Mono"
        matplotlib.rcParams["mathtext.it"] = "DejaVu Sans:italic"
        matplotlib.rcParams["mathtext.bf"] = "DejaVu Sans:bold"
        logging.getLogger("matplotlib.mathtext").addFilter(
            _RadicalProbeFilter())
    except Exception as exc:  # pragma: no cover - matplotlib 版本差异
        print(f"[MathRenderHub] mathtext 字族配置失败（沿用默认字体集）: {exc!r}",
              file=sys.stderr)


@lru_cache(maxsize=1)
def _ensure_agg_backend() -> None:
    """惰性设置 Agg 后端：首次渲染前、且宿主未导入 pyplot 时。

    模块导入期不再全局调用 ``matplotlib.use("Agg")``，避免污染宿主：
    若宿主在首次公式渲染前已导入 pyplot（交互绘图），跳过设置以免
    破坏其交互后端；此时 ``Figure.savefig`` 在多数后端下仍可工作。
    """
    if "matplotlib.pyplot" not in sys.modules:
        import matplotlib
        matplotlib.use("Agg")


def render_png(latex: str, color_hex: str, pt: float, family: str) -> bytes:
    """同步渲染一条公式为 PNG 字节流。

    注意：``math_to_image`` 要求数学部分必须包在 ``$...$`` 中，
    否则整串按普通文本排版；mathtext 不支持 ``\\displaystyle``，
    其 ``\\frac``/``\\sum`` 等本就以展示样式排版，调用方的 display
    仅用于字号放大。``savefig`` 必须 ``transparent=True``，
    否则暗色主题下公式带不透明白底。

    字号按逻辑 pt 传入（不加超采样倍率），清晰度由 savefig 的
    2x dpi 与 QImage 的 devicePixelRatio 承担，避免双重计入
    导致公式显示为预期的 2 倍大小。

    Figure 用完立即释放：流式场景下公式数量无上限，每条都新建一个
    Figure 而不清理，长会话会持续占用内存（matplotlib 的 Figure 不走
    pyplot 管理器，不会自动回收）。
    """
    _ensure_agg_backend()
    _ensure_math_font(family)
    from matplotlib import mathtext
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontProperties

    src = f"${latex}$"
    prop = FontProperties(size=pt)
    parser = mathtext.MathTextParser("path")
    width, height, depth, _, _ = parser.parse(src, dpi=72, prop=prop)
    fig = Figure(figsize=(width / 72.0, height / 72.0))
    try:
        fig.text(0, depth / height, src, fontproperties=prop, color=color_hex)
        buf = io.BytesIO()
        fig.savefig(buf, dpi=96 * SCALE, format="png", transparent=True)
        return buf.getvalue()
    finally:
        fig.clear()


def _serve():
    """一行一条请求。仅返回带状态前缀的单行 Base64，输入中的换行由 JSON 转义。"""
    output = sys.stdout.buffer
    # 第三方库的普通输出也走标准错误，避免写入图片流。
    with redirect_stdout(sys.stderr):
        for line in sys.stdin.buffer:
            try:
                payload = render_png(*json.loads(line))
                status = b"+"
            except Exception as exc:
                status = b"-"
                payload = repr(exc)[:1024].encode("utf-8", errors="replace")
            output.write(status + base64.b64encode(payload) + b"\n")
            output.flush()


if __name__ == "__main__":
    _serve()
