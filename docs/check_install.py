"""Check the build instructions readers get on the home page."""

from html.parser import HTMLParser
from pathlib import Path
import re
import sys


class Setup(HTMLParser):
    in_setup = False
    in_pre = False
    commands = None

    def handle_starttag(self, tag, attrs):
        if tag == "section" and "setup" in dict(attrs).get("class", "").split():
            self.in_setup = True
        if self.in_setup and tag == "pre" and self.commands is None:
            self.in_pre = True
            self.commands = ""

    def handle_endtag(self, tag):
        if tag == "section":
            self.in_setup = False
        if tag == "pre":
            self.in_pre = False

    def handle_data(self, data):
        if self.in_pre:
            self.commands += data


page = Setup()
page.feed(Path(sys.argv[1]).read_text())
page.close()
guide = Path("install.md").read_text()
first = re.search(r"^```sh\n(.*?)\n```$", guide, re.M | re.S)
if not first or page.commands != first[1]:
    sys.exit("Expected the first shell block of install.md in the home page build section")
