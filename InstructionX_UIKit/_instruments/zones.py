# -*- coding: utf-8 -*-
"""按调用方指定的时区格式化航段与记录时刻，永不猜测源数据的时区。"""

import re
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def zone(name):
    if name in ("UTC", "local"):
        return timezone.utc if name == "UTC" else None
    match = re.fullmatch(r"UTC([+-])(\d\d):(\d\d)", name)
    if match:
        hours, minutes = int(match[2]), int(match[3])
        if hours < 24 and minutes < 60:
            offset = timedelta(hours=hours, minutes=minutes)
            return timezone(offset if match[1] == "+" else -offset)
        raise ValueError("固定时区偏移不合法")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("请指定本机可用时区、UTC 偏移、local 或 UTC") from exc
