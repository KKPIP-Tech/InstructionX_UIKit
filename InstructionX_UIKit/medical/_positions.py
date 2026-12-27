# -*- coding: utf-8 -*-
"""可逆的字节、Python 字符和 Qt UTF-16 光标位置，换行保留原文偏移。"""

from array import array
from bisect import bisect_right
import re

from .source import MedicalError


class Positions:
    """仅在非 ASCII 码点、代理对或折叠换行后为偏移差增加锚点。"""

    def __init__(self, raw, encoding="utf8", cancel=None):
        self.encoding = encoding
        try:
            text = raw.decode(encoding)
        except (UnicodeError, LookupError):
            raise MedicalError("text.encoding") from None
        self.chars = array("I",[0])
        self.bytes = array("I",[0])
        self.units = array("I",[0])
        b = u = removed = 0
        # 单字节回退仍然保存完整原件，不用“替换字符”猜测原始字节。
        pattern = r"\r\n|[^\x00-\x7f]" if not text.isascii() else r"\r\n"
        for i,m in enumerate(re.finditer(pattern, text)):
            if cancel and not i%8192:
                cancel.check()
            point = m[0]
            if point == "\r\n":
                removed += 1
                b += 1
            else:
                size = len(point.encode(encoding))
                if size == 1:
                    continue
                b += size-1
                u += int(ord(point) > 0xffff)
            pos = m.end()-removed
            self.chars.append(pos)
            self.bytes.append(pos+b)
            self.units.append(pos+u)
        self.text = text.replace("\r\n","\n").replace("\r","\n")
        self.length = len(raw)
        if len(self.text)+b != len(raw):
            raise MedicalError("text.encoding")

    def byte_at(self, char):
        k = bisect_right(self.chars, char)-1
        return char + self.bytes[k] - self.chars[k]

    def char_at(self, byte):
        k = bisect_right(self.bytes, byte)-1
        char = byte + self.chars[k] - self.bytes[k]
        if k+1 < len(self.chars):
            char = min(char, self.chars[k+1]-1)
        return char

    def unit_at(self, byte):
        char = self.char_at(byte)
        k = bisect_right(self.chars, char)-1
        return char + self.units[k] - self.chars[k]

    def byte_from_unit(self, unit):
        k = bisect_right(self.units, unit)-1
        char = unit + self.chars[k] - self.units[k]
        if k+1 < len(self.units):
            char = min(char, self.chars[k+1]-1)
        return self.byte_at(char)
