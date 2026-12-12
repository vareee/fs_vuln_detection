#define _GNU_SOURCE
#include <errno.h>
#include <linux/perf_event.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(void) {
 struct perf_event_attr a = {0};
 a.type = PERF_TYPE_SOFTWARE; a.size = sizeof(a); a.config = PERF_COUNT_SW_CPU_CLOCK;
 a.sample_period = 1000000; a.sample_type = PERF_SAMPLE_IP | PERF_SAMPLE_CALLCHAIN;
 a.disabled = 1; a.exclude_kernel = 1; a.exclude_hv = 1;
 int fd = (int)syscall(SYS_perf_event_open, &a, 0, -1, -1, 0);
 if (fd < 0) { printf("perf_event_open: errno=%d %s\n", errno, strerror(errno)); return 1; }
 puts("perf_event_open available"); close(fd); return 0;
}
