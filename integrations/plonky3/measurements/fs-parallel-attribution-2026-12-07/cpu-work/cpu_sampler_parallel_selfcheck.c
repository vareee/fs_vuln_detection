#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static _Thread_local volatile uint64_t sink;
static void (*resume_sampling)(void);
static void (*pause_sampling)(void);
static pthread_barrier_t ready_barrier, start_barrier, end_barrier;
static unsigned int worker_count;

static uint64_t cpu_ns(void) {
    struct timespec value;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &value)) exit(2);
    return (uint64_t)value.tv_sec * UINT64_C(1000000000) + (uint64_t)value.tv_nsec;
}

__attribute__((noinline)) void hot_owner(void) {
    uint64_t value = sink + 17;
    for (unsigned int i = 0; i < 200000; ++i) value = value * UINT64_C(6364136223846793005) + 1;
    sink = value;
}
__attribute__((noinline)) void hot_worker_a(void) {
    uint64_t value = sink + 31;
    for (unsigned int i = 0; i < 200000; ++i) value = value * UINT64_C(2862933555777941757) + 3037000493;
    sink = value;
}
__attribute__((noinline)) void hot_worker_b(void) {
    uint64_t value = sink + 13;
    for (unsigned int i = 0; i < 200000; ++i) value = value * UINT64_C(6364136223846793007) + 113;
    sink = value;
}
__attribute__((noinline)) void paused_hot(void) {
    uint64_t value = sink + 47;
    for (unsigned int i = 0; i < 200000; ++i) value = value * UINT64_C(3202034522624059733) + 77;
    sink = value;
}
static void run_for(void (*work)(void), uint64_t duration) {
    uint64_t start = cpu_ns();
    do { work(); } while (cpu_ns() - start < duration);
}
static void *worker(void *raw) {
    unsigned int id = (unsigned int)(uintptr_t)raw;
    pthread_barrier_wait(&ready_barrier);
    for (unsigned int phase = 0; phase < 3; ++phase) {
        pthread_barrier_wait(&start_barrier);
        if (phase == 1) run_for(paused_hot, UINT64_C(300000000));
        else run_for(id % 2 ? hot_worker_a : hot_worker_b, id % 2 ? UINT64_C(200000000) : UINT64_C(400000000));
        pthread_barrier_wait(&end_barrier);
    }
    pthread_barrier_wait(&start_barrier);
    return NULL;
}
static void *wrong_owner(void *unused) {
    (void)unused;
    resume_sampling();
    return NULL;
}
static void *exit_worker(void *unused) {
    (void)unused;
    pthread_barrier_wait(&ready_barrier);
    pthread_barrier_wait(&start_barrier);
    return NULL;
}
int main(int argc, char **argv) {
    resume_sampling = dlsym(RTLD_DEFAULT, "collector_resume");
    pause_sampling = dlsym(RTLD_DEFAULT, "collector_pause");
    if (!resume_sampling || !pause_sampling) return 2;
    if (argc > 1 && strcmp(argv[1], "wrong-owner") == 0) {
        pthread_t thread;
        if (pthread_create(&thread, NULL, wrong_owner, NULL) || pthread_join(thread, NULL)) return 3;
        return 4;
    }
    if (argc > 1 && strcmp(argv[1], "late-thread") == 0) {
        resume_sampling();
        run_for(hot_owner, UINT64_C(30000000));
        pause_sampling();
        pthread_t thread;
        pthread_create(&thread, NULL, wrong_owner, NULL);
        return 4;
    }
    if (argc > 1 && strcmp(argv[1], "worker-exit") == 0) {
        pthread_barrier_init(&ready_barrier, NULL, 2);
        pthread_barrier_init(&start_barrier, NULL, 2);
        pthread_t thread;
        pthread_create(&thread, NULL, exit_worker, NULL);
        pthread_barrier_wait(&ready_barrier);
        resume_sampling();
        pthread_barrier_wait(&start_barrier);
        pthread_join(thread, NULL);
        return 4;
    }
    if (argc > 1 && strncmp(argv[1], "handler-", 8) == 0) {
        struct sigaction action;
        sigaction(SIGRTMIN + 6, NULL, &action);
        if (strcmp(argv[1], "handler-nodefer") == 0) action.sa_flags |= SA_NODEFER;
        else if (strcmp(argv[1], "handler-reset") == 0) action.sa_flags |= SA_RESETHAND;
        else action.sa_flags &= ~SA_SIGINFO;
        sigaction(SIGRTMIN + 6, &action, NULL);
        resume_sampling();
        return 4;
    }
    worker_count = argc > 1 ? (unsigned int)strtoul(argv[1], NULL, 10) : 0;
    if (worker_count > 4) return 2;
    pthread_t workers[4];
    if (pthread_barrier_init(&ready_barrier, NULL, worker_count + 1) ||
        pthread_barrier_init(&start_barrier, NULL, worker_count + 1) ||
        pthread_barrier_init(&end_barrier, NULL, worker_count + 1)) return 2;
    for (unsigned int i = 0; i < worker_count; ++i)
        if (pthread_create(&workers[i], NULL, worker, (void *)(uintptr_t)i)) return 3;
    /* every worker is registered before freezing the inventory */
    pthread_barrier_wait(&ready_barrier);
    pause_sampling();
    run_for(paused_hot, UINT64_C(100000000));
    for (unsigned int phase = 0; phase < 3; ++phase) {
        if (phase != 1) resume_sampling();
        pthread_barrier_wait(&start_barrier);
        run_for(phase == 1 ? paused_hot : hot_owner, UINT64_C(200000000));
        pthread_barrier_wait(&end_barrier);
        if (phase != 1) pause_sampling();
    }
    pthread_barrier_wait(&start_barrier);
    for (unsigned int i = 0; i < worker_count; ++i)
        if (pthread_join(workers[i], NULL)) return 3;
    run_for(paused_hot, UINT64_C(100000000));
    printf("selfcheck completed, workers=%u: %llu\n", worker_count, (unsigned long long)sink);
    return 0;
}
