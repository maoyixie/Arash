#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>
#include "buffer.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  if (size < 4) {
    return 0;
  }

  size_t src_len = *(size_t *)data;
  data += sizeof(size_t);
  size -= sizeof(size_t);
  src_len = src_len > size ? size : src_len;

  char *src = malloc(src_len);
  if (!src) {
      return 0;
  }
  memcpy(src, data, src_len);

  data += src_len;
  size -= src_len;
  if (size < 4) {
      free(src);
      return 0;
  }

  size_t path_info_len = *(size_t *)data;
  data += sizeof(size_t);
  size -= sizeof(size_t);
  path_info_len = path_info_len > size ? size : path_info_len;

  char *path_info = malloc(path_info_len);
    if (!path_info) {
        free(src);
        return 0;
    }
  memcpy(path_info, data, path_info_len);

  buffer *b = buffer_init();
  if (b && src && path_info) {
        buffer_copy_path_len2(b, src, src_len, path_info, path_info_len);
  }

  buffer_free(b);
  free(src);
  free(path_info);
  return 0;
}
