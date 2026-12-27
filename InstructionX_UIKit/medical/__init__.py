# -*- coding: utf-8 -*-
"""原生医疗数据可视化组件。导入包时不创建窗口或扫描适配器。"""

__all__ = []

from ._source import (
    SourceToken,
)

__all__ += [
    "SourceToken",
]

from .models import (
    BufferLease, DocumentRef, Electrode, ClockMap, Channel, SignalBlock,
    SignalWindow, SignalEvent,
)

__all__ += [
    "BufferLease", "DocumentRef", "Electrode", "ClockMap", "Channel", "SignalBlock",
    "SignalWindow", "SignalEvent",
]

from .documents import (
    Geometry, FrameRef, Volume, Mesh, MeshPatch,
    FieldTree, DisplayEvent, Annotation, Measurement,
)

__all__ += [
    "Geometry", "FrameRef", "Volume", "Mesh", "MeshPatch",
    "FieldTree", "DisplayEvent", "Annotation", "Measurement",
]

from .source import (
    Limits, CancelToken, ByteSource, MedicalError, SourceSet,
    PacketBuffer,
)

__all__ += [
    "Limits", "CancelToken", "ByteSource", "MedicalError", "SourceSet",
    "PacketBuffer",
]

from .extensions import (
    Manifest, Probe, Encoded, Adapter, Session,
    Registry,
)

__all__ += [
    "Manifest", "Probe", "Encoded", "Adapter", "Session",
    "Registry",
]

from .tables import (
    SignalColumn, SignalMapping, read_signal_csv,
)

__all__ += [
    "SignalColumn", "SignalMapping", "read_signal_csv",
]

_LAZY = {
    "VideoFrameReader": "video_reader",
    "BodySiteMap": "body_site",
    "BodyRegion": "body_site",
    "BodyMarker": "body_site",
    "PeriodontalChart": "periodontal",
    "CurvedReformatView": "curved",
    "VendorFieldView": "vendor_view",
    "Wst846MessageView": "wst_view",
    "FhirResourceView": "fhir_view",
    "Hl7MessageView": "hl7_view",
    "DicomWebPartsView": "web_parts",
    "BedTile": "bed_tile",
    "ReferenceBand": "reference_band",
    "ResultCellDelegate": "result_cells",
    "ResultTableModel": "result_cells",
    "ClinicalValueEdit": "clinical_edit",
    "MetricTile": "metric",
    "ElectrodeMap": "electrodes",
    "DentalFilmGrid": "dental_grid",
    "MeasurementReportView": "report_view",
    "LandmarkLayer": "landmark_layer",
    "LandmarkReview": "landmark_layer",
    "SegmentationLayer": "segmentation",
    "FusionLayer": "fusion",
    "TransferFunctionEditor": "transfer_editor",
    "TransferCurve": "transfer",
    "DimensionSelector": "dimension_selector",
    "FrameNavigator": "navigator",
    "CallTile": "call_tile",
    "PatientBanner": "patient_banner",
    "Odontogram": "odontogram",
    "SurfaceMeasureLayer": "surface_measure",
    "MeshView": "mesh",
    "VolumeView": "volume",
    "ViewLink": "crosshair",
    "CrosshairLayer": "crosshair",
    "MprView": "mpr",
    "AnnotationLayer": "annotation_layer",
    "WindowLevelEditor": "window_level",
    "OrientationLayer": "orientation",
    "ImageViewport": "image",
    "frame_image": "_render.pixels",
    "SeriesEntry": "series",
    "SeriesStrip": "series",
    "DicomElementView": "elements",
    "SignalCaliperLayer": "calipers",
    "EcgView": "ecg",
    "WaveformView": "wave",
}

__all__ += list(_LAZY)


def __getattr__(name):
    if name not in _LAZY:
        raise AttributeError(name)
    from importlib import import_module
    value = getattr(import_module("." + _LAZY[name], __name__), name)
    globals()[name] = value
    return value

from ._signals import (
    Sample,
)

__all__ += [
    "Sample",
]

