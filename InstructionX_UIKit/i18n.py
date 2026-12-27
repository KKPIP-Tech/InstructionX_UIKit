# -*- coding: utf-8 -*-
"""应用和单个 Qt 对象树的界面文案。翻译只作用于 UIKit 默认值。"""

from __future__ import annotations

from collections.abc import Mapping
from string import Formatter
from weakref import WeakSet, ref

from PySide6.QtCore import QCoreApplication, QEvent, QLocale, QObject, QThread
from shiboken6 import isValid

from ._messages import MESSAGES

__all__ = ["set_language", "set_translations", "translation_catalog", "translate", "retranslate"]

_default_locale = QLocale("zh_CN")
_language = _default_locale
_overrides = {}
_bindings = WeakSet()
_scopes = WeakSet()


class _DefaultText(str):
    """区分缺省文案和用户碰巧传入相同文字，保留旧 str 参数签名。"""

    def __new__(cls, key, value=None):
        obj = super().__new__(cls, MESSAGES[key][0] if value is None else value)
        obj.key = key
        return obj

    def __reduce__(self):
        return type(self), (self.key, str(self))


def default_text(key):
    return _DefaultText(key)


def _locale(value):
    if isinstance(value, QLocale):
        return QLocale(value)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("语言须为 QLocale 或有效的地区标识")
    language = QLocale(value)
    if language.language() == QLocale.C and value != "C":
        raise ValueError(f"无法识别的语言 {value!r}")
    return language


def _index(language):
    return 0 if language.language() == QLocale.Chinese else 1


def translation_catalog(language: str | QLocale = "zh_CN") -> dict[str, str]:
    """返回指定语言内置文案的独立副本。非中文地区用英文补全未覆盖的键。"""
    index = _index(_locale(language))
    return {key: pair[index] for key, pair in MESSAGES.items()}


def _check_root(root):
    if root is not None and (not isinstance(root, QObject) or not isValid(root)):
        raise TypeError("root 须为仍然有效的 QObject")


def _check_thread():
    app = QCoreApplication.instance()
    if app is not None and app.thread() != QThread.currentThread():
        raise RuntimeError("请在应用的界面线程设置文案")


def _parents(obj):
    # 无父级弹窗沿锚点继续查找文案，保持 Qt 顶层窗口的所有权不变。
    visited = None
    while obj is not None:
        yield obj
        parent = QObject.parent(obj)
        if parent is None:
            binding = getattr(obj, "_uik_i18n", None)
            if binding is not None and binding.anchor is not None:
                if visited is None:
                    visited = set()
                if binding in visited:
                    return
                visited.add(binding)
                parent = binding.anchor()
                if parent is not None and not isValid(parent):
                    return
        obj = parent


def locale_for(obj):
    if _scopes:
        for current in _parents(obj):
            binding = getattr(current, "_uik_i18n", None)
            if binding is not None and binding.language is not None:
                return binding.language
    return _language


def _lookup(obj, key):
    language = None
    if _scopes:
        for current in _parents(obj):
            binding = getattr(current, "_uik_i18n", None)
            if binding is not None:
                if key in binding.overrides:
                    return binding.overrides[key]
                if language is None:
                    language = binding.language
    if key in _overrides:
        return _overrides[key]
    return MESSAGES[key][_index(language if language is not None else _language)]


def tr(obj, key, **fields):
    template = _lookup(obj, key)
    return template.format(**fields) if fields else template


def translate(key: str, *, root: QObject | None = None, **fields) -> str:
    """按对象所在范围读取文案。可传入命名参数填充模板，省略参数则返回模板本身。"""
    _check_root(root)
    return tr(root, key, **fields)


def text_value(value):
    """保持默认值标记，其他输入仍按原有 str 转换规则处理。"""
    return value if isinstance(value, _DefaultText) else str(value)


def localized_default(obj, key):
    """供内置补全项等字符串数据使用，保留窗口重新解析默认文案的能力。"""
    return _DefaultText(key, tr(obj, key))


