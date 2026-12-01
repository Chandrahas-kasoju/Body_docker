#!/usr/bin/env python3
"""Draws the raw radar points on the thermal image, for the VR headset.

Runs on the operator's computer, so it adds no load to the robot. It reads the
thermal image and the radar point cloud from the head, moves the points into the
camera's frame with the camera-radar calibration the head publishes on /tf_static,
and publishes the result as a JPEG that the VR page shows.
"""
import cv2
import numpy as np
import signal

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.time import Time
from cv_bridge import CvBridge
from sensor_msgs.msg import CameraInfo, CompressedImage, Image, PointCloud2
from sensor_msgs_py import point_cloud2
import tf2_ros

POINT_COLOR = (0, 255, 0)       # BGR: green, easy to see on the grayscale picture
OUTLINE_COLOR = (0, 0, 0)


class ThermalRadarOverlay(Node):

    def __init__(self):
        super().__init__('thermal_radar_overlay')
        # /hospibot/thermal_raw holds temperatures; it is shown here as a grayscale picture.
        # A colour image topic such as /hospibot/thermal_image works too.
        self.declare_parameter('image_topic', '/hospibot/thermal_raw')
        self.declare_parameter('radar_topic', '/radar_vitals/points')
        self.declare_parameter('camera_info_topic', '/hospibot/camera_info')
        self.declare_parameter('output_topic', '/vr/thermal_radar/compressed')
        self.declare_parameter('scale', 3)                 # The thermal image is small; enlarge it so the dots are crisp
        self.declare_parameter('max_rate_hz', 15.0)
        self.declare_parameter('jpeg_quality', 80)
        self.declare_parameter('point_radius_px', 5)       # Every point is drawn the same size, as in RViz
        self.declare_parameter('radar_timeout_s', 0.5)     # Older radar points are not drawn
        self.declare_parameter('show_range', False)        # Optionally write each point's distance next to it
        param = lambda name: self.get_parameter(name).value

        self.scale = int(param('scale'))
        self.min_period = 1.0 / float(param('max_rate_hz'))
        self.bridge = CvBridge()
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.camera = None       # (fx, fy, cx, cy)
        self.rotation = None     # Radar frame -> camera frame
        self.translation = None
        self.points = np.zeros((0, 4))
        self.points_time = 0.0
        self.last_output = 0.0

        self.create_subscription(CameraInfo, param('camera_info_topic'), self.camera_info_callback, 10)
        self.create_subscription(PointCloud2, param('radar_topic'), self.radar_callback, 10)
        self.create_subscription(Image, param('image_topic'), self.image_callback, 5)
        self.publisher = self.create_publisher(CompressedImage, param('output_topic'), 5)
        self.get_logger().info(f"Drawing {param('radar_topic')} on {param('image_topic')} -> {param('output_topic')}")

    def now(self):
        return self.get_clock().now().nanoseconds / 1e9

    def camera_info_callback(self, msg):
        self.camera = (msg.k[0], msg.k[4], msg.k[2], msg.k[5])

    def radar_callback(self, msg):
        if self.rotation is None and not self.read_calibration(msg.header.frame_id):
            return
        cloud = point_cloud2.read_points_numpy(msg, field_names=('x', 'y', 'z', 'velocity'), skip_nans=True)
        xyz = cloud[:, :3] @ self.rotation.T + self.translation
        self.points = np.c_[xyz, cloud[:, 3]]
        self.points_time = self.now()

    def read_calibration(self, radar_frame):
        """Reads the fixed camera-radar transform once. Returns False while it is not available yet."""
        try:
            t = self.tf_buffer.lookup_transform('thermal_camera_link', radar_frame, Time()).transform
        except tf2_ros.TransformException:
            self.get_logger().warn('Waiting for the camera-radar calibration on /tf_static...',
                                   throttle_duration_sec=5)
            return False
        x, y, z, w = t.rotation.x, t.rotation.y, t.rotation.z, t.rotation.w
        self.rotation = np.array([
            [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
        self.translation = np.array([t.translation.x, t.translation.y, t.translation.z])
        self.get_logger().info('Camera-radar calibration received.')
        return True

    def image_callback(self, msg):
        now = self.now()
        if now - self.last_output < self.min_period:
            return
        self.last_output = now
        image = self.to_picture(msg)
        k = self.scale
        image = cv2.resize(image, (image.shape[1] * k, image.shape[0] * k), interpolation=cv2.INTER_CUBIC)
        fresh = now - self.points_time < self.get_parameter('radar_timeout_s').value
        if self.camera is not None and fresh:
            self.draw_points(image)
        ok, jpeg = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, int(self.get_parameter('jpeg_quality').value)])
        if ok:
            out = CompressedImage()
            out.header = msg.header
            out.format = 'jpeg'
            out.data = jpeg.tobytes()
            self.publisher.publish(out)

    def to_picture(self, msg):
        """Turns the incoming image into a colour picture that can be drawn on."""
        if msg.encoding != '32FC1':
            return self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        # Temperatures: spread the scene's own range over black to white. The coldest
        # and hottest 1 % are cut off, so one hot spot does not make everything else dark.
        temperature = self.bridge.imgmsg_to_cv2(msg, desired_encoding='32FC1')
        low, high = np.percentile(temperature, (1, 99))
        gray = np.clip((temperature - low) / max(high - low, 0.5) * 255, 0, 255).astype(np.uint8)
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    def draw_points(self, image):
        """Draws every radar point from the topic as a plain dot, the way RViz shows them."""
        fx, fy, cx, cy = self.camera
        k = self.scale
        height, width = image.shape[:2]
        radius = int(self.get_parameter('point_radius_px').value)
        show_range = self.get_parameter('show_range').value
        for x, y, z, speed in self.points.tolist():
            if z <= 0.05:
                continue  # Behind the camera
            u, v = int((fx * x / z + cx) * k), int((fy * y / z + cy) * k)
            if not (0 <= u < width and 0 <= v < height):
                continue
            cv2.circle(image, (u, v), radius + 1, OUTLINE_COLOR, -1, cv2.LINE_AA)
            cv2.circle(image, (u, v), radius, POINT_COLOR, -1, cv2.LINE_AA)
            if show_range:
                position = (u + radius + 4, v + 5)
                cv2.putText(image, f'{z:.1f}m', position, cv2.FONT_HERSHEY_SIMPLEX, 0.17 * k, OUTLINE_COLOR, k + 1, cv2.LINE_AA)
                cv2.putText(image, f'{z:.1f}m', position, cv2.FONT_HERSHEY_SIMPLEX, 0.17 * k, POINT_COLOR, 1, cv2.LINE_AA)


def main(args=None):
    rclpy.init(args=args)
    node = ThermalRadarOverlay()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass  # Ctrl-C: stop quietly
    finally:
        # Ctrl-C reaches the node from both the terminal and ros2 launch; finish cleaning up anyway
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
