# -*- coding: utf-8 -*-
"""按设备像素柔化透明剪影，供动画和浮层共用。"""

from bisect import bisect_left
from functools import lru_cache
import math

try:
    from compression import zstd
except ImportError:  # 部分精简 Python 未编译可选的 _zstd 模块。
    zstd = None

from PySide6.QtCore import QPointF, QRect, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap

from .theme import T
from .tokens import TokenState


def _radii(maximum: int) -> list[int]:
    """由小到大的卷积支撑半径，小半径密集，宽光晕复用前档。"""
    radii = [maximum]
    while radii[-1]:
        radius = radii[-1]
        radii.append(radius - max(1, round(radius * 0.35)))
    return radii[::-1]


def _spread(source: QImage, distance: int) -> QImage:
    """水平、垂直各做一次对称的 1:2:1 卷积，全程保留原始分辨率。

    每次平移半叠加与反向半叠加成对出现，重心不移动。调用者保证边缘
    有完整的透明留白，四个方向最远各扩展 distance 个设备像素。
    """
    for dx, dy in ((distance, 0), (-distance, 0), (0, distance), (0, -distance)):
        result = source.copy()
        painter = QPainter(result)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.setOpacity(0.5)
        painter.drawImage(dx, dy, source)
        # 反向平移的末端在源图之外，drawImage 会直接跳过。用透明像素
        # 补齐卷积，否则右侧和底部会多留一条较深的色带。
        painter.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        if dx < 0:
            painter.fillRect(result.width() + dx, 0, -dx, result.height(), Qt.white)
        if dy < 0:
            painter.fillRect(0, result.height() + dy, result.width(), -dy, Qt.white)
        painter.end()
        source = result
    return source


