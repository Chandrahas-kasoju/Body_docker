#!/usr/bin/env python3
import http.server
import ssl
import os
import subprocess

# Generate a self-signed certificate if it doesn't exist
if not os.path.exists('cert.pem') or not os.path.exists('key.pem'):
    print("Generating self-signed certificate...")
    subprocess.run([
        'openssl', 'req', '-x509', '-newkey', 'rsa:4096', 
        '-nodes', '-out', 'cert.pem', '-keyout', 'key.pem', 
        '-days', '365', '-subj', '/CN=localhost'
    ])

server_address = ('0.0.0.0', 4443)
httpd = http.server.HTTPServer(server_address, http.server.SimpleHTTPRequestHandler)

context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain(certfile='cert.pem', keyfile='key.pem')
httpd.socket = context.wrap_socket(httpd.socket, server_side=True)

import socket

def get_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # doesn't even have to be reachable
        s.connect(('10.255.255.255', 1))
        IP = s.getsockname()[0]
    except Exception:
        IP = '127.0.0.1'
    finally:
        s.close()
    return IP

print(f"Serving HTTPS on port {server_address[1]}...")
local_ip = get_ip()
print(f"From Meta Quest browser, go EXACTLY to: https://{local_ip}:4443")
print("Then click through the folders: src -> vr_imitation_learning -> web -> vr_teleop.html")
print("Note: You will need to click 'Advanced' -> 'Proceed to [IP] (unsafe)' because the certificate is self-signed.")
httpd.serve_forever()
