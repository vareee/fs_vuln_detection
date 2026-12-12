#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <pthread.h>
#include <sched.h>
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

#if !defined(__linux__) || !defined(__x86_64__) || !defined(__GLIBC__)
#error "cpu sampler requires Linux GNU x86_64"
#endif
#if ATOMIC_INT_LOCK_FREE != 2
#error "cpu sampler requires lock-free int atomics"
#endif

/* independent thread CPU timers avoid process-timer delivery bias */
enum { FRAME_LIMIT = 128, SAMPLE_LIMIT = 65536, WINDOW_LIMIT = 4096, THREAD_LIMIT = 16 };
enum { STOP_END, STOP_BOUNDS, STOP_ORDER, STOP_DEPTH, STOP_STACK };
enum { COMMAND_NONE, COMMAND_RESUME, COMMAND_PAUSE };
struct sample {
    uintptr_t frames[FRAME_LIMIT];
    unsigned int depth, window, stop, thread, timer_overrun;
};
struct thread_state {
    pid_t tid;
    timer_t timer;
    clockid_t cpu_clock;
    uintptr_t stack_low, stack_high;
    atomic_int ready, alive, command;
    atomic_uint ack;
    int active;
    unsigned int index, samples, discarded, overruns, boundary_ticks;
    struct timespec start, measured_start;
};
struct window {
    unsigned int begin, end;
    uint64_t wall_ns, process_cpu_ns;
    uint64_t thread_cpu_ns[THREAD_LIMIT];
    uint64_t armed_thread_cpu_ns[THREAD_LIMIT];
};
static struct sample *samples;
static struct thread_state threads[THREAD_LIMIT];
static struct window windows[WINDOW_LIMIT];
static unsigned int capacity = SAMPLE_LIMIT, window_count, expected_threads;
static atomic_uint thread_count, sample_count, current_window;
static atomic_int frozen, recording, unexpected_signal, overflow;
static int initialized, active, unclosed_window, signal_number;
static pid_t owner_tid, process_pid;
static sigset_t sample_set;
static struct sigaction old_action;
static FILE *output;
static const char *output_path;
static struct timespec wall_start, process_start;
static int (*real_pthread_create)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);

static void fail(const char *message) {
    fprintf(stderr, "cpu_sampler_parallel: %s\n", message);
    _exit(97);
}

static pid_t current_tid(void) {
    long result;
    __asm__ volatile("syscall" : "=a"(result) : "a"((long)SYS_gettid)
                     : "rcx", "r11", "memory");
    return (pid_t)result;
}

static uint64_t nanos(struct timespec value) {
    return (uint64_t)value.tv_sec * UINT64_C(1000000000) + (uint64_t)value.tv_nsec;
}

static uint64_t delta(struct timespec start, struct timespec end) {
    if (nanos(end) < nanos(start)) fail("clock went backwards");
    return nanos(end) - nanos(start);
}

static struct thread_state *find_thread(pid_t tid) {
    unsigned int count = atomic_load_explicit(&thread_count, memory_order_acquire);
    for (unsigned int i = 0; i < count && i < THREAD_LIMIT; ++i)
        if (atomic_load_explicit(&threads[i].ready, memory_order_acquire) && threads[i].tid == tid)
            return &threads[i];
    return NULL;
}

static long wait_pending(siginfo_t *info, const struct timespec *timeout) {
    /* linux x86_64 has 64 kernel signal bits; bypass glibc cancellation machinery */
    register long signal_bytes __asm__("r10") = 8;
    long result;
    __asm__ volatile("syscall" : "=a"(result)
                     : "a"((long)SYS_rt_sigtimedwait), "D"(&sample_set), "S"(info),
                       "d"(timeout), "r"(signal_bytes)
                     : "rcx", "r11", "memory");
    return result;
}

