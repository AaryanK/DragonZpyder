"""Fixed unprivileged host launcher. Never evaluates caller code."""
import ctypes
import fcntl
import os
import signal
import sys

# Linux UAPI values; Python builds may omit these symbolic constants.
F_ADD_SEALS = getattr(fcntl, "F_ADD_SEALS", 1033)
F_GET_SEALS = getattr(fcntl, "F_GET_SEALS", 1034)
F_SEAL_WRITE = getattr(fcntl, "F_SEAL_WRITE", 0x0008)
F_SEAL_GROW = getattr(fcntl, "F_SEAL_GROW", 0x0004)
F_SEAL_SHRINK = getattr(fcntl, "F_SEAL_SHRINK", 0x0002)
F_SEAL_SEAL = getattr(fcntl, "F_SEAL_SEAL", 0x0001)


def sealed_bwrap_arguments(options):
    """Keep physical bind-source paths out of the guest's process argv.

    This does not conceal paths from mountinfo or the trusted host. The
    descriptor is the only intentional inherited fd; bwrap consumes it.
    """
    encoded = b"".join(os.fsencode(option) + b"\0" for option in options)
    if not encoded or len(encoded) > 65536 or any("\0" in option for option in options):
        raise ValueError("Invalid namespace arguments")
    fd = os.memfd_create("dz-namespace-args", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        with os.fdopen(os.dup(fd), "wb") as stream:
            stream.write(encoded)
        os.lseek(fd, 0, os.SEEK_SET)
        fcntl.fcntl(fd, F_ADD_SEALS, F_SEAL_WRITE | F_SEAL_GROW | F_SEAL_SHRINK | F_SEAL_SEAL)
        return fd
    except BaseException:
        os.close(fd)
        raise


def main():
    if len(sys.argv) < 5:
        raise SystemExit(70)
    parent = int(sys.argv[1])
    seconds = int(sys.argv[2])
    physical_uid = int(sys.argv[3])
    if (physical_uid != 10001 and not 2000000000 <= physical_uid <= 2000999999
            or os.getuid() != physical_uid or os.getgid() != physical_uid):
        raise SystemExit(70)
    if not 10 <= seconds <= 515 or os.getppid() != parent:
        raise SystemExit(71)
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    # Set after the controller has dropped UID/GID, before exec; check the parent
    # again to close the race where it dies before PR_SET_PDEATHSIG is installed.
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) or os.getppid() != parent:
        raise SystemExit(72)
    args = sys.argv[4:]
    boundary = args.index("--")
    options, command = args[:boundary], args[boundary+1:]
    if command != ["/usr/bin/python3", "-I", "-B", "-S", "/opt/dz-namespace-guest.py"]:
        raise SystemExit(73)
    fd = sealed_bwrap_arguments(options)
    try:
        os.set_inheritable(fd, True)
        if os.getppid() != parent:
            raise SystemExit(72)
        os.execv("/usr/bin/timeout", ["/usr/bin/timeout", "--signal=KILL", str(seconds)+"s",
                                    "/usr/bin/bwrap", "--args", str(fd), "--", *command])
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
