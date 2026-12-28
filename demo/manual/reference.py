# -*- coding: utf-8 -*-
"""从公开的 UIKit 类型派生手册签名，Qt 的通用入口只收录与示例有关的部分。"""

from dataclasses import dataclass, fields, is_dataclass
from functools import lru_cache
import inspect
import re

from PySide6.QtCore import Signal

import InstructionX_UIKit as kit
from InstructionX_UIKit import components, layouts, media, spatial
from InstructionX_UIKit import anim, blueprint, charts, code_editor
from InstructionX_UIKit.charts import ChartWidget
from InstructionX_UIKit.charts.line_primitive import LinePrimitiveView
from InstructionX_UIKit.theme import T, ThemeManager, set_font, set_property
from InstructionX_UIKit.tokens import TokenState

from .catalog import topics


_SUPPORT = {
    "media_workbench": (components.VideoViewer, components.MediaBin, components.MediaTimeline,
                        components.MediaTransport, components.ClipInspector, components.CaptionEditor,
                        components.VideoScopes, components.ExportPanel),
    "export_panel": (components.ExportPanel, media.ExportVideo, media.ExportAudio, media.ExportPreset, media.ExportCapability, media.ExportProject, media.ExportSource, media.ExportSpec, media.ExportRequest, media.ExportJob, media.ExportPreview, media.ExportQueue,),
    "channel_matrix": (components.ChannelMatrix, media.RoutePorts, media.GainRange, media.RouteChange, media.OutputSummary, media.RouteMap, media.Channel,),
    "loudness_history": (components.LoudnessHistory, media.LoudnessSession, media.LoudnessMetrics, media.LoudnessSeries, media.LoudnessRequest,),
    "spectrum_analyzer": (components.SpectrumAnalyzer, media.SpectrumFormat, media.SpectrumHistory, media.SpectrumBand, media.SpectrumProbe, media.SpectrumAxis, media.SpectrumFrame,),
    "spatial_audio_panner": (components.SpatialAudioPanner, media.SoundObject, media.SoundProjection, media.ChannelLayout, media.Channel, media.move_sound_objects,),
    "effect_browser": (components.EffectBrowser, media.EffectPreset, media.EffectCapabilities, media.EffectTarget, media.EffectInstance, media.EffectPreview, media.EffectPlan, media.effect_mime, media.plan_effect,),
    "color_inspector": (components.ColorInspector, media.ColorContext, media.GradeStack, media.GradeLayer, media.ColorWheel, media.TonePoint, media.LutPreset, media.ColorLut, media.GradePreview, media.LutRequest,),
    "video_scopes": (components.VideoScopes, media.AnalysisKey, media.SignalRange, media.ScopeFrame, media.scope_region,),
    "caption_editor": (components.CaptionEditor, media.CaptionCue, media.CaptionTrack, media.CaptionPolicy, media.CaptionSource, media.CaptionTask, media.CaptionProblem, media.grapheme_boundaries,),
    "keyframe_editor": (components.KeyframeEditor, media.Keyframe, media.KeyCurve, media.ClipParameter,),
    "audio_level_meter": (components.AudioLevelMeter, media.Channel, media.ChannelLayout, media.MeterBlock, media.LevelInbox, media.LevelReading, media.PeakReset,),
    "media_bin": (components.MediaBin, media.MediaAsset, media.MediaImport, media.MediaDrop,),
    "filmstrip": (components.Filmstrip, media.ThumbnailRequest, media.MediaAsset, media.SourceRange,),
    "audio_waveform": (components.AudioWaveform, media.PeakRequest, media.PeakBlock, media.SourceRange,),
    "media_timeline": (components.MediaTimeline, media.MediaWindow, media.FrameClock, media.TimeSegment,
                       media.MediaClip, media.MediaTrack, media.MediaSequence, media.SequenceIndex,
                       media.EditPolicy, media.MediaMarker, media.EditConflict, media.plan_edit,
                       media.AudioChange, media.SourceAudio,),
    "media_transport": (components.MediaTransport, media.FrameClock, media.MediaCommand,),
    "clip_inspector": (components.ClipInspector, media.ClipParameter, media.MediaEdit,),
    "video_viewer": (components.VideoViewer, media.ComparisonFrame, media.ComparisonMapping, media.MediaTransform, media.CropConstraints, media.MediaFrame, media.MediaView, media.MediaHit,
                     media.MediaMapping, media.MediaTime, media.MediaSpan, media.NV12, media.VideoTexture, media.VideoInbox,
                     media.MediaEdit, media.MediaMask, media.MaskNode, media.mask_coverage, media.mask_combine,
                     media.linear_difference, media.linear_rgb),
    "tokens": (ThemeManager, T, TokenState, set_font, set_property, kit.Breakpoint,
               kit.DensityManager, kit.DensitySpec, kit.apply_shadow, kit.build_qss,
               kit.set_accessible, kit.accessibility_state),
    "i18n": (kit.set_translations, kit.translation_catalog, kit.translate, kit.set_language, kit.retranslate),
    "icon_library": (kit.get_icon, kit.search_icons, kit.Icon, kit.icon_names,
                     kit.icon_svg, kit.get_pixmap),
    "list_view": (components.ListWidget, components.ListItemDelegate),
    "card_grid": (layouts.CardGrid, layouts.create_card_grid, layouts.content_card,
                  layouts.TokenColorChip, layouts.apply_token_font, layouts.empty_placeholder),
    "dashboard_grid": (layouts.DashboardGrid, layouts.create_dashboard_grid, layouts.titled_card),
    "radio": (components.RadioButton, components.RadioGroup),
    "form": (components.FormLayout, components.FormItem, components.extract_value),
    "budget_slider": (components.BudgetSliderGroup, components.BudgetSpec),
    "attachment_composer": (components.AttachmentComposer, components.Attachment, components.ComposerDraft),
    "dot_flow": (components.DotFlow, components.DotFlowStep),
    "trace_waterfall": (components.TraceWaterfall, components.TraceSpan, components.TraceStats),
    "data_grid": (components.DataGrid, kit.DataColumn, kit.DataModel),
    "filter_panel": (components.FilterPanel, kit.DataFilterProxyModel),
    "property_grid": (components.PropertyGrid, components.PropertyEntry, components.PropertyEditorSpec),
    "data_inspector": (components.DataInspector, components.PropertyEntry),
    "task_panel": (components.TaskPanel, components.TaskItem),
    "charts": (
        ChartWidget, charts.ChartOptionModel, charts.ChartAnimation, charts.Title,
        charts.Legend, charts.Tooltip, charts.register_series, charts.register_component,
        charts.SeriesRenderer, charts.SimpleLineSeriesRenderer, charts.AxisModel,
        charts.Coord, charts.GridCoord, charts.PolarCoord, charts.SingleAxisCoord,
        charts.CalendarCoord, charts.default_palette, charts.nice_ticks,
        charts.format_value, charts.parse_data_point, charts.chart_font,
    ),
    "hero_section": (layouts.HeroSection, layouts.create_hero_section, layouts.HeroIllustration),
    "media_left_right": (layouts.MediaLeftRight, layouts.create_media_left_right, layouts.MediaSection),
    "line_primitive": (LinePrimitiveView,),
    "spatial_view": (components.SpatialView, *(getattr(spatial, name) for name in spatial.__all__)),
    "blueprint": (
        blueprint.BlueprintCanvas, blueprint.BlueprintGraph, blueprint.BlueprintNode,
        blueprint.BlueprintGroup, blueprint.Pin, blueprint.PinDirection, blueprint.Edge,
        blueprint.ExecutionController, blueprint.NodeRegistry, blueprint.NodeSpec,
        blueprint.register_node_type, blueprint.register_pin_type, blueprint.pin_color,
        blueprint.types_compatible, blueprint.GraphNodeVisualRegistry,
        blueprint.GraphNodeVisualContribution, blueprint.NodeWidget, blueprint.PinHandle,
        blueprint.EdgeWidget, blueprint.TempWire, blueprint.NodeCreationMenu,
        blueprint.NodeContextMenu, blueprint.SpatialIndex, blueprint.bezier_path,
        blueprint.format_elapsed,
    ),
    "workspace_view": (kit.WorkspaceView, kit.FocusManager, kit.DragDropManager,
                       kit.DragDropPayload, kit.ClipboardManager, kit.UndoRedoManager,
                       kit.UndoRedoCommand),
    "command_palette": (kit.CommandPalette, kit.CommandRegistry, kit.CommandSpec,
                        kit.ShortcutManager),
    "dock_manager": (kit.DockManager, kit.DockPanelSpec, kit.WorkspaceLayout, kit.PanelPlacement),
    "desktop_contributions": (
        kit.PageContribution, kit.PageContributionRegistry, kit.PageContributionHost,
        kit.PanelContribution, kit.PanelContributionRegistry, kit.PanelContributionHost,
        kit.CommandContribution, kit.CommandContributionRegistry, kit.CommandContributionHost,
        kit.NavigationContribution, kit.NavigationContributionRegistry, kit.NavigationContributionHost,
        kit.MenuContribution, kit.MenuContributionRegistry, kit.MenuContributionHost,
        kit.ContextMenuRequest, kit.ContextMenuContribution,
        kit.ContextMenuContributionRegistry, kit.ContextMenuContributionHost,
        kit.ToolbarContribution, kit.ToolbarContributionRegistry, kit.ToolbarContributionHost,
        kit.PropertyEditorContribution, kit.PropertyEditorContributionRegistry,
        kit.PropertyEditorContributionHost, kit.EditorContribution,
        kit.EditorContributionRegistry, kit.EditorContributionHost,
    ),
    "showcase_workbench": (
        kit.WorkspaceView, kit.DockManager, kit.TabWorkspace, kit.PageContributionHost,
        kit.CommandPalette, kit.CommandRegistry, kit.ShortcutManager,
        kit.set_screen_adaptation, kit.WorkspaceWindowManager, kit.LayoutPersistence,
        kit.WindowPlacement, kit.WorkspaceWindowLayout,
        kit.PaintContribution, kit.PaintContributionRegistry, kit.PaintContributionHost,
    ),
    "code_editor": (
        code_editor.CodeEditor, code_editor.LanguageProvider,
        code_editor.register_language_provider, code_editor.unregister_language_provider,
        code_editor.language_provider_for, code_editor.register_language,
        code_editor.unregister_language, code_editor.registered_languages,
        code_editor.language_for_file, code_editor.create_engine, code_editor.syntax_palette,
        code_editor.HighlightEngine, code_editor.HighlightRule, code_editor.register_completion,
        code_editor.unregister_completion, code_editor.completion_languages,
        code_editor.completion_provider_for, code_editor.CompletionPopup,
        code_editor.RegionManager, code_editor.FindReplaceBar, code_editor.Gutter,
        code_editor.MiniMap, code_editor.HoverBubble,
    ),
}

