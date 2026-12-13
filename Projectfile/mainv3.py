import sys
import platform
from collections import deque
import threading
import cv2
import time
import math
import mediapipe as mp
import numpy as np
from ctypes import POINTER, cast
from comtypes import CLSCTX_ALL, CoInitialize, CoUninitialize
from comtypes.client import CreateObject
from comtypes import GUID

# Kivy Imports
from kivy.app import App
from kivy.clock import Clock
from kivy.graphics.texture import Texture
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.widget import Widget
from kivy.lang import Builder
from kivy.properties import StringProperty, NumericProperty, ListProperty, ObjectProperty, BooleanProperty
from kivy.core.window import Window
from kivy.uix.spinner import Spinner

# --- OS CHECK ---
if platform.system() != "Windows":
    raise SystemExit("This script runs only on Windows.")

try:
    from pycaw.pycaw import IAudioEndpointVolume, IMMDeviceEnumerator, AudioUtilities, ISimpleAudioVolume
except ImportError:
    raise SystemExit("Install required packages: pip install pycaw comtypes kivy opencv-python mediapipe")

# --- CONFIG ---
eRender = 0
eCapture = 1 
eConsole = 0
GUID_MMDEVICE = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"

# --- TUNING PARAMETERS ---
TARGET_FPS = 30
MIN_DETECTION_CONF = 0.7      # MediaPipe detection confidence
MIN_TRACKING_CONF = 0.5       # MediaPipe tracking confidence
LOCK_ZONE_MAX_X = 0.55        # Lock zone: wrist x below this value (normalized)
VOLUME_ZONE_MIN_X = 0.4       # Volume zone: wrist x above this value (normalized)
ANGLE_MIN_DEG = 20            # Thumb-index angle mapped to 0% volume
ANGLE_MAX_DEG = 80            # Thumb-index angle mapped to 100% volume
SMOOTH_ALPHA = 0.1            # EMA smoothing factor
DEAD_ZONE_PCT = 2             # Volume below this value is treated as mute
LOCK_HOLD_SECONDS = 0.5       # Hold time required to toggle the lock
MIN_VOLUME_STEP = 0.5         # Minimum change (%) before updating Windows
SESSION_CACHE_SECONDS = 1.0   # Audio session cache duration
FPS_REPORT_SECONDS = 5        # FPS log interval
MODEL_COMPLEXITY = 0          # MediaPipe hand model (0 = fast, 1 = accurate)
CAM_WIDTH = 640
CAM_HEIGHT = 480
ANGLE_MEDIAN_WINDOW = 5       # Median filter window (frames)
ANGLE_DEADBAND_DEG = 1.5      # Minimum angle change to register

# --- CUSTOM WIDGET ---
class CurvedNeonBox(Widget):
    glow_color = ListProperty([0, 1, 1, 1])

