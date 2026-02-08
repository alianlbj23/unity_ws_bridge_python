import asyncio
import struct
import threading

import rclpy
from geometry_msgs.msg import Twist
from rclpy.node import Node
from std_msgs.msg import Float32MultiArray

import websockets
from unity_ws_bridge_python.lidar_scan_bridge import LidarScanRepublisher


class UnityWsBridge(Node):
    def __init__(self):
        super().__init__('unity_ws_bridge_python')

        # Parameters
        self.declare_parameter('host', '0.0.0.0')
        self.declare_parameter('port', 8767)
        self.declare_parameter('scan_topic', 'unity/scan')
        self.declare_parameter('scan_frame_id', 'laser')
        self.declare_parameter('rear_wheel_topic', '/car_C_rear_wheel')
        self.declare_parameter('cmd_vel_topic', '/cmd_vel')

        host = self.get_parameter('host').value
        port = self.get_parameter('port').value
        scan_topic = self.get_parameter('scan_topic').value
        self.scan_frame_id = self.get_parameter('scan_frame_id').value
        rear_wheel_topic = self.get_parameter('rear_wheel_topic').value
        cmd_vel_topic = self.get_parameter('cmd_vel_topic').value

        # ROS publishers / bridges / subscriptions
        self.lidar_bridge = LidarScanRepublisher(
            node=self,
            scan_topic=scan_topic,
            scan_frame_id=self.scan_frame_id,
        )
        self.rear_wheel_sub = self.create_subscription(
            Float32MultiArray,
            rear_wheel_topic,
            self._on_rear_wheel_msg,
            10,
        )
        self.cmd_vel_sub = self.create_subscription(
            Twist,
            cmd_vel_topic,
            self._on_cmd_vel_msg,
            10,
        )
        self._ws_clients = set()

        # Start websocket server in another thread
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(
            target=self._run_ws_server,
            args=(host, port),
            daemon=True
        )
        self.thread.start()

        self.get_logger().info(f'WebSocket server started at ws://{host}:{port}')

    def _run_ws_server(self, host, port):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._start_server(host, port))
        self.loop.run_forever()

    async def _start_server(self, host, port):
        await websockets.serve(self._ws_handler, host, port)

    async def _ws_handler(self, websocket):
        self.get_logger().info('Unity connected')
        self._ws_clients.add(websocket)

        try:
            async for message in websocket:
                if isinstance(message, str):
                    self.get_logger().debug('Ignored text frame')
                elif isinstance(message, bytes):
                    self.lidar_bridge.handle_frame(message)
        except websockets.exceptions.ConnectionClosed:
            self.get_logger().info('Unity disconnected')
        finally:
            self._ws_clients.discard(websocket)

    def _on_rear_wheel_msg(self, msg: Float32MultiArray):
        if not msg.data:
            return
        if not self.loop.is_running():
            return

        payload = struct.pack(f'<{len(msg.data)}f', *msg.data)
        asyncio.run_coroutine_threadsafe(self._broadcast_binary(payload), self.loop)

    def _on_cmd_vel_msg(self, msg: Twist):
        if not self.loop.is_running():
            return

        payload = struct.pack(
            '<6f',
            float(msg.linear.x),
            float(msg.linear.y),
            float(msg.linear.z),
            float(msg.angular.x),
            float(msg.angular.y),
            float(msg.angular.z),
        )
        asyncio.run_coroutine_threadsafe(self._broadcast_binary(payload), self.loop)

    async def _broadcast_binary(self, payload: bytes):
        disconnected = []
        for client in tuple(self._ws_clients):
            try:
                await client.send(payload)
            except websockets.exceptions.ConnectionClosed:
                disconnected.append(client)
        for client in disconnected:
            self._ws_clients.discard(client)


def main():
    rclpy.init()
    node = UnityWsBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    if node.loop.is_running():
        node.loop.call_soon_threadsafe(node.loop.stop)
    if node.thread.is_alive():
        node.thread.join(timeout=1.0)
    node.destroy_node()
    rclpy.shutdown()