# 由 Qt 自己调用的绘制、事件分发、模型虚函数和内部尺寸计算不作为业务操作入口。
_HOOKS = frozenset("""
    event eventFilter sizeHint minimumSizeHint heightForWidth hasHeightForWidth
    hitButton checkStateSet nextCheckState sliderChange moveCursor closeEditor
    updateGeometries paintCell styleHint initStyleOption inputMethodQuery
    createMimeDataFromSelection canInsertFromMimeData insertFromMimeData
    filterAcceptsRow lessThan data flags headerData rowCount columnCount setData
    update paint render
""".split())


# 这些协议对象没有 QWidget 基类，paint/data/update 属于它们公开的扩展接口。
_PROTOCOLS = {charts.SeriesRenderer, charts.SimpleLineSeriesRenderer, charts.Title,
              charts.Legend, charts.Tooltip, blueprint.SpatialIndex}


def targets(key):
    if key in {"anim_property", "anim_painted"}:
        from .motion import SECTIONS
        types = tuple(getattr(anim, name) for _, group in SECTIONS[key] for name, _ in group)
        return types + ((anim.clear_ripple,) if key == "anim_property" else ())
    if key in _SUPPORT:
        return _SUPPORT[key]
    topic = topics()[key]
    if topic.group == "medical":
        from InstructionX_UIKit import medical
        if key == "medical_caliper":
            return medical.SignalCaliperLayer, medical.WaveformView, medical.EcgView
        if key == "medical_elements":
            return medical.DicomElementView, medical.FieldTree
        if key == "medical_series":
            return medical.SeriesStrip, medical.SeriesEntry,
        if key == "medical_image":
            return (medical.ImageViewport, medical.FrameRef, medical.Geometry,
                    medical.PresentationState, medical.DisplayGraphic, medical.read_gsps)
        if key == "medical_orientation":
            return medical.OrientationLayer, medical.ImageViewport,
        if key == "medical_window_level":
            return medical.WindowLevelEditor, medical.ImageViewport,
        if key == "medical_annotations":
            return medical.AnnotationLayer, medical.Annotation, medical.ImageViewport
        if key == "medical_mpr":
            return medical.MprView, medical.Volume,
        if key == "medical_crosshair":
            return medical.CrosshairLayer, medical.ViewLink, medical.MprView
        if key == "medical_volume":
            return medical.VolumeView, medical.Volume,
        if key == "medical_mesh":
            return medical.MeshView, medical.Mesh, medical.MeshPatch, medical.EncapsulatedModel
        if key == "medical_surface_measure":
            return medical.SurfaceMeasureLayer, medical.MeshView, medical.Annotation
        if key == "medical_odontogram":
            return medical.Odontogram, medical.DocumentRef
        if key == "medical_patient_banner":
            return medical.PatientBanner, medical.DisplayEvent, medical.DocumentRef
        if key == "medical_call_tile":
            return medical.CallTile, medical.DisplayEvent, medical.DocumentRef
        if key == "medical_frame_navigator":
            return (medical.FrameNavigator, medical.FramePoint, medical.DocumentRef, medical.VideoTrack,
                    medical.VideoFrameReader, medical.open_video, medical.open_dicom_video)
        if key == "medical_dimension_selector":
            return medical.DimensionSelector, medical.DimensionIndex, medical.DimensionAxis
        if key == "medical_transfer_function":
            return medical.TransferFunctionEditor, medical.TransferCurve
        if key == "medical_fusion":
            return medical.FusionLayer, medical.SpatialMapping
        if key == "medical_segmentation":
            return medical.SegmentationLayer, medical.Segmentation, medical.Segment, medical.MaskPatch, medical.MaskEdits
        if key == "medical_landmarks":
            return medical.LandmarkLayer, medical.LandmarkReview, medical.LandmarkPair, medical.SpatialMapping, medical.RigidRegistration
        if key == "medical_report":
            return medical.MeasurementReportView, medical.MeasurementReport, medical.ReportItem, medical.ReportCode, medical.ReportTarget, medical.ReportReferences, medical.ReportLocation, medical.read_sr
        if key == "medical_dental_grid":
            return medical.DentalFilmGrid, medical.DentalFilm, medical.Projection, medical.read_projection, medical.projection_info
        if key == "medical_electrodes":
            return medical.ElectrodeMap, medical.Electrode, medical.DisplayEvent, medical.DocumentRef, medical.SourceToken
        if key == "medical_metric":
            return medical.MetricTile, medical.DisplayEvent, medical.DocumentRef, medical.SourceToken
        if key == "medical_clinical_edit":
            return (medical.ClinicalValueEdit,)
        if key == "medical_results":
            return medical.ResultCellDelegate, medical.ResultTableModel, medical.DisplayEvent, medical.DocumentRef
        if key == "medical_reference_band":
            return medical.ReferenceBand, medical.BandRow, medical.ReferenceInterval, medical.DocumentRef
        if key == "medical_bed":
            return medical.BedTile, medical.DisplayEvent, medical.DocumentRef
        if key == "medical_web_parts":
            return medical.DicomWebPartsView, medical.DicomPart, medical.DocumentRef
        if key == "medical_hl7":
            return medical.Hl7MessageView, medical.Hl7Message, medical.Hl7Field, medical.DocumentRef
        if key == "medical_fhir":
            return medical.FhirResourceView, medical.FhirDocument, medical.FhirResource, medical.FhirLink
        if key == "medical_wst":
            return medical.Wst846MessageView, medical.WstDocument, medical.WstTemplate, medical.WstCatalog
        if key == "medical_vendor":
            return medical.VendorFieldView, medical.VendorField, medical.VendorRule, medical.VendorDocument, medical.VendorDictionary, medical.VendorIdentity, medical.AcquisitionInspection, medical.inspect_acquisition
        if key == "medical_curved":
            return medical.CurvedReformatView, medical.ArchPath, medical.Volume
        if key == "medical_periodontal":
            return medical.PeriodontalChart, medical.DocumentRef, medical.ClinicalValueEdit
        if key == "medical_body_site":
            return medical.BodySiteMap, medical.BodyRegion, medical.BodyMarker, medical.DocumentRef
        if key == "medical_sources":
            return medical.EcgView, components.ComboBox, components.SegmentedControl, components.Button
        if key in {"medical_ecg", "medical_waveform"}:
            return (getattr(medical, topic.name), medical.Channel, medical.SignalBlock, medical.SignalWindow, medical.SignalEvent)
        return (getattr(medical, topic.name),)
    if topic.group == "flight_instruments":
        from ..instruments.catalog import supporting_types
        from ..instruments.overlays import types_for
        return (getattr(components, topic.name), *supporting_types(key), *types_for(key))
    if topic.group == "layouts":
        return getattr(layouts, topic.name), getattr(layouts, "create_" + key)
    for module in (components, code_editor, kit):
        if hasattr(module, topic.name):
            return (getattr(module, topic.name),)
    return ()


