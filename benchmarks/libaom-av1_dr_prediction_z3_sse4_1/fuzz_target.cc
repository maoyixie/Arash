#include "/work/build/config/av1_rtcd.h"
#include <fuzzer/FuzzedDataProvider.h>
#include <stddef.h>
#include <stdint.h>
#include <cassert>
#include <climits>
#include <algorithm>
#include <vector>

void av1_dr_prediction_z3_sse4_1(uint8_t *, ptrdiff_t, int, int, const uint8_t *, const uint8_t *, int, int, int);

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    FuzzedDataProvider stream(data, size);
    ptrdiff_t stride = stream.ConsumeIntegralInRange<ptrdiff_t>(1, INT_MAX);
    int bw = stream.ConsumeIntegralInRange(4, 64);
    int bh = stream.ConsumeIntegralInRange(4, 64);
    int upsample_left = stream.ConsumeIntegral<int>();
    int dx = 1;
    int dy = stream.ConsumeIntegralInRange(1, INT_MAX);
    const size_t above_size = bw * stride;
    const size_t left_size = bh;
    const size_t dst_size = bh * stride;
    if (stream.remaining_bytes() < above_size + left_size + dst_size)
    {
        return 0;
    }
    std::vector<uint8_t> above_vec(above_size);
    stream.ConsumeData(above_vec.data(), above_size);
    uint8_t *above = above_vec.data();
    std::vector<uint8_t> left_vec(left_size);
    stream.ConsumeData(left_vec.data(), left_size);
    uint8_t *left = left_vec.data();
    std::vector<uint8_t> dst_vec(dst_size);
    stream.ConsumeData(dst_vec.data(), dst_size);
    uint8_t *dst = dst_vec.data();

    dx = std::min(dx, bw - 1);
    dx = std::max(dx, 1);

    stride = std::max(stride, (ptrdiff_t)bw);

    dy = std::min(dy, bh - 1);
    dy = std::max(dy, 1);

    av1_dr_prediction_z3_sse4_1(dst, stride, bw, bh, above, left, upsample_left,
                                dx, dy);
    return 0;
}
