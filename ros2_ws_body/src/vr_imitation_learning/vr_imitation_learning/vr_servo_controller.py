#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Vector3
from std_msgs.msg import Float64

class VRServoController(Node):
    def __init__(self):
        super().__init__('vr_servo_controller')

        self.declare_parameter('pan_topic', '/servo_command_pan')
        self.declare_parameter('tilt_topic', '/servo_command')
        self.declare_parameter('home_pan', 300.0)
        self.declare_parameter('home_tilt', 63.0)
        self.declare_parameter('pan_direction', -1.0)
        self.declare_parameter('tilt_direction', 1.0)

        pan_topic = self.get_parameter('pan_topic').value
        tilt_topic = self.get_parameter('tilt_topic').value
        
        self.home_pan = self.get_parameter('home_pan').value
        self.home_tilt = self.get_parameter('home_tilt').value
        self.pan_direction = self.get_parameter('pan_direction').value
        self.tilt_direction = self.get_parameter('tilt_direction').value

        self.pan_pub = self.create_publisher(Float64, pan_topic, 10)
        self.tilt_pub = self.create_publisher(Float64, tilt_topic, 10)

        self.sub = self.create_subscription(
            Vector3,
            '/vr_head_commands',
            self.vr_command_callback,
            10
        )
        
        self.get_logger().info('VR Servo Controller Node has started.')

    def vr_command_callback(self, msg):
        safety_engaged = (msg.z == 1.0)

        if safety_engaged:
            # Map VR angles to target motor angles
            target_pan = self.home_pan + (msg.x * self.pan_direction)
            target_tilt = self.home_tilt + (msg.y * self.tilt_direction)

            # The angle limits are handled directly by the actuator nodes now
            self.publish_commands(target_pan, target_tilt)
        else:
            # Safety off, return to home position
            self.publish_commands(self.home_pan, self.home_tilt)

    def publish_commands(self, pan_val, tilt_val):
        pan_msg = Float64()
        pan_msg.data = float(pan_val)
        self.pan_pub.publish(pan_msg)

        tilt_msg = Float64()
        tilt_msg.data = float(tilt_val)
        self.tilt_pub.publish(tilt_msg)

def main(args=None):
    rclpy.init(args=args)
    node = VRServoController()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()
