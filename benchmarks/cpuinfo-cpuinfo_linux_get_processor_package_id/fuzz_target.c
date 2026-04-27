#include <stdint.h>
#include <stdio.h>
#include "/src/cpuinfo/src/linux/api.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  if (size == 0) {
    return 0;
  }

  uint32_t processor = *(uint32_t *)data % 256;
  uint32_t package_id;
  cpuinfo_linux_get_processor_package_id(processor, &package_id);

  return 0;
}
