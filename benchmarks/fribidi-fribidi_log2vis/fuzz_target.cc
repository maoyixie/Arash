#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <fribidi.h>

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size <= 1)
    {
        return 0;
    }
    const FriBidiStrIndex str_len = size / 2;
    if (str_len == 0)
    {
        return 0;
    }
    FriBidiChar *str = (FriBidiChar *)malloc(str_len * sizeof(FriBidiChar));
    if (str == NULL)
    {
        return 0;
    }
    memcpy(str, data, str_len * sizeof(FriBidiChar));
    FriBidiParType par_type = FRIBIDI_PAR_ON;
    FriBidiChar *visual_str = (FriBidiChar *)calloc(str_len, sizeof(FriBidiChar));
    FriBidiStrIndex *positions_L_to_V =
        (FriBidiStrIndex *)calloc(str_len, sizeof(FriBidiStrIndex));
    FriBidiStrIndex *positions_V_to_L =
        (FriBidiStrIndex *)calloc(str_len, sizeof(FriBidiStrIndex));
    FriBidiLevel *embedding_levels = (FriBidiLevel *)calloc(str_len, sizeof(FriBidiLevel));
    if (visual_str == NULL || positions_L_to_V == NULL ||
        positions_V_to_L == NULL || embedding_levels == NULL)
    {
        free(str);
        free(visual_str);
        free(positions_L_to_V);
        free(positions_V_to_L);
        free(embedding_levels);
        return 0;
    }
    if (data != NULL && size > 0)
    {
        memcpy(str, data, str_len * sizeof(FriBidiChar));
    }
    FriBidiLevel level = fribidi_log2vis(str, str_len, &par_type, visual_str,
                                         positions_L_to_V, positions_V_to_L,
                                         embedding_levels);
    if ((0))
        assert(level);
    free(visual_str);
    free(positions_L_to_V);
    free(positions_V_to_L);
    free(embedding_levels);
    free(str);
    return 0;
}
