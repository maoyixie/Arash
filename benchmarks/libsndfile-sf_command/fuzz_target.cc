#include <inttypes.h>
#include <sndfile.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <fuzzer/FuzzedDataProvider.h>
#include "sndfile_fuzz_header.h"

extern "C"
{
    int sf_command(SNDFILE *, int, void *, int);
    SNDFILE *sf_open_virtual(SF_VIRTUAL_IO *, int, SF_INFO *, void *);
    int sf_close(SNDFILE *sndfile);

    static sf_count_t sf_vio_get_filelen_impl(void *user_data) { return 0; }
    static sf_count_t sf_vio_seek_impl(sf_count_t offset, int whence, void *user_data) { return 0; }
    static sf_count_t sf_vio_read_impl(void *ptr, sf_count_t count, void *user_data) { return 0; }
    static sf_count_t sf_vio_write_impl(const void *ptr, sf_count_t count, void *user_data) { return count; }
    static sf_count_t sf_vio_tell_impl(void *user_data) { return 0; }

    static SF_VIRTUAL_IO sfvirtual_io = {
        sf_vio_get_filelen_impl,
        sf_vio_seek_impl,
        sf_vio_read_impl,
        sf_vio_write_impl,
        sf_vio_tell_impl};
}

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size <= sizeof(SF_INFO))
    {
        return 0;
    }

    FuzzedDataProvider fuzzed_data_provider(data, size);
    SF_INFO sf_info;
    memset(&sf_info, 0, sizeof(sf_info));

    sf_info.samplerate = fuzzed_data_provider.ConsumeIntegral<int>();
    sf_info.channels = fuzzed_data_provider.ConsumeIntegral<int>();
    sf_info.format = fuzzed_data_provider.ConsumeIntegral<int>();
    sf_info.sections = fuzzed_data_provider.ConsumeIntegral<int>();
    sf_info.seekable = fuzzed_data_provider.ConsumeBool();

    SNDFILE *sndfile =
        sf_open_virtual(&sfvirtual_io, SFM_WRITE, &sf_info, (void *)(data));
    if (sndfile == NULL)
    {
        return 0;
    }

    sf_command(sndfile, fuzzed_data_provider.ConsumeIntegral<int>(),
               (void *)fuzzed_data_provider.ConsumeRemainingBytes<uint8_t>().data(),
               fuzzed_data_provider.ConsumeIntegral<int>());

    sf_close(sndfile);
    return 0;
}
