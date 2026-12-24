"""TEMPORARY: deliberately unsafe code, to test how GitHub shows findings. Never merge this."""
import subprocess


def ping(host):
    return subprocess.check_output("ping -c 1 " + host, shell=True)


def show(name):
    return subprocess.check_output("cat " + name, shell=True)