static void drain_ticks(struct thread_state *thread) {
    struct timespec zero = {0};
    for (;;) {
        siginfo_t info;
        long result = wait_pending(&info, &zero);
        if (result == signal_number) {
            if (info.si_code != SI_TIMER || info.si_value.sival_ptr != thread)
                atomic_store_explicit(&unexpected_signal, 1, memory_order_relaxed);
            ++thread->discarded;
        } else if (result == -EINTR) {
            continue;
        } else if (result == -EAGAIN) {
            break;
        } else {
            _exit(97);
        }
    }
}

/* called with the sampling signal blocked on the thread being controlled */
static void control_thread(struct thread_state *thread, int command) {
    struct itimerspec timer = {0};
    if (command == COMMAND_RESUME) {
        if (thread->active) _exit(97);
        drain_ticks(thread);
        if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &thread->start)) _exit(97);
        thread->active = 1;
        timer.it_interval.tv_nsec = 1000000;
        timer.it_value.tv_nsec = 1000000;
        if (timer_settime(thread->timer, 0, &timer, NULL)) _exit(97);
    } else if (command == COMMAND_PAUSE) {
        struct timespec end;
        if (!thread->active || clock_gettime(CLOCK_THREAD_CPUTIME_ID, &end)) _exit(97);
        if (timer_settime(thread->timer, 0, &timer, NULL)) _exit(97);
        thread->active = 0;
        drain_ticks(thread);
        unsigned int window = atomic_load_explicit(&current_window, memory_order_relaxed);
        windows[window].armed_thread_cpu_ns[thread->index] = nanos(end) - nanos(thread->start);
    } else {
        atomic_store_explicit(&unexpected_signal, 1, memory_order_relaxed);
    }
    atomic_store_explicit(&thread->command, COMMAND_NONE, memory_order_relaxed);
    atomic_fetch_add_explicit(&thread->ack, 1, memory_order_release);
}

static void sample_handler(int signo, siginfo_t *info, void *context) {
    int saved_errno = errno;
    struct thread_state *thread = find_thread(current_tid());
    if (!thread || signo != signal_number) {
        atomic_store_explicit(&unexpected_signal, 1, memory_order_relaxed);
        errno = saved_errno;
        return;
    }
    if (info->si_code == SI_TKILL && info->si_pid == process_pid) {
        int command = atomic_load_explicit(&thread->command, memory_order_acquire);
        control_thread(thread, command);
        errno = saved_errno;
        return;
    }
    if (info->si_code != SI_TIMER || info->si_value.sival_ptr != thread || !thread->active) {
        atomic_store_explicit(&unexpected_signal, 1, memory_order_relaxed);
        errno = saved_errno;
        return;
    }
    if (!atomic_load_explicit(&recording, memory_order_acquire)) {
        ++thread->boundary_ticks;
        errno = saved_errno;
        return;
    }
    if (info->si_overrun > 0) thread->overruns += (unsigned int)info->si_overrun;
    unsigned int index = atomic_fetch_add_explicit(&sample_count, 1, memory_order_relaxed);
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
    sample->window = atomic_load_explicit(&current_window, memory_order_relaxed);
    sample->thread = thread->index;
    sample->timer_overrun = info->si_overrun > 0 ? (unsigned int)info->si_overrun : 0;
    sample->stop = STOP_END;
    if (sp < thread->stack_low || sp >= thread->stack_high) {
        sample->stop = STOP_STACK;
    } else {
        while (fp != 0) {
            if (sample->depth == FRAME_LIMIT) { sample->stop = STOP_DEPTH; break; }
            if (fp < sp || fp < thread->stack_low || fp > thread->stack_high - 2 * sizeof(uintptr_t) ||
                fp % _Alignof(uintptr_t) != 0) { sample->stop = STOP_BOUNDS; break; }
            const volatile uintptr_t *frame = (const volatile uintptr_t *)fp;
            uintptr_t next = frame[0], return_pc = frame[1];
            if (!return_pc) break;
            sample->frames[sample->depth++] = return_pc;
            if (next != 0 && next <= fp) { sample->stop = STOP_ORDER; break; }
            fp = next;
        }
    }
    ++thread->samples;
    errno = saved_errno;
}

