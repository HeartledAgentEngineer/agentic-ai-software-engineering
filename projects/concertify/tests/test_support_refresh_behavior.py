from pathlib import Path
import shutil
import subprocess


TEST_FILE = Path(__file__).with_name("support_refresh_behavior.test.cjs")


def test_support_refresh_javascript_behavior():
    node = shutil.which("node")
    assert node, "Node.js is required for the support refresh behavior tests"
    result = subprocess.run(
        [node, "--test", str(TEST_FILE)],
        executable=node,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
