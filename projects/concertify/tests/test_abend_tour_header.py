from pathlib import Path
import shutil
import subprocess


TEST_FILE = Path(__file__).with_name("abend_tour_header.test.cjs")


def test_abend_tour_header_javascript_behavior():
    node = shutil.which("node")
    assert node, "Node.js is required for the abend tour header behavior tests"
    result = subprocess.run(
        [node, "--test", str(TEST_FILE)],
        executable=node,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
