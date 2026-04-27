#include "/src/pjsip/pjmedia/include/pjmedia/rtcp_fb.h"
#include <stdio.h>
#include <stddef.h>
#include <stdint.h>

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {
  if (size <= offsetof(pjmedia_rtcp_fb_common, ssrc_src) + sizeof(pj_uint32_t)) {
    return 0;
  }

  const size_t kMaxSliCount = 10;
  pjmedia_rtcp_fb_sli sli[kMaxSliCount];
  unsigned int sli_cnt = kMaxSliCount;
  pjmedia_rtcp_fb_parse_sli(data, size, &sli_cnt, sli);

  return 0;
}