static struct thread_state *register_thread(void) {
    if (atomic_load_explicit(&frozen, memory_order_acquire)) fail("thread created after sampling began");
    unsigned int index = atomic_fetch_add_explicit(&thread_count, 1, memory_order_relaxed);
    if (index >= THREAD_LIMIT) fail("too many threads");
    struct thread_state *thread = &threads[index];
    thread->index = index;
    thread->tid = current_tid();
    pthread_attr_t attributes;
    void *stack_address;
    size_t stack_size;
    if (pthread_getattr_np(pthread_self(), &attributes)) fail("cannot inspect thread stack");
    int a = pthread_attr_getstack(&attributes, &stack_address, &stack_size);
    int b = pthread_attr_destroy(&attributes);
    if (a || b) fail("cannot inspect thread stack bounds");
    thread->stack_low = (uintptr_t)stack_address;
    if (stack_size < 2 * sizeof(uintptr_t) || thread->stack_low > UINTPTR_MAX - stack_size)
        fail("invalid thread stack bounds");
    thread->stack_high = thread->stack_low + stack_size;
    sigset_t mask;
    if (pthread_sigmask(SIG_SETMASK, NULL, &mask) || sigismember(&mask, signal_number))
        fail("sampling signal blocked on registering thread");
    if (pthread_getcpuclockid(pthread_self(), &thread->cpu_clock)) fail("cannot acquire thread CPU clock");
    struct sigevent event = {0};
    event.sigev_notify = SIGEV_THREAD_ID;
    event.sigev_signo = signal_number;
    event.sigev_value.sival_ptr = thread;
    event._sigev_un._tid = thread->tid;
    if (timer_create(CLOCK_THREAD_CPUTIME_ID, &event, &thread->timer)) fail("cannot create per-thread CPU timer");
    atomic_store_explicit(&thread->alive, 1, memory_order_relaxed);
    atomic_store_explicit(&thread->ready, 1, memory_order_release);
    return thread;
}

struct start_context { void *(*function)(void *); void *argument; };
static void *registered_start(void *raw) {
    struct start_context start = *(struct start_context *)raw;
    free(raw);
    struct thread_state *thread = register_thread();
    void *result = start.function(start.argument);
    if (thread->active) fail("thread exited inside sample window");
    if (timer_delete(thread->timer)) fail("cannot delete exiting thread timer");
    atomic_store_explicit(&thread->alive, 0, memory_order_release);
    return result;
}

int pthread_create(pthread_t *thread, const pthread_attr_t *attributes, void *(*function)(void *), void *argument) {
    if (!real_pthread_create) fail("pthread_create before sampler initialization");
    if (atomic_load_explicit(&frozen, memory_order_acquire)) fail("thread creation after sampling began");
    struct start_context *context = malloc(sizeof(*context));
    if (!context) fail("cannot allocate thread registration context");
    *context = (struct start_context){ .function = function, .argument = argument };
    int result = real_pthread_create(thread, attributes, registered_start, context);
    if (result) free(context);
    return result;
}

static void check_threads(void) {
    unsigned int count = atomic_load_explicit(&thread_count, memory_order_acquire);
    if (count != expected_threads) fail("registered thread count differs from expectation");
    for (unsigned int i = 0; i < count; ++i)
        if (!atomic_load_explicit(&threads[i].ready, memory_order_acquire) ||
            !atomic_load_explicit(&threads[i].alive, memory_order_acquire)) fail("registered worker unavailable");
    DIR *directory = opendir("/proc/self/task");
    if (!directory) fail("cannot enumerate process threads");
    struct dirent *entry;
    unsigned int found = 0;
    while ((entry = readdir(directory))) {
        char *end;
        long tid = strtol(entry->d_name, &end, 10);
        if (!*entry->d_name || *end) continue;
        if (!find_thread((pid_t)tid)) fail("unregistered process thread");
        ++found;
    }
    if (closedir(directory) || found != expected_threads) fail("process thread inventory mismatch");
}

