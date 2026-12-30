// A disk that does not answer, for the tests of the panel: what is under DEAD_UNDER waits while the file DEAD_WHILE is there.
// It is loaded in the program from outside (DYLD_INSERT_LIBRARIES, LD_PRELOAD), so the program has nothing of it.
#define _GNU_SOURCE
#include <dirent.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static void wait_for(const char *path) {
  const char *under = getenv("DEAD_UNDER"), *file = getenv("DEAD_WHILE");
  if (!path || !under || !file || strncmp(path, under, strlen(under))) return;
  while (access(file, F_OK) == 0) usleep(20000);
}

#ifdef __APPLE__
#define REAL(name) name
#define NEW(name) new_##name
#define PUT(name) __attribute__((used, section("__DATA,__interpose"))) static const void *const put_##name[2] = {(const void *)new_##name, (const void *)name};
#else
#define REAL(name) ((__typeof__(&name))dlsym(RTLD_NEXT, #name))
#define NEW(name) name
#define PUT(name)
#endif
#define ONE(kind, name, takes, gives) kind NEW(name) takes { wait_for(path); return REAL(name) gives; } PUT(name)
#define OPENS(name, takes, first) int NEW(name) takes { va_list more; va_start(more, how); int mode = how & O_CREAT ? va_arg(more, int) : 0; va_end(more); wait_for(path); return REAL(name) first; } PUT(name)

ONE(int, lstat, (const char *path, struct stat *into), (path, into))
ONE(int, stat, (const char *path, struct stat *into), (path, into))
ONE(ssize_t, readlink, (const char *path, char *into, size_t size), (path, into, size))
ONE(char *, realpath, (const char *path, char *into), (path, into))
ONE(DIR *, opendir, (const char *path), (path))
OPENS(open, (const char *path, int how, ...), (path, how, mode))
OPENS(openat, (int at, const char *path, int how, ...), (at, path, how, mode))
#ifndef __APPLE__
ONE(int, statx, (int at, const char *path, int how, unsigned what, struct statx *into), (at, path, how, what, into))
OPENS(open64, (const char *path, int how, ...), (path, how, mode))
#endif
