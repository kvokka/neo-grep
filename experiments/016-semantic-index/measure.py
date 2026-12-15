"""Wall time, CPU time and peak RSS of command lines, run in turns: python3 measure.py N DIR 'command' ['command' ...]

A command may start with NAME=value. Prints min and median, since the machine is shared."""

import os
import shlex
import statistics
import subprocess
import sys
import time

runs, cwd, commands = int(sys.argv[1]), sys.argv[2], sys.argv[3:]
rows = {command: [] for command in commands}
for _ in range(runs):
    for command in commands:
        words = shlex.split(command)
        env = dict(os.environ)
        while "=" in words[0]:
            name, _, value = words.pop(0).partition("=")
            env[name] = value
        started = time.perf_counter()
        process = subprocess.Popen(words, cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _, status, usage = os.wait4(process.pid, 0)
        wall = time.perf_counter() - started
        process.returncode = os.waitstatus_to_exitcode(status)
        rows[command].append((wall * 1e3, (usage.ru_utime + usage.ru_stime) * 1e3, usage.ru_maxrss / 1024))
print(f"load average {os.getloadavg()[0]:.1f}; {runs} runs in turns; min / median")
for command, measured in rows.items():
    wall, cpu, rss = zip(*measured)
    cell = lambda values: f"{min(values):8.1f} / {statistics.median(values):8.1f}"  # noqa: E731
    print(f"wall ms {cell(wall)}   cpu ms {cell(cpu)}   rss MB {max(rss):6.0f}   {command}")
