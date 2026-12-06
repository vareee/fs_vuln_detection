#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static volatile uint64_t sink;
static void (*resume_sampling)(void);
static void (*pause_sampling)(void);

static uint64_t cpu_ns(void) {
    struct timespec value;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &value)) exit(2);
    return (uint64_t)value.tv_sec * UINT64_C(1000000000) + (uint64_t)value.tv_nsec;
}

__attribute__((noinline)) static void hot_a(void) {
    uint64_t value = sink + 17;
    for (unsigned int i = 0; i < 200000; ++i) value = value * UINT64_C(6364136223846793005) + 1;
    sink = value;
}

__attribute__((noinline)) static void hot_b(void) {
    uint64_t value = sink + 31;
    for (unsigned int i = 0; i < 200000; ++i) value = value * UINT64_C(2862933555777941757) + 3037000493;
    sink = value;
}

__attribute__((noinline)) static void paused_hot(void) {
    uint64_t value = sink + 47;
    for (unsigned int i = 0; i < 200000; ++i) value = value * UINT64_C(3202034522624059733) + 77;
    sink = value;
}

static void run_for(void (*work)(void), uint64_t duration) {
    uint64_t start = cpu_ns();
    do { work(); } while (cpu_ns() - start < duration);
}

static void *wrong_owner(void *unused) {
    (void)unused;
    resume_sampling();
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
    pause_sampling();
    run_for(paused_hot, UINT64_C(300000000));
    resume_sampling();
    run_for(hot_a, UINT64_C(300000000));
    pause_sampling();
    run_for(paused_hot, UINT64_C(600000000));
    resume_sampling();
    run_for(hot_b, UINT64_C(300000000));
    pause_sampling();
    run_for(paused_hot, UINT64_C(300000000));
    printf("selfcheck completed: %llu\n", (unsigned long long)sink);
    return 0;
}