static void send_control(struct thread_state *thread, int command) {
    unsigned int ack = atomic_load_explicit(&thread->ack, memory_order_acquire);
    if (atomic_load_explicit(&thread->command, memory_order_relaxed) != COMMAND_NONE)
        fail("control already pending");
    atomic_store_explicit(&thread->command, command, memory_order_release);
    if (thread->tid == owner_tid) {
        sigset_t previous;
        if (pthread_sigmask(SIG_BLOCK, &sample_set, &previous)) fail("cannot block owner sampling signal");
        if (sigismember(&previous, signal_number)) fail("owner sampling signal was blocked");
        control_thread(thread, command);
        if (pthread_sigmask(SIG_SETMASK, &previous, NULL)) fail("cannot restore owner sampling mask");
    } else if (syscall(SYS_tgkill, process_pid, thread->tid, signal_number)) {
        fail("cannot deliver worker control");
    }
    struct timespec start, now;
    if (clock_gettime(CLOCK_MONOTONIC, &start)) fail("cannot read control clock");
    while (atomic_load_explicit(&thread->ack, memory_order_acquire) == ack) {
        if (clock_gettime(CLOCK_MONOTONIC, &now)) fail("cannot read control clock");
        if (delta(start, now) > UINT64_C(5000000000)) fail("worker control timed out");
        sched_yield();
    }
}

static void dump_maps(const char *suffix) {
    size_t length = strlen(output_path) + strlen(suffix) + 1;
    char *path = malloc(length);
    if (!path) fail("cannot allocate map path");
    snprintf(path, length, "%s%s", output_path, suffix);
    int target = open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    free(path);
    int source = open("/proc/self/maps", O_RDONLY | O_CLOEXEC);
    if (target < 0 || source < 0) fail("cannot open maps output");
    char buffer[8192];
    for (;;) {
        ssize_t size = read(source, buffer, sizeof(buffer));
        if (size < 0 && errno == EINTR) continue;
        if (size < 0) fail("cannot read mappings");
        if (!size) break;
        ssize_t written = 0;
        while (written < size) {
            ssize_t part = write(target, buffer + written, (size_t)(size - written));
            if (part < 0 && errno == EINTR) continue;
            if (part <= 0) fail("cannot write mappings");
            written += part;
        }
    }
    if (close(source) || close(target)) fail("cannot close maps files");
}

void collector_resume(void) {
    if (!initialized || current_tid() != owner_tid) fail("invalid collector owner");
    if (active) fail("nested sample window");
    check_threads();
    struct sigaction action;
    if (sigaction(signal_number, NULL, &action) || action.sa_sigaction != sample_handler ||
        !(action.sa_flags & SA_SIGINFO) || (action.sa_flags & (SA_NODEFER | SA_RESETHAND)))
        fail("sampler signal ownership changed");
    if (window_count == WINDOW_LIMIT) fail("too many windows");
    if (!window_count) dump_maps(".maps.before");
    atomic_store_explicit(&frozen, 1, memory_order_release);
    atomic_store_explicit(&current_window, window_count, memory_order_relaxed);
    windows[window_count].begin = atomic_load_explicit(&sample_count, memory_order_relaxed);
    active = 1;
    /* worker controls finish before the benchmark's prove call begins */
    for (unsigned int i = 1; i < expected_threads; ++i) send_control(&threads[i], COMMAND_RESUME);
    send_control(&threads[0], COMMAND_RESUME);
    if (clock_gettime(CLOCK_MONOTONIC, &wall_start) || clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &process_start))
        fail("cannot read sample window clocks");
    for (unsigned int i = 0; i < expected_threads; ++i)
        if (clock_gettime(threads[i].cpu_clock, &threads[i].measured_start)) fail("cannot read measured thread clock");
    atomic_store_explicit(&recording, 1, memory_order_release);
}

