# -*- coding: utf-8 -*-
"""只读受控的 DICOM 元素、波形、图像和目录接口。"""

from .dataset import Dataset, Element, read_dicom, is_dicom
from .waveform import read_dicom_waveform

__all__ = ["Dataset", "Element", "read_dicom", "is_dicom", "read_dicom_waveform"]

from .images import (
    frame_geometry, read_dicom_frame, DicomSeries, DicomIndex, dicom_index,
)

__all__ += [
    "frame_geometry", "read_dicom_frame", "DicomSeries", "DicomIndex", "dicom_index",
]

from .enhanced import (
    EnhancedSeries, enhanced_series,
)

__all__ += [
    "EnhancedSeries", "enhanced_series",
]

from .cine import (
    cine_points,
)

__all__ += [
    "cine_points",
]

from .cbct import (
    read_cbct,
)

__all__ += [
    "read_cbct",
]

from .seg import (
    read_seg, SegDocument, SegFrame,
)

__all__ += [
    "read_seg", "SegDocument", "SegFrame",
]

from .report import (
    read_sr,
)

__all__ += [
    "read_sr",
]

from .presentation import (
    DisplayGraphic, PresentationState, read_gsps,
)

__all__ += [
    "DisplayGraphic", "PresentationState", "read_gsps",
]

from .projection import (
    Projection, projection_info, read_projection,
)

__all__ += [
    "Projection", "projection_info", "read_projection",
]

from .manufacturing import (
    EncapsulatedModel, read_encapsulated_model,
)

__all__ += [
    "EncapsulatedModel", "read_encapsulated_model",
]

from .registration import (
    RigidRegistration, read_rigid_registration,
)

__all__ += [
    "RigidRegistration", "read_rigid_registration",
]

from .video import (
    open_dicom_video,
)

__all__ += [
    "open_dicom_video",
]

from ._output import (
    DicomOutput, DicomExport,
)

__all__ += [
    "DicomOutput", "DicomExport",
]

from .gsps_output import (
    encode_gsps,
)

__all__ += [
    "encode_gsps",
]

from .seg_output import (
    SegmentProperty, encode_seg,
)

__all__ += [
    "SegmentProperty", "encode_seg",
]

from .sr_output import (
    LineMeasurement, encode_sr,
)

__all__ += [
    "LineMeasurement", "encode_sr",
]

from .private_decoder import (
    PixelLayout, PrivatePixelDecoder,
)

__all__ += [
    "PixelLayout", "PrivatePixelDecoder",
]
