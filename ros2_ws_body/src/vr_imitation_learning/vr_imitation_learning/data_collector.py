#!/usr/bin/env python3
import os
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from geometry_msgs.msg import Vector3
from cv_bridge import CvBridge
import cv2
import csv
import numpy as np

class DataCollectorNode(Node):
    def __init__(self):
        super().__init__('data_collector')
        
        self.bridge = CvBridge()
        
        # Dataset directory setup
        self.dataset_dir = os.path.join(os.getcwd(), 'dataset')
        self.images_dir = os.path.join(self.dataset_dir, 'images')
        os.makedirs(self.images_dir, exist_ok=True)
        
        self.labels_file = os.path.join(self.dataset_dir, 'labels.csv')
        self.init_csv()

        self.latest_command = None
        self.frame_count = 0

        # Subscriptions
        self.cmd_sub = self.create_subscription(
            Vector3,
            '/vr_head_commands',
            self.cmd_callback,
            10
        )
        
        self.img_sub = self.create_subscription(
            Image,
            '/hospibot/thermal_raw',
            self.img_callback,
            10
        )
        
        self.get_logger().info('Data Collector Node has been started.')
        self.get_logger().info(f'Saving dataset to {self.dataset_dir}')

    def init_csv(self):
        # Create CSV and write header if it doesn't exist
        file_exists = os.path.isfile(self.labels_file)
        with open(self.labels_file, 'a', newline='') as csvfile:
            writer = csv.writer(csvfile)
            if not file_exists:
                writer.writerow(['filename', 'max_temp', 'avg_temp', 'pan', 'tilt'])

    def cmd_callback(self, msg):
        self.latest_command = msg

    def img_callback(self, msg):
        if self.latest_command is None:
            # Wait until we have at least one command before saving data
            return

        # 1. Clamp the VR angles
        # Pan: -90 to 90 degrees
        pan = max(-90.0, min(90.0, self.latest_command.x))
        # Tilt: -45 to 45 degrees
        tilt = max(-45.0, min(45.0, self.latest_command.y))
        
        # 2. Convert and save the thermal image
        try:
            # The topic is 32FC1. Use 'passthrough' to keep the float32 array
            cv_image = self.bridge.imgmsg_to_cv2(msg, desired_encoding='passthrough')
            
            # Extract temp stats from the raw float32 image
            max_temp = float(np.max(cv_image))
            avg_temp = float(np.mean(cv_image))
            
            # The user specified resolution as 192x168 in the prompt response
            # Note: We resize first (optional) or just save. The raw float32 might already be 192x168.
            cv_image = cv2.resize(cv_image, (192, 168))
            
            # Normalize to 0-255 grayscale for saving as JPG
            norm_image = cv2.normalize(cv_image, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
            
            filename = f"frame_{self.frame_count:06d}.jpg"
            img_path = os.path.join(self.images_dir, filename)
            cv2.imwrite(img_path, norm_image)
            
            # 3. Save the corresponding labels with temp stats
            with open(self.labels_file, 'a', newline='') as csvfile:
                writer = csv.writer(csvfile)
                writer.writerow([filename, max_temp, avg_temp, pan, tilt])
                
            self.frame_count += 1
            if self.frame_count % 100 == 0:
                self.get_logger().info(f'Saved {self.frame_count} frames.')

        except Exception as e:
            self.get_logger().error(f"Error processing thermal image: {e}")

def main(args=None):
    rclpy.init(args=args)
    node = DataCollectorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
