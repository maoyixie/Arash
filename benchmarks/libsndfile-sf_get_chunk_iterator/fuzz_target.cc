#include <iostream>
#include <fuzzer/FuzzedDataProvider.h>
#include <algorithm>
#include <vector>
#include <cstring>

extern "C"
{
#include <sndfile.h>
    SF_CHUNK_ITERATOR *sf_get_chunk_iterator(SNDFILE *, const SF_CHUNK_INFO *);
}

struct VIO_DATA
{
    uint8_t *data;
    size_t size;
    size_t current;
};

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    FuzzedDataProvider fuzzed_data(data, size);

    if (size <= sizeof(SF_INFO) + sizeof(SF_CHUNK_INFO))
    {
        return 0;
    }

    SF_INFO sfinfo;
    if (fuzzed_data.remaining_bytes() < sizeof(SF_INFO))
    {
        return 0;
    }
    fuzzed_data.ConsumeData(&sfinfo, sizeof(SF_INFO));

    SF_CHUNK_INFO chunk_info;
    if (fuzzed_data.remaining_bytes() < sizeof(SF_CHUNK_INFO))
    {
        return 0;
    }
    fuzzed_data.ConsumeData(&chunk_info, sizeof(SF_CHUNK_INFO));

    SNDFILE *sndfile = NULL;

    std::vector<uint8_t> dummy_buffer = fuzzed_data.ConsumeRemainingBytes<uint8_t>();
    if (dummy_buffer.empty())
    {
        return 0;
    }

    SF_VIRTUAL_IO vio;
    memset(&vio, 0, sizeof(vio));

    VIO_DATA vio_data;
    vio_data.data = dummy_buffer.data();
    vio_data.size = dummy_buffer.size();
    vio_data.current = 0;

    vio.get_filelen = [](void *user_data) -> sf_count_t
    {
        VIO_DATA *v = (VIO_DATA *)user_data;
        return v->size;
    };

    vio.seek = [](sf_count_t offset, int whence, void *user_data) -> sf_count_t
    {
        VIO_DATA *v = (VIO_DATA *)user_data;
        switch (whence)
        {
        case SEEK_SET:
            v->current = offset;
            break;
        case SEEK_CUR:
            v->current += offset;
            break;
        case SEEK_END:
            v->current = v->size + offset;
            break;
        }
        return v->current;
    };

    vio.read = [](void *ptr, sf_count_t count, void *user_data) -> sf_count_t
    {
        VIO_DATA *v = (VIO_DATA *)user_data;
        sf_count_t bytes_to_copy = std::min((sf_count_t)(v->size - v->current), count);
        memcpy(ptr, v->data + v->current, bytes_to_copy);
        v->current += bytes_to_copy;
        return bytes_to_copy;
    };

    vio.write = [](const void *, sf_count_t, void *) -> sf_count_t
    { return 0; };
    vio.tell = [](void *user_data) -> sf_count_t
    { return ((VIO_DATA *)user_data)->current; };

    sndfile = sf_open_virtual(&vio, SFM_READ, &sfinfo, &vio_data);

    if (sndfile != NULL)
    {
        SF_CHUNK_ITERATOR *it = sf_get_chunk_iterator(sndfile, &chunk_info);
        sf_close(sndfile);
    }

    return 0;
}
