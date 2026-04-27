#include <assert.h>
#include <config.h>
#include <fcntl.h>
#include <internal.h>
#include <liblouis.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define LANGUAGE "en"

static int initialized = 0;

#define BOLDRED(x) "\x1b[31m\x1b[1m" x "\x1b[0m"

static const char *table_default;

static void __attribute__((destructor)) free_ressources(void) { lou_free(); }

void avoid_log(logLevels level, const char *msg)
{
    (void)level;
    (void)msg;
}

extern "C" int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    int inputLen = 0;
    int outputLen = 0;
    static int counter = 0;
    if (!initialized)
    {
        lou_registerLogCallback(avoid_log);
        initialized = 1;
    }

    if (size < 512 + 16)
    {
        return 0;
    }

    char new_file[256];
    sprintf(new_file, "/tmp/libfuzzer-%d.ctb", counter);
    counter++;

    FILE *fp = fopen(new_file, "wb");
    if (!fp)
    {
        return 0;
    }
    fwrite(data, 512, 1, fp);
    fclose(fp);

    data += 512;
    size -= 512;

    if (lou_checkTable(new_file) == 0)
    {
        lou_free();
        unlink(new_file);
        return 0;
    }
    char *mutable_data = NULL;
    table_default = new_file;

    mutable_data = strndup((char *)data, 16);
    if (!mutable_data)
    {
        perror("malloc");
        exit(1);
    }
    data += 16;
    size -= 16;

    widechar *inputText = (widechar *)malloc((16 * 16 + 1) * sizeof(widechar));
    int len = (int)_lou_extParseChars(mutable_data, inputText);
    free(mutable_data);
    if (len <= 0)
    {
        free(inputText);
        unlink(new_file);
        lou_free();
        return -1;
    }

    assert(len <= (16 * 16));
    inputLen = len;
    outputLen = len * 16;
    widechar *outputText = (widechar *)malloc((outputLen + 1) * sizeof(widechar));
    formtype typeform = {0};
    char spacing[16] = {0};
    int outputPos = 0;
    int inputPos[16] = {0};
    int cursorPos = 0;
    char inputHyphens[16] = {0};
    char outputHyphens[16] = {0};

    lou_translatePrehyphenated(table_default, inputText, &inputLen, outputText, &outputLen, &typeform, spacing, &outputPos,
                               inputPos, &cursorPos, inputHyphens, outputHyphens, 0);

    free(inputText);
    free(outputText);

    lou_free();
    unlink(new_file);

    return 0;
}
