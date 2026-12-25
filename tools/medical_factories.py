# -*- coding: utf-8 -*-
"""逐项构造医疗手册中的真实视口和附着层。不加载样例，不在 Kit 注册审计对象。"""

from InstructionX_UIKit import medical


# 公共类名、手册尾键、附着层所需的真实视口。
ENTRIES = {
    "I01": ("ImageViewport", "image", ""),
    "I02": ("SeriesStrip", "series", ""),
    "I03": ("WindowLevelEditor", "window_level", ""),
    "V01": ("MprView", "mpr", ""),
    "V02": ("VolumeView", "volume", ""),
    "A01": ("CrosshairLayer", "crosshair", "MprView"),
    "A02": ("OrientationLayer", "orientation", "ImageViewport"),
    "A03": ("AnnotationLayer", "annotations", "ImageViewport"),
    "D01": ("Odontogram", "odontogram", ""),
    "D02": ("MeshView", "mesh", ""),
    "D03": ("SurfaceMeasureLayer", "surface_measure", "MeshView"),
    "W01": ("WaveformView", "waveform", ""),
    "W02": ("EcgView", "ecg", ""),
    "W03": ("SignalCaliperLayer", "caliper", "WaveformView"),
    "H01": ("PatientBanner", "patient_banner", ""),
    "H06": ("CallTile", "call_tile", ""),
    "I04": ("FrameNavigator", "frame_navigator", ""),
    "I05": ("DimensionSelector", "dimension_selector", ""),
    "V03": ("TransferFunctionEditor", "transfer_function", ""),
    "V04": ("FusionLayer", "fusion", "ImageViewport"),
    "A04": ("SegmentationLayer", "segmentation", "ImageViewport"),
    "A05": ("LandmarkLayer", "landmarks", "ImageViewport"),
    "A06": ("MeasurementReportView", "report", ""),
    "D04": ("DentalFilmGrid", "dental_grid", ""),
    "W04": ("ElectrodeMap", "electrodes", ""),
    "W05": ("MetricTile", "metric", ""),
    "H02": ("ClinicalValueEdit", "clinical_edit", ""),
    "H03": ("ResultCellDelegate", "results", "DataGrid"),
    "H04": ("ReferenceBand", "reference_band", ""),
    "H05": ("BedTile", "bed", ""),
    "X02": ("DicomWebPartsView", "web_parts", ""),
    "X03": ("Hl7MessageView", "hl7", ""),
    "X04": ("FhirResourceView", "fhir", ""),
    "X05": ("Wst846MessageView", "wst", ""),
    "X06": ("VendorFieldView", "vendor", ""),
    "V05": ("CurvedReformatView", "curved", ""),
    "D05": ("PeriodontalChart", "periodontal", ""),
    "H07": ("BodySiteMap", "body_site", ""),
    "X01": ("DicomElementView", "elements", ""),
}


def build(key):
    """分别返回拥有显示表面的根组件及实际受测实例，附着层必须在宿主上构造。"""
    name, _, host = ENTRIES[key]
    cls = getattr(medical, name)
    if not host:
        widget = cls()
        return widget, widget
    if host == "DataGrid":
        from InstructionX_UIKit.components import DataGrid
        widget = DataGrid()
    else:
        widget = getattr(medical, host)()
    layer = cls(widget)
    return widget, layer
