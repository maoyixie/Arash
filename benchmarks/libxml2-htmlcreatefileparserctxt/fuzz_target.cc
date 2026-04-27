#include <libxml/HTMLparser.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    const char *filename;
    const char *encoding;

    size_t filename_len = (size > 0) ? (size / 2) : 0;
    size_t encoding_len = size - filename_len;

    if (filename_len > 0)
    {
        filename = (const char *)malloc(filename_len + 1);
        if (filename == NULL)
        {
            return 0;
        }
        memcpy((char *)filename, data, filename_len);
        ((char *)filename)[filename_len] = '\0';
    }
    else
    {
        filename = "test.html";
    }

    if (encoding_len > 0)
    {
        encoding = (const char *)malloc(encoding_len + 1);
        if (encoding == NULL)
        {
            free((char *)filename);
            return 0;
        }
        memcpy((char *)encoding, data + filename_len, encoding_len);
        ((char *)encoding)[encoding_len] = '\0';
    }
    else
    {
        encoding = "UTF-8";
    }

    htmlParserCtxtPtr ctxt = htmlCreateFileParserCtxt(filename, encoding);

    if (ctxt)
    {
        htmlParseDocument(ctxt);
        xmlFreeParserCtxt(ctxt);
    }

    free((char *)encoding);

    return 0;
}
