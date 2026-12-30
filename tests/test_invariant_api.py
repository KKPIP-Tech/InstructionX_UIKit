# -*- coding: utf-8 -*-
"""只在本进程构造破坏性接口变化，确保兼容性检查能抓到并正确归因。"""

from unittest.mock import patch
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import InstructionX_UIKit as kit
from InstructionX_UIKit import code_editor
from tests.test_api_compat import check_baseline, signature_change_is_allowed


class PublicContract(unittest.TestCase):
    def test_mutated_exports(self):
        # 三种问题应一次全部报出。替身退出作用域后重新读原快照，不能遗留假报告。
        def renamed(key_name: str):
            raise AssertionError("核对签名时不应调用函数")

        names = [name for name in kit.__all__ if name != "T"]
        with (patch.object(kit, "T", renamed), patch.object(kit, "__all__", names),
              patch.object(code_editor, "DIAGNOSTIC_SEVERITIES", [])):
            differences = check_baseline()["differences"]
        self.assertEqual(len(differences), 3, differences)
        for issue in ("__all__ 缺少 T", "T 签名", "DIAGNOSTIC_SEVERITIES"):
            self.assertTrue(any(issue in message for message in differences), issue)
        self.assertEqual(check_baseline()["differences"], [])

    def test_only_declared_optional_extensions(self):
        module = "InstructionX_UIKit.blueprint"
        for cls, expected, suffix in (
            ("NodeWidget", "(node, parent=None)", "*, visual_registry=None"),
            ("NodeSpec", "(title: str) -> None", "visual_id: str | None = None"),
            ("register_node_type", "(name: str) -> NodeSpec", "visual_id: str = None"),
        ):
            with self.subTest(name=cls):
                allowed = expected.replace(")", f", {suffix})")
                self.assertTrue(signature_change_is_allowed(module, cls, expected, allowed))
                for wrong in (allowed.replace(")", ", extra=None)"),
                              allowed.replace("=None", "").replace(" = None", ""),
                              allowed.replace("None)", "1)"), allowed.replace("(", "(new, ")):
                    self.assertFalse(signature_change_is_allowed(module, cls, expected, wrong), wrong)
                self.assertFalse(signature_change_is_allowed("another", cls, expected, allowed))


if __name__ == "__main__":
    unittest.main(verbosity=2)
