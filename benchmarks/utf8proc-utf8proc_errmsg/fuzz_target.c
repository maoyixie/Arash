#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include "/src/utf8proc/utf8proc.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  if (size < 1) {
    return 0;
  }

  if (size > (64 * 1024)) {
    return 0;
  }

  utf8proc_ssize_t errcode = *(utf8proc_ssize_t *)data % 6;
  if (size > sizeof(utf8proc_ssize_t)) {
     errcode = *(utf8proc_ssize_t *)data % (size / sizeof(utf8proc_ssize_t));
  }

  const char *errmsg = utf8proc_errmsg(errcode);
  if (errmsg) {
    size_t len = strlen(errmsg);
    if (len > 0) {
      char first_char = errmsg[0];
    }
  }

  return 0;
}
