"""Run a command that may open TCP connections only to one local port and
sees its own empty /tmp.

Usage: python3 -I netjail.py <port> <tmp-dir> -- <command>...

Agents reach the model through FortBench's proxy on that port. Every other
connection fails, so neither the agent nor its shell commands can fetch the
upstream fix. Runs on one host also must not see each other's scratch files,
since an earlier run may have left the fix in /tmp. Linux binds <tmp-dir> over
/tmp in a private mount namespace and uses Landlock for the network (kernel
6.7 or later, no root needed). macOS uses Seatbelt, which denies /tmp and
points TMPDIR to <tmp-dir>. Without either the command does not run.
"""

import ctypes
import os
import platform
import struct
import sys

# Landlock: generic syscall numbers, the same on x86_64 and aarch64.
SYS_CREATE_RULESET, SYS_ADD_RULE, SYS_RESTRICT_SELF = 444, 445, 446
CREATE_RULESET_VERSION = 1
ACCESS_NET_CONNECT_TCP = 1 << 1
RULE_NET_PORT = 2
PR_SET_NO_NEW_PRIVS = 38
MS_BIND, MS_REC, MS_PRIVATE = 0x1000, 0x4000, 1 << 18


def private_tmp(tmp: str) -> None:
    uid, gid = os.getuid(), os.getgid()
    try:
        os.unshare(os.CLONE_NEWUSER | os.CLONE_NEWNS)
        for name, text in (("setgroups", "deny"), ("uid_map", f"{uid} {uid} 1"), ("gid_map", f"{gid} {gid} 1")):
            with open(f"/proc/self/{name}", "w") as f:
                f.write(text)
    except OSError as e:
        sys.exit(f"netjail: a private /tmp needs unprivileged user namespaces ({e}); on Ubuntu set kernel.apparmor_restrict_unprivileged_userns=0")
    libc = ctypes.CDLL(None, use_errno=True)
    for source, target, flags in ((None, b"/", MS_REC | MS_PRIVATE), (tmp.encode(), b"/tmp", MS_BIND | MS_REC)):
        if libc.mount(source, target, None, ctypes.c_ulong(flags), None) != 0:
            sys.exit(f"netjail: mount {target.decode()} failed: {os.strerror(ctypes.get_errno())}")


def landlock(port: int) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    abi = libc.syscall(SYS_CREATE_RULESET, None, ctypes.c_size_t(0), ctypes.c_uint32(CREATE_RULESET_VERSION))
    if abi < 4:
        sys.exit(f"netjail: Landlock network rules need ABI 4 (Linux 6.7), this kernel has {abi}")
    attr = ctypes.create_string_buffer(struct.pack("QQ", 0, ACCESS_NET_CONNECT_TCP))
    fd = libc.syscall(SYS_CREATE_RULESET, attr, ctypes.c_size_t(len(attr.raw)), ctypes.c_uint32(0))
    if fd < 0:
        sys.exit(f"netjail: landlock_create_ruleset failed: {os.strerror(ctypes.get_errno())}")
    rule = ctypes.create_string_buffer(struct.pack("QQ", ACCESS_NET_CONNECT_TCP, port))
    if libc.syscall(SYS_ADD_RULE, ctypes.c_int(fd), ctypes.c_int(RULE_NET_PORT), rule, ctypes.c_uint32(0)) != 0:
        sys.exit(f"netjail: landlock_add_rule failed: {os.strerror(ctypes.get_errno())}")
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        sys.exit(f"netjail: prctl failed: {os.strerror(ctypes.get_errno())}")
    if libc.syscall(SYS_RESTRICT_SELF, ctypes.c_int(fd), ctypes.c_uint32(0)) != 0:
        sys.exit(f"netjail: landlock_restrict_self failed: {os.strerror(ctypes.get_errno())}")
    os.close(fd)


def seatbelt_profile(port: int, tmp: str) -> str:
    return (
        "(version 1)(allow default)(deny network-outbound)"
        f'(allow network-outbound (remote ip "localhost:{port}"))'
        '(allow network-outbound (remote unix-socket))'
        '(deny file-read* file-write* (subpath "/private/tmp") (subpath "/private/var/tmp"))'
        f'(allow file-read* file-write* (subpath "{tmp}"))'
    )


def main(argv: list[str]) -> None:
    if len(argv) < 5 or argv[3] != "--":
        sys.exit(__doc__)
    port, tmp, command = int(argv[1]), os.path.realpath(argv[2]), argv[4:]
    os.makedirs(tmp, exist_ok=True)
    system = platform.system()
    if system == "Linux":
        private_tmp(tmp)
        landlock(port)
        os.execvp(command[0], command)
    if system == "Darwin":
        os.environ["TMPDIR"] = tmp
        os.execv("/usr/bin/sandbox-exec", ["sandbox-exec", "-p", seatbelt_profile(port, tmp), *command])
    sys.exit(f"netjail: no network sandbox on {system}")


if __name__ == "__main__":
    main(sys.argv)
