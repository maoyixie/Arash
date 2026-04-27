#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "/src/dbus-broker/src/util/log.h"
#include <stdio.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  Log log = {};
  const char *format = (const char *)data;
  char dummy_format[] = "dummy";
  va_list args;
  char buffer[1024];

  if (size == 0) {
    return 0;
  }

  if (format == NULL || memchr(format, '\0', size) == NULL) {
    format = dummy_format;
  } else {
    char* format_copy = (char*)malloc(size + 1);
    if (format_copy == NULL) {
        return 0;
    }
    memcpy(format_copy, format, size);
    format_copy[size] = '\0';
    format = format_copy;
  }

  vsnprintf(buffer, sizeof(buffer), format, args);
  log_appendf(&log, "%s", buffer);

  if (format != dummy_format) {
      free((void*)format);
  }

  return 0;
}
