# -*- coding: utf-8 -*-
"""仅在逐页测试内重定向 Demo 的两个默认输入位置，不改变工作目录和真实加载流程。"""

from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
from unittest.mock import patch


@contextmanager
def demo_sample_roots():
    from demo.pages import medical, spatial_data
    from tests.medical_inputs import sample_root

    with ExitStack() as stack:
        if "UIKIT_MEDICAL_SAMPLE_ROOT" in os.environ:
            # 现有页面工厂用本模块位置的上三级定位样本。只替换定位锚点，保留真实工厂。
            anchor = sample_root() / "demo" / "pages" / "medical.py"
            stack.enter_context(patch.object(medical, "__file__", str(anchor)))
        if "UIKIT_SPATIAL_DATA" in os.environ:
            folder = Path(os.environ["UIKIT_SPATIAL_DATA"]).resolve()
            stack.enter_context(patch.object(spatial_data, "DATA", folder))
        yield
