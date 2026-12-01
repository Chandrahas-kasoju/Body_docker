from setuptools import find_packages, setup

package_name = 'vr_imitation_learning'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', ['launch/teleop_launch.py']),
        ('share/' + package_name + '/web', ['web/vr_teleop.html']),
        ('share/' + package_name + '/scripts', ['scripts/serve_https.py']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='chandrahas',
    maintainer_email='kasoju.chandrahas@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'data_collector = vr_imitation_learning.data_collector:main',
            'vr_servo_controller = vr_imitation_learning.vr_servo_controller:main',
            'thermal_radar_overlay = vr_imitation_learning.thermal_radar_overlay:main',
            'vr_web_server = vr_imitation_learning.vr_web_server:main',
        ],
    },
)
