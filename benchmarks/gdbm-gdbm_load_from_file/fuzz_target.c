#include <stdio.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <stdint.h>
#include <time.h>
#include <gdbmtool.h>

static char dbname[] = "a.db";


int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  int fd;
  GDBM_FILE db = NULL;
  FILE *fp;

  fd = syscall(SYS_memfd_create, dbname, 0);
  if (fd == -1) {
    perror("memfd_create");
    exit(1);
  }

  if (write(fd, data, size) < size) {
    close(fd);
    perror("write");
    exit(1);
  }

  if (lseek(fd, 0, SEEK_SET) != 0) {
    close(fd);
    perror("write");
    exit(1);
  }

  fp = fdopen(fd, "r");
  if (!fp) {
    close(fd);
    perror("fdopen");
    exit(1);
  }

  gdbm_load_from_file(&db, fp, 0, 0, NULL);

  fclose(fp);
  close(fd);

  return 0;
}
