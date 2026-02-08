import struct

from sensor_msgs.msg import LaserScan


class LidarScanRepublisher:
    LIDAR_MAGIC = 0x4C494452  # 'LIDR'
    LIDAR_VERSION = 2
    LIDAR_HEADER_FMT = '<IHIiIfffffff'
    LIDAR_HEADER_SIZE = struct.calcsize(LIDAR_HEADER_FMT)

    def __init__(self, node, scan_topic: str, scan_frame_id: str):
        self._node = node
        self._scan_frame_id = scan_frame_id
        self._scan_pub = node.create_publisher(LaserScan, scan_topic, 10)

    def handle_frame(self, frame: bytes):
        if len(frame) < self.LIDAR_HEADER_SIZE:
            self._log_malformed(frame, reason='too short')
            return

        try:
            (
                magic,
                version,
                point_count,
                stamp_sec,
                stamp_nanosec,
                angle_min,
                angle_max,
                angle_increment,
                time_increment,
                scan_time,
                range_min,
                range_max,
            ) = struct.unpack_from(self.LIDAR_HEADER_FMT, frame, 0)
        except struct.error:
            self._log_malformed(frame, reason='failed to unpack header')
            return

        expected_size = self.LIDAR_HEADER_SIZE + point_count * 4
        if magic != self.LIDAR_MAGIC or version != self.LIDAR_VERSION:
            self._log_malformed(frame, magic=magic, version=version)
            return
        if len(frame) != expected_size:
            self._log_malformed(
                frame,
                magic=magic,
                version=version,
                reason=f'size mismatch (expected={expected_size})',
            )
            return

        try:
            ranges = struct.unpack_from(f'<{point_count}f', frame, self.LIDAR_HEADER_SIZE)
        except struct.error:
            self._log_malformed(frame, magic=magic, version=version, reason='failed to unpack payload')
            return

        scan = LaserScan()
        scan.header.stamp.sec = int(stamp_sec)
        scan.header.stamp.nanosec = int(stamp_nanosec)
        scan.header.frame_id = self._scan_frame_id
        scan.angle_min = float(angle_min)
        scan.angle_max = float(angle_max)
        scan.angle_increment = float(angle_increment)
        scan.time_increment = float(time_increment)
        scan.scan_time = float(scan_time)
        scan.range_min = float(range_min)
        scan.range_max = float(range_max)
        scan.ranges = list(ranges)
        self._scan_pub.publish(scan)

    def _log_malformed(self, frame: bytes, magic: int = 0, version: int = 0, reason: str = 'unknown'):
        head = frame[:8].hex(' ') if frame else ''
        self._node.get_logger().warn(
            f'Dropped malformed/unknown binary frame (len={len(frame)}, magic=0x{magic:08X}, '
            f'version={version}, reason={reason}, head={head})'
        )
