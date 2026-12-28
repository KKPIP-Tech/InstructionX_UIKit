# -*- coding: utf-8 -*-
"""检查 Demo 的外部图片边界。验证不需要任何相机照片或网络。"""

import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "InstructionX_UIKit").is_dir())
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from demo.manual.examples import lessons, medical
from InstructionX_UIKit.medical import SourceToken, SourceSet, CancelToken


def copied(page):
    ns = {"__name__": "example"}
    exec(compile(lessons()[page].source(runnable=True), page, "exec"), ns)
    return ns


class Examples(unittest.TestCase):
    def test_demo_static_images(self):
        # 内置位图只允许产品标识，截图在文档目录，其他画面由 Demo 绘制。
        demo = ROOT / "demo"
        paths = [p.relative_to(demo).as_posix() for p in demo.rglob("*")
                 if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp", ".avif", ".gif", ".heic", ".webp")]
        self.assertEqual(paths, ["assets/logo.png"])

    def test_arbitrary_raster_rejected_before_decoding(self):
        ns = copied("medical_segmentation")
        with patch("InstructionX_UIKit.medical.read_photo", side_effect=AssertionError("不应解码未核验的图片")):
            for load in (medical._tooth_masks, ns["_tooth_masks"]):
                for key in ("manual", "denpar"):
                    with self.assertRaises(ValueError):
                        load(SourceSet({"image.png": b"invalid"}), SourceToken(key, 1), CancelToken())

    def test_approved_archive(self):
        ns = copied("medical_segmentation")
        with TemporaryDirectory() as folder:
            self.assertFalse(ns["_denpar"](folder)["path"].exists())
        info = ns["_denpar"](os.getenv("UIKIT_MEDICAL_SAMPLE_ROOT", ROOT))
        if info["path"].is_file():
            token = CancelToken(30000)
            source = info["load"](token)
            frame, masks = ns["_tooth_masks"](source, SourceToken("manual", 1), token)
            self.assertEqual(len(masks.segments), 5)
            self.assertEqual(masks.pixel_reference, frame.ref)

    def test_mesh_ignores_external_texture(self):
        data = b"mtllib material.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nusemtl M\nf 1 2 3\n"
        src = SourceSet({"test.obj": data, "material.mtl": b"newmtl M\nmap_Kd test.png\n"}, primary="test.obj")
        for page in ("medical_mesh", "medical_surface_measure"):
            with self.subTest(page=page), patch("InstructionX_UIKit.medical._materials.resolve",
                                                side_effect=AssertionError("不应读取贴图")):
                mesh, = copied(page)["_scan_files"](src, SourceToken("manual", 3), CancelToken())
                self.assertEqual(len(mesh.faces), 1)

    def test_dicom_camera_and_secondary_capture(self):
        from unittest.mock import Mock
        token = SourceToken("manual", 1)
        doc = Mock()
        for page in ("medical_image", "medical_series", "medical_mpr", "medical_annotations", "medical_report"):
            scan = copied(page)["_scan_only"]
            for modality, storage in (("XC", "77.1.4"), ("ES", "77.1.1"), ("CT", "77.1.4"), ("CT", "7"),
                                      ("CT", "7.3"), ("SM", "77.1.6"), ("OT", "2")):
                attrs = {0x00080060: modality, 0x00080016: "1.2.840.10008.5.1.4.1.1."+storage}
                doc.value.side_effect = attrs.get
                with self.subTest(page=page, modality=modality, storage=storage), self.assertRaises(ValueError):
                    scan(doc, token)
            for modality, storage in (("MR", "4"), ("CT", "2"), ("US", "3.1")):
                doc.value.side_effect = {0x00080060: modality, 0x00080016: "1.2.840.10008.5.1.4.1.1."+storage}.get
                scan(doc, token)

    def test_unverified_movie_is_never_decoded(self):
        ns = copied("medical_frame_navigator")
        with TemporaryDirectory() as folder, \
                patch.dict(ns, {"_file_example": lambda _, build, load, apply, **kw: (load, kw["sample"][0])}):
            load, movie = ns["medical_frame_navigator"](root=folder)
            data = b"\x00\x00\x00\x00ftyp" + bytes(128)
            source = SourceSet({"example.mp4": data})
            with patch("InstructionX_UIKit.medical.open_video", side_effect=AssertionError("未验证视频进入解码")):
                for size in (movie["original_size"], len(data)):
                    movie["original_size"] = size
                    with self.assertRaises(ValueError):
                        load(source, SourceToken("manual", 1), CancelToken())
            with patch("InstructionX_UIKit.medical.is_dicom", return_value=True), \
                    patch("InstructionX_UIKit.medical.read_dicom") as parser, \
                    patch("InstructionX_UIKit.medical.open_dicom_video", side_effect=AssertionError("光学视频进入解码")):
                parser.return_value.value.return_value = "ES"
                with self.assertRaises(ValueError):
                    load(source, SourceToken("manual", 2), CancelToken())


if __name__ == "__main__":
    unittest.main(verbosity=2)
