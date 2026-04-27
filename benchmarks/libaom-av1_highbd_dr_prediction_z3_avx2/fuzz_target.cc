#include <fuzzer/FuzzedDataProvider.h>
#include <stddef.h>
#include <stdint.h>
#include <cassert>
#include <stdlib.h>
#include <algorithm>

#include "/work/build/config/av1_rtcd.h"

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    FuzzedDataProvider fuzzed_data_provider(data, size);
    if (fuzzed_data_provider.remaining_bytes() < 4)
    {
        return 0;
    }

    ptrdiff_t stride = fuzzed_data_provider.ConsumeIntegral<ptrdiff_t>();
    if (stride < 64 || stride > 2048)
    {
        return 0;
    }
    int bw = fuzzed_data_provider.ConsumeIntegralInRange(4, 64);
    int bh = fuzzed_data_provider.ConsumeIntegralInRange(4, 64);

    uint16_t *dst = reinterpret_cast<uint16_t *>(malloc(sizeof(uint16_t) * stride * bh));
    if (!dst)
    {
        return 0;
    }

    uint16_t above[64];
    uint16_t left[64];
    for (int i = 0; i < 64; ++i)
    {
        above[i] = fuzzed_data_provider.ConsumeIntegral<uint16_t>();
        left[i] = fuzzed_data_provider.ConsumeIntegral<uint16_t>();
    }

    int upsample_left = fuzzed_data_provider.ConsumeIntegral<int>();
    int dx = 1;
    int dy = fuzzed_data_provider.ConsumeIntegral<int>();
    if (dy <= 0)
    {
        free(dst);
        return 0;
    }
    int bd = fuzzed_data_provider.ConsumeIntegral<int>();

    bw = std::min(bw, static_cast<int>(stride));
    bh = std::min(bh, 64);

    av1_highbd_dr_prediction_z3_avx2(dst, stride, bw, bh, above, left, upsample_left, dx, dy, bd);

    free(dst);
    return 0;
}
