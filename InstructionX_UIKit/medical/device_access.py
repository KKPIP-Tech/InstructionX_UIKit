# -*- coding: utf-8 -*-
"""固定插件、设备版次与来源代次的宿主许可快照。"""

from __future__ import annotations

from dataclasses import dataclass, field

from .extensions import Manifest, Session
from .models import SourceToken
from .source import MedicalError
from .vendor import VendorIdentity


@dataclass(frozen=True, slots=True)
class DeviceAccess:
    """宿主独立确认后授予单个来源的操作。授权变化时由宿主立即关闭旧会话。"""

    session: Session = field(repr=False)
    expected: Manifest
    identity: VendorIdentity
    token: SourceToken
    granted: frozenset
    verified: frozenset
    backend: frozenset

    def __post_init__(self):
        if (not isinstance(self.session, Session) or not isinstance(self.expected, Manifest)
                or not isinstance(self.identity, VendorIdentity) or not isinstance(self.token, SourceToken)):
            raise MedicalError("vendor.identity")
        self.session.check()
        hit, m, device = self.session.probe, self.session.manifest, self.identity
        if (not hit or m != self.expected or not m.firmware or not m.mapping.strip()
                or (hit.namespace, hit.device_model, hit.firmware, hit.edition)
                != (device.namespace, device.model, device.firmware, device.edition)):
            raise MedicalError("unsupported_version")
        for name in ("granted", "verified", "backend"):
            items = getattr(self, name)
            if not isinstance(items, (list, tuple, set, frozenset)) or not all(
                    isinstance(v,str) and v for v in items):
                raise MedicalError("restricted")
            object.__setattr__(self, name, frozenset(items))
        self.require("read")

    def reason(self, operation):
        """返回当前操作的首个阻断原因。数据本身的有效性由具体模型另行检查。"""
        self.session.check()
        for actions, reason in ((self.expected.capabilities, "unsupported"), (self.granted, "restricted"),
                                (self.verified, "unverified"), (self.backend, "backend")):
            if operation not in actions:
                return reason
        return ""

    def require(self, *operations):
        for operation in operations:
            issue = self.reason(operation)
            if issue:
                raise MedicalError(issue)

    def check_model(self, model, schema=1):
        self.session.check()
        if (self.expected.model, self.expected.schema) != (model, schema):
            raise MedicalError("incompatible")