from .annotations import (
    encode_annotations, decode_annotations,
)

__all__ += [
    "encode_annotations", "decode_annotations",
]

from .wfdb import (
    WfdbHeader, wfdb_header, wfdb_events, wfdb_annotations, read_wfdb,
)

__all__ += [
    "WfdbHeader", "wfdb_header", "wfdb_events", "wfdb_annotations", "read_wfdb",
]

from .tables import (
    read_signal_json,
)

__all__ += [
    "read_signal_json",
]

from .dicom import (
    Dataset, Element, read_dicom, is_dicom, read_dicom_waveform,
)

__all__ += [
    "Dataset", "Element", "read_dicom", "is_dicom", "read_dicom_waveform",
]

from .dicom import (
    frame_geometry, read_dicom_frame, DicomSeries, DicomIndex, dicom_index,
)

__all__ += [
    "frame_geometry", "read_dicom_frame", "DicomSeries", "DicomIndex", "dicom_index",
]

from .measurement import (
    image_annotation, measure_image, migrate_image_annotation,
)

__all__ += [
    "image_annotation", "measure_image", "migrate_image_annotation",
]

from .mesh_io import (
    read_mesh,
)

__all__ += [
    "read_mesh",
]

from .nifti import (
    NiftiSlices, open_nifti, read_nifti, volume_at,
)

__all__ += [
    "NiftiSlices", "open_nifti", "read_nifti", "volume_at",
]

from ._frame_track import (
    FramePoint,
)

__all__ += [
    "FramePoint",
]

from .dimensions import (
    DimensionAxis, DimensionIndex,
)

__all__ += [
    "DimensionAxis", "DimensionIndex",
]

from .media import (
    media_sources,
)

__all__ += [
    "media_sources",
]

from .dicom import (
    EnhancedSeries, enhanced_series,
)

__all__ += [
    "EnhancedSeries", "enhanced_series",
]

from .photos import (
    read_photo,
)

__all__ += [
    "read_photo",
]

from .dicom import (
    cine_points,
)

__all__ += [
    "cine_points",
]

from .registration import (
    SpatialMapping,
)

__all__ += [
    "SpatialMapping",
]

from .dicom import (
    read_cbct,
)

__all__ += [
    "read_cbct",
]

from .nrrd import (
    read_nrrd,
)

__all__ += [
    "read_nrrd",
]

from .metaimage import (
    read_metaimage,
)

__all__ += [
    "read_metaimage",
]

from .masks import (
    Segment, Segmentation,
)

__all__ += [
    "Segment", "Segmentation",
]

from .dicom import (
    read_seg, SegDocument, SegFrame,
)

__all__ += [
    "read_seg", "SegDocument", "SegFrame",
]

from .mask_edit import (
    MaskPatch, MaskEdits,
)

__all__ += [
    "MaskPatch", "MaskEdits",
]

from .landmarks import (
    LandmarkPair,
)

__all__ += [
    "LandmarkPair",
]

from .dicom import (
    read_sr,
)

__all__ += [
    "read_sr",
]

from .reports import (
    ReportCode, ReportItem, ReportTarget, MeasurementReport,
)

__all__ += [
    "ReportCode", "ReportItem", "ReportTarget", "MeasurementReport",
]

from .references import (
    ReportReferences, ReportLocation,
)

__all__ += [
    "ReportReferences", "ReportLocation",
]

from .dicom import (
    DisplayGraphic, PresentationState, read_gsps,
)

__all__ += [
    "DisplayGraphic", "PresentationState", "read_gsps",
]

from .dicom import (
    Projection, projection_info, read_projection,
)

__all__ += [
    "Projection", "projection_info", "read_projection",
]

from .films import (
    DentalFilm,
)

__all__ += [
    "DentalFilm",
]

from .edf import (
    EdfHeader, edf_header, read_edf,
)

__all__ += [
    "EdfHeader", "edf_header", "read_edf",
]

from .device_xml import (
    SignalXmlMapping, read_signal_xml, signal_xml_fields, signal_reading,
)

