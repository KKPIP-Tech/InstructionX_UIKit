# -*- coding: utf-8 -*-
"""语言服务注册表。扩展包与原有分项注册独立，卸载时恢复原有行为。"""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication, QObject, QThread, Signal

__all__ = [
    "LanguageProvider",
    "language_provider_for",
    "register_language_provider",
    "unregister_language_provider",
]


def _extensions(values) -> tuple[str, ...]:
    if isinstance(values, str):
        values = (values,)
    result = {}
    for value in values:
        if not isinstance(value, str):
            raise TypeError("扩展名必须是字符串")
        ext = value.strip().lower().lstrip(".")
        if not ext or any(c in ext for c in "/\\") or ext.endswith("."):
            raise ValueError("需要有效的文件扩展名")
        result[ext] = None
    return tuple(result)


@dataclass(frozen=True, slots=True)
class LanguageProvider:
    """可独立卸载的语言服务。空回调沿用同名语言的已有能力。"""

    name: str
    extensions: tuple[str, ...] = ()
    engine_factory: Callable | None = None
    completion: Callable | None = None
    hover: Callable | None = None

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("语言名不能为空")
        for callback in (self.engine_factory, self.completion, self.hover):
            if callback is not None and not callable(callback):
                raise TypeError("语言服务回调必须可调用")
        object.__setattr__(self, "name", self.name.strip())
        object.__setattr__(self, "extensions", _extensions(self.extensions))


class _LanguageEvents(QObject):
    changed = Signal(str)


# 延迟到首次构造编辑器再创建 QObject，模块导入不要求已有 QApplication。
_events = None
_registered: dict[str, LanguageProvider] = {}


def _language_events():
    global _events
    if _events is None:
        _events = _LanguageEvents()
    return _events


def _notify_editors(name):
    if _events is not None:
        _events.changed.emit(name)


def _check_thread():
    app = QCoreApplication.instance()
    if app is not None and QThread.currentThread() != app.thread():
        raise RuntimeError("请在应用主线程注册或卸载语言服务")


def register_language_provider(provider: LanguageProvider) -> None:
    """安装整组服务，允许扩展内置语言。同名扩展应先卸载再注册。"""
    _check_thread()
    if not isinstance(provider, LanguageProvider):
        raise TypeError("需要 LanguageProvider 实例")
    if provider.name in _registered:
        raise ValueError("同名语言服务已注册")
    _registered[provider.name] = provider
    _notify_editors(provider.name)


def unregister_language_provider(name: str) -> None:
    """卸载整组服务，不删除内置语言或旧接口分项注册的回调。"""
    _check_thread()
    name = str(name).strip()
    if _registered.pop(name, None) is not None:
        _notify_editors(name)


def language_provider_for(name: str) -> LanguageProvider | None:
    """返回该语言当前生效的服务快照，不含编辑器实例级覆盖。"""
    from .completion import completion_provider_for
    from .highlight import _LANGUAGES, _engine_factory

    name = str(name).strip()
    provider = _registered.get(name)
    completion = completion_provider_for(name)
    if provider is None and name not in _LANGUAGES and completion is None:
        return None
    extensions = _LANGUAGES[name][1] if name in _LANGUAGES else ()
    return LanguageProvider(
        name,
        (*extensions, *(provider.extensions if provider else ())),
        _engine_factory(name),
        completion,
        provider.hover if provider else None,
    )
