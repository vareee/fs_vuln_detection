#define _GNU_SOURCE
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static volatile sig_atomic_t count;
static void tick(int sig) { (void)sig; ++count; }
static void work(void) {
    struct timespec start, now;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &start);
    volatile unsigned long x = 1;
    do {
        for (int i = 0; i < 100000; ++i) x = x * 1664525 + 1013904223;
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &now);
    } while ((now.tv_sec-start.tv_sec)*1e9 + now.tv_nsec-start.tv_nsec < 200000000);
}
int main(void) {
    struct sigaction action = {0};
    action.sa_handler = tick; sigemptyset(&action.sa_mask);
    if (sigaction(SIGPROF, &action, NULL)) { perror("sigaction"); return 1; }
    struct itimerval interval = { .it_interval = {0, 1000}, .it_value = {0, 1000} };
    errno = 0; int rc = setitimer(ITIMER_PROF, &interval, NULL);
    printf("setitimer(PROF)=%d errno=%d %s\n", rc, errno, strerror(errno));
    if (!rc) { work(); struct itimerval zero = {0}; setitimer(ITIMER_PROF, &zero, NULL); printf("signals=%d\n", count); }
    for (int kind = 0; kind < 3; ++kind) {
        struct sigevent event = {0};
        event.sigev_notify = SIGEV_THREAD_ID; event.sigev_signo = SIGPROF;
        event._sigev_un._tid = syscall(SYS_gettid);
        timer_t timer;
        clockid_t clock = kind == 0 ? CLOCK_THREAD_CPUTIME_ID : kind == 1 ? CLOCK_PROCESS_CPUTIME_ID : CLOCK_REALTIME;
        errno = 0; rc = timer_create(clock, &event, &timer);
        printf("timer_create(clock=%d)=%d errno=%d %s\n", clock, rc, errno, strerror(errno));
        if (!rc) {
            struct itimerspec spec = { .it_interval = {0,1000000}, .it_value = {0,1000000} };
            errno=0;rc=timer_settime(timer,0,&spec,NULL);
            printf("timer_settime=%d errno=%d %s\n",rc,errno,strerror(errno));
            count=0;if(!rc)work();timer_delete(timer);printf("signals=%d\n",count);
        }
    }
}