__all__ += [
    "SignalXmlMapping", "read_signal_xml", "signal_xml_fields", "signal_reading",
]

from .scp import (
    ScpSection, ScpLead, ScpHeader, scp_header, read_scp_ecg,
)

__all__ += [
    "ScpSection", "ScpLead", "ScpHeader", "scp_header", "read_scp_ecg",
]

from .isolation import (
    IsolatedReader,
)

__all__ += [
    "IsolatedReader",
]

from .bands import (
    ReferenceInterval, BandRow,
)

__all__ += [
    "ReferenceInterval", "BandRow",
]

from .dicomweb import (
    DicomPart, read_dicomweb, web_payload, web_frame,
)

__all__ += [
    "DicomPart", "read_dicomweb", "web_payload", "web_frame",
]

from .hl7 import (
    Hl7Field, Hl7Message, read_hl7,
)

__all__ += [
    "Hl7Field", "Hl7Message", "read_hl7",
]

from .fhir import (
    FhirResource, FhirLink, FhirDocument, read_fhir,
)

__all__ += [
    "FhirResource", "FhirLink", "FhirDocument", "read_fhir",
]

from .wst import (
    WstTemplate, WstCatalog, WstDocument, wst_template, read_wst846,
)

__all__ += [
    "WstTemplate", "WstCatalog", "WstDocument", "wst_template", "read_wst846",
]

from .vendor import (
    VendorIdentity, VendorRule, VendorDictionary, VendorField, VendorDocument, vendor_fields, private_fields,
)

__all__ += [
    "VendorIdentity", "VendorRule", "VendorDictionary", "VendorField", "VendorDocument", "vendor_fields", "private_fields",
]

from .arch import (
    ArchPath,
)

__all__ += [
    "ArchPath",
]

from .dicom import (
    EncapsulatedModel, read_encapsulated_model,
)

__all__ += [
    "EncapsulatedModel", "read_encapsulated_model",
]

from .dicom import (
    RigidRegistration, read_rigid_registration,
)

__all__ += [
    "RigidRegistration", "read_rigid_registration",
]

from .video import (
    VideoTrack, open_video,
)

__all__ += [
    "VideoTrack", "open_video",
]

from .dicom import (
    open_dicom_video,
)

__all__ += [
    "open_dicom_video",
]

from .dicom import (
    DicomOutput, DicomExport,
)

__all__ += [
    "DicomOutput", "DicomExport",
]

from .dicom import (
    encode_gsps,
)

__all__ += [
    "encode_gsps",
]

from .dicom import (
    SegmentProperty, encode_seg,
)

__all__ += [
    "SegmentProperty", "encode_seg",
]

from .dicom import (
    LineMeasurement, encode_sr,
)

__all__ += [
    "LineMeasurement", "encode_sr",
]

from .device_access import (
    DeviceAccess,
)

__all__ += [
    "DeviceAccess",
]

from .dicom import (
    PixelLayout, PrivatePixelDecoder,
)

__all__ += [
    "PixelLayout", "PrivatePixelDecoder",
]

from .scan_project import (
    ScanMember, ScanProject, read_scan_project,
)

__all__ += [
    "ScanMember", "ScanProject", "read_scan_project",
]

from .device_packet import (
    SampleField, PacketLayout, DevicePacket, read_signal_packet,
)

__all__ += [
    "SampleField", "PacketLayout", "DevicePacket", "read_signal_packet",
]

from .instrument_results import (
    InstrumentValue, InstrumentResults, read_instrument_results,
)

__all__ += [
    "InstrumentValue", "InstrumentResults", "read_instrument_results",
]

from .acquisition import (
    AcquisitionInspection, inspect_acquisition,
)

__all__ += [
    "AcquisitionInspection", "inspect_acquisition",
]

from .reconstruction import (
    VoxelReference, ReconstructionReference, verify_reconstruction, read_reconstructed_volume,
)

__all__ += [
    "VoxelReference", "ReconstructionReference", "verify_reconstruction", "read_reconstructed_volume",
]
