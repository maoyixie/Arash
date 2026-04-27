#include "/src/sqlite3/bld/sqlite3.h"
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
  sqlite3 *db;
  if (sqlite3_open(":memory:", &db) != SQLITE_OK)
  {
    return 0;
  }

  sqlite3_stmt *stmt;
  const void *tail;
  int sqlite3_prepare16_v2(sqlite3 *, const void *, int, sqlite3_stmt **,
                           const void **);
  if (size > 0)
  {
    sqlite3_prepare16_v2(db, data, size - 1, &stmt, &tail);
  }

  sqlite3_finalize(stmt);
  sqlite3_close(db);
  return 0;
}
