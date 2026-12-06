"""Cloud integration test. Run through the manifest, inside the pinned ROS image."""
import json
import os
import signal
import subprocess
import time
import unittest
from pathlib import Path


@unittest.skipUnless(os.environ.get("NODEAI_OPENRMF_RUN") == "1", "Requires the ROS/Gazebo recording container")
class OfficeRecording(unittest.TestCase):
    def test_patrol_and_record(self):
        from office_client import run
        output = Path("output")
        output.mkdir(exist_ok=True)
        processes, handles = [], []

        def start(name, command):
            handle = (output / (name + ".log")).open("w")
            handles.append(handle)
            process = subprocess.Popen(command, stdout=handle, stderr=subprocess.STDOUT, start_new_session=True)
            processes.append(process)
            return process

        try:
            display = start("display", ["Xvfb", ":99", "-screen", "0", "1280x720x24", "-nolisten", "tcp"])
            for _ in range(100):
                if display.poll() is not None:
                    self.fail("Virtual display failed; see display.log")
                if subprocess.run(["xdpyinfo", "-display", ":99"], stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL).returncode == 0:
                    break
                time.sleep(0.1)
            else:
                self.fail("Virtual display did not become ready")
            start("office", ["ros2", "launch", "rmf_demos_gz", "office.launch.xml", "headless:=false"])
            start("rosbag", ["ros2", "bag", "record", "-o", str(output / "rosbag"),
                             "/clock", "/fleet_states", "/task_api_requests", "/task_api_responses"])
            start("video", ["ffmpeg", "-y", "-f", "x11grab", "-video_size", "1280x720", "-framerate", "15",
                            "-i", ":99", "-t", "360", "-c:v", "libx264", "-preset", "ultrafast",
                            "-crf", "23", "-pix_fmt", "yuv420p", str(output / "office.mp4")])
            result = run(output)
            self.assertEqual(result["result"], "arrival_verified")
        finally:
            # Stop the recorder first so MP4 metadata is finalized before display teardown.
            for process in reversed(processes):
                if process.poll() is None:
                    try:
                        os.killpg(process.pid, signal.SIGINT)
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait(timeout=5)
                    except ProcessLookupError:
                        pass
            for handle in handles:
                handle.close()
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "json", str(output / "office.mp4")],
                               capture_output=True, text=True, check=True)
        self.assertGreater(float(json.loads(probe.stdout)["format"]["duration"]), 1)
