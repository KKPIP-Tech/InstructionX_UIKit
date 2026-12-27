# -*- coding: utf-8 -*-
"""带跨度的 NV12 帧及软件回退。像素范围和矩阵由宿主指明。"""

from dataclasses import dataclass, field

from PySide6.QtGui import QImage


def _coefficients(matrix):
    kr, kb = {"bt601": (0.299, 0.114), "bt709": (0.2126, 0.0722),
              "bt2020": (0.2627, 0.0593)}[matrix]
    kg = 1-kr-kb
    return 2*(1-kr), -2*kb*(1-kb)/kg, -2*kr*(1-kr)/kg, 2*(1-kb)


@dataclass(frozen=True, slots=True, eq=False)
class NV12:
    """8 位 4:2:0，两平面均从首行开始。按字节描述跨度，行尾填充不参与取样。"""

    width: int
    height: int
    y: bytes | QImage = field(repr=False)
    uv: bytes | QImage = field(repr=False)
    y_stride: int | None = None
    uv_stride: int | None = None
    limited: bool = True
    matrix: str = "bt709"

    def __post_init__(self):
        if any(type(n) is not int or n <= 0 or n % 2 for n in (self.width, self.height)):
            raise ValueError("NV12 宽高须为正偶数")
        if self.matrix not in ("bt601", "bt709", "bt2020"):
            raise ValueError("未知 YUV 矩阵")
        for name, rows in (("y", self.height), ("uv", self.height//2)):
            stride = getattr(self, name+"_stride")
            data = getattr(self, name)
            if isinstance(data, QImage):
                fmt = QImage.Format_Grayscale8 if name == "y" else QImage.Format_Grayscale16
                width = self.width if name == "y" else self.width//2
                if (data.format() != fmt or data.size().toTuple() != (width, rows)
                        or data.bytesPerLine() % 4 or stride is not None
                        and (type(stride) is not int or stride != data.bytesPerLine())):
                    raise ValueError("NV12 图像平面的格式、尺寸或字节跨度不匹配")
                # 复制图像引用。保留原始行跨度，不能调用 convertedTo() 转换 UV 值。
                plane = QImage(data)
                plane.setDevicePixelRatio(1.)
                object.__setattr__(self, name+"_stride", plane.bytesPerLine())
                object.__setattr__(self, name, plane)
                continue
            stride = self.width if stride is None else stride
            src = memoryview(data)
            if type(stride) is not int or stride < self.width or src.nbytes < stride*rows:
                raise ValueError("平面跨度或字节数不足")
            if type(data) is not bytes or len(data) != stride*rows:
                data = src.tobytes()[:stride*rows]
            object.__setattr__(self, name+"_stride", stride)
            object.__setattr__(self, name, data)

    @classmethod
    def from_images(cls, y, uv, *, limited=True, matrix="bt709"):
        """复用 Qt 管理的两张图。Y 为 Grayscale8，UV 用半宽半高 Grayscale16 原样存储字节对。

        通过 bits() 写下一帧前必须重新获取可写缓冲，确保 Qt 在必要时分离。
        外部内存包装的图像在提交前应先 copy()。
        """
        if not isinstance(y, QImage) or not isinstance(uv, QImage):
            raise TypeError("需要两个 QImage 平面")
        return cls(y.width(), y.height(), y, uv, limited=limited, matrix=matrix)

    def _buffers(self):
        """读取当前帧的平面，调用者须持有本帧直到读取结束。"""
        return (self.y.constBits() if isinstance(self.y, QImage) else self.y,
                self.uv.constBits() if isinstance(self.uv, QImage) else self.uv)

    def coefficients(self):
        return _coefficients(self.matrix)

    def to_image(self):
        """仅用于无 GPU 的显式软件显示和数值对照，按块转换，避免整帧浮点副本。"""
        import numpy as np

        w, h = self.width, self.height
        out = QImage(w, h, QImage.Format_RGBA8888)
        pixels = np.frombuffer(out.bits(), np.uint8).reshape(h, w, 4)
        y, uv = self._buffers()
        y = np.frombuffer(y, np.uint8).reshape(h, self.y_stride)
        uv = np.frombuffer(uv, np.uint8).reshape(h//2, self.uv_stride)
        r, gu, gv, b = self.coefficients()
        for i in range(0, h, 64):
            end = min(h, i+64)
            luma = y[i:end, :w].astype(np.float32)
            chroma = uv[i//2:end//2, :w].reshape(-1, w//2, 2).astype(np.float32)-128
            if self.limited:
                luma = (luma-16)*(255/219)
                chroma *= 255/224
            chroma = chroma.repeat(2, 0).repeat(2, 1)
            u, v = chroma[..., 0], chroma[..., 1]
            for channel, value in enumerate((luma+r*v, luma+gu*u+gv*v, luma+b*u)):
                pixels[i:end, :, channel] = np.clip(np.rint(value), 0, 255)
            pixels[i:end, :, 3] = 255
        return out


@dataclass(frozen=True, slots=True, eq=False)
class VideoTexture:
    """由宿主按本次 QRhi 设备借出一帧。

    acquire(device, commands) 返回上下文管理器。进入时给出 RGBA8 纹理或 NV12 两张纹理。
    纹理必须在同一设备上有效、单采样、从顶行开始，且可用作复制源。仅接收 Qt 纹理对象。
    退出时可通过 QRhi 的 deleteLater 释放，或在同一命令队列继续使用。
    设备更换、缓存失效时可能重新取得同一帧。无法再次提供时返回 None 或借出 None。
    每个不同内容使用独立的 VideoTexture，禁止借出仍在跨设备写入的纹理。
    """

    width: int
    height: int
    acquire: object = field(repr=False)
    format: str = "rgba8"
    limited: bool = True
    matrix: str = "bt709"
    fallback: QImage | NV12 | None = field(default=None, repr=False)

    def __post_init__(self):
        if (self.format not in ("rgba8", "nv12") or not callable(self.acquire)
                or any(type(n) is not int or n <= 0 for n in (self.width, self.height))):
            raise ValueError("需要正整数尺寸、纹理格式和借用函数")
        size = self.width, self.height
        image = self.fallback
        if self.format == "nv12":
            if (any(n % 2 for n in size) or type(self.limited) is not bool
                    or self.matrix not in ("bt601", "bt709", "bt2020")):
                raise ValueError("NV12 纹理尺寸或颜色约定无效")
            if image is not None and (not isinstance(image, NV12) or (image.width, image.height) != size
                                      or (image.limited, image.matrix) != (self.limited, self.matrix)):
                raise ValueError("备用 NV12 与纹理的尺寸、量程或矩阵不一致")
        elif image is not None:
            if not isinstance(image, QImage) or image.isNull() or image.size().toTuple() != size:
                raise ValueError("备用图像必须与纹理尺寸相同")
            copy = QImage(image)
            copy.setDevicePixelRatio(1)
            object.__setattr__(self, "fallback", copy)

    def coefficients(self):
        if self.format != "nv12":
            raise ValueError("RGBA8 不使用 YUV 系数")
        return _coefficients(self.matrix)


def cpu_image(image):
    """只取明确提供的备用平面。不要隐式回读或猜测颜色空间。"""
    return image.fallback if isinstance(image, VideoTexture) else image


def frame_sides(mapping):
    if hasattr(mapping, "pair"):
        return tuple((side, ref.frame) for side, ref in zip("AB", mapping.pair) if ref)
    return (("A", mapping.frame),)
