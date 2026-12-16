// peak [-t] RUNS CMD... : min / median / max peak RSS MiB, median CPU ms, median wall ms, huge pages off (-t: on)
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/wait.h>
static int cmp(const void*a,const void*b){double x=*(double*)a,y=*(double*)b;return (x>y)-(x<y);}
int main(int c,char**v){int on=!strcmp(v[1],"-t");v+=on;int n=atoi(v[1]);double r[999],u[999],w[999];
for(int i=-1;i<n;i++){struct timespec a,b;clock_gettime(CLOCK_MONOTONIC,&a);pid_t p=fork();
if(!p){if(!on)prctl(PR_SET_THP_DISABLE,1,0,0,0);int d=open("/dev/null",O_RDWR);dup2(d,0);dup2(d,1);dup2(d,2);execvp(v[2],v+2);_exit(127);}
struct rusage g;int s;wait4(p,&s,0,&g);clock_gettime(CLOCK_MONOTONIC,&b);if(i<0)continue;
r[i]=g.ru_maxrss/1024.0;u[i]=(g.ru_utime.tv_sec+g.ru_stime.tv_sec)*1e3+(g.ru_utime.tv_usec+g.ru_stime.tv_usec)/1e3;w[i]=(b.tv_sec-a.tv_sec)*1e3+(b.tv_nsec-a.tv_nsec)/1e6;}
qsort(r,n,8,cmp);qsort(u,n,8,cmp);qsort(w,n,8,cmp);
printf("%6.2f %6.2f %6.2f MiB  %7.1f cpu  %6.1f ms\n",r[0],r[n/2],r[n-1],u[n/2],w[n/2]);}
