"""Run a command that may open TCP connections only to one local port.

Usage: python3 -I netjail.py <port> -- <command>...

Agents reach the model through FortBench's proxy on that port. Every other
connection fails, so neither the agent nor its shell commands can fetch the
upstream fix. Linux uses Landlock (kernel 6.7 or later, no root needed),
macOS uses Seatbelt. Without either the command does not run.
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


def seatbelt_profile(port: int) -> str:
    return (
        "(version 1)(allow default)(deny network-outbound)"
        f'(allow network-outbound (remote ip "localhost:{port}"))'
        '(allow network-outbound (remote unix-socket))'
    )


def main(argv: list[str]) -> None:
    if len(argv) < 4 or argv[2] != "--":
        sys.exit(__doc__)
    port, command = int(argv[1]), argv[3:]
    system = platform.system()
    if system == "Linux":
        landlock(port)
        os.execvp(command[0], command)
    if system == "Darwin":
        os.execv("/usr/bin/sandbox-exec", ["sandbox-exec", "-p", seatbelt_profile(port), *command])
    sys.exit(f"netjail: no network sandbox on {system}")


if __name__ == "__main__":
    main(sys.argv)
