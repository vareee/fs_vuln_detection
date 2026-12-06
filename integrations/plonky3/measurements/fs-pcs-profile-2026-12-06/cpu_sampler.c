#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>

#if !defined(__linux__) || !defined(__x86_64__) || !defined(__GLIBC__)
#error "cpu sampler requires Linux GNU x86_64"
#endif
#if ATOMIC_INT_LOCK_FREE != 2
#error "cpu sampler requires lock-free int atomics"
#endif

/* diagnostic sampling only; elapsed times include sampler overhead */
enum { FRAME_LIMIT = 64, SAMPLE_LIMIT = 65536, WINDOW_LIMIT = 4096 };
enum { STOP_END, STOP_BOUNDS, STOP_ORDER, STOP_DEPTH, STOP_STACK };
struct sample {
    uintptr_t frames[FRAME_LIMIT];
    unsigned int depth;
    unsigned int window;
    unsigned int stop;
};
struct window {
    unsigned int begin;
    unsigned int end;
    uint64_t cpu_ns;
};
static struct sample *samples;
static struct window windows[WINDOW_LIMIT];
static unsigned int capacity = SAMPLE_LIMIT;
static unsigned int window_count;
static unsigned int current_window;
static atomic_uint sample_count;
static atomic_int active;
static atomic_int foreign_signal;
static atomic_int unexpected_signal;
static atomic_int overflow;
static unsigned int pending_discarded;
static int unclosed_window;
static int initialized;
static pid_t owner_tid;
static uintptr_t stack_low;
static uintptr_t stack_high;
static sigset_t prof_set;
static struct sigaction old_action;
static FILE *output;
static const char *output_path;
static struct timespec window_start;

static void fail(const char *message) {
    fprintf(stderr, "cpu_sampler: %s\n", message);
    _exit(97);
}

static pid_t current_tid(void) {
    /* avoid a lazy libc symbol resolution from the signal handler */
    long result;
    __asm__ volatile("syscall" : "=a"(result) : "a"((long)SYS_gettid)
                     : "rcx", "r11", "memory");
    return (pid_t)result;
}

static void check_owner(void) {
    if (current_tid() != owner_tid) fail("collector control called by a foreign thread");
}

static void check_single_thread(void) {
    DIR *directory = opendir("/proc/self/task");
    if (!directory) fail("cannot inspect process threads");
    unsigned int count = 0;
    struct dirent *entry;
    errno = 0;
    while ((entry = readdir(directory))) {
        if (entry->d_name[0] >= '0' && entry->d_name[0] <= '9') ++count;
    }
    int read_error = errno;
    if (closedir(directory) || read_error) fail("cannot enumerate process threads");
    if (count != 1) fail("sampling requires exactly one process thread");
}

static void block_prof(sigset_t *previous) {
    if (pthread_sigmask(SIG_BLOCK, &prof_set, previous)) fail("cannot block SIGPROF");
}

static void restore_mask(const sigset_t *previous) {
    if (pthread_sigmask(SIG_SETMASK, previous, NULL)) fail("cannot restore signal mask");
}

static uint64_t clock_delta(const struct timespec *start, const struct timespec *end) {
    int64_t seconds = (int64_t)end->tv_sec - (int64_t)start->tv_sec;
    int64_t nanos = seconds * INT64_C(1000000000) + end->tv_nsec - start->tv_nsec;
    if (nanos < 0) fail("owner CPU clock went backwards");
    return (uint64_t)nanos;
}

