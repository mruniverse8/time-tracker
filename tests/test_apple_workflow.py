import os
import shutil
import subprocess

import pytest


def test_apple_script_workflows():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the Apple-script fixture")
    subprocess.run(
        [node, "tests/apple_workflow.cjs"], env={**os.environ, "TZ": "America/La_Paz"},
        check=True, timeout=15,
    )
