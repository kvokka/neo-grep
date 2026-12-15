"""Print median/min wall, median CPU (user+sys) and median peak RSS per command of a hyperfine JSON export."""
import json, statistics as st, sys

for r in json.load(open(sys.argv[1]))["results"]:
    m = r["measurements"]
    wall = [x["time_wall_clock"]["value"] * 1e3 for x in m]
    cpu = [(x["time_user"]["value"] + x["time_system"]["value"]) * 1e3 for x in m]
    rss = [x["memory_peak_resident"]["value"] / 2**20 for x in m]
    name = r["command"].split("/")[-1][:70]
    print(f"| {name} | {st.median(wall):.0f} | {min(wall):.0f} | {st.median(cpu):.0f} | {st.median(rss):.0f} |")
