#include "hiredis.h"
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  redisContext *redis_context = NULL;
  const char **argv = NULL;
  size_t *argvlen = NULL;
  int argc;
  size_t i;
  char *new_str;

  if (size < 1)
    return 0;

  struct timeval timeout = {1, 0};
  if (!(redis_context = redisConnectWithTimeout("127.0.0.1", 6379, timeout)))
    return 0;

  argc = (int)(data[0]);

  if (argc <= 0) {
    redisFree(redis_context);
    return 0;
  }

  if (size < (size_t)(argc) + 1) {
    redisFree(redis_context);
    return 0;
  }

  argv = malloc(sizeof(char *) * argc);
  if (argv == NULL) {
    redisFree(redis_context);
    return 0;
  }

  argvlen = malloc(sizeof(size_t) * argc);
  if (argvlen == NULL) {
    free(argv);
    redisFree(redis_context);
    return 0;
  }

  for (i = 0; i < (size_t)argc; i++) {
    size_t arg_size = data[i + 1];
    if (arg_size > size - (argc + 1))
      arg_size = size - (argc + 1);
    new_str = malloc(arg_size + 1);
    if (new_str == NULL) {
      for (size_t j = 0; j < i; ++j) {
        free((void *)argv[j]);
      }
      free(argv);
      free(argvlen);
      redisFree(redis_context);
      return 0;
    }
    memcpy(new_str, data + argc + 1 + i, arg_size);
    new_str[arg_size] = '\0';
    argv[i] = new_str;
    argvlen[i] = arg_size;
  }

  redisCommandArgv(redis_context, argc, argv, argvlen);

  for (i = 0; i < (size_t)argc; i++)
    free((void *)argv[i]);
  free(argv);
  free(argvlen);
  redisFree(redis_context);
  return 0;
}
