"""Run native Office helpers from classes compiled once per application process."""

from functools import cache
from os import pathsep
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock

from setup_tika import JAR


_compile_lock = Lock()


@cache
def compiled_helper(source):
    javac = shutil.which("javac")
    if javac is None:
        return None
    directory = TemporaryDirectory(prefix="aidocprep-java-", ignore_cleanup_errors=True)
    try:
        subprocess.run([javac, "--release", "17", "-encoding", "UTF-8", "-cp", str(JAR),
                        "-d", directory.name, str(source)], capture_output=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        directory.cleanup()
        return None
    return directory


def helper_command(name, heap, *args):
    source = Path(__file__).with_name(name + ".java")
    with _compile_lock:
        classes = compiled_helper(source)
    classpath, main = (pathsep.join((classes.name, str(JAR))), name) if classes else (str(JAR), str(source))
    return ["java", heap, "--class-path", classpath, main, *map(str, args)]
