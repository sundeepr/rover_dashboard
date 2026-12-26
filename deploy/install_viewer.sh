#!/usr/bin/env bash
# Run as the desktop user (not with sudo): ./deploy/install_viewer.sh
# Installs viewer.py's requirements and starts it whenever this user logs in to the desktop.
set -euo pipefail
[[ $EUID -ne 0 ]] || { echo 'Run as the desktop user, without sudo.' >&2; exit 1; }
SOURCE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
sudo apt-get install -y python3-tk python3-opencv python3-pil python3-pil.imagetk python3-venv
python3 -m venv --system-site-packages "$SOURCE/.venv-viewer"
"$SOURCE/.venv-viewer/bin/pip" install eclipse-zenoh==1.10.1 msgpack==1.1.1

CONFIG_DIR=$HOME/.config/rover-viewer
mkdir -p "$CONFIG_DIR" "$HOME/.config/autostart"
if [[ ! -f "$CONFIG_DIR/viewer.env" ]]; then
    (umask 077; cat > "$CONFIG_DIR/viewer.env" <<'CONFIG'
# Leave a camera empty to show "No camera" in its section. Keep the single quotes.
# Characters such as @ : / # in the password must be percent-encoded (@ is %40).
CAMERA_PASSWORD=''
CAMERA1=''   # e.g. 'rtsp://admin:${CAMERA_PASSWORD}@10.0.1.101:554/video/live?channel=1&subtype=1'
CAMERA2=''
CAMERA3=''
NAME1='Front'
NAME2='Down'
NAME3='Rear'
IMU_INSTANCE=controller   # for the Jetson bno08x driver: imu
IMU_STREAM=imu            # for the Jetson bno08x driver: data
CONFIG
    )
fi
cat > "$HOME/.config/autostart/rover-viewer.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Rover view
Exec=/usr/bin/env bash "$SOURCE/deploy/run_viewer.sh"
X-GNOME-Autostart-enabled=true
DESKTOP
echo "Edit cameras in $CONFIG_DIR/viewer.env"
echo 'To start at boot, also turn on Automatic Login for this user in the desktop settings.'