def resolve(obj, value):
    """显式值（包括空字符串）按调用方原样保留。"""
    return tr(obj, value.key) if isinstance(value, _DefaultText) else value


def _discard_binding(weak_binding):
    # 对象树可能在 Python 循环回收时析构，此时接收者的动态槽可能已失效。
    binding = weak_binding()
    if binding is not None:
        _bindings.discard(binding)
        _scopes.discard(binding)


class _Binding(QObject):
    """绑定随接收者销毁。仅保存属性名、键和方法名，不捕获控件。"""

    def __init__(self, target):
        super().__init__(target)
        self.language = None
        self.overrides = {}
        self.applied_locale = None
        self.properties = {}
        self.methods = []
        self.anchor = None
        self.popups = None
        target._uik_i18n = self
        _bindings.add(self)
        target.installEventFilter(self)
        weak_binding = ref(self)
        target.destroyed.connect(lambda: _discard_binding(weak_binding))

    def eventFilter(self, target, event):
        if event.type() == QEvent.ParentChange and _scopes:
            _observe_parents(target)
            retranslate(target)
        return False

    def update_texts(self, target):
        if self.applied_locale is not None:
            if target.locale() != self.applied_locale:
                self.applied_locale = None
            else:
                self.applied_locale = locale_for(target)
                target.setLocale(self.applied_locale)
                if not isValid(target):
                    return
        for prop, (key, previous) in tuple(self.properties.items()):
            # 调用方通过 Qt setter 再次指定文案后，后续换语言保留该值。
            if getattr(target, prop)() != previous:
                del self.properties[prop]
                continue
            value = tr(target, key)
            if value != previous:
                self.properties[prop] = (key, value)
                getattr(target, "set" + prop[0].upper() + prop[1:])(value)
                if not isValid(target):
                    return

    def update_content(self, target):
        for method in self.methods:
            getattr(target, method)()
            if not isValid(target):
                return


def _observe_parents(target):
    # Qt 只给实际换父级的容器发送 ParentChange，子控件不会收到通知。
    # 仅存在局部配置时沿路径安装，已记录的共同祖先可以直接复用。
    for parent in _parents(QObject.parent(target)):
        if getattr(parent, "_uik_i18n", None) is not None:
            break
        _Binding(parent)


def _binding(target):
    current = getattr(target, "_uik_i18n", None)
    if current is None:
        current = _Binding(target)
        if _scopes:
            _observe_parents(target)
    return current


def bind_anchor(popup, anchor):
    """弹窗无显式父级时跟随锚点。两端均为弱引用，允许重复弹出和更换锚点。"""
    if QObject.parent(popup) is not None:
        return
    binding = _binding(popup)
    previous = binding.anchor() if binding.anchor is not None else None
    if previous is anchor:
        return
    if previous is not None and isValid(previous):
        old = getattr(previous, "_uik_i18n", None)
        if old is not None and old.popups is not None:
            old.popups.discard(binding)
    binding.anchor = None
    if anchor is not None and not any(obj is popup for obj in _parents(anchor)):
        owner = _binding(anchor)
        if owner.popups is None:
            owner.popups = WeakSet()
        owner.popups.add(binding)
        binding.anchor = ref(anchor)
    if _scopes:
        retranslate(popup)


def bind_locale(target):
    """使控件的 Qt 地区跟随文案范围，保留调用方随后指定的地区。"""
    binding = _binding(target)
    binding.applied_locale = locale_for(target)
    target.setLocale(binding.applied_locale)


def bind_text(target, key, prop="text"):
    """关联 Qt 字符串属性，适合固定文案。"""
    binding = _binding(target)
    value = tr(target, key)
    binding.properties[prop] = (key, value)
    getattr(target, "set" + prop[0].upper() + prop[1:])(value)


def bind_default(target, value, prop="text"):
    """构造参数为缺省标记时关联文案，其他值保持原有 setter 语义。"""
    if isinstance(value, _DefaultText):
        bind_text(target, value.key, prop)
    else:
        binding = getattr(target, "_uik_i18n", None)
        if binding is not None:
            binding.properties.pop(prop, None)
        getattr(target, "set" + prop[0].upper() + prop[1:])(value)