static void sample_handler(int signo, siginfo_t *info, void *context) {
    int saved_errno = errno;
    if (current_tid() != owner_tid) {
        atomic_store_explicit(&foreign_signal, 1, memory_order_relaxed);
        errno = saved_errno;
        return;
    }
    if (signo != SIGPROF || info->si_code != SI_KERNEL ||
        !atomic_load_explicit(&active, memory_order_relaxed)) {
        atomic_store_explicit(&unexpected_signal, 1, memory_order_relaxed);
        errno = saved_errno;
        return;
    }
    unsigned int index = atomic_load_explicit(&sample_count, memory_order_relaxed);
    if (index >= capacity) {
        atomic_store_explicit(&overflow, 1, memory_order_relaxed);
        errno = saved_errno;
        return;
    }
    ucontext_t *machine = context;
    uintptr_t sp = (uintptr_t)machine->uc_mcontext.gregs[REG_RSP];
    uintptr_t fp = (uintptr_t)machine->uc_mcontext.gregs[REG_RBP];
    struct sample *sample = &samples[index];
    sample->frames[0] = (uintptr_t)machine->uc_mcontext.gregs[REG_RIP];
    sample->depth = 1;
    sample->window = current_window;
    sample->stop = STOP_END;
    if (sp < stack_low || sp >= stack_high) {
        sample->stop = STOP_STACK;
    } else {
        while (fp != 0) {
            if (sample->depth == FRAME_LIMIT) {
                sample->stop = STOP_DEPTH;
                break;
            }
            if (fp < sp || fp < stack_low || fp > stack_high - 2 * sizeof(uintptr_t) ||
                fp % _Alignof(uintptr_t) != 0) {
                sample->stop = STOP_BOUNDS;
                break;
            }
            const volatile uintptr_t *frame = (const volatile uintptr_t *)fp;
            uintptr_t next = frame[0];
            uintptr_t return_pc = frame[1];
            if (return_pc == 0) break;
            sample->frames[sample->depth++] = return_pc;
            if (next != 0 && next <= fp) {
                sample->stop = STOP_ORDER;
                break;
            }
            fp = next;
        }
    }
    atomic_store_explicit(&sample_count, index + 1, memory_order_relaxed);
    errno = saved_errno;
}

static void check_ownership(int running) {
    struct sigaction action;
    if (sigaction(SIGPROF, NULL, &action)) fail("cannot inspect sampler signal ownership");
    if (!(action.sa_flags & SA_SIGINFO) || action.sa_sigaction != sample_handler)
        fail("SIGPROF handler changed during sampling");
    struct itimerval timer;
    if (getitimer(ITIMER_PROF, &timer)) fail("cannot inspect sampler timer ownership");
    if (running) {
        if (timer.it_interval.tv_sec != 0 || timer.it_interval.tv_usec != 1000)
            fail("ITIMER_PROF interval changed during sampling");
    } else if (timer.it_value.tv_sec || timer.it_value.tv_usec ||
               timer.it_interval.tv_sec || timer.it_interval.tv_usec) {
        fail("ITIMER_PROF started outside a sampling window");
    }
}

static void dump_maps(const char *suffix) {
    size_t length = strlen(output_path) + strlen(suffix) + 1;
    char *path = malloc(length);
    if (!path) fail("cannot allocate maps path");
    snprintf(path, length, "%s%s", output_path, suffix);
    int target = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    free(path);
    if (target < 0) fail("cannot create maps file (already exists or unavailable)");
    int source = open("/proc/self/maps", O_RDONLY | O_CLOEXEC);
    if (source < 0) fail("cannot read process mappings");
    char buffer[8192];
    for (;;) {
        ssize_t size = read(source, buffer, sizeof(buffer));
        if (size < 0 && errno == EINTR) continue;
        if (size < 0) fail("cannot read process mappings");
        if (size == 0) break;
        ssize_t written = 0;
        while (written < size) {
            ssize_t part = write(target, buffer + written, (size_t)(size - written));
            if (part < 0 && errno == EINTR) continue;
            if (part <= 0) fail("cannot write process mappings");
            written += part;
        }
    }
    if (close(source) || close(target)) fail("cannot close maps file");
}

void collector_resume(void) {
    if (!initialized) fail("sampler is not initialized");
    check_owner();
    check_single_thread();
    sigset_t previous;
    block_prof(&previous);
    if (sigismember(&previous, SIGPROF)) fail("SIGPROF was blocked before resume");
    if (atomic_load_explicit(&active, memory_order_relaxed)) fail("nested resume");
    check_ownership(0);
    if (window_count == WINDOW_LIMIT) fail("too many profiling windows");
    sigset_t pending;
    if (sigpending(&pending)) fail("cannot inspect pending signals");
    if (sigismember(&pending, SIGPROF)) fail("unexpected pending SIGPROF before resume");
    if (window_count == 0) dump_maps(".maps.before");
    current_window = window_count++;
    windows[current_window].begin = atomic_load_explicit(&sample_count, memory_order_relaxed);
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &window_start)) fail("cannot read owner CPU clock");
    struct itimerval timer = { .it_interval = { .tv_sec = 0, .tv_usec = 1000 },
                              .it_value = { .tv_sec = 0, .tv_usec = 1000 } };
    atomic_store_explicit(&active, 1, memory_order_relaxed);
    if (setitimer(ITIMER_PROF, &timer, NULL)) fail("cannot start ITIMER_PROF");
    restore_mask(&previous);
}

