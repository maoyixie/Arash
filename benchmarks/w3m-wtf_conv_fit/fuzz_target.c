#include "wc.h"
#include "wtf.h"
#include <gc.h>
#include <stdint.h>
#include <stdlib.h>

static void *die_oom(size_t bytes)
{
    fprintf(stderr, "Out of memory: %lu bytes unavailable!\n", (unsigned long)bytes);
    exit(1);
}

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    static int init_done = 0;

    if (!init_done)
    {
        setenv("GC_LARGE_ALLOC_WARN_INTERVAL", "30000", 1);
        GC_INIT();
#if (GC_VERSION_MAJOR > 7) || ((GC_VERSION_MAJOR == 7) && (GC_VERSION_MINOR >= 2))
        GC_set_oom_fn(die_oom);
#else
        GC_oom_fn = die_oom;
#endif
#ifdef USE_M17N
#ifdef USE_UNICODE
        wtf_init(WC_CES_UTF_8, WC_CES_UTF_8);
#else
        wtf_init(WC_CES_EUC_JP, WC_CES_EUC_JP);
#endif
#endif
        init_done = 1;
    }
    if (size > 0)
    {
        char *s = (char *)malloc(size + 1);
        memcpy(s, data, size);
        s[size] = '\0';
        char *ret = wtf_conv_fit(s, WC_CES_UTF_8);
        if (ret != s)
            free(ret);
        free(s);
    }

    return 0;
}
