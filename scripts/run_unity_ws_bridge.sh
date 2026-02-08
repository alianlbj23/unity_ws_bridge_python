#!/usr/bin/env bash
set -e

# =========================
# Args
# =========================
HOST=${1:-0.0.0.0}
PORT=${2:-8765}
ROS_DISTRO="jazzy"
PKG_NAME="unity_ws_bridge_python"

# =========================
# Find workspace root
# (search upward for src/<package>)
# =========================
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PKG_DIR="$(dirname "$SCRIPT_DIR")"
CUR_DIR="$PKG_DIR"
WS_DIR=""

while [ "$CUR_DIR" != "/" ]; do
  if [ -d "$CUR_DIR/src/$PKG_NAME" ]; then
    WS_DIR="$CUR_DIR"
    break
  fi
  CUR_DIR="$(dirname "$CUR_DIR")"
done

if [ -z "$WS_DIR" ]; then
  echo "[ERROR] ROS 2 workspace not found (missing src/$PKG_NAME)"
  exit 1
fi

echo "========================================"
echo " Unity WebSocket ROS 2 Bridge Launcher"
echo "----------------------------------------"
echo " Workspace : $WS_DIR"
echo " Package   : $PKG_NAME"
echo " Host      : $HOST"
echo " Port      : $PORT"
echo " ROS       : $ROS_DISTRO"
echo "========================================"

# =========================
# Source ROS 2
# =========================
if [ ! -f "/opt/ros/$ROS_DISTRO/setup.bash" ]; then
  echo "[ERROR] ROS 2 $ROS_DISTRO not found"
  exit 1
fi
source /opt/ros/$ROS_DISTRO/setup.bash

# =========================
# Python venv
# =========================
VENV_DIR="$WS_DIR/.venv"
if [ -d "$VENV_DIR" ]; then
  source "$VENV_DIR/bin/activate"
else
  echo "[WARN] Python venv not found at $VENV_DIR (skip)"
fi

# =========================
# Build workspace
# =========================
cd "$WS_DIR"

echo "[INFO] Running colcon build..."
colcon build --packages-select "$PKG_NAME"

# =========================
# Source workspace
# =========================
if [ ! -f "$WS_DIR/install/setup.bash" ]; then
  echo "[ERROR] Workspace setup not found: $WS_DIR/install/setup.bash"
  exit 1
fi
source "$WS_DIR/install/setup.bash"

# =========================
# Run node
# =========================
echo
echo "[INFO] Starting ${PKG_NAME}_node..."
echo

ros2 run "$PKG_NAME" "${PKG_NAME}_node" \
  --ros-args \
  -p host:="$HOST" \
  -p port:="$PORT"