def import_line(key: str, owner: str) -> str:
    """优先从所属子包的公开入口导入，并确认同名对象的身份。"""
    target = next(obj for obj in targets(key) if obj.__name__ == owner)
    if target.__module__.startswith("InstructionX_UIKit.medical."):
        return f"from InstructionX_UIKit.medical import {owner}"
    if key == "spatial_view" and getattr(spatial, owner, None) is target:
        return f"from InstructionX_UIKit.spatial import {owner}"
    for module in (components, layouts, media, spatial, charts, blueprint, code_editor, anim, kit):
        if getattr(module, owner, None) is target:
            return f"from {module.__name__} import {owner}"
    return f"from {target.__module__} import {owner}"


def exports(cls):
    """遍历当前类和 Kit 混入类，子类同名实现覆盖基类。"""
    if not inspect.isclass(cls):
        return {}
    public = {}
    for base in reversed(cls.__mro__):
        if not base.__module__.startswith("InstructionX_UIKit"):
            continue
        for name, member in vars(base).items():
            if name.startswith("_") or name.endswith("Event"):
                continue
            if name in _HOOKS and base not in _PROTOCOLS:
                if name == "data" and base.__module__.startswith("InstructionX_UIKit._instruments"):
                    public[name] = member
                continue
            if isinstance(member, (Signal, property, staticmethod, classmethod)) or inspect.isfunction(member):
                public[name] = member
    return public


