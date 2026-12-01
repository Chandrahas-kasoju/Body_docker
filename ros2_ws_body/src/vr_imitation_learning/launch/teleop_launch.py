"""Everything the VR headset needs: page server, secure rosbridge, head control and images.

On the operator's computer (as before):
    ros2 launch vr_imitation_learning teleop_launch.py
On Tele's body (started by the VR Teleoperation button):
    ros2 launch vr_imitation_learning teleop_launch.py cert_dir:=/root/ros2_ws/vr_certs rosbridge_port:=9091
The body keeps its plain rosbridge on 9090 for the driving page, so the VR one gets
its own port. The headset only allows VR on secure pages, hence the certificate; it
is created on first use if it does not exist yet.
"""
import os
import subprocess

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def ensure_certificate(cert_dir):
    cert, key = os.path.join(cert_dir, 'cert.pem'), os.path.join(cert_dir, 'key.pem')
    if not (os.path.exists(cert) and os.path.exists(key)):
        os.makedirs(cert_dir, exist_ok=True)
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                        '-out', cert, '-keyout', key, '-days', '3650', '-subj', '/CN=Tele VR'],
                       check=True, capture_output=True)
    return cert, key


def nodes(context):
    cert_dir = os.path.expanduser(LaunchConfiguration('cert_dir').perform(context))
    rosbridge_port = int(LaunchConfiguration('rosbridge_port').perform(context))
    web_port = int(LaunchConfiguration('web_port').perform(context))
    cert_path, key_path = ensure_certificate(cert_dir)

    return [
        Node(
            package='rosbridge_server',
            executable='rosbridge_websocket',
            name='vr_rosbridge_websocket',
            output='screen',
            parameters=[{
                'port': rosbridge_port,
                'certfile': cert_path,
                'keyfile': key_path
            }]
        ),
        Node(
            package='vr_imitation_learning',
            executable='vr_servo_controller',
            name='vr_servo_controller',
            output='screen'
        ),
        # Serves the VR page: the headset opens https://<this machine>:<web_port>/
        Node(
            package='vr_imitation_learning',
            executable='vr_web_server',
            name='vr_web_server',
            output='screen',
            parameters=[{
                'port': web_port,
                'rosbridge_port': rosbridge_port,
                'certfile': cert_path,
                'keyfile': key_path
            }]
        ),
        # Thermal image with the raw radar points drawn on it, for the second VR view
        Node(
            package='vr_imitation_learning',
            executable='thermal_radar_overlay',
            name='thermal_radar_overlay',
            output='screen'
        ),
        Node(
            package='image_transport',
            executable='republish',
            name='image_compressor',
            arguments=['raw', 'compressed'],
            remappings=[
                ('in', '/hospibot/image_raw'),
                ('out/compressed', '/hospibot/image_raw/compressed')
            ]
        ),
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('cert_dir', default_value='/home/chandrahas/Hospibot/imitation_learning',
                              description='Folder with cert.pem and key.pem (created if missing)'),
        DeclareLaunchArgument('rosbridge_port', default_value='9090'),
        DeclareLaunchArgument('web_port', default_value='4443'),
        OpaqueFunction(function=nodes),
    ])
