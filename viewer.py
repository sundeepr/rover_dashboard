#!/usr/bin/env python3
"""Full-screen rover view: three RTSP cameras and an IMU compass in a 2x2 grid.

    python3 viewer.py --camera 'rtsp://user:${CAMERA_PASSWORD}@10.0.1.101:554/...' \
                      --camera rtsp://... --camera rtsp://...

IMU data comes from SensorHub (by default the STM32 board's `controller/imu`).
Esc or q quits, F11 toggles full screen.
"""
from __future__ import annotations

import argparse
import math
import os
import threading
import time
import tkinter as tk

BG, PANEL, TEXT, DIM, RED = '#101418', '#1a2027', '#e8eef4', '#7d8b99', '#ff5c5c'
CAMERA_STALE_S = 3.0
IMU_STALE_S = 2.0
RETRY_S = 2.0
REFRESH_MS = 40  # 25 redraws per second


def number(value):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


def needle_point(cx, cy, radius, heading_deg):
    """Screen position for a compass bearing: 0 is up (north), 90 is right (east)."""
    angle = math.radians(heading_deg)
    return cx + radius * math.sin(angle), cy - radius * math.cos(angle)


class Camera:
    """Reads one stream in a thread and keeps only the newest frame."""

    def __init__(self, url):
        self.url = url
        self.frame = None
        self.arrival = 0.0
        self.stop = threading.Event()
        if url:
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        import cv2

        params = [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000]
        while not self.stop.is_set():
            capture = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG, params)
            try:
                while not self.stop.is_set():
                    ok, frame = capture.read()
                    if not ok:
                        break
                    self.frame, self.arrival = frame, time.monotonic()
            finally:
                capture.release()
            self.stop.wait(RETRY_S)

    def latest(self):
        if self.frame is None or time.monotonic() - self.arrival > CAMERA_STALE_S:
            return None
        return self.frame


class Imu:
    """The latest IMU message from SensorHub."""

    def __init__(self, router, topic):
        self.router, self.topic = router, topic
        self.hub = None
        self.reason = 'Connecting to SensorHub'
        threading.Thread(target=self._connect, daemon=True).start()

    def _connect(self):
        while self.hub is None:
            try:
                from vendor.sensorhub_client import Hub

                hub = Hub(self.router, connect_timeout=5)
                hub.watch(self.topic)
                self.hub = hub
            except Exception as exc:
                self.reason = f'SensorHub unavailable: {type(exc).__name__}'
                time.sleep(RETRY_S)

    def read(self):
        """(data, None), or (None, why there is nothing to show)."""
        if self.hub is None:
            return None, self.reason
        message = self.hub.fresh(self.topic, IMU_STALE_S)
        if message is None:
            return None, 'No IMU messages'
        if message.data.get('valid') is False:
            return None, 'IMU not responding'
        return message.data, None