@dataclass(frozen=True)
class Member:
    """同一份声明同时供页面可见文本和全局搜索使用。"""

    owner: str
    name: str
    kind: str
    signature: str
    summary: str
    detail: str = ""

    @property
    def anchor(self):
        return f"{self.owner}.{self.name}"


def _clean(text: str) -> str:
    text = re.sub(r"(?:InstructionX_UIKit\.[\w.]+\.|PySide6\.Qt\w+\.|collections\.abc\.|typing\.)", "", text)
    text = re.sub(r"<(\w+)\.(\w+): [^>]+>", r"\1.\2", text)
    text = re.sub(r"<object object at 0x\w+>", "…", text)
    return text.replace("<factory>", "…").replace("``", "").replace("；", "。")


def _is_media(cls):
    # 声道与医疗信号都有 Channel，必须先看对象来源再按短名称查说明。
    return cls.__module__.startswith(("InstructionX_UIKit.media.", "InstructionX_UIKit.components.media_"))


def _doc(target, cls, name: str) -> tuple[str, str]:
    from .notes import COMMON
    if _is_media(cls):
        from .media_notes import DETAILS, NOTES
    else:
        from .notes import DETAILS, NOTES
    owner = cls.__name__
    custom = NOTES.get(owner, {}).get(name)
    note = DETAILS.get(f"{owner}.{name}")
    text = inspect.getdoc(target) or ""
    if text.startswith(("Initialize self.", f"{owner}(")):
        text = ""
    if not text:
        return custom or COMMON.get(name, ""), note or ""
    parts = _clean(text).replace("**", "").split("\n\n")
    intro = parts[0].replace("\n", "")
    lead = intro.partition("。")[0]
    if lead.count("（") > lead.count("）"):
        lead = intro.partition("）")[0] + "）"
    if "_SIZES" in lead:
        lead = COMMON["set_size"]
    lead = re.sub(r"（[^（）]*SPEC[^（）]*）", "", lead)
    lead = re.sub(r"，[^，]*SPEC[^）]*", "", lead)
    lead = lead.removesuffix("。") + "。" if lead else ""
    summary = custom or lead or COMMON.get(name, "")
    if note:
        return summary, note
    details = []
    if intro.startswith(lead) and lead and len(intro) > len(lead):
        rest = intro[len(lead):].strip()
        if "SPEC" not in rest and "::" not in rest:
            details.append(rest)
    for part in parts[1:]:
        if "::" in part or "SPEC" in part:
            continue
        if part.startswith(("参数", "返回", "异常", "说明", "注意", "信号", "备注")):
            details.append(part)
        elif name != owner and len(part) <= 220 and not re.search(
                r"(^[\W]*_|\b_[a-zA-Z]|^示例|^用法|>>>|\.py\b|实测|历史版本|基线|内部实现)", part):
            details.append(part.replace("\n", " ") if "\n-" not in part else part)
    return summary, "\n\n".join(details)


