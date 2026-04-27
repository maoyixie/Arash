#include "/src/libyaml/include/yaml.h"
#include "yaml_write_handler.h"
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef NDEBUG
#undef NDEBUG
#endif

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  if (size < 2)
    return 0;

  yaml_emitter_t emitter;

  if (!yaml_emitter_initialize(&emitter)) {
    return 1;
  }

  yaml_output_buffer_t out = {NULL, 0, 1000};
  yaml_emitter_set_output(&emitter, yaml_write_handler, &out);

  int width = *(int*)data;

  yaml_emitter_set_width(&emitter, width);

  free(out.buf);
  yaml_emitter_delete(&emitter);

  return 0;
}
