# -*- coding: utf-8 -*-
"""读取公开 TurtleBot3 的固定子集。只解析数据字段，不执行宏、脚本或网络请求。"""

from dataclasses import dataclass
from math import cos, pi, sin
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np

from InstructionX_UIKit.spatial import Entity, Joint, MeshAsset, Pose, Sensor

FILE = "turtlebot3-main.zip"
DOWNLOAD = "https://github.com/ROBOTIS-GIT/turtlebot3/archive/refs/heads/main.zip"
_ROOT = "turtlebot3-main/turtlebot3_description/"


@dataclass(frozen=True)
class Robot:
    meshes: tuple
    entities: tuple
    wheels: tuple

    def joints(self, seconds):
        return {key: seconds*pi*1.25 for key in self.wheels}


def _read(z, name, size):
    entry = z.getinfo(_ROOT+name)
    if not 0 < entry.file_size <= size:
        raise ValueError(name)
    return z.read(entry)


def _stl(data, key, scale):
    n = int.from_bytes(data[80:84], "little")
    if len(data) != 84 + 50*n or not n:
        raise ValueError("STL")
    records = np.frombuffer(data, dtype=[("normal", "<f4", (3,)), ("xyz", "<f4", (3, 3)),
                                        ("attribute", "<u2")], count=n, offset=84)
    v = records["xyz"].reshape(-1, 3)*np.array(scale, np.float32)
    return MeshAsset(key, v, np.arange(3*n, dtype=np.uint32).reshape(-1, 3),
                     normals=np.repeat(records["normal"], 3, axis=0))


def _vec(element, key, default="0 0 0"):
    values = tuple(map(float, (element.get(key, default) if element is not None else default).split()))
    if len(values) != 3 or not np.isfinite(values).all():
        raise ValueError(key)
    return values


def _origin(node):
    pos = _vec(node, "xyz")
    roll, pitch, yaw = (x*.5 for x in _vec(node, "rpy"))
    a, b, c = cos(roll), cos(pitch), cos(yaw)
    x, y, z = sin(roll), sin(pitch), sin(yaw)
    return Pose(pos, (x*b*c-a*y*z, a*y*c+x*b*z, a*b*z-x*y*c, a*b*c+x*y*z))


def load(path, variant="burger"):
    if variant not in ("burger", "waffle_pi"):
        raise ValueError(variant)
    meshes, entities, wheels = {}, [], []
    with ZipFile(path) as z:
        xml = _read(z, f"urdf/turtlebot3_{variant}.urdf", 1 << 20)
        if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
            raise ValueError("URDF")
        root = ElementTree.fromstring(xml.replace(b"${namespace}", b""))
        links = {n.get("name"): n for n in root.findall("link")}
        joints = {j.find("child").get("link"): j for j in root.findall("joint")
                  if j.find("child") is not None and j.find("parent") is not None}
        if not links or len(links) > 128:
            raise ValueError("links")
        for key, link in links.items():
            joint = joints.get(key)
            parent, motion, pose = None, None, Pose()
            if joint is not None:
                parent = joint.find("parent").get("link")
                pose = _origin(joint.find("origin"))
                if joint.get("type") in ("continuous", "revolute"):
                    motion = Joint("revolute", _vec(joint.find("axis"), "xyz"))
                    wheels.append(key)
            sensor = Sensor(.32, pi*.7, channel="pose") if key == "base_scan" else None
            entities.append(Entity(key, parent=parent, pose=pose, joint=motion,
                                   tracked=parent is None, sensor=sensor))
            for i, visual in enumerate(link.findall("visual")):
                node = visual.find("geometry/mesh")
                if node is None:
                    continue
                filename = node.get("filename", "").removeprefix("package://turtlebot3_description/")
                if not filename.startswith("meshes/") or ".." in filename or not filename.endswith(".stl"):
                    raise ValueError("asset")
                if filename not in meshes:
                    meshes[filename] = _stl(_read(z, filename, 32 << 20), filename,
                                             _vec(node, "scale", "1 1 1"))
                role = ("instrument.grid" if "tire" in filename else "instrument.draft" if "lds" in filename
                        else "instrument.actual")
                entities.append(Entity(f"{key}/{i}", filename, _origin(visual.find("origin")),
                                       parent=key, role=role, layer="robot"))
    if not meshes or not wheels:
        raise ValueError("mesh")
    return Robot(tuple(meshes.values()), tuple(entities), tuple(wheels))
