#include "/src/pjsip/pjmedia/include/pjmedia/rtcp_fb.h"
#include <stddef.h>
#include <stdint.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  if (size < sizeof(pjmedia_rtcp_fb_common) + 1) {
    return 0;
  }

  pjmedia_rtcp_fb_rpsi rpsi;
  pjmedia_rtcp_fb_parse_rpsi(data, size, &rpsi);
  return 0;
}
