"""Sketch of wiring EpisodeRecorder into a ROS2 node.

This is not a runnable node on its own -- it shows where add_frame() and
finish() go relative to your existing subscriber callbacks and
start/stop-episode service calls. Adapt topic names/types to your robot.
"""
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image, JointState

from teleop_uploader import EpisodeRecorder, TeleopClient


class EpisodeUploaderNode(Node):
    def __init__(self, api_url: str, robot_api_key: str):
        super().__init__("episode_uploader")
        self._bridge = CvBridge()
        self._client = TeleopClient(api_url=api_url, robot_api_key=robot_api_key)
        self._recorder = None
        self._latest_image = None

        self.create_subscription(Image, "/camera/front/image_raw", self._on_image, 10)
        self.create_subscription(JointState, "/teleop/action", self._on_action, 10)

    def _on_image(self, msg: Image):
        self._latest_image = self._bridge.imgmsg_to_cv2(msg, desired_encoding="rgb8")

    def _on_action(self, msg: JointState):
        if self._recorder is None or self._latest_image is None:
            return
        self._recorder.add_frame(
            images={"front": self._latest_image},
            action=list(msg.position),
        )

    def start_episode(self, task_name: str, operator: str = None):
        self._recorder = EpisodeRecorder(
            self._client, task_name=task_name, operator=operator, camera_names=["front"], fps=30
        )

    def stop_episode(self, success: bool = True):
        if self._recorder is None:
            return
        episode_id = self._recorder.finish(success=success)
        self.get_logger().info(f"uploaded episode: {episode_id}")
        self._recorder = None
