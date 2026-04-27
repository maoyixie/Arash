#include "/src/gpac/include/gpac/tools.h"
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

GF_Err gf_dir_cleanup(const char *);

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size < 10) {
        return 0;
    }

    size_t dir_size = size * 2;
    char *dir = (char *)malloc(dir_size); 
    if (!dir) {
        return 0;
    }

    memcpy(dir, data, size);
    dir[dir_size - 1] = '\0';
    gf_dir_cleanup(dir);

    free(dir);
    return 0;
}
