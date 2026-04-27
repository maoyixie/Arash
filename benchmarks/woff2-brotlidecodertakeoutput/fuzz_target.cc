#include <fuzzer/FuzzedDataProvider.h>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include "/src/woff2/brotli/c/include/brotli/decode.h"

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    FuzzedDataProvider stream(data, size);
    BrotliDecoderState *s = BrotliDecoderCreateInstance(0, 0, 0);
    if (!s)
    {
        return 0;
    }

    size_t available_in = size;
    const uint8_t *next_in = data;
    size_t available_out = stream.ConsumeIntegralInRange<size_t>(0, 1024);
    uint8_t *next_out = (uint8_t *)malloc(available_out);
    if (!next_out)
    {
        BrotliDecoderDestroyInstance(s);
        return 0;
    }

    BrotliDecoderResult result = BrotliDecoderDecompressStream(
        s, &available_in, &next_in, &available_out, &next_out, 0);
    size_t output_size = 1024;
    const uint8_t *output = BrotliDecoderTakeOutput(s, &output_size);
    if (output)
    {
        // Use the output
    }

    if (result == BROTLI_DECODER_RESULT_ERROR)
    {
        // Handle the error
    }

    free(next_out);
    BrotliDecoderDestroyInstance(s);
    return 0;
}
