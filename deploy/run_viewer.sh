#!/usr/bin/env bash
# Start viewer.py with the settings in ~/.config/rover-viewer/viewer.env (used at login).
set -u
SOURCE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
CONFIG=${ROVER_VIEWER_CONFIG:-$HOME/.config/rover-viewer/viewer.env}
CAMERA_PASSWORD= CAMERA1= CAMERA2= CAMERA3=
NAME1='Camera 1' NAME2='Camera 2' NAME3='Camera 3'
IMU_INSTANCE=controller IMU_STREAM=imu
[[ -f "$CONFIG" ]] && source "$CONFIG"
export CAMERA_PASSWORD
# keep the screen on (X11 sessions)
command -v xset >/dev/null && { xset s off -dpms s noblank || true; }
# restart after a crash; Esc or q exits cleanly and stays closed
until "$SOURCE/.venv-viewer/bin/python" "$SOURCE/viewer.py" \
    --camera "$CAMERA1" --camera "$CAMERA2" --camera "$CAMERA3" \
    --name "$NAME1" --name "$NAME2" --name "$NAME3" \
    --imu-instance "$IMU_INSTANCE" --imu-stream "$IMU_STREAM"; do
    sleep 5
done