@lru_cache(maxsize=16)
def _palette(rgba: int) -> tuple[int, ...]:
    rgb, alpha = rgba & 0xFFFFFF, rgba >> 24
    return tuple(rgb | ((i * alpha + 127) // 255 << 24) for i in range(256))


def colorize(mask: QImage, color: QColor) -> QImage:
    """把 8 位透明度作为色表下标，在合成时保留指定颜色自身的透明度。"""
    if mask.isNull():
        return QImage()
    # 只在此函数内借用扫描线，设置色表不必分离并复制整张透明度图。
    image = QImage(mask.constBits(), mask.width(), mask.height(), mask.bytesPerLine(),
                   QImage.Format_Indexed8)
    image.setColorTable(_palette(color.rgba()))
    if mask.sizeInBytes() < 1024 ** 2:
        return image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    # 大图让 Qt 光栅引擎按块展开色表，直接覆盖目标，保留预乘像素精度。
    result = QImage(mask.size(), QImage.Format_ARGB32_Premultiplied)
    if not result.isNull():
        painter = QPainter(result)
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.drawImage(0, 0, image)
        painter.end()
    return result


def _ink_bounds(mask: QImage) -> QRect:
    """按行检查所有非零透明度，忽略扫描线补齐，保留重采样所需的透明边缘。"""
    pixels = mask.constBits()
    width, stride = mask.width(), mask.bytesPerLine()
    blank = bytes(width)
    left, top, right, bottom = width, mask.height(), 0, 0
    for y in range(mask.height()):
        row = pixels[y * stride:y * stride + width].tobytes()
        if row == blank:
            continue
        top, bottom = min(top, y), y + 1
        if left:
            left = min(left, width - len(row.lstrip(b"\0")))
        if right < width:
            right = max(right, len(row.rstrip(b"\0")))
    if not bottom:
        return QRect(0, 0, 1, 1)
    bounds = QRect(left, top, right - left, bottom - top)
    return bounds.adjusted(-2, -2, 2, 2).intersected(mask.rect())


def _fold_axis(mask: QImage, edge: int, pad: int, horizontal: bool) -> QImage:
    """仅合并完全相同的行或列，两侧各保留完整卷积半径和中间采样点。"""
    width, height = mask.width(), mask.height()
    length = width if horizontal else height
    keep = edge + pad + 2
    if length <= 2 * keep:
        return mask
    span = length - 2 * edge - 1
    # 两个相差一个设备像素的区间逐像素相等，才能确定整段没有细线、
    # 透明孔洞或文字剪影。只采样几条扫描线会漏掉中间的细节。
    if horizontal:
        first = mask.copy(edge, 0, span, height)
        second = mask.copy(edge + 1, 0, span, height)
    else:
        first = mask.copy(0, edge, width, span)
        second = mask.copy(0, edge + 1, width, span)
    if first.isNull() or first != second:
        return mask
    del first, second
    result = QImage(2 * keep if horizontal else width, height if horizontal else 2 * keep,
                    QImage.Format_Alpha8)
    if result.isNull():
        return mask
    painter = QPainter(result)
    painter.setCompositionMode(QPainter.CompositionMode_Source)
    if horizontal:
        painter.drawImage(0, 0, mask, 0, 0, keep, height)
        painter.drawImage(keep, 0, mask, width - keep, 0, keep, height)
    else:
        painter.drawImage(0, 0, mask, 0, 0, width, keep)
        painter.drawImage(0, keep, mask, 0, height - keep, width, keep)
    painter.end()
    return result


def _align_frame(painter: QPainter, target: QRectF, dpr: float,
                 width: int, height: int) -> tuple[QRectF, bool]:
    """在截取或延展局部剪影前，按原图的绘制范围统一对齐设备像素。"""
    transform = painter.deviceTransform()
    mapped = transform.mapRect(target)
    scale = transform.m11()
    if (not transform.isAffine() or transform.isRotating()
            or scale != dpr or transform.m22() != dpr
            or abs(mapped.width() - width) >= 1e-6 or abs(mapped.height() - height) >= 1e-6):
        return target, False
    # Qt 在无缩放时将负半像素向外舍入，缩放映射则向正方向取整。
    # 清除分数 DPR 乘除后刚好低于半像素的浮点尾差。
    origin = (mapped.topLeft().toPoint() if scale == 1 else
              QPointF(math.floor(round(mapped.x(), 9) + 0.5),
                      math.floor(round(mapped.y(), 9) + 0.5)))
    return QRectF((origin.x() - transform.dx()) / scale, (origin.y() - transform.dy()) / scale,
                  target.width(), target.height()), True


def _draw_slices(painter: QPainter, image: QImage, target: QRectF,
                 full_width: int, full_height: int, *, center: bool, tiled: bool = False) -> None:
    """两侧保留设备像素边界，只延展内部完全相同的窄条。"""
    if target.isEmpty() or image.isNull():
        return
    transform = painter.deviceTransform()

    def segments(pixels, full, start, size, scale, origin):
        if pixels == full:
            return [(0, pixels, start, size)]

        def snap(pos):
            return (round(pos * scale + origin) - origin) / scale if scale else pos

        # 共享边界对齐到目标设备像素，同时反推源切点。外侧的原始
        # 缩放与平移不变，分数位移时也不叠加两次半透明覆盖。
        cut = size * (pixels // 2 - 1) / full
        end = start + size
        left, right = snap(start + cut), snap(end - cut)
        a, b = (left - start) * full / size, (end - right) * full / size
        return [(0, a, start, left - start),
                (a, pixels - a - b, left, right - left),
                (pixels - b, b, right, end - right)]

    xs = segments(image.width(), full_width, target.x(), target.width(),
                  transform.m11(), transform.dx())
    ys = segments(image.height(), full_height, target.y(), target.height(),
                  transform.m22(), transform.dy())
    # 大幅辉光的渐变只沿直边的法线变化。源图与输出的设备像素一一对应
    # 时，重复一小段同色行列可避免在整条边上反复双线性插值。
    for i, (sx, sw, x, w) in enumerate(xs):
        for j, (sy, sh, y, h) in enumerate(ys):
            if i == j == 1 and not center:
                continue
            dest, src = QRectF(x, y, w, h), QRectF(sx, sy, sw, sh)
            if i == j == 1 and painter.opacity() == 1.0:
                painter.fillRect(dest, image.pixelColor(image.rect().center()))
            elif tiled and (i == 1 or j == 1):
                strip = image.copy(src.toRect())
                # 窄条沿完全相同的轴重复为 64 像素小块，法线方向保持原分辨率。
                tile = strip.scaled(64 if i == 1 else strip.width(),
                                    64 if j == 1 else strip.height())
                painter.drawTiledPixmap(dest, QPixmap.fromImage(tile))
            else:
                painter.drawImage(dest, image, src)


class ShadowFrames:
    """单次快照持有的单通道缓存。总档数和驻留字节均受限。"""

    MAX_LEVELS = 16
    MAX_BYTES = 8 * 1024 * 1024

    def __init__(self, pixmap: QPixmap, margin: int):
        self._dpr = pixmap.devicePixelRatio()
        # 以下图像一律使用设备像素，避免 drawImage 再把剪影除以 DPR。
        pad = round(margin * self._dpr)
        source = pixmap.toImage().convertToFormat(QImage.Format_Alpha8)
        source.setDevicePixelRatio(1.0)
        self._width = source.width() + 2 * pad
        self._height = source.height() + 2 * pad
        self._crop = None
        self._radii = _radii(pad)
        area = self._width * self._height
        if area * len(self._radii) > self.MAX_BYTES and not source.isNull():
            # 大号透明标签常常只有居中的少量文字。先裁去空白再补齐卷积
            # 半径，记录原图中的位置，避免把局部剪影拉伸到整个控件。
            bounds = _ink_bounds(source)
            width, height = bounds.width() + 2 * pad, bounds.height() + 2 * pad
            if width * height <= area * 0.75:
                self._crop = QRect(bounds.x(), bounds.y(), width, height)
                source = source.copy(bounds)
            edge = max(0, math.ceil(2 * T("radius.lg") * self._dpr))
            source = _fold_axis(source, edge, pad, True)
            source = _fold_axis(source, edge, pad, False)
        self._mask = source.copy(-pad, -pad, source.width() + 2 * pad,
                                 source.height() + 2 * pad)
        self._levels: dict[int, QImage] = {}
        self._packed: dict[int, bytes] = {}
        size = max(1, self._mask.sizeInBytes())
        self._capacity = min(self.MAX_LEVELS, self.MAX_BYTES // size)
        self._reserve = 0
        if zstd is not None and self._capacity < len(self._radii) - 1:
            # 只有大幅、不规则剪影才需要压缩。插值最多同时读取相邻两档，
            # 其余档位共用剩余空间，避免呼吸收缩时从零重新卷积。
            # 即使预算恰好能容纳两张原图，也给冷档留出空间。
            self._capacity = min(2, self.MAX_LEVELS, self.MAX_BYTES * 7 // (8 * size))
            self._reserve = self.MAX_BYTES - self._capacity * size

    def _remember(self, radius: int, mask: QImage) -> None:
        """最近使用的两档优先留在内存，其余档位在同一预算内无损保存。"""
        if self._capacity:
            self._levels[radius] = mask
            if len(self._levels) <= self._capacity:
                return
            radius = next(iter(self._levels))
            mask = self._levels.pop(radius)
        if not self._reserve or self._capacity >= self.MAX_LEVELS:
            return
        data = zstd.compress(mask.constBits(), level=1)
        if len(data) > self._reserve:
            return
        while (len(self._packed) + self._capacity >= self.MAX_LEVELS
               or sum(map(len, self._packed.values())) + len(data) > self._reserve):
            del self._packed[next(iter(self._packed))]
        self._packed[radius] = data

    def _restore(self, radius: int) -> QImage:
        """只读本次快照生成的透明度层，限制解压长度并保留扫描线对齐。"""
        mask = self._mask
        data = self._packed[radius]
        raw = zstd.ZstdDecompressor().decompress(data, max_length=mask.sizeInBytes())
        image = QImage(raw, mask.width(), mask.height(), mask.bytesPerLine(), QImage.Format_Alpha8)
        if self._capacity:
            del self._packed[radius]
            self._remember(radius, image)
        return image

    def _level(self, radius: int) -> QImage:
        if radius == 0:
            return self._mask
        if radius in self._levels:
            mask = self._levels.pop(radius)
            self._levels[radius] = mask
            return mask
        keys = self._levels.keys() | self._packed.keys()
        start = max((key for key in keys if key <= radius), default=0)
        mask = (self._restore(start) if start in self._packed
                else self._levels.get(start, self._mask))
        for end in self._radii:
            if end > radius:
                break
            if end > start:
                mask = _spread(mask, end - start)
                start = end
                self._remember(end, mask)
        return mask

    def frame(self, radius: float, color: QColor) -> QImage:
        """在相邻档间按半径插值，避免半径取整引起呼吸跳变。"""
        value = min(self._radii[-1], max(0.0, radius * self._dpr))
        index = bisect_left(self._radii, value)
        high = self._radii[index]
        if high == value:
            mask = self._level(high)
        else:
            low = self._radii[index - 1]
            mask = self._level(low).copy()
            upper = self._level(high)
            painter = QPainter(mask)
            painter.setCompositionMode(QPainter.CompositionMode_Source)
            painter.setOpacity((value - low) / (high - low))
            painter.drawImage(0, 0, upper)
            painter.end()
        image = colorize(mask, color)
        image.setDevicePixelRatio(self._dpr)
        return image

    def draw(self, painter: QPainter, frame: QImage, target: QRectF,
             *, covered: bool = False) -> None:
        width, height = self._width, self._height
        if frame.width() == width and frame.height() == height:
            painter.drawImage(target, frame, QRectF(frame.rect()))
            return
        target, tiled = _align_frame(painter, target, self._dpr, width, height)
        if self._crop is not None:
            sx, sy = target.width() / width, target.height() / height
            width, height = self._crop.width(), self._crop.height()
            target = QRectF(target.x() + self._crop.x() * sx, target.y() + self._crop.y() * sy,
                            width * sx, height * sy)
        # 两轴都折叠时，中心矩形的每个像素都与这个采样点完全相同。
        # 只有原位、不透明的内容会完整覆盖它，细缝与半透明内容仍画全图。
        skip = (covered and tiled and frame.width() < width and frame.height() < height
                and self._mask.pixelColor(self._mask.rect().center()).alpha() == 255)
        _draw_slices(painter, frame, target, width, height, center=not skip, tiled=tiled)


def shadow_key(level: str) -> tuple:
    """冻结当帧的阴影参数，供 Canvas 比较场景与构建绘制命令。"""
    spec = T(f"shadow.{level}")
    return max(0, spec["blur"]), tuple(spec["offset"]), tuple(spec["color"])


def shadow_margin(level: str) -> int:
    """为双轴偏移和柔化核最远的像素预留透明边缘。"""
    spec = T(f"shadow.{level}")
    return math.ceil(max(0, spec["blur"]) + max(map(abs, spec["offset"]))) + 1


def shadow_inset(level: str) -> int:
    """浮层布局向上取最近的偶数间距档，超出刻度的自定义阴影仍保留完整留白。"""
    minimum = shadow_margin(level)
    steps = TokenState.instance().spacing().values()
    return min((v for v in steps if isinstance(v, int) and v >= minimum and v % 2 == 0),
               default=minimum + minimum % 2)


class PathShadow:
    """每个浮层仅持有一张剪影，平移不改变缓存键。"""

    def __init__(self, level: str):
        self._level = level
        self._key = None
        self._image = QImage()

    def _prepare(self, painter: QPainter, path: QPainterPath):
        spec = T(f"shadow.{self._level}")
        bounds = path.boundingRect()
        if bounds.isEmpty() or not spec["color"][3]:
            return None
        dpr = painter.device().devicePixelRatioF()
        radius = math.ceil(max(0, spec["blur"]) * dpr)
        pad = radius + 1
        dx, dy = spec["offset"]
        # 所有切片共用同一组设备像素边界。分数缩放下不能让 Qt 分别
        # 舍入各段起点和终点，否则相邻段会漏画或叠画一行。
        pos = QPointF((round((bounds.x() + dx) * dpr) - pad) / dpr,
                      (round((bounds.y() + dy) * dpr) - pad) / dpr)
        local = path.translated(-bounds.topLeft())
        key = (local, dpr, radius, tuple(spec["color"]))
        if key != self._key:
            width = math.ceil(bounds.width() * dpr) + 2 * pad
            height = math.ceil(bounds.height() * dpr) + 2 * pad
            mask = QImage(width, height, QImage.Format_Alpha8)
            if mask.isNull():
                return None
            mask.fill(0)
            brush = QPainter(mask)
            brush.setRenderHint(QPainter.Antialiasing)
            brush.translate(pad, pad)
            brush.scale(dpr, dpr)
            brush.fillPath(local, Qt.white)
            brush.end()
            radii = _radii(radius)
            for low, high in zip(radii, radii[1:]):
                mask = _spread(mask, high - low)
            self._image = colorize(mask, QColor(*spec["color"]))
            self._key = key
        return pos, dpr

    def draw(self, painter: QPainter, path: QPainterPath) -> None:
        """按卡体与箭头合并后的实际轮廓绘制。"""
        prepared = self._prepare(painter, path)
        if prepared is None:
            return
        pos, dpr = prepared
        painter.drawImage(QRectF(pos, QSizeF(self._image.size()) / dpr), self._image)

    def draw_panel(self, painter: QPainter, rect: QRectF, radius: float,
                   *, flat_edge: str = "") -> None:
        """大面板只缓存四角与一小段直边，拉伸直边，跳过被面板遮住的中心。"""
        if rect.isEmpty():
            return
        extent = math.ceil(radius) + shadow_margin(self._level)
        size = 2 * extent + 4
        width, height = min(rect.width(), size), min(rect.height(), size)
        box = QRectF(rect.x(), rect.y(), width, height)
        path = QPainterPath()
        path.addRoundedRect(box, radius, radius)
        if flat_edge:
            # 抽屉与窗口相接的一侧保留直角。
            path.setFillRule(Qt.WindingFill)
            strip = QRectF(box)
            if flat_edge in ("left", "right"):
                strip.setWidth(min(radius, width))
                if flat_edge == "right":
                    strip.moveRight(box.right())
            else:
                strip.setHeight(min(radius, height))
                if flat_edge == "bottom":
                    strip.moveBottom(box.bottom())
            path.addRect(strip)
        prepared = self._prepare(painter, path)
        if prepared is None:
            return
        pos, dpr = prepared

        full_width = self._image.width() + round((rect.width() - width) * dpr)
        full_height = self._image.height() + round((rect.height() - height) * dpr)
        target = QRectF(pos, QSizeF(full_width / dpr, full_height / dpr))
        _draw_slices(painter, self._image, target, full_width, full_height, center=False)
