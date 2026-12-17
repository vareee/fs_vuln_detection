#define _GNU_SOURCE
#include <errno.h>
#include <inttypes.h>
#include <link.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>

// collect only the interrupted instruction of the calling thread in inspection_time
#if !defined(__x86_64__) || !defined(__linux__) || !defined(__GLIBC__)
#error "requires Linux x86-64 glibc"
#endif
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "lock-free signal counters required");
enum { LIMIT = 131072 };
struct sample { uintptr_t pc; unsigned clock_count, overruns; };
struct stamp { int64_t mono_ns, cpu_ns; uintptr_t caller; };
static struct sample samples[LIMIT];
static struct stamp stamps[LIMIT];
static atomic_uint enabled, ticks, clocks;
static uintptr_t base, low, high;
static pid_t owner;
static timer_t timer;
static const char *output;

static int64_t ns(struct timespec value) {
    return (int64_t)value.tv_sec * 1000000000 + value.tv_nsec;
}

static int image(struct dl_phdr_info *info, size_t len, void *unused) {
    (void)len;
    (void)unused;
    base = info->dlpi_addr;
    for (size_t i = 0; i < info->dlpi_phnum; ++i) {
        const ElfW(Phdr) *h = &info->dlpi_phdr[i];
        if (h->p_type == PT_LOAD && (h->p_flags & PF_X)) {
            if (high) _exit(91);
            low = base + h->p_vaddr;
            high = low + h->p_memsz;
        }
    }
    return 1;
}

static uintptr_t address(uintptr_t pc) {
    return pc >= low && pc < high ? pc - base : 0;
}

static void tick(int sig, siginfo_t *info, void *context) {
    (void)sig;
    int saved = errno;
    if (atomic_load_explicit(&enabled, memory_order_relaxed)) {
        if (info->si_code != SI_TIMER || info->si_value.sival_ptr != &timer) _exit(92);
        unsigned i = atomic_fetch_add_explicit(&ticks, 1, memory_order_relaxed);
        if (i >= LIMIT) _exit(93);
        ucontext_t *u = context;
        samples[i].pc = address((uintptr_t)u->uc_mcontext.gregs[REG_RIP]);
        samples[i].clock_count = atomic_load_explicit(&clocks, memory_order_relaxed);
        samples[i].overruns = info->si_overrun > 0 ? (unsigned)info->si_overrun : 0;
    }
    errno = saved;
}

// keep all monotonic timestamps and match each duration to the benchmark JSON offline
int clock_gettime(clockid_t clock, struct timespec *out) {
    int rc = (int)syscall(SYS_clock_gettime, clock, out);
    if (rc || clock != CLOCK_MONOTONIC || !atomic_load_explicit(&enabled, memory_order_relaxed))
        return rc;
    int saved = errno;
    if ((pid_t)syscall(SYS_gettid) != owner) _exit(94);
    unsigned i = atomic_load_explicit(&clocks, memory_order_relaxed);
    if (i >= LIMIT) _exit(95);
    struct timespec cpu;
    if (syscall(SYS_clock_gettime, CLOCK_THREAD_CPUTIME_ID, &cpu)) _exit(96);
    stamps[i].mono_ns = ns(*out);
    stamps[i].cpu_ns = ns(cpu);
    stamps[i].caller = address((uintptr_t)__builtin_return_address(0));
    atomic_store_explicit(&clocks, i + 1, memory_order_relaxed);
    errno = saved;
    return rc;
}

__attribute__((constructor)) static void start_collector(void) {
    const char *target = getenv("P3_PC_TARGET");
    output = getenv("P3_PC_LOG");
    const char *period = getenv("P3_PC_PERIOD_US");
    char exe[4096];
    ssize_t len = readlink("/proc/self/exe", exe, sizeof exe - 1);
    if (len < 1 || !target || !output || !period) _exit(80);
    exe[len] = 0;
    if (strcmp(target, exe) || strcmp(strrchr(exe, '/') + 1, "inspection_time")) _exit(81);
    long us = strtol(period, NULL, 10);
    if (us < 1000 || us > 50000) _exit(82);
    dl_iterate_phdr(image, NULL);
    if (!high) _exit(83);
    owner = (pid_t)syscall(SYS_gettid);
    struct sigaction previous, action = {0};
    if (sigaction(SIGPROF, NULL, &previous) || previous.sa_handler != SIG_DFL) _exit(84);
    action.sa_sigaction = tick;
    action.sa_flags = SA_SIGINFO | SA_RESTART;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGPROF, &action, NULL)) _exit(85);
    struct sigevent event = { .sigev_notify = SIGEV_THREAD_ID, .sigev_signo = SIGPROF };
    event._sigev_un._tid = owner;
    event.sigev_value.sival_ptr = &timer;
    if (timer_create(CLOCK_THREAD_CPUTIME_ID, &event, &timer)) _exit(86);
    struct itimerspec spec = {{0, us * 1000}, {0, us * 431}};
    atomic_store(&enabled, 1);
    if (timer_settime(timer, 0, &spec, NULL)) _exit(87);
}

__attribute__((destructor)) static void finish_collector(void) {
    atomic_store(&enabled, 0);
    if (timer_delete(timer)) _exit(88);
    FILE *f = fopen(output, "wx");
    if (!f) _exit(89);
    for (unsigned i = 0; i < atomic_load(&clocks); ++i)
        fprintf(f, "clock %u %" PRId64 " %" PRId64 " %" PRIxPTR "\n", i,
                stamps[i].mono_ns, stamps[i].cpu_ns, stamps[i].caller);
    for (unsigned i = 0; i < atomic_load(&ticks); ++i)
        fprintf(f, "sample %u %u %" PRIxPTR "\n", samples[i].clock_count,
                samples[i].overruns, samples[i].pc);
    if (ferror(f) || fclose(f)) _exit(90);
}
