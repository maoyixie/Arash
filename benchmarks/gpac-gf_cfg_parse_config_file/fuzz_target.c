#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "/src/gpac/src/utils/configfile.c"
#include "gpac/list.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  GF_Config *cfg = NULL;
  char *tmp = NULL;
  char *fileName = NULL;

  if (size <= 1) {
    return 0;
  }

  tmp = (char*)malloc(size + 1);
  fileName = (char*)malloc(size + 1);
  if (!tmp || !fileName) {
    free(tmp);
    free(fileName);
    return 0;
  }

  memcpy(tmp, data, size);
  tmp[size] = '\0';

  char *slash = strrchr(tmp, '/');
  if (slash) {
    slash[0] = '\0';

    strcpy(fileName, slash + 1);
  } else {
    strcpy(fileName, tmp);
    tmp[0] = '\0';
  }

  cfg = gf_cfg_new(tmp, fileName);
  if (!cfg) {
    free(tmp);
    free(fileName);
    return 0;
  }
  
  gf_cfg_parse_config_file(cfg, tmp, fileName);

  gf_cfg_del(cfg);
  free(tmp);
  free(fileName);
  return 0;
}