void collector_pause(void) {
    if (!initialized) fail("sampler is not initialized");
    check_owner();
    sigset_t previous;
    block_prof(&previous);
    if (!atomic_load_explicit(&active, memory_order_relaxed)) {
        restore_mask(&previous);
        return;
    }
    if (sigismember(&previous, SIGPROF)) fail("SIGPROF was blocked before active pause");
    check_ownership(1);
    atomic_store_explicit(&active, 0, memory_order_relaxed);
    struct itimerval timer = {0};
    if (setitimer(ITIMER_PROF, &timer, NULL)) fail("cannot stop ITIMER_PROF");
    struct timespec end;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &end)) fail("cannot read owner CPU clock");
    /* no sender remains after disarming; consume pending ticks while blocked */
    struct timespec no_wait = {0};
    for (;;) {
        siginfo_t info;
        int result = sigtimedwait(&prof_set, &info, &no_wait);
        if (result == SIGPROF) {
            if (info.si_code != SI_KERNEL) atomic_store_explicit(&unexpected_signal, 1, memory_order_relaxed);
            ++pending_discarded;
            continue;
        }
        if (result < 0 && errno == EINTR) continue;
        if (result < 0 && errno == EAGAIN) break;
        fail("cannot drain pending SIGPROF");
    }
    windows[current_window].end = atomic_load_explicit(&sample_count, memory_order_relaxed);
    windows[current_window].cpu_ns = clock_delta(&window_start, &end);
    restore_mask(&previous);
    check_single_thread();
}

__attribute__((constructor)) static void initialize_sampler(void) {
    owner_tid = current_tid();
    output_path = getenv("FS_CPU_OUTPUT");
    if (!output_path || !*output_path) fail("FS_CPU_OUTPUT must name a new output file");
    const char *requested = getenv("FS_CPU_MAX_SAMPLES");
    if (requested) {
        char *end;
        errno = 0;
        unsigned long parsed = strtoul(requested, &end, 10);
        if (errno || *end || !*requested || parsed < 1 || parsed > SAMPLE_LIMIT)
            fail("FS_CPU_MAX_SAMPLES must be between 1 and 65536");
        capacity = (unsigned int)parsed;
    }
    check_single_thread();
    if (sigemptyset(&prof_set) || sigaddset(&prof_set, SIGPROF)) fail("cannot initialize signal set");
    sigset_t previous;
    block_prof(&previous);
    if (sigismember(&previous, SIGPROF)) fail("SIGPROF is already blocked");
    sigset_t pending;
    if (sigpending(&pending) || sigismember(&pending, SIGPROF)) fail("SIGPROF is already pending");
    struct itimerval timer;
    if (getitimer(ITIMER_PROF, &timer)) fail("cannot inspect ITIMER_PROF");
    if (timer.it_value.tv_sec || timer.it_value.tv_usec || timer.it_interval.tv_sec || timer.it_interval.tv_usec)
        fail("ITIMER_PROF is already owned");
    if (sigaction(SIGPROF, NULL, &old_action)) fail("cannot inspect SIGPROF handler");
    if (old_action.sa_handler != SIG_DFL) fail("SIGPROF handler is already owned");
    pthread_attr_t attributes;
    void *stack_address;
    size_t stack_size;
    if (pthread_getattr_np(pthread_self(), &attributes)) fail("cannot inspect owner stack");
    int stack_result = pthread_attr_getstack(&attributes, &stack_address, &stack_size);
    int destroy_result = pthread_attr_destroy(&attributes);
    if (stack_result || destroy_result) fail("cannot inspect owner stack bounds");
    stack_low = (uintptr_t)stack_address;
    if (stack_size < 2 * sizeof(uintptr_t) || stack_low > UINTPTR_MAX - stack_size)
        fail("invalid owner stack bounds");
    stack_high = stack_low + stack_size;
    samples = calloc(capacity, sizeof(*samples));
    if (!samples) fail("cannot allocate fixed sample buffer");
    volatile unsigned char *pages = (volatile unsigned char *)samples;
    size_t bytes = (size_t)capacity * sizeof(*samples);
    for (size_t offset = 0; offset < bytes; offset += 4096) pages[offset] = 0;
    pages[bytes - 1] = 0;
    int fd = open(output_path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0) fail("cannot create output file (already exists or unavailable)");
    output = fdopen(fd, "w");
    if (!output) fail("cannot open output stream");
    struct sigaction action = {0};
    action.sa_sigaction = sample_handler;
    action.sa_flags = SA_SIGINFO | SA_RESTART;
    if (sigemptyset(&action.sa_mask) || sigaction(SIGPROF, &action, NULL)) fail("cannot install SIGPROF handler");
    initialized = 1;
    restore_mask(&previous);
}