def _signature(name: str, target) -> str:
    signature = inspect.signature(target)
    params = list(signature.parameters.values())
    if params and params[0].name in ("self", "cls"):
        signature = signature.replace(parameters=params[1:])
    return name + _clean(signature.format(quote_annotation_strings=False))


def _signal(member) -> str:
    text = str(member)
    for qt, python in (("QString", "str"), ("PyObject", "object"), ("QVariantList", "list"),
                       ("double", "float"), ("QWidget*", "QWidget")):
        text = text.replace(qt, python)
    return text.replace(",", ", ")


def _describe(cls, name, raw) -> Member:
    owner = cls.__name__
    if isinstance(raw, Signal):
        kind = "信号"
        signature = _signal(raw)
    elif isinstance(raw, property):
        kind = "属性"
        signature = _signature(name, raw.fget).replace("()", "", 1)
    else:
        if isinstance(raw, (staticmethod, classmethod)):
            kind = "静态方法" if isinstance(raw, staticmethod) else "类方法"
            raw = raw.__func__
        else:
            kind = "方法"
        signature = _signature(name, raw)
    summary, detail = _doc(raw, cls, name)
    if getattr(cls, "_title", "") and hasattr(cls, "_fields"):
        from ..instruments.declarations import describe
        detail = "\n\n".join(filter(None, (detail, describe(cls, name))))
    return Member(owner, name, kind, signature, summary, detail)


