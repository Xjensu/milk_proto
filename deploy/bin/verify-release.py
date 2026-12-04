#!/usr/bin/env python3
"""Verify effective Compose image selectors and resolve their registry digests."""
import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "RELEASE.json"


def fail(message: str) -> None:
    print(f"Release verification failed: {message}", file=sys.stderr)
    raise SystemExit(1)


if not MANIFEST.is_file():
    fail("RELEASE.json is missing; run this from an extracted release archive")

try:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError) as error:
    fail(f"cannot read RELEASE.json ({error.__class__.__name__})")

if not isinstance(manifest, dict):
    fail("RELEASE.json must contain a JSON object")

images = manifest.get("runtime_images")
sources = manifest.get("sources")
if not isinstance(images, list) or not images or not all(
    isinstance(image, str) and image for image in images
):
    fail("RELEASE.json has no valid runtime_images list")
if not isinstance(sources, dict) or not sources:
    fail("RELEASE.json has no source revision record")
dirty = [name for name, source in sources.items() if not isinstance(source, dict) or source.get("dirty") is not False]
if dirty:
    fail("release source worktrees are not clean: " + ", ".join(sorted(dirty)))

if not (ROOT / ".env.local").is_file():
    fail(".env.local is missing; configure the production environment before verifying selectors")
if not (ROOT / "deploy/generated/compose.env").is_file():
    fail("deploy/generated/compose.env is missing; run deploy/bin/prepare-discovery.py first")

try:
    compose = subprocess.run(
        ["./deploy/bin/compose.sh", "config", "--images"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
except OSError as error:
    fail(f"cannot run Docker Compose ({error.__class__.__name__})")
if compose.returncode:
    fail("cannot render Compose image selectors; check the private environment and Docker Compose")
effective = {line.strip() for line in compose.stdout.splitlines() if line.strip()}
expected = set(images)
if effective != expected:
    missing = sorted(expected - effective)
    extra = sorted(effective - expected)
    details = []
    if missing:
        details.append("missing: " + ", ".join(missing))
    if extra:
        details.append("unexpected: " + ", ".join(extra))
    fail("effective Compose images differ from RELEASE.json (" + "; ".join(details) + ")")

digest_pattern = re.compile(r"^Digest:\s+(sha256:[0-9a-f]{64})\s*$", re.MULTILINE)
resolved = []
for image in sorted(expected):
    try:
        inspect = subprocess.run(
            ["docker", "buildx", "imagetools", "inspect", image],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        fail(f"cannot inspect registry images ({error.__class__.__name__})")
    if inspect.returncode:
        fail(f"registry image is unavailable or inaccessible: {image}")
    match = digest_pattern.search(inspect.stdout)
    if not match:
        fail(f"registry returned no manifest digest for: {image}")
    resolved.append((image, match.group(1)))

print(f"Verified release {manifest.get('tag', '(untagged)')} against effective Compose configuration.")
print("Registry manifest digests:")
for image, digest in resolved:
    print(f"{image}\t{digest}")
