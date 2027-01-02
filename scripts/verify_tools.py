"""Compare the stand's effective mise inputs with the candidate checkout."""

import json
from pathlib import Path
import subprocess
import sys
import tomllib


def mise(*args):
    return json.loads(subprocess.check_output(["mise", *args, "--json"], timeout=30))


def verify():
    project = Path.cwd() / "mise.toml"
    sources = [row["path"] for row in mise("config", "ls")]
    if sources != [str(project)]:
        sys.exit(f"Expected only {project}. Stop and check the disposable shell.")
    print("Configuration", "STAND/" + str(project.relative_to(project.parent.parent)))
    tools = tomllib.loads(project.read_text())["tools"]
    locked = tomllib.loads(Path("mise.lock").read_text())["tools"]
    active = mise("ls", "--current")
    if not tools or tools.keys() != locked.keys() or tools.keys() != active.keys():
        sys.exit(f"Tool names differ. Declared {sorted(tools)}, locked {sorted(locked)}, selected {sorted(active)}")
    for name, spec in sorted(tools.items()):
        requested = spec["version"] if isinstance(spec, dict) else spec
        versions = [row["version"] for row in locked[name]]
        selected = [(row["requested_version"], row["version"], row["source"].get("path"), row["installed"], row["active"])
                    for row in active[name]]
        if len(versions) != 1 or selected != [(requested, versions[0], str(project), True, True)]:
            sys.exit(f"{name} requires {requested}, locked {versions}, selected {selected}. Check mise install.")
        print(f"{name} requested {requested} locked {versions[0]} active {selected[0][1]}")


if __name__ == "__main__":
    verify()