# --- KIVY KV DESIGN ---
KV = '''
#:import hex kivy.utils.get_color_from_hex

<CurvedNeonBox>:
    canvas.before:
        Color:
            rgba: (self.glow_color[0], self.glow_color[1], self.glow_color[2], 0.15)
        RoundedRectangle:
            pos: (self.x - 2, self.y - 2)
            size: (self.width + 4, self.height + 4)
            radius: [15,]
        Color:
            rgba: self.glow_color
        Line:
            width: 1.2
            rounded_rectangle: (self.x, self.y, self.width, self.height, 15)

<MainUI>:
    mode_spinner: mode_spinner_id
    device_spinner: device_spinner_id

    canvas.before:
        Color:
            rgba: hex('#020205')
        Rectangle:
            pos: self.pos
            size: self.size
        # Center Divider Line to show Zones
        Color:
            rgba: (1, 1, 1, 0.1)
        Line:
            points: (self.width * 0.58, self.height * 0.1, self.width * 0.58, self.height * 0.9)
            dash_length: 10
            dash_offset: 5

    # --- TOP HEADER ---
    Label:
        text: "AirVolume - GESTURE CONTROL CENTER"
        font_size: '32sp'
        font_name: 'Roboto'
        bold: True
        color: hex('#00FFFF')
        pos_hint: {'center_x': 0.5, 'top': 0.98}
        size_hint: (None, None)
        size: (400, 50)
        canvas.before:
            Color:
                rgba: (0, 1, 1, 0.05)
            RoundedRectangle:
                pos: (self.center_x - 200, self.y)
                size: (400, 50)
                radius: [10,]

    Label:
        text: "Team: Oviya | Rashad | Dhanush | Girija"
        font_size: '12sp'
        letter_spacing: 1.5
        color: hex('#0088AA')
        pos_hint: {'center_x': 0.5, 'top': 0.92}
        size_hint: (None, None)
        size: (300, 30)

    # --- LEFT PANEL (LOGS) ---
    FloatLayout:
        pos_hint: {'x': 0.02, 'center_y': 0.48}
        size_hint: (0.34, 0.8)
        
        CurvedNeonBox:
            pos_hint: {'x': 0, 'y': 0}
            size_hint: (1, 1)
            glow_color: (0, 1, 0.5, 1) # Spring Green

        Label:
            text: "/// SYSTEM_LOGS"
            color: hex('#00FF88')
            pos_hint: {'x': 0.05, 'top': 0.96}
            size_hint: (0.9, 0.05)
            text_size: self.size
            halign: 'left'
            valign: 'middle'
            bold: True
            font_size: '12sp'

        Label:
            text: root.log_text
            markup: True 
            font_size: '11sp'
            font_name: 'Roboto'
            line_height: 1.3
            pos_hint: {'x': 0.05, 'top': 0.89}
            size_hint: (0.9, 0.85)
            text_size: self.size
            halign: 'left'
            valign: 'top'

    # --- CENTER PANEL (CAMERA) ---
    FloatLayout:
        pos_hint: {'center_x': 0.58, 'center_y': 0.48}
        size_hint: (0.38, 0.8)

        CurvedNeonBox:
            pos_hint: {'x': 0, 'y': 0}
            size_hint: (1, 1)
            glow_color: (0, 1, 1, 1) # Cyan

        Image:
            id: cam_feed
            allow_stretch: True
            keep_ratio: False
            size_hint: (0.94, 0.94)
            pos_hint: {'center_x': 0.5, 'center_y': 0.5}
            canvas.before:
                Color:
                    rgba: (0, 0, 0, 0.8)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [10,]

        # --- LOCK INDICATOR OVERLAY ---
        Label:
            text: "LOCKED" if root.is_locked else "UNLOCKED"
            font_size: '14sp'
            bold: True
            color: (1, 0, 0, 1) if root.is_locked else (0, 1, 0, 1)
            pos_hint: {'right': 0.95, 'top': 0.95}
            size_hint: (None, None)
            size: (100, 30)
            canvas.before:
                Color:
                    rgba: (0, 0, 0, 0.6)
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [5,]
                Color:
                    rgba: (1, 0, 0, 1) if root.is_locked else (0, 1, 0, 1)
                Line:
                    width: 1.5
                    rounded_rectangle: (self.x, self.y, self.width, self.height, 5)

        # --- ZONE INDICATORS ---
        Label:
            text: "LOCK ZONE (LEFT)"
            font_size: '10sp'
            color: (1, 1, 1, 0.3)
            pos_hint: {'x': 0.05, 'bottom': 0.05}
        
        Label:
            text: "VOLUME ZONE (RIGHT)"
            font_size: '10sp'
            color: (1, 1, 1, 0.3)
            pos_hint: {'right': 0.95, 'bottom': 0.05}

    # --- RIGHT PANEL (CONTROLS) ---
    FloatLayout:
        pos_hint: {'right': 0.98, 'center_y': 0.48}
        size_hint: (0.18, 0.8)

        CurvedNeonBox:
            pos_hint: {'x': 0, 'y': 0}
            size_hint: (1, 1)
            glow_color: (1, 0, 0.5, 1) # Magenta

        BoxLayout:
            orientation: 'vertical'
            pos_hint: {'center_x': 0.5, 'center_y': 0.5}
            size_hint: (0.9, 0.95)
            spacing: 5
            padding: 5

            Label:
                text: "SETTINGS"
                font_size: '14sp'
                bold: True
                color: hex('#FF00AA')
                size_hint_y: 0.05
                canvas.before:
                    Color:
                        rgba: (1, 0, 0.5, 0.1)
                    Rectangle:
                        pos: self.pos
                        size: self.size

            Label:
                text: "AUDIO DEVICE"
                font_size: '10sp'
                bold: True
                color: hex('#AAAAAA')
                size_hint_y: 0.05
                valign: 'bottom'

            Spinner:
                id: device_spinner_id
                text: 'Output (Speakers)'
                values: ['Output (Speakers)', 'Input (Microphone)']
                size_hint_y: 0.1
                background_normal: ''
                background_color: (0.1, 0.1, 0.2, 1)
                color: (0, 1, 0.8, 1)
                font_size: '11sp'
                bold: True
                on_text: root.on_device_change(self.text)
                canvas.after:
                    Color:
                        rgba: (0, 1, 1, 0.3)
                    Line:
                        width: 1
                        rounded_rectangle: (self.x, self.y, self.width, self.height, 5)

            Label:
                text: "TARGET APP"
                font_size: '10sp'
                bold: True
                color: hex('#AAAAAA')
                size_hint_y: 0.05
                valign: 'bottom'

            Spinner:
                id: mode_spinner_id
                text: 'Master Volume'
                values: ['Master Volume', 'chrome.exe', 'Crisp.exe', 'Discord.exe']
                size_hint_y: 0.1
                background_normal: ''
                background_color: (0.1, 0.1, 0.2, 1)
                color: (1, 0, 1, 1)
                font_size: '11sp'
                bold: True
                canvas.after:
                    Color:
                        rgba: (1, 0, 1, 0.3)
                    Line:
                        width: 1
                        rounded_rectangle: (self.x, self.y, self.width, self.height, 5)

            Widget:
                size_hint_y: 0.05

            Label:
                text: "GESTURE ANGLE"
                font_size: '9sp'
                color: hex('#AAAAAA')
                size_hint_y: 0.05

            Label:
                text: str(int(root.current_angle)) + "°"
                font_size: '22sp'
                bold: True
                color: hex('#00FFFF')
                size_hint_y: 0.08

            Label:
                text: str(int(root.volume_percent)) + "%"
                font_size: '48sp'
                bold: True
                color: hex('#FFFFFF')
                size_hint_y: 0.15
                
            Label:
                text: "GAIN LEVEL"
                font_size: '9sp'
                bold: True
                color: hex('#AAAAAA')
                size_hint_y: 0.05

            Widget:
                id: vol_bar_bg
                size_hint_y: 0.05
                canvas:
                    Color:
                        rgba: (0.15, 0.15, 0.15, 1)
                    RoundedRectangle:
                        pos: self.pos
                        size: self.size
                        radius: [3,]
                    Color:
                        rgba: (0, 1, 0.5, 1)
                    RoundedRectangle:
                        pos: self.pos
                        size: (self.width * (root.volume_percent / 100), self.height)
                        radius: [3,]

            Label:
                text: "FPS  " + str(int(root.fps))
                font_size: '11sp'
                bold: True
                color: hex('#FFFF00')
                size_hint_y: 0.05

            Button:
                id: status_btn
                text: "LOCKED" if root.is_locked else "ACTIVE"
                font_size: '12sp'
                bold: True
                background_color: (0,0,0,0)
                color: (1, 0.2, 0.2, 1) if root.is_locked else (0.2, 1, 0.5, 1)
                size_hint_y: 0.12
                canvas.before:
                    Color:
                        rgba: (0.8, 0, 0, 0.15) if root.is_locked else (0, 0.8, 0.2, 0.15)
                    RoundedRectangle:
                        pos: self.pos
                        size: self.size
                        radius: [6,]
                    Color:
                        rgba: (1, 0, 0, 0.8) if root.is_locked else (0, 1, 0, 0.8)
                    Line:
                        width: 1
                        rounded_rectangle: (self.x, self.y, self.width, self.height, 6)
'''

