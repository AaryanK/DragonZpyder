"""Fixed unprivileged host launcher. Never evaluates caller code."""
import ctypes
import os
import signal
import sys

if os.getuid() != 10001 or len(sys.argv) < 4:
    raise SystemExit(70)
parent = int(sys.argv[1])
seconds = int(sys.argv[2])
if not 10 <= seconds <= 515 or os.getppid() != parent:
    raise SystemExit(71)
libc = ctypes.CDLL(None, use_errno=True)
libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
libc.prctl.restype = ctypes.c_int
# Set after the controller has dropped UID/GID, before exec; check the parent
# again to close the race where it dies before PR_SET_PDEATHSIG is installed.
if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
    raise SystemExit(72)
os.execv("/usr/bin/timeout", ["/usr/bin/timeout", "--signal=KILL", str(seconds)+"s",
                              "/usr/bin/bwrap", *sys.argv[3:]])