__attribute__((destructor)) static void finish_sampler(void) {
    if (!initialized) return;
    check_owner();
    if (atomic_load_explicit(&active, memory_order_relaxed)) {
        unclosed_window = 1;
        collector_pause();
    }
    sigset_t previous;
    block_prof(&previous);
    check_ownership(0);
    unsigned int count = atomic_load_explicit(&sample_count, memory_order_relaxed);
    int foreign = atomic_load_explicit(&foreign_signal, memory_order_relaxed);
    int unexpected = atomic_load_explicit(&unexpected_signal, memory_order_relaxed);
    int full = atomic_load_explicit(&overflow, memory_order_relaxed);
    int valid = !foreign && !unexpected && !full && !unclosed_window && count > 0 && window_count > 0;
    uint64_t cpu_ns = 0;
    for (unsigned int i = 0; i < window_count; ++i) cpu_ns += windows[i].cpu_ns;
    fprintf(output, "{\"kind\":\"metadata\",\"sampler\":\"sigprof-frame-pointer-v1\",\"valid\":%s,\"interval_us\":1000,\"owner_tid\":%d,\"sample_count\":%u,\"window_count\":%u,\"frame_limit\":%d,\"capacity\":%u,\"buffer_bytes\":%zu,\"pending_discarded\":%u,\"foreign_signal\":%d,\"unexpected_signal\":%d,\"overflow\":%d,\"unclosed_window\":%d,\"profiled_cpu_ns\":%llu}\n",
            valid ? "true" : "false", owner_tid, count, window_count, FRAME_LIMIT, capacity,
            (size_t)capacity * sizeof(*samples), pending_discarded, foreign, unexpected, full,
            unclosed_window, (unsigned long long)cpu_ns);
    for (unsigned int i = 0; i < window_count; ++i)
        fprintf(output, "{\"kind\":\"window\",\"window\":%u,\"begin\":%u,\"end\":%u,\"cpu_ns\":%llu}\n",
                i, windows[i].begin, windows[i].end, (unsigned long long)windows[i].cpu_ns);
    const char *stops[] = { "end", "bounds", "order", "depth", "stack" };
    for (unsigned int i = 0; i < count; ++i) {
        struct sample *sample = &samples[i];
        fprintf(output, "{\"kind\":\"sample\",\"window\":%u,\"stop_reason\":\"%s\",\"frames\":[",
                sample->window, stops[sample->stop]);
        for (unsigned int frame = 0; frame < sample->depth; ++frame)
            fprintf(output, "%s\"0x%lx\"", frame ? "," : "", (unsigned long)sample->frames[frame]);
        fputs("]}\n", output);
    }
    if (ferror(output) || fclose(output)) fail("cannot finish sample output");
    dump_maps(".maps.after");
    if (sigaction(SIGPROF, &old_action, NULL)) fail("cannot restore SIGPROF handler");
    initialized = 0;
    restore_mask(&previous);
    free(samples);
    if (!valid) fail("invalid profile; inspect metadata flags");
}