def watch(target, method="_retranslate"):
    """关联动态文案刷新方法。首次构造由组件在状态就绪后自行初始化。"""
    binding = _binding(target)
    if method not in binding.methods:
        binding.methods.append(method)


def retranslate(root: QObject | None = None) -> None:
    """在界面线程更新已有控件，适用于外部容器重新挂载后的主动刷新。"""
    _check_thread()
    _check_root(root)
    if root is None:
        bindings = tuple(_bindings)
    else:
        bindings = root.findChildren(_Binding)
        # 只访问属于该范围的弹窗，嵌套弹窗按相同规则展开。
        seen = set(bindings)
        for owner in bindings:
            if not isValid(owner) or not owner.popups:
                continue
            for binding in tuple(owner.popups):
                if binding in seen or not isValid(binding):
                    continue
                popup = binding.parent()
                if popup is not None and QObject.parent(popup) is None:
                    children = popup.findChildren(_Binding)
                    bindings.extend(children)
                    seen.update(children)
    # 先更新 Qt 属性，再让容器按子项的新文字重排。不依赖弱集合的遍历顺序。
    pending = []
    for binding in bindings:
        if not isValid(binding):
            continue
        target = binding.parent()
        if target is None or not isValid(target):
            continue
        binding.update_texts(target)
        if binding.methods:
            pending.append((binding, target))
    for binding, target in pending:
        if isValid(binding) and isValid(target):
            binding.update_content(target)


def _changed(binding):
    if binding.overrides or binding.language is not None:
        first = not _scopes
        _scopes.add(binding)
        if first:
            for existing in tuple(_bindings):
                if isValid(existing) and existing.parent() is not None:
                    _observe_parents(existing.parent())
    else:
        _scopes.discard(binding)
    retranslate(binding.parent())


def set_language(language: str | QLocale | None, *, root: QObject | None = None) -> None:
    """切换应用或某个组件及其子控件的界面语言。传入 None 恢复继承或中文默认值。"""
    global _language
    _check_thread()
    _check_root(root)
    value = None if language is None else _locale(language)
    if root is None:
        value = _default_locale if value is None else value
        if _language != value:
            _language = value
            retranslate()
    else:
        binding = _binding(root)
        if binding.language != value:
            binding.language = value
            _changed(binding)


def _checked_texts(texts):
    if texts is None:
        return {}
    if not isinstance(texts, Mapping):
        raise TypeError("文案须为键到字符串的映射")
    result = dict(texts)
    formatter = Formatter()
    for key, text in result.items():
        if key not in MESSAGES:
            raise KeyError(key)
        if not isinstance(text, str):
            raise TypeError(f"{key} 的文案须为字符串")
        # 不同语言可省略字段，例如英文页码后缀显示总页数，中文仅显示量词。
        fields = {name: spec for template in MESSAGES[key]
                  for _, name, spec, _ in formatter.parse(template) if name}
        # 纯文字键不走 format。文件名、数学表达式或代码中的花括号均按原样显示。
        if not fields:
            continue
        if key == "hold.holding":
            # 原有按住按钮既支持剩余秒数，也允许仅显示进度百分比。
            fields["percent"] = ""
        for _, name, spec, conversion in formatter.parse(text):
            if name is not None and (name not in fields or conversion or spec not in ("", fields[name])):
                raise ValueError(f"{key} 的占位符无效 {name!r}")
    return result


def set_translations(texts: Mapping[str, str] | None, *, root: QObject | None = None) -> None:
    """替换应用或指定组件树的自定义文案。未指定的键按父级和语言回退，None 清除覆盖。"""
    global _overrides
    _check_thread()
    _check_root(root)
    values = _checked_texts(texts)
    if root is None:
        if values != _overrides:
            _overrides = values
            retranslate()
    else:
        binding = _binding(root)
        if binding.overrides != values:
            binding.overrides = values
            _changed(binding)
