// floor FILE MODE BUF THREADS : MODE r = pread only, s = pread + memmem-like scan (memchr of a rare byte), m = mmap + scan
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
static int fd; static size_t size, buf; static char mode; static atomic_size_t next; static _Atomic long hits;
static void *work(void *_) {
  (void)_; char *b = malloc(buf); long n = 0;
  for (;;) { size_t i = atomic_fetch_add(&next, 1) * buf; if (i >= size) break;
    ssize_t len = pread(fd, b, buf, i);
    if (mode == 's') for (char *p = b; (p = memchr(p, 0x01, b + len - p)); p++) n++; }
  hits += n; return 0; }
int main(int c, char **v) { (void)c; fd = open(v[1], O_RDONLY); struct stat s; fstat(fd, &s); size = s.st_size; mode = *v[2];
  buf = atol(v[3]) << 10; int t = atoi(v[4]);
  if (mode == 'm') { char *b = mmap(0, size, PROT_READ, MAP_PRIVATE, fd, 0); long n = 0; for (char *p = b; (p = memchr(p, 1, b + size - p)); p++) n++; hits = n; }
  else { pthread_t p[64]; for (int i = 1; i < t; i++) pthread_create(p + i, 0, work, 0); work(0); for (int i = 1; i < t; i++) pthread_join(p[i], 0); }
  return hits > 0; }