# --- AUDIO HELPERS ---
def _create_mmdevice_enumerator():
    try:
        return CreateObject("MMDeviceEnumerator.MMDeviceEnumerator", interface=IMMDeviceEnumerator)
    except Exception:
        clsid = GUID(GUID_MMDEVICE)
        return CreateObject(clsid, interface=IMMDeviceEnumerator)

def _get_new_interface(data_flow_type):
    enumerator = _create_mmdevice_enumerator()
    default_device = enumerator.GetDefaultAudioEndpoint(data_flow_type, eConsole)
    iface = default_device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(iface, POINTER(IAudioEndpointVolume))

def _percent_to_scalar(p):
    return max(0.0, min(1.0, p / 100.0))

class CameraStream:
    """Threaded webcam reader that returns the latest frame."""

    def __init__(self, index, width, height, fps):
        # DirectShow backend with MJPG for faster capture on Windows
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            self.cap = cv2.VideoCapture(index)  # Fallback to the default backend
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Keep only the latest frame
        self._lock = threading.Lock()
        self._frame = None
        self._running = self.cap.isOpened()
        self._thread = threading.Thread(target=self._reader, daemon=True)
        if self._running:
            self._thread.start()

    def _reader(self):
        while self._running:
            ok, frame = self.cap.read()
            if ok:
                with self._lock:
                    self._frame = frame
            else:
                time.sleep(0.01)

    def isOpened(self):
        return self.cap.isOpened()

    def read(self):
        with self._lock:
            frame, self._frame = self._frame, None  # Each frame is returned once
        return (frame is not None), frame

    def release(self):
        self._running = False
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self.cap.release()


