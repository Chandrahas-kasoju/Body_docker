#!/usr/bin/env python3
"""Serves the VR page over HTTPS, so the headset can open it with one address.

Started by teleop_launch.py. The page is then at https://<this computer>:4443/
with no folders to click through. The headset only allows VR on secure pages,
which is why this uses the same certificate as the rosbridge connection.
"""
import functools
import os
import socket
import ssl
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import signal

import rclpy
from rclpy.executors import ExternalShutdownException
from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node

PAGE = 'vr_teleop.html'


class PageHandler(SimpleHTTPRequestHandler):

    rosbridge_port = 9090

    def do_GET(self):
        if self.path == '/config.js':
            # Tells the page which port the secure rosbridge listens on
            body = f'window.ROSBRIDGE_PORT = {self.rosbridge_port};\n'.encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/javascript')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path in ('/', '/index.html'):
            self.path = '/' + PAGE
        super().do_GET()

    def end_headers(self):
        # Always hand out the current page, never one the headset stored earlier
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *args):
        pass


def local_ip():
    """The address other devices on the network reach this computer at."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))  # Nothing is sent; this only picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


class VRWebServer(Node):

    def __init__(self):
        super().__init__('vr_web_server')
        self.declare_parameter('port', 4443)
        self.declare_parameter('rosbridge_port', 9090)
        self.declare_parameter('certfile', '')
        self.declare_parameter('keyfile', '')
        self.declare_parameter('web_dir', os.path.join(get_package_share_directory('vr_imitation_learning'), 'web'))
        port = self.get_parameter('port').value
        certfile, keyfile = self.get_parameter('certfile').value, self.get_parameter('keyfile').value
        web_dir = self.get_parameter('web_dir').value

        if not os.path.exists(os.path.join(web_dir, PAGE)):
            raise FileNotFoundError(f'{PAGE} not found in {web_dir}')
        if not (os.path.exists(certfile) and os.path.exists(keyfile)):
            raise FileNotFoundError(f'Certificate not found: {certfile} / {keyfile}')

        ThreadingHTTPServer.allow_reuse_address = True
        PageHandler.rosbridge_port = int(self.get_parameter('rosbridge_port').value)
        self.server = ThreadingHTTPServer(('0.0.0.0', port), functools.partial(PageHandler, directory=web_dir))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certfile=certfile, keyfile=keyfile)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.get_logger().info(f'VR page: open https://{local_ip()}:{port}/ in the headset')


def main(args=None):
    rclpy.init(args=args)
    node = VRWebServer()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass  # Ctrl-C: stop quietly
    finally:
        # Ctrl-C reaches the node from both the terminal and ros2 launch; finish cleaning up anyway
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        threading.Thread(target=node.server.shutdown, daemon=True).start()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
