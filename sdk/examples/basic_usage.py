"""Minimal example: record one episode from a custom teleop loop and upload it.

Run with:
    TELEOP_API_URL=http://localhost:8000 TELEOP_ROBOT_API_KEY=rk_xxx python basic_usage.py
"""
import os
import time

import numpy as np

from teleop_uploader import EpisodeRecorder, TeleopClient


def get_camera_frame() -> np.ndarray:
    # Replace with your real camera read (must be RGB, HxWx3 uint8).
    return np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)


def get_action() -> list:
    # Replace with your real teleop action vector (e.g. joint deltas + gripper).
    return list(np.random.uniform(-1, 1, size=7))


def main():
    client = TeleopClient(
        api_url=os.environ["TELEOP_API_URL"],
        robot_api_key=os.environ["TELEOP_ROBOT_API_KEY"],
    )

    recorder = EpisodeRecorder(
        client,
        task_name="pick_and_place",
        operator="liam",
        camera_names=["front"],
        fps=30,
        tags=["demo"],
    )

    for _ in range(90):  # ~3 seconds at 30fps
        recorder.add_frame(
            images={"front": get_camera_frame()},
            action=get_action(),
        )
        time.sleep(1 / 30)

    episode_id = recorder.finish(success=True)
    print("uploaded episode:", episode_id)


if __name__ == "__main__":
    main()