def _data_fields(cls):
    """单独展示可由调用方传入的字段，避免把默认值和类型再抄一遍。"""
    if not is_dataclass(cls):
        return
    from .data_fields import field_note

    signature = inspect.signature(cls)
    owner = cls.__name__
    if _is_media(cls):
        from .media_notes import FIELDS
        notes = FIELDS.get(owner, {})
    else:
        notes = None
    for field in fields(cls):
        if field.name.startswith("_") or field.name not in signature.parameters:
            continue
        parameter = signature.parameters[field.name]
        single = signature.replace(parameters=[parameter], return_annotation=inspect.Signature.empty)
        text = single.format(quote_annotation_strings=False)[1:-1].removeprefix("*, ")
        note = field_note(owner, field.name) if notes is None else notes.get(field.name, "")
        yield Member(owner, field.name, "数据字段", _clean(text), note)


@lru_cache(maxsize=256)
def reference(key: str) -> tuple[Member, ...]:
    """延迟提取声明，不实例化控件，也不读取用户的应用数据。"""
    from .attributes import ATTRIBUTES
    from .qt_members import common_members
    topic = topics()[key]
    result = []
    for i, cls in enumerate(targets(key)):
        name = cls.__name__
        summary, detail = _doc(cls, cls, name)
        kind = "构造器" if inspect.isclass(cls) else "函数"
        signature = _signature(name, cls)
        if cls is blueprint.PinDirection:
            kind, signature = "枚举", "PinDirection.Input, PinDirection.Output"
        if key in {"anim_property", "anim_painted"} and cls is not anim.clear_ripple:
            from .motion import description
            summary, _, detail = description(name)
        elif i == 0 and name == topic.name:
            summary = topic.summary
        result.append(Member(name, name, kind, signature, summary, detail))
        result.extend(_data_fields(cls))
        for method, raw in exports(cls).items():
            result.append(_describe(cls, method, raw))
        for signature, description in ATTRIBUTES.get(name, ()):
            field = signature.partition(":")[0]
            result.append(Member(name, field, "实例属性", signature, description))
        if (i == 0 or key == "anim_painted") and inspect.isclass(cls):
            for method, signature, note in common_members(cls):
                attr = getattr(cls, method)
                kind = "Qt 信号" if isinstance(attr, Signal) else "Qt 方法"
                result.append(Member(name, method, kind, signature, note))
    return tuple(result)
