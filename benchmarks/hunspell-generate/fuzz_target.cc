#include <fstream>
#include <hunspell/hunspell.hxx>
#include <sstream>

extern "C" int LLVMFuzzerTestOneInput(const char *data, size_t size)
{
    if (size < 2)
        return 0;
    int wordlen = data[0];
    ++data;
    --size;
    if (wordlen > size)
        return 0;

    std::string word(data, wordlen);
    data += wordlen;
    size -= wordlen;

    int patternlen = data[0];
    ++data;
    --size;
    if (patternlen > size)
        return 0;

    std::string pattern(data, patternlen);
    data += patternlen;
    size -= patternlen;

    size_t affsize = size / 2;
    std::ofstream aff("/tmp/test.aff", std::ios_base::out | std::ios_base::trunc | std::ios_base::binary);
    aff.write(data, affsize);
    aff.close();

    size_t dicsize = size - affsize;
    std::ofstream dic("/tmp/test.dic", std::ios_base::out | std::ios_base::trunc | std::ios_base::binary);
    dic.write(data + affsize, dicsize);
    dic.close();

    Hunspell dict("/tmp/test.aff", "/tmp/test.dic");

    char ***ws = 0;
    dict.generate(ws, word.c_str(), pattern.c_str());

    return 0;
}
