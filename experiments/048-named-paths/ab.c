// ab [-n] ROUNDS CMD... [-- CMD...]...: runs the commands in a new random order every round, with stdin, stdout and stderr on
// /dev/null, and prints for each the medians of wall us, CPU us, peak RSS KiB and minor page faults, and the ratio of the wall
// medians to the first command with its 95% bootstrap interval. -n: without huge pages. For differences of 0.1 ms, where
// measure.py of 047 would take an hour.
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int by_value(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static double median(double *v, int n) {
    double s[n];
    memcpy(s, v, sizeof s);
    qsort(s, n, sizeof *s, by_value);
    return (s[(n - 1) / 2] + s[n / 2]) / 2;
}

static double redraw(double *v, int n) {
    double s[n];
    for (int i = 0; i < n; i++) s[i] = v[rand() % n];
    return median(s, n);
}

int main(int argc, char **argv) {
    int plain = !strcmp(argv[1], "-n"), n = atoi(argv[1 + plain]), count = 0;
    char **cmds[16];
    cmds[count++] = argv + 2 + plain;
    for (int i = 2 + plain; i < argc; i++)
        if (!strcmp(argv[i], "--")) argv[i] = NULL, cmds[count++] = argv + i + 1;
    double *v = calloc((size_t)count * 4 * n, sizeof *v);
    srand(48);
    int codes[16];
    for (int round = -2; round < n; round++) {
        int order[16];
        for (int i = 0; i < count; i++) order[i] = i;
        for (int i = count - 1; i > 0; i--) {
            int j = rand() % (i + 1), t = order[i];
            order[i] = order[j], order[j] = t;
        }
        for (int i = 0; i < count; i++) {
            int c = order[i], status;
            struct timespec a, b;
            struct rusage u;
            clock_gettime(CLOCK_MONOTONIC, &a);
            pid_t pid = fork();
            if (!pid) {
                if (plain) prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0);
                int null = open("/dev/null", O_RDWR);
                for (int fd = 0; fd < 3; fd++) dup2(null, fd);
                execvp(cmds[c][0], cmds[c]);
                _exit(127);
            }
            if (pid < 0 || wait4(pid, &status, 0, &u) < 0) return perror("spawn"), 1;
            clock_gettime(CLOCK_MONOTONIC, &b);
            if (!WIFEXITED(status) || WEXITSTATUS(status) > 1) return fprintf(stderr, "%s failed\n", cmds[c][0]), 1;
            codes[c] = WEXITSTATUS(status);
            if (round < 0) continue;
            v[(c * 4 + 0) * n + round] = (b.tv_sec - a.tv_sec) * 1e6 + (b.tv_nsec - a.tv_nsec) / 1e3;
            v[(c * 4 + 1) * n + round] = (u.ru_utime.tv_sec + u.ru_stime.tv_sec) * 1e6 + u.ru_utime.tv_usec + u.ru_stime.tv_usec;
            v[(c * 4 + 2) * n + round] = u.ru_maxrss;
            v[(c * 4 + 3) * n + round] = u.ru_minflt;
        }
        for (int i = 1; i < count; i++)
            if (codes[i] != codes[0]) return fprintf(stderr, "%s exit differs from baseline\n", cmds[i][0]), 1;
    }
    for (int c = 0; c < count; c++) {
        double *at = v + (size_t)c * 4 * n, draws[1000];
        for (int i = 0; i < 1000; i++) draws[i] = redraw(at, n) / redraw(v, n);
        qsort(draws, 1000, sizeof *draws, by_value);
        printf("wall %7.0f  cpu %7.0f  rss %6.0f  faults %5.0f  ratio %.3f [%.3f, %.3f]  ", median(at, n), median(at + n, n),
               median(at + 2 * n, n), median(at + 3 * n, n), median(at, n) / median(v, n), draws[24], draws[975]);
        char *name = strrchr(cmds[c][0], '/');
        printf("%s", name ? name + 1 : cmds[c][0]);
        for (char **arg = cmds[c] + 1; *arg; arg++) printf(" %s", *arg);
        puts("");
    }
}