void collector_pause(void) {
    if (!initialized || current_tid() != owner_tid) fail("invalid collector owner");
    if (!active) return;
    atomic_store_explicit(&recording, 0, memory_order_release);
    struct timespec wall_end, process_end;
    if (clock_gettime(CLOCK_MONOTONIC, &wall_end) || clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &process_end))
        fail("cannot read sample window clocks");
    for (unsigned int i = 0; i < expected_threads; ++i) {
        struct timespec end;
        if (clock_gettime(threads[i].cpu_clock, &end)) fail("cannot read measured thread clock");
        windows[window_count].thread_cpu_ns[i] = delta(threads[i].measured_start, end);
    }
    send_control(&threads[0], COMMAND_PAUSE);
    for (unsigned int i = 1; i < expected_threads; ++i) send_control(&threads[i], COMMAND_PAUSE);
    struct window *window = &windows[window_count];
    window->end = atomic_load_explicit(&sample_count, memory_order_acquire);
    window->wall_ns = delta(wall_start, wall_end);
    window->process_cpu_ns = delta(process_start, process_end);
    ++window_count;
    active = 0;
    check_threads();
}

__attribute__((constructor)) static void initialize_sampler(void) {
    owner_tid = current_tid();
    process_pid = getpid();
    signal_number = SIGRTMIN + 6;
    output_path = getenv("FS_CPU_OUTPUT");
    if (!output_path || !*output_path) fail("FS_CPU_OUTPUT must name a new file");
    const char *requested = getenv("FS_CPU_EXPECT_THREADS");
    expected_threads = 1;
    if (requested) {
        char *end;
        errno = 0;
        unsigned long parsed = strtoul(requested, &end, 10);
        if (errno || !*requested || *end || !parsed || parsed > THREAD_LIMIT)
            fail("invalid expected thread count");
        expected_threads = (unsigned int)parsed;
    }
    requested = getenv("FS_CPU_MAX_SAMPLES");
    if (requested) {
        char *end;
        errno = 0;
        unsigned long parsed = strtoul(requested, &end, 10);
        if (errno || !*requested || *end || !parsed || parsed > SAMPLE_LIMIT) fail("invalid sample capacity");
        capacity = (unsigned int)parsed;
    }
    void *create_symbol = dlsym(RTLD_NEXT, "pthread_create");
    memcpy(&real_pthread_create, &create_symbol, sizeof(real_pthread_create));
    if (!real_pthread_create) fail("cannot find real pthread_create");
    if (sigemptyset(&sample_set) || sigaddset(&sample_set, signal_number)) fail("cannot initialize signal set");
    if (sigaction(signal_number, NULL, &old_action) || old_action.sa_handler != SIG_DFL)
        fail("sampling signal already owned");
    struct sigaction action = {0};
    action.sa_sigaction = sample_handler;
    action.sa_flags = SA_SIGINFO | SA_RESTART;
    if (sigemptyset(&action.sa_mask) || sigaction(signal_number, &action, NULL)) fail("cannot install signal handler");
    samples = calloc(capacity, sizeof(*samples));
    if (!samples) fail("cannot allocate fixed sample buffer");
    size_t bytes = (size_t)capacity * sizeof(*samples);
    volatile unsigned char *pages = (volatile unsigned char *)samples;
    for (size_t offset = 0; offset < bytes; offset += 4096) pages[offset] = 0;
    pages[bytes - 1] = 0;
    int fd = open(output_path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0 || !(output = fdopen(fd, "w"))) fail("cannot open new output stream");
    register_thread();
    initialized = 1;
}

