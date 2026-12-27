# -*- coding: utf-8 -*-
"""按受信适配器的版次与来源核对私有读取结果。"""

from .device_access import DeviceAccess
from .models import DocumentRef
from .source import CancelToken, MedicalError


def check(access, ref, model, cancel, *actions):
    if not isinstance(access, DeviceAccess):
        raise MedicalError("restricted")
    access.check_model(model)
    access.require("view", *actions)
    if (not isinstance(ref, DocumentRef) or ref.token != access.token or not isinstance(ref.key, str)
            or not ref.key.strip() or len(ref.key)>1024 or type(ref.revision) is not int
            or ref.mapping != access.expected.mapping or ref.parser != access.expected.plugin_id):
        raise MedicalError("vendor.reference")
    cancel = cancel or CancelToken(access.session.source.limits.timeout_ms)
    cancel.check()
    return cancel


def request(access, ref, cancel, operation, *, isolated=False, **fields):
    selection = dict(operation=operation, source_id=ref.token.source_id, epoch=ref.token.epoch,
                     key=ref.key, revision=ref.revision, mapping=ref.mapping, parser=ref.parser, **fields)
    result = access.session.read(selection, cancel=cancel, require_isolation=isolated)
    cancel.check()
    access.session.check()
    return result
