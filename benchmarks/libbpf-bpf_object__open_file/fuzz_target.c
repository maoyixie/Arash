#include "libbpf.h"
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>

static int libbpf_print_fn(enum libbpf_print_level level, const char *format, va_list args) { return 0; }

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  char *filename = "/tmp/fuzzer-XXXXXX";
  int fd = mkstemp(filename);
  if (fd == -1) {
    return 0;
  }

  unsigned char elf_header[] = {
    0x7f, 0x45, 0x4c, 0x46, 0x02, 0x01, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x03, 0x00, 0x3e, 0x00, 0x01, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
  };

  write(fd, elf_header, sizeof(elf_header));

  size_t write_size = size < 4096 ? size : 4096;

  if (write_size > 0) {
      write(fd, data, write_size);
  }
  lseek(fd, 0, SEEK_SET);
  close(fd); 

  struct bpf_object *obj = NULL;

  libbpf_set_print(libbpf_print_fn);

  struct bpf_object_open_opts opts = {0};
  obj = bpf_object__open_file(filename, &opts);

  if (libbpf_get_error(obj)) {
    bpf_object__close(obj);
    unlink(filename);
    return 0;
  }

  bpf_object__close(obj);
  unlink(filename);

  return 0;
}