class Viewer:
    def __init__(self, root, cameras, names, imu):
        self.root, self.cameras, self.names, self.imu = root, cameras, names, imu
        root.title('Rover view')
        root.configure(bg=BG)
        root.geometry('1280x720')
        self.panels = []
        for index in range(4):
            panel = tk.Canvas(root, bg=PANEL, highlightthickness=0)
            panel.grid(row=index // 2, column=index % 2, sticky='nsew', padx=2, pady=2)
            self.panels.append(panel)
        for i in range(2):
            root.rowconfigure(i, weight=1, uniform='row')
            root.columnconfigure(i, weight=1, uniform='column')
        self.drawn = [None] * 3  # what each camera panel currently shows
        self.photos = [None] * 3  # Tk drops images that nothing references
        root.bind('<Escape>', lambda _: root.destroy())
        root.bind('q', lambda _: root.destroy())
        root.bind('<F11>', lambda _: root.attributes(
            '-fullscreen', not root.attributes('-fullscreen')))

    def tick(self):
        for index in range(3):
            self.draw_camera(index)
        self.draw_compass()
        self.root.after(REFRESH_MS, self.tick)

    def draw_camera(self, index):
        panel, camera = self.panels[index], self.cameras[index]
        width, height = panel.winfo_width(), panel.winfo_height()
        frame = camera.latest()
        key = (camera.arrival if frame is not None else None, width, height)
        if key == self.drawn[index] or width < 10 or height < 10:
            return
        self.drawn[index] = key
        panel.delete('all')
        if frame is None:
            text = 'No signal' if camera.url else 'No camera'
            panel.create_text(width / 2, height / 2, text=text, fill=DIM, font=('Sans', 18))
        else:
            import cv2
            from PIL import Image, ImageTk

            scale = min(width / frame.shape[1], height / frame.shape[0])
            size = (max(1, int(frame.shape[1] * scale)), max(1, int(frame.shape[0] * scale)))
            rgb = cv2.cvtColor(cv2.resize(frame, size), cv2.COLOR_BGR2RGB)
            self.photos[index] = ImageTk.PhotoImage(Image.fromarray(rgb), master=panel)
            panel.create_image(width / 2, height / 2, image=self.photos[index])
        panel.create_text(10, 8, text=self.names[index], anchor='nw', fill=TEXT,
                          font=('Sans', 13, 'bold'))

    def draw_compass(self):
        panel = self.panels[3]
        width, height = panel.winfo_width(), panel.winfo_height()
        panel.delete('all')
        if width < 10 or height < 10:
            return
        data, reason = self.imu.read()
        data = data or {}
        heading = number(data.get('heading_deg'))
        cx, cy = width / 2, height * 0.45
        radius = max(20, min(width * 0.35, height * 0.34))
        size = max(9, int(radius / 9))
        panel.create_text(10, 8, text='IMU', anchor='nw', fill=TEXT, font=('Sans', 13, 'bold'))
        panel.create_oval(cx - radius, cy - radius, cx + radius, cy + radius,
                          outline=DIM, width=2)
        for bearing in range(0, 360, 15):
            inner = 0.90 if bearing % 45 == 0 else 0.95
            panel.create_line(*needle_point(cx, cy, radius * inner, bearing),
                              *needle_point(cx, cy, radius, bearing), fill=DIM)
        for bearing, label in zip(range(0, 360, 45), ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')):
            panel.create_text(*needle_point(cx, cy, radius * 0.76, bearing), text=label,
                              fill=RED if label == 'N' else TEXT, font=('Sans', size, 'bold'))
        if heading is not None:
            panel.create_line(cx, cy, *needle_point(cx, cy, radius * 0.62, heading),
                              fill=RED, width=6, arrow=tk.LAST, arrowshape=(18, 22, 8))
            panel.create_oval(cx - 6, cy - 6, cx + 6, cy + 6, fill=TEXT, outline='')
            title = f"{heading % 360:.0f}°  {data.get('compass') or ''}".strip()
        else:
            title = reason or 'Heading unavailable'
        y = cy + radius + size * 1.6
        panel.create_text(cx, y, text=title, fill=TEXT, font=('Sans', int(size * 1.4), 'bold'))
        euler = data.get('euler_deg') or {}
        accel = data.get('linear_accel_mps2') or {}

        def show(value, spec):
            return '--' if number(value) is None else format(value, spec)

        lines = (f"Roll {show(euler.get('roll'), '.1f')}°   "
                 f"Pitch {show(euler.get('pitch'), '.1f')}°   "
                 f"Yaw {show(euler.get('yaw'), '.1f')}°\n"
                 f"Linear accel (m/s²)  x {show(accel.get('x'), '+.2f')}  "
                 f"y {show(accel.get('y'), '+.2f')}  z {show(accel.get('z'), '+.2f')}")
        panel.create_text(cx, y + size * 2.6, text=lines, fill=DIM, justify='center',
                          font=('Sans', max(9, int(size * 0.85))))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--camera', action='append', default=[], metavar='URL',
                        help='RTSP URL; give up to three times. $VARIABLES are expanded')
    parser.add_argument('--name', action='append', default=[],
                        help='title for the camera in the same position')
    parser.add_argument('--router', default=os.environ.get('SENSORHUB_ROUTER'),
                        help='SensorHub router (default tcp/127.0.0.1:7447)')
    parser.add_argument('--imu-instance',
                        default=os.environ.get('SENSORHUB_IMU_INSTANCE', 'controller'))
    parser.add_argument('--imu-stream', default=os.environ.get('SENSORHUB_IMU_STREAM', 'imu'),
                        help="'imu' for the STM32 board, 'data' for the bno08x driver")
    parser.add_argument('--windowed', action='store_true', help='do not start full screen')
    args = parser.parse_args(argv)
    if len(args.camera) > 3 or len(args.name) > 3:
        parser.error('at most three cameras')
    args.camera = [os.path.expandvars(url) for url in args.camera]
    args.camera += [None] * (3 - len(args.camera))
    args.name += [f'Camera {i + 1}' for i in range(len(args.name), 3)]
    return args


def main():
    args = parse_args()
    # must be set before OpenCV opens a stream; TCP avoids smeared frames from lost packets
    os.environ.setdefault('OPENCV_FFMPEG_CAPTURE_OPTIONS', 'rtsp_transport;tcp')
    root = tk.Tk()
    imu = Imu(args.router, f'hub/sensors/{args.imu_instance}/{args.imu_stream}')
    cameras = [Camera(url) for url in args.camera]
    viewer = Viewer(root, cameras, args.name, imu)
    root.attributes('-fullscreen', not args.windowed)
    viewer.tick()
    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        for camera in cameras:
            camera.stop.set()


if __name__ == '__main__':
    main()
