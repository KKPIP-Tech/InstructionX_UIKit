// 仅验证测试脚本生成的无压缩 SEG。标签图只核对字节布局，不宣称语义复读。
#include "dcmtk/config/osconfig.h"
#include "dcmtk/dcmseg/segdoc.h"
#include "dcmtk/dcmdata/dctk.h"

#include <cstdint>
#include <iostream>
#include <memory>

int main(int argc, char* argv[]) {
    if (argc != 2) return 1;
    DcmFileFormat file;
    if (file.loadFile(argv[1]).bad()) return 2;

    DcmDataset* data = file.getDataset();
    OFString kind;
    if (data->findAndGetOFString(DCM_SegmentationType, kind).bad()) return 3;
    Uint16 width, height, bits;
    Sint32 frames;
    if (data->findAndGetUint16(DCM_Columns, width).bad() ||
        data->findAndGetUint16(DCM_Rows, height).bad() ||
        data->findAndGetUint16(DCM_BitsAllocated, bits).bad() ||
        data->findAndGetSint32(DCM_NumberOfFrames, frames).bad() ||
        !width || !height || frames < 1) return 4;

    const std::uint64_t pixels = std::uint64_t(width) * height;
    const auto total = pixels * frames;
    if (total > (1U << 24)) return 5;
    if (kind == "LABELMAP") {
        const Uint16* words = nullptr;
        const Uint8* bytes = nullptr;
        unsigned long count = 0;
        if (bits == 16) {
            if (data->findAndGetUint16Array(DCM_PixelData, words, &count).bad() || !words) return 6;
        } else if (bits == 8) {
            if (data->findAndGetUint8Array(DCM_PixelData, bytes, &count).bad() || !bytes) return 6;
        } else {
            return 7;
        }
        if (count != total + (bits == 8 && total % 2)) return 8;
        for (unsigned long i = 0; i < total; ++i)
            std::cout << (bits == 16 ? words[i] : int(bytes[i])) << " ";
        return 0;
    }

    if (!((kind == "BINARY" && bits == 1) || (kind == "FRACTIONAL" && bits == 8))) return 9;
    DcmSegmentation* seg = nullptr;
    auto status = DcmSegmentation::loadDataset(*data, seg);
    std::unique_ptr<DcmSegmentation> guard(seg);
    if (status.bad() || !seg) {
        std::cerr << status.text();
        return 10;
    }
    if (seg->getNumberOfFrames() != size_t(frames) || !seg->getNumberOfSegments()) return 11;
    for (Sint32 k = 0; k < frames; ++k) {
        const DcmIODTypes::Frame* frame = seg->getFrame(k);
        if (!frame || !frame->pixData || frame->length < (pixels * bits + 7) / 8) return 12;
        for (unsigned j = 0; j < pixels; ++j) {
            const unsigned value = bits == 1 ? (frame->pixData[j / 8] >> (j % 8)) & 1 : frame->pixData[j];
            std::cout << value << " ";
        }
    }
    return 0;
}
