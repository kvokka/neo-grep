// spawn [-n] CMD ARGS...: runs one command with stdin, stdout and stderr on /dev/null and prints wall ms, CPU ms, peak RSS in
// KiB and the exit code. -n: without huge pages. A small parent, because a child's peak RSS starts with that of its parent.
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

int main(int argc, char **argv) {
    (void)argc;
    int plain = !strcmp(argv[1], "-n");
    argv += 1 + plain;
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    pid_t pid = fork();
    if (!pid) {
        if (plain) prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0);
        int null = open("/dev/null", O_RDWR);
        for (int fd = 0; fd < 3; fd++) dup2(null, fd);
        execvp(argv[0], argv);
        _exit(127);
    }
    struct rusage u;
    int status;
    if (pid < 0 || wait4(pid, &status, 0, &u) < 0) return perror("spawn"), 1;
    clock_gettime(CLOCK_MONOTONIC, &b);
    printf("%.3f %.3f %ld %d\n", (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6,
           (u.ru_utime.tv_sec + u.ru_stime.tv_sec) * 1e3 + (u.ru_utime.tv_usec + u.ru_stime.tv_usec) / 1e3, u.ru_maxrss,
           WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status));
}
