# System packages under an OrderWitness guest image, for a recipe that needs programs such as git.
#
# It adds the Debian packages of a recipe's system.lock to the recipe's base. The unchanged
# guest Containerfile then builds on the result, so a recipe without a lock is untouched.
# Each archive comes from Debian's dated snapshot archive and must match its SHA-256; apt sees
# only those files and has no package lists, so nothing is resolved at build time.
#
# Build from the recipe's directory, then pass the tag as the guest Containerfile's BASE_IMAGE:
#   docker build -f images/guest/System.Containerfile \
#     --build-arg BASE_IMAGE=<base from source.json> -t <tag>-system recipes/<name>
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

ARG SYSTEM_LOCK=system.lock
COPY ${SYSTEM_LOCK} /tmp/system.lock
RUN python - <<'PYTHON'
import hashlib
import os
import shutil
import subprocess
import time
import urllib.request

ARCHIVE = "https://snapshot.debian.org/archive/"
shutil.rmtree("/var/lib/apt/lists", ignore_errors=True)
machine = subprocess.check_output(["dpkg", "--print-architecture"]).decode().strip()
os.mkdir("/tmp/system")
files = []
for line in open("/tmp/system.lock"):
    if not line.strip() or line.startswith("#"):
        continue
    digest, path = line.split()
    if not path.endswith(("_all.deb", "_%s.deb" % machine)):
        continue
    for attempt in range(1, 6):
        try:
            with urllib.request.urlopen(ARCHIVE + path, timeout=120) as response:
                data = response.read()
            break
        except OSError:
            if attempt == 5:
                raise
            time.sleep(5 * attempt)
    if hashlib.sha256(data).hexdigest() != digest:
        raise SystemExit("wrong SHA-256 for " + path)
    name = "/tmp/system/%03d_%s.deb" % (len(files), machine)
    with open(name, "wb") as out:
        out.write(data)
    files.append(name)
if not files:
    raise SystemExit("the lock names no package for " + machine)
subprocess.check_call(
    ["apt-get", "install", "--yes", "--no-install-recommends"] + files,
    env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"),
)
PYTHON
RUN rm -rf /tmp/system /tmp/system.lock