__attribute__((destructor)) static void finish_sampler(void) {
    if (!initialized) return;
    if (current_tid() != owner_tid) fail("destructor on foreign thread");
    if (active) { unclosed_window = 1; collector_pause(); }
    unsigned int count = atomic_load_explicit(&sample_count, memory_order_relaxed);
    int unexpected = atomic_load_explicit(&unexpected_signal, memory_order_relaxed);
    int full = atomic_load_explicit(&overflow, memory_order_relaxed);
    int valid = !unexpected && !full && !unclosed_window && count && window_count;
    if (count > capacity) count = capacity;
    unsigned int total_discarded = 0, total_overruns = 0;
    uint64_t total_cpu = 0, total_wall = 0;
    for (unsigned int i = 0; i < expected_threads; ++i) {
        total_discarded += threads[i].discarded;
        total_overruns += threads[i].overruns;
    }
    for (unsigned int i = 0; i < window_count; ++i) {
        total_cpu += windows[i].process_cpu_ns;
        total_wall += windows[i].wall_ns;
    }
    fprintf(output, "{\"kind\":\"metadata\",\"sampler\":\"thread-cpu-timer-frame-pointer-v1\",\"valid\":%s,\"interval_us\":1000,\"signal\":%d,\"owner_tid\":%d,\"thread_count\":%u,\"sample_count\":%u,\"window_count\":%u,\"frame_limit\":%d,\"capacity\":%u,\"buffer_bytes\":%zu,\"pending_discarded\":%u,\"timer_overruns\":%u,\"unexpected_signal\":%d,\"overflow\":%d,\"unclosed_window\":%d,\"profiled_cpu_ns\":%llu,\"profiled_wall_ns\":%llu}\n", valid ? "true" : "false", signal_number, owner_tid, expected_threads, count, window_count, FRAME_LIMIT, capacity, (size_t)capacity*sizeof(*samples), total_discarded, total_overruns, unexpected, full, unclosed_window, (unsigned long long)total_cpu, (unsigned long long)total_wall);
    for (unsigned int i = 0; i < expected_threads; ++i)
        fprintf(output, "{\"kind\":\"thread\",\"thread\":%u,\"tid\":%d,\"samples\":%u,\"pending_discarded\":%u,\"timer_overruns\":%u,\"boundary_ticks\":%u}\n", i, threads[i].tid, threads[i].samples, threads[i].discarded, threads[i].overruns, threads[i].boundary_ticks);
    for (unsigned int i = 0; i < window_count; ++i) {
        struct window *window = &windows[i];
        fprintf(output, "{\"kind\":\"window\",\"window\":%u,\"begin\":%u,\"end\":%u,\"cpu_ns\":%llu,\"wall_ns\":%llu,\"thread_cpu_ns\":[", i, window->begin, window->end, (unsigned long long)window->process_cpu_ns, (unsigned long long)window->wall_ns);
        for (unsigned int j = 0; j < expected_threads; ++j)
            fprintf(output, "%s%llu", j ? "," : "", (unsigned long long)window->thread_cpu_ns[j]);
        fputs("],\"armed_thread_cpu_ns\":[", output);
        for (unsigned int j = 0; j < expected_threads; ++j)
            fprintf(output, "%s%llu", j ? "," : "", (unsigned long long)window->armed_thread_cpu_ns[j]);
        fputs("]}\n", output);
    }
    const char *stops[] = { "end", "bounds", "order", "depth", "stack" };
    for (unsigned int i = 0; i < count; ++i) {
        struct sample *sample = &samples[i];
        fprintf(output, "{\"kind\":\"sample\",\"window\":%u,\"thread\":%u,\"stop_reason\":\"%s\",\"timer_overrun\":%u,\"frames\":[", sample->window, sample->thread, stops[sample->stop], sample->timer_overrun);
        for (unsigned int frame = 0; frame < sample->depth; ++frame)
            fprintf(output, "%s\"0x%lx\"", frame ? "," : "", (unsigned long)sample->frames[frame]);
        fputs("]}\n", output);
    }
    if (ferror(output) || fclose(output)) fail("cannot finish output");
    dump_maps(".maps.after");
    initialized = 0;
    /* all timers are disarmed; retain handler and buffer until process teardown */
    if (!valid) fail("invalid CPU profile; inspect metadata");
}
