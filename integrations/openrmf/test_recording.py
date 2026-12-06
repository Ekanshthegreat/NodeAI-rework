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
        import yaml
        from PIL import Image, ImageStat
        from ament_index_python.packages import get_package_share_directory
        output = Path("output")
        output.mkdir(exist_ok=True)
        processes, handles = [], []

        def start(name, command, display=":99"):
            handle = (output / (name + ".log")).open("w")
            handles.append(handle)
            environment = {**os.environ, "DISPLAY": display}
            process = subprocess.Popen(command, stdout=handle, stderr=subprocess.STDOUT,
                                       env=environment, start_new_session=True)
            processes.append(process)
            return process

        try:
            for number in (99, 100):
                display = start(f"display-{number}", ["Xvfb", f":{number}", "-screen", "0",
                                                     "1280x720x24", "-nolisten", "tcp"])
                for _ in range(100):
                    if display.poll() is not None:
                        self.fail(f"Virtual display {number} failed")
                    if subprocess.run(["xdpyinfo", "-display", f":{number}"], stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL).returncode == 0:
                        break
                    time.sleep(0.1)
                else:
                    self.fail(f"Virtual display {number} did not become ready")
            start("office", ["ros2", "launch", "rmf_demos_gz", "office.launch.xml", "headless:=true"])
            start("gazebo-view", ["gz", "sim", "--force-version", "8", "-g", "--gui-config", "tilted.config"])
            rviz = Path(get_package_share_directory("rmf_demos")) / "include/office/office.rviz"
            settings = yaml.safe_load(rviz.read_text())
            # Upstream saves a multi-monitor desktop position and dock byte array.
            # Reset it for the virtual display instead of restoring off-screen geometry.
            visualization = settings["Visualization Manager"]
            visualization["Views"]["Current"] = {
                "Class": "rviz_default_plugins/Orbit", "Name": "Office overview",
                "Distance": 32, "Pitch": 1.5706, "Yaw": 4.7124,
                "Focal Point": {"X": 14.2, "Y": -7.1, "Z": 0},
                "Target Frame": "<Fixed Frame>", "Near Clip Distance": 0.01,
            }
            # Keep upstream map/traffic displays, but discard the saved desktop panels.
            settings = {"Panels": [], "Visualization Manager": visualization,
                        "Preferences": {"PromptSaveOnExit": False},
                        "Window Geometry": {"Width": 1280, "Height": 720, "X": 0, "Y": 0}}
            rviz_config = output / "office.rviz"
            rviz_config.write_text(yaml.safe_dump(settings))
            # This demo's map coordinates are the simulator's world coordinates.
            # Give RViz an explicit TF root even when no Nav2 TF tree is running.
            start("map-frame", ["ros2", "run", "tf2_ros", "static_transform_publisher",
                                "--x", "0", "--y", "0", "--z", "0",
                                "--yaw", "0", "--pitch", "0", "--roll", "0",
                                "--frame-id", "world", "--child-frame-id", "map"])
            start("rviz-view", ["rviz2", "-d", str(rviz_config), "--ros-args", "-p", "use_sim_time:=true"], ":100")
            start("rosbag", ["ros2", "bag", "record", "-o", str(output / "rosbag"),
                             "/clock", "/fleet_states", "/task_api_requests", "/task_api_responses"])
            # A connected ROS graph can precede mesh loading by tens of seconds.
            # Check the scene region, excluding toolbars, before starting the task.
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                ready = []
                for name, display_number, threshold in (("scene", 99, 18), ("rviz", 100, 8)):
                    screenshot = output / (name + "-ready.png")
                    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", "1280x720",
                                    "-i", f":{display_number}", "-frames:v", "1", str(screenshot)], check=True, timeout=10)
                    with Image.open(screenshot) as frame:
                        variation = ImageStat.Stat(frame.convert("RGB").crop((160, 180, 1120, 620))).stddev
                    ready.append(max(variation) > threshold)
                if all(ready):
                    break
                time.sleep(2)
            else:
                self.fail("A view stayed blank; inspect scene-ready.png, rviz-ready.png and viewer logs")
            time.sleep(12)
            recording_start = time.monotonic()
            for name, display_number in (("office", 99), ("rviz", 100)):
                start(name + "-video", ["ffmpeg", "-y", "-f", "x11grab", "-video_size", "1280x720", "-framerate", "15",
                                       "-i", f":{display_number}", "-t", "300", "-c:v", "libx264", "-preset", "ultrafast",
                                       "-crf", "23", "-pix_fmt", "yuv420p", str(output / (name + ".mp4"))])
            (output / "recording.json").write_text(json.dumps({"wall_start": recording_start,
                     "gazebo_camera_pose": [4, -20, 19, 0, 0.85, 1.0], "views": ["office.mp4", "rviz.mp4"]}, indent=2))
            result = run(output)
            self.assertEqual(result["result"], "arrival_verified")
            time.sleep(5)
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
        for name in ("office", "rviz"):
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                    "-of", "json", str(output / (name + ".mp4"))],
                                   capture_output=True, text=True, check=True)
            self.assertGreater(float(json.loads(probe.stdout)["format"]["duration"]), 1)
