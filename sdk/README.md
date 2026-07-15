# teleop-uploader

Python SDK for robot control machines (ROS/ROS2 nodes or custom scripts) to
record a teleoperation episode and stream it to the dataset website.

## Install

```bash
pip install -e .
# or once published: pip install teleop-uploader
```

Requires Python 3.8+. Uses `opencv-python-headless` for video encoding and
`pyarrow` for the action/state parquet file, so it stays lightweight on
robot control machines that don't need a GUI.

## Getting a robot API key

An org admin creates the robot in the dashboard (or via `POST /robots`),
which returns a one-time API key (`rk_...`). Store it on the robot machine,
e.g. as `TELEOP_ROBOT_API_KEY` in the environment.

## Basic usage

```python
from teleop_uploader import TeleopClient, EpisodeRecorder

client = TeleopClient(api_url="https://your-domain/api", robot_api_key="rk_...")

recorder = EpisodeRecorder(
    client,
    task_name="pick_and_place",
    operator="liam",
    camera_names=["front", "wrist"],  # first camera is the primary/playback feed
    fps=30,
)

while not episode_done:
    recorder.add_frame(
        images={"front": front_rgb_frame, "wrist": wrist_rgb_frame},  # HxWx3 uint8, RGB
        action=action_vector,      # list/array of floats
        state=state_vector,        # optional
    )

episode_id = recorder.finish(success=True)
```

See `examples/basic_usage.py` for a runnable script and
`examples/ros2_node_example.py` for how this slots into a ROS2 node's
subscriber callbacks.

## What gets uploaded

- `video.mp4` -- primary camera, encoded locally with OpenCV
- `data.parquet` -- one row per frame: timestamp, frame index, `action_i`, `state_i`
- `thumbnail.jpg` -- first frame of the primary camera
- Extra cameras beyond the first are uploaded as `cam_<name>.mp4` but the
  MVP dashboard only plays back the primary feed today.

Frames+actions are buffered locally, then encoded and uploaded via
presigned URLs when you call `finish()` -- this is a "near-real-time"
pipeline (seconds to minutes after episode end), not a live video stream.

## Handling flaky robot networks

If the upload fails after retries, `finish()` does **not** raise -- it
leaves the encoded episode directory on disk under `~/.teleop_uploader/pending/`
and returns `None`. Retry later (e.g. from a cron job once connectivity is
back) with:

```bash
teleop-uploader flush-pending --api-url https://your-domain/api --robot-api-key rk_...
```
