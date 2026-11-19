#include "polysurface/c_api.h"
#include <cstdio>
#include <cstdlib>
int main(int argc,char**argv){
  int32_t n = (int32_t)strtol(argv[1],0,10);
  std::printf("ps_lob_create(%d) ...\n", n); std::fflush(stdout);
  void* h = ps_lob_create(n);
  std::printf("returned %p\n", h); ps_lob_destroy(h); return 0;
}