class MainUI(FloatLayout):
    log_text = StringProperty("[color=#888888]Initializing AI Core...[/color]\n")
    volume_percent = NumericProperty(0)
    current_angle = NumericProperty(0)
    is_locked = BooleanProperty(False) 
    mode_spinner = ObjectProperty(None)
    device_spinner = ObjectProperty(None)
    fps = NumericProperty(0)
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.log_list = [] 
        self.smooth_vol = 0 
        self.volume_interface = None
        self.current_data_flow = eRender 
        self.prev_time = 0
        self.frame_counter = 0  
        self.hand_present_prev = False
        # Angle filter
        self.angle_history = deque(maxlen=ANGLE_MEDIAN_WINDOW)
        self.angle_last_time = 0.0
        self.angle_last_value = 0.0
        # FPS statistics
        self.fps_smooth = 0.0
        self.fps_min = None
        self.fps_sum = 0.0
        self.fps_count = 0
        self.fps_last_report = time.perf_counter()
        # Lock gesture debounce
        self.lock_pending = None
        self.lock_pending_since = 0.0
        # Volume update throttling
        self.last_applied_vol = -1.0
        self.last_applied_mode = None
        # Texture, audio session cache and error log
        self.texture = None
        self._sessions = []
        self._sessions_time = 0.0
        self._err_last = {}
        
        self.add_log("SYS", "UI Loaded successfully.", "FFFFFF")
        Clock.schedule_once(self.start_resources, 0.1)

    def start_resources(self, dt):
        try:
            self.add_log("INIT", "Connecting to Audio API...", "00FFFF")
            CoInitialize()
            self.volume_interface = _get_new_interface(self.current_data_flow)
            self.add_log("OK", "Audio Endpoint Connected.", "00FF00")
            self.sync_volume_from_system()
            
            self.add_log("INIT", "Starting Computer Vision...", "00FFFF")
            self.capture = CameraStream(0, CAM_WIDTH, CAM_HEIGHT, TARGET_FPS)
            
            if not self.capture.isOpened():
                self.add_log("ERR", "Camera Not Found!", "FF0000")
            else:
                self.add_log("OK", "Camera Active.", "00FF00")

            self.mp_hands = mp.solutions.hands
            self.hands = self.mp_hands.Hands(
                max_num_hands=2,
                model_complexity=MODEL_COMPLEXITY,
                min_detection_confidence=MIN_DETECTION_CONF,
                min_tracking_confidence=MIN_TRACKING_CONF
            )
            
            Clock.schedule_interval(self.update, 1.0 / TARGET_FPS)
            
        except Exception as e:
            self.add_log("CRIT", str(e), "FF0000")

    def sync_volume_from_system(self):
        """Initialize smoothing from the current system volume."""
        try:
            current = self.volume_interface.GetMasterVolumeLevelScalar() * 100.0
            self.smooth_vol = current
            self.volume_percent = float(current)
            self.last_applied_vol = -1.0
            self.add_log("SYNC", f"System volume = {int(current)}%", "00FFFF")
        except Exception as e:
            self.report_error("sync volume", e)

    def report_error(self, key, err):
        """Log an error at most once every 5 seconds per key."""
        now = time.time()
        if now - self._err_last.get(key, 0) > 5:
            self._err_last[key] = now
            self.add_log("ERR", f"{key}: {err}", "FF0000")

    def on_device_change(self, text):
        try:
            if "Speakers" in text:
                self.current_data_flow = eRender 
                self.add_log("CFG", "Switched to: SPEAKERS", "FFAA00")
            else:
                self.current_data_flow = eCapture 
                self.add_log("CFG", "Switched to: MICROPHONE", "FFAA00")
            self.volume_interface = _get_new_interface(self.current_data_flow)
            self.sync_volume_from_system()
        except Exception as e:
            self.add_log("ERR", f"Device Switch Failed: {e}", "FF0000")

    def add_log(self, tag, msg, color_hex):
        from datetime import datetime
        time_str = datetime.now().strftime("%H:%M:%S")
        new_entry = f"[color=#555555]{time_str}[/color] [b][color=#{color_hex}]{tag}:[/color][/b] {msg}"
        self.log_list.insert(0, new_entry)
        if len(self.log_list) > 18: 
            self.log_list.pop()
        self.log_text = "\n".join(self.log_list)

    def set_application_volume(self, app_name, volume_scalar):
        now = time.time()
        if now - self._sessions_time > SESSION_CACHE_SECONDS:
            self._sessions = AudioUtilities.GetAllSessions()
            self._sessions_time = now
        sessions = self._sessions
        found = False
        for session in sessions:
            if session.Process and session.Process.name() == app_name:
                volume = session._ctl.QueryInterface(ISimpleAudioVolume)
                volume.SetMasterVolume(volume_scalar, None)
                found = True
        return found

    def update(self, dt):
        if not hasattr(self, 'capture') or not self.capture.isOpened():
            return
            
        ret, frame = self.capture.read()
        if not ret:
            return  # No new frame yet

        self.frame_counter += 1
        curr_time = time.perf_counter()
        if self.prev_time != 0:
            frame_time = curr_time - self.prev_time
            if frame_time > 0:
                inst_fps = 1.0 / frame_time
                # Smoothed FPS for display
                self.fps_smooth = inst_fps if self.fps_smooth == 0 else (0.9 * self.fps_smooth + 0.1 * inst_fps)
                self.fps = self.fps_smooth
                # Session statistics
                self.fps_sum += inst_fps
                self.fps_count += 1
                if self.fps_count > 30:  # Ignore start-up frames
                    self.fps_min = inst_fps if self.fps_min is None else min(self.fps_min, inst_fps)
        self.prev_time = curr_time
        fps = self.fps_smooth

        # Periodic FPS report
        if curr_time - self.fps_last_report >= FPS_REPORT_SECONDS and self.fps_count:
            avg = self.fps_sum / self.fps_count
            low = int(self.fps_min) if self.fps_min is not None else 0
            self.add_log("FPS", f"avg {avg:.1f} | min {low} | now {int(self.fps_smooth)}", "FFFF00")
            self.fps_last_report = curr_time


        frame = cv2.flip(frame, 1)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Frame dimensions
        h, w, c = frame.shape
        
        rgb_frame.flags.writeable = False
        results = self.hands.process(rgb_frame)
        
        hand_present = False
        lock_hand_seen = False

        if results.multi_hand_landmarks:
            hand_present = True
            
            for hand_landmarks, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                
                hand_label = handedness.classification[0].label 
                lm = hand_landmarks.landmark
                
                # Get Wrist X-Coordinate (0.0 = Left, 1.0 = Right)
                wrist_x = lm[0].x

                # LOCKING ZONE (LEFT HAND MUST BE ON LEFT SIDE)
                # Rule: 'Left' label and wrist position inside the lock zone
                if hand_label == 'Left' and wrist_x < LOCK_ZONE_MAX_X:
                    
                    thumb_tip_y = lm[4].y
                    thumb_ip_y = lm[3].y  # IP joint
                    lock_hand_seen = True

                    # Gesture classification (image y increases downward)
                    if thumb_tip_y < thumb_ip_y:
                        wanted = 'unlock'  # Thumb up
                    elif thumb_tip_y > thumb_ip_y:
                        wanted = 'lock'  # Thumb down
                    else:
                        wanted = None

                    # Toggle the lock only after the gesture is held (debounce)
                    if wanted != self.lock_pending:
                        self.lock_pending = wanted
                        self.lock_pending_since = curr_time
                    elif wanted is not None and (curr_time - self.lock_pending_since) >= LOCK_HOLD_SECONDS:
                        if wanted == 'unlock' and self.is_locked:
                            self.is_locked = False
                            self.add_log("CMD", "UNLOCKED (Left Zone)", "00FF00")
                        elif wanted == 'lock' and not self.is_locked:
                            self.is_locked = True
                            self.add_log("CMD", "LOCKED (Left Zone)", "FF0000")

                    # Draw Visual
                    status_text = "LOCKED" if self.is_locked else "FREE"
                    color = (0, 0, 255) if self.is_locked else (0, 255, 0)
                    cv2.putText(frame, f"ZONE-L: {status_text}", (int(lm[4].x*w), int(lm[4].y*h)-20), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

                # --- 2. VOLUME ZONE (RIGHT HAND LOGIC) ---
                # Rule: 'Right' label and wrist position inside the volume zone
                elif hand_label == 'Right': 
                    
                    # Fail-safe: ignore a 'Right' label detected inside the lock zone
                    if wrist_x < VOLUME_ZONE_MIN_X:
                        continue 

                    mp.solutions.drawing_utils.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)

                    if not self.is_locked:
                        x17, y17 = int(lm[17].x * w), int(lm[17].y * h)
                        x4, y4 = int(lm[4].x * w), int(lm[4].y * h)
                        x8, y8 = int(lm[8].x * w), int(lm[8].y * h)

                        v1 = np.array([x4 - x17, y4 - y17]) 
                        v2 = np.array([x8 - x17, y8 - y17]) 

                        norm_v1 = np.linalg.norm(v1)
                        norm_v2 = np.linalg.norm(v2)
                        
                        angle_deg = 0
                        if norm_v1 != 0 and norm_v2 != 0:
                            dot_product = np.dot(v1, v2)
                            cosine_angle = dot_product / (norm_v1 * norm_v2)
                            cosine_angle = max(-1.0, min(1.0, cosine_angle))
                            angle_deg = np.degrees(np.arccos(cosine_angle))

                        # Noise filter: median window followed by a dead-band
                        if curr_time - self.angle_last_time > 0.3:
                            self.angle_history.clear()  # Hand re-detected: reset the filter
                            self.angle_last_value = angle_deg
                        self.angle_last_time = curr_time
                        self.angle_history.append(angle_deg)
                        median_angle = float(np.median(self.angle_history))
                        if abs(median_angle - self.angle_last_value) >= ANGLE_DEADBAND_DEG:
                            self.angle_last_value = median_angle
                        angle_deg = self.angle_last_value

                        self.current_angle = float(angle_deg)

                        cv2.arrowedLine(frame, (x17, y17), (x4, y4), (0, 255, 255), 4, tipLength=0.1) 
                        cv2.arrowedLine(frame, (x17, y17), (x8, y8), (0, 255, 255), 4, tipLength=0.1)

                        target_vol = np.interp(angle_deg, [ANGLE_MIN_DEG, ANGLE_MAX_DEG], [0, 100])
                        self.smooth_vol = ((1 - SMOOTH_ALPHA) * self.smooth_vol) + (SMOOTH_ALPHA * target_vol)
                        final_vol = 0 if self.smooth_vol < DEAD_ZONE_PCT else self.smooth_vol
                        self.volume_percent = float(final_vol)

                        current_app_mode = self.mode_spinner.text
                        scalar_val = _percent_to_scalar(final_vol)

                        # Update Windows only when the volume or target changes
                        changed = abs(final_vol - self.last_applied_vol) >= MIN_VOLUME_STEP
                        if changed or current_app_mode != self.last_applied_mode:
                            self.last_applied_vol = final_vol
                            self.last_applied_mode = current_app_mode
                            if current_app_mode == "Master Volume":
                                if self.volume_interface:
                                    try:
                                        self.volume_interface.SetMasterVolumeLevelScalar(scalar_val, None)
                                        is_muted = 1 if final_vol == 0 else 0
                                        self.volume_interface.SetMute(is_muted, None)
                                    except Exception as e:
                                        self.report_error("master volume", e)
                            else:
                                try:
                                    self.set_application_volume(current_app_mode, scalar_val)
                                except Exception as e:
                                    self.report_error("app volume", e)
                    else:
                        cx, cy = int(lm[9].x * w), int(lm[9].y * h)
                        cv2.putText(frame, "LOCKED", (cx, cy), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

        else:
            if self.hand_present_prev:
                 pass 

        if not lock_hand_seen:
            self.lock_pending = None

        self.hand_present_prev = hand_present

        # Draw FPS
        cv2.putText(frame, f"FPS: {int(fps)}", (20, 50), 
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        
        # Draw Zone Divider Line
        cv2.line(frame, (int(w*0.5), 0), (int(w*0.5), h), (255, 255, 255), 1)

        # Kivy Conversion
        buf = cv2.flip(frame, 0).tobytes()
        # Reuse a single texture
        frame_size = (frame.shape[1], frame.shape[0])
        if self.texture is None or tuple(self.texture.size) != frame_size:
            self.texture = Texture.create(size=frame_size, colorfmt='bgr')
            self.ids.cam_feed.texture = self.texture
        self.texture.blit_buffer(buf, colorfmt='bgr', bufferfmt='ubyte')
        self.ids.cam_feed.canvas.ask_update()

    def clean_up(self):
        self.add_log("SYS", "Shutting down...", "FF00FF")
        if self.fps_count:
            low = int(self.fps_min) if self.fps_min is not None else 0
            print(f"[AirVolume] Session FPS: avg {self.fps_sum / self.fps_count:.1f}, min {low}")
        if hasattr(self, 'capture'):
            self.capture.release()
        try:
            CoUninitialize()
        except:
            pass

class AirVolumeApp(App):
    def build(self):
        Window.clearcolor = (0.01, 0.01, 0.02, 1)
        Window.size = (1100, 680)
        Builder.load_string(KV)
        self.ui = MainUI()
        return self.ui

    def on_stop(self):
        if hasattr(self, 'ui'):
            self.ui.clean_up()

if __name__ == '__main__':
    AirVolumeApp().run()