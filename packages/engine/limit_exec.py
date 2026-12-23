"""Linux child process launcher. No preexec_fn in the threaded API."""
import ctypes
import os
import resource
import signal
import sys


def main():
    parent, size, seconds, tool, *args = sys.argv[1:]
    libc = ctypes.CDLL(None)
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != int(parent):
        sys.exit(125)
    if libc.prctl(38, 1, 0, 0, 0):  # PR_SET_NO_NEW_PRIVS
        sys.exit(125)
    for kind, limit in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_AS, 2 << 30),
                        (resource.RLIMIT_FSIZE, int(size)), (resource.RLIMIT_CPU, int(seconds)),
                        (resource.RLIMIT_NOFILE, 64)):
        resource.setrlimit(kind, (limit, limit))
    os.execvp(tool, [tool, *args])


if __name__ == "__main__":
    main()
