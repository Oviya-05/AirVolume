# AirVolume: Volume_Control_Using_Hand_Gesture
 
**Team Members:** Oviya K P, Girija, Muhammad Rashad, Dhanush
**Mentor:** Dr. D. Bhanu Prakash
**Platform:** Infosys Springboard
 
---
## Project Overview
 
<img width="1376" height="897" alt="image" src="https://github.com/user-attachments/assets/3276725b-aea2-4409-a7f3-6c8f1f715f57" />
 
AirVolume is a Human-Computer Interaction (HCI) application designed to translate physical hand gestures into real-time digital system commands. By leveraging a standard webcam and the Windows Core Audio APIs, this project eliminates the need for physical peripherals, offering a touchless and intuitive control mechanism. The system utilizes a computer vision pipeline to detect hand landmarks and interfaces directly with the operating system to adjust master volume levels (or the volume of a single chosen application).
 
---
## Quick Start
 
**Requirements:** Windows 10/11, a webcam, and Python 3.11 (the version this project was tested on).
 
```bash
cd Projectfile
py -3.11 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python mainv3.py
```
 
In PowerShell, activate the environment with `.\venv\Scripts\Activate.ps1`.
 
`requirements.txt`
```
mediapipe==0.10.21
numpy<2
kivy>=2.3.0
pycaw
comtypes
```
 
> **Why MediaPipe is pinned:** the project uses MediaPipe's legacy `mp.solutions.hands` interface. Newer MediaPipe releases no longer include `mp.solutions`, so `0.10.21` is pinned. MediaPipe installs OpenCV (`cv2`) as a dependency, so it is not listed separately.
 
**How to use**
 
| Hand | Gesture | Result |
| :--- | :--- | :--- |
| Right hand (right zone) | Open and close thumb and index finger | Sets volume: 20° = 0%, 80° = 100% |
| Left hand (left zone) | Thumb **down**, held for about 0.5 s | Locks volume control |
| Left hand (left zone) | Thumb **up**, held for about 0.5 s | Unlocks volume control |
 
The dashboard also lets you choose the audio device (speakers or microphone) and the target (master volume or a specific application such as `chrome.exe`).
 
---
## 1. Development Methodology: Agile-Iterative Approach
To manage the multifaceted nature of the AirVolume system, the team utilized an Agile-Iterative methodology. This approach allowed for the concurrent development of three critical modules: the Computer Vision Pipeline, the Dynamic UI Layer, and the Core Audio Interface.
 
### 1.1 Iterative Lifecycle
The project progressed through three high-impact phases:
- **Phase 1**: Environment Setup: Establishing the dependency stack (OpenCV, MediaPipe, Kivy, and Pycaw) on Windows.
- **Phase 2:** Core Logic Synthesis: Engineering the vector-based gesture recognition engine and the signal smoothing algorithms.
- **Phase 3:** System Validation: Stress-testing the Windows Core Audio API integration and optimizing the real-time UI frame rate.
 
### 1.2 Cross-Functional Synchronization
We bridged the gap between backend execution and frontend visualization. By implementing a live system-log panel within the Kivy dashboard, the team ensured that real-time backend events (e.g., device switching, lock states, FPS statistics, errors) were mirrored instantly for the user.
 
---
## 2. System Architecture
The application operates on a linear, low-latency pipeline defined by three distinct stages: Acquisition, Cognition, and Execution.
 
<img width="816" height="452" alt="image" src="https://github.com/user-attachments/assets/2d108532-200d-4e54-bb23-f55d0508edc6" />
 
### 2.1 Image Acquisition
- **Ingestion:** A background thread (`CameraStream`) reads 640x480 frames from the webcam (DirectShow backend, MJPG) and always provides the latest frame, so the main loop never waits for the camera.
- **Geometric Normalization:** Frames undergo a horizontal flip transformation (`cv2.flip`) to provide a naturalistic mirror interface for the user. The flip is applied before hand detection, because MediaPipe assumes a mirrored image when it labels hands as Left or Right.
- **Stack:** OpenCV for vision processing and NumPy for matrix manipulation.
 
### 2.2 Gesture Recognition
The system leverages Google's MediaPipe framework for real-time hand-mesh reconstruction, but adds a custom mathematical layer for gesture interpretation.
- **Spatial Mapping:** Identification of 21 localized hand landmarks per hand (up to two hands).
- **Vector Geometry:** To ensure depth-robustness, we transitioned away from distance-based measurements. Instead, we calculate the angle at the base of the little finger (Point 17) between the vector to the Thumb Tip (Point 4) and the vector to the Index Tip (Point 8). Point 17 barely moves while the thumb and index finger open and close, so it works as a stable pivot.
- **Scale Invariance:** By utilizing the dot product formula to derive angles, the reading stays largely independent of the user's distance from the lens. (It is a 2D approximation: tilting or rotating the hand also changes the angle.)
- **Volume Mapping:** The angle is mapped linearly from 20°-80° to 0%-100%.
- **Hand Roles:** The right hand controls volume and the left hand controls the lock. Each hand is identified by MediaPipe's Left/Right label and confirmed by its position on screen (left zone / right zone).
 
<div align="center">
 <img width="216" height="56" alt="image" src="https://github.com/user-attachments/assets/0eb5cdad-3112-4559-9550-08c4f614680a" />
</div>
 
### 2.3 System Interfacing
- **Audio Endpoint Management:** Using the Pycaw library, the system communicates with Windows Core Audio APIs.
- **COM Implementation:** The backend initializes a Component Object Model (COM) interface to gain direct, granular control over the system's default render (speakers) and capture (microphone) devices.
- **Start-up Sync:** On launch, the current system volume is read so the first gesture does not cause a sudden jump.
 
---
## 3. Technical Implementation
### 3.1 Responsive UI Engineering (Kivy)
The dashboard was designed for clear, real-time feedback.
- **Component Design:** Implementation of the CurvedNeonBox widget for a modern "Glow-UI" feel.
- **Real-Time Analytics:** The interface renders live metrics including Vector Angle, Volume Percentage, FPS, and a dynamic Gain Level bar.
- **Frame Loop:** The video loop is driven by `Clock.schedule_interval`, which calls the update function up to 30 times per second on Kivy's main thread. Camera capture runs in a separate thread, while hand detection and drawing run on the main thread. To keep the loop fast, the system uses MediaPipe's lighter hand model (`model_complexity=0`), 640x480 frames, a single reused texture, cached audio-session lookups, and Windows calls only when the volume actually changes.
  <img width="1381" height="893" alt="image" src="https://github.com/user-attachments/assets/e138954a-d8c3-426d-95e0-485ecb7d8e60" />
 
 
 
### 3.2 Signal Processing & Smoothing
To mitigate "jitter" (unintentional volume fluctuations caused by minor hand tremors and landmark noise) the signal passes through several stages:
1. **Median filter:** the median of the last 5 angle readings removes single-frame spikes.
2. **Dead-band:** angle changes smaller than 1.5° are ignored.
3. **Exponential Moving Average (EMA)** with smoothing factor α = 0.1:
<div align="center">
<img width="377" height="44" alt="image" src="https://github.com/user-attachments/assets/9fbed76c-2eb0-4ecc-9564-f0f51a449790" />
</div>
 
4. **Dead zone:** below 2% the volume snaps to 0 and is muted.
 
- **Impact**: The result is smooth volume transitions that follow the hand without visible flicker, at the cost of a small response delay.
 
### 3.3 Lock Gesture
The left hand (in the left zone) locks and unlocks volume control with a thumbs-down / thumbs-up gesture. The gesture must be **held for 0.5 seconds** before the state changes, which prevents accidental toggles. While locked, the right hand is displayed but the volume is frozen.
 
### 3.4 Target-Specific Audio Routing
Unlike standard volume controllers, our code allows for **Application-Specific Control**. By iterating through active audio sessions, the system can target specific processes like chrome.exe or Discord.exe without affecting the global system volume. Errors from the audio layer are shown in the on-screen log instead of being silently ignored.
 
---
## 4. Challenges & Solutions
| Challenge | Impact | Solution |
| :--- | :--- | :--- |
| **Z-Axis Variance** | Distance from camera caused volume "drift." | Replaced Euclidean distance with Angular Vector Logic. |
| **Interface Latency** | MediaPipe detection plus per-frame overhead held the UI near 15 FPS. | Lighter hand model, 640x480 frames, threaded camera reader, reused texture, cached audio sessions, throttled Windows calls: typically 22-28 FPS with a hand in view. |
| **Hand Ambiguity** | Left hand movements accidentally triggered volume. | Implemented Zonal Logic (Left Zone for Locking, Right Zone for Volume). |
| **Jitter** | Landmark noise and hand tremor made the volume fluctuate. | Median filter, dead-band, and EMA smoothing. |
| **Accidental Lock Toggles** | A brief thumb flicker flipped the lock state repeatedly. | Required the lock gesture to be held for 0.5 s. |
| **Volume Jump at Start** | Smoothing started from 0, so the first gesture dropped the volume. | Read the current system volume at start-up. |
 
---
## 5. Milestone Outcomes & Insights
 
### **Milestone 1: Computer Vision Fundamentals**
- **Numerical Perception:** Established the foundational concept that digital images are processed as multi-dimensional numerical grids, where every pixel corresponds to an intensity value within a NumPy matrix.
- **Matrix Manipulation:** Gained the ability to treat video frames as live data structures, allowing for real-time mathematical operations on the underlying image arrays.
 
### **Milestone 2: Spatial Mapping & OpenCV Proficiency**
- **API Mastery:** Developed technical fluency in OpenCV basics, specifically managing the lifecycle of image data through ingestion (cv2.imread), real-time rendering (cv2.imshow), and frame transformation.
- **Coordinate Logic:** Internalized the Top-Left Origin (0,0) coordinate system. Mastering this spatial orientation was critical for aligning physical hand movements with digital screen coordinates.
 
### **Milestone 3: Deep Learning Concepts**
- We explored how Convolutional Neural Networks (CNNs) emulate biological neurons to process visual data.
- We learned that traditional linear layers are insufficient for vision; Activation Functions are required to introduce non-linearity and "unlock" the network's ability to learn complex shapes.
 
### **Milestone 4: System Integration**
- We learned that Windows uses Audio Endpoints to abstract hardware devices.
- We discovered that Pycaw acts as a Pythonic wrapper, hiding the complexity of low-level C++ COM pointers and allowing us to control system volume with high-level commands.
 
---
## 6. Future Scope & Roadmap
To advance the AirVolume pipeline, the following strategic enhancements are prioritized:
 
### **Advanced Gesture Logic**
- **Learned Gesture Classifier:** Replacing the hand-written thumb rule with a small classifier trained on landmark data.
- **Motion Tracking:** Implementing LSTM/GRU networks to recognize dynamic gestures like swipes or circular motions.
- **Voice Fusion:** Adding multi-modal confirmation to prevent accidental triggers in busy environments.
### **Robustness & Security**
- **Hand Biometrics:** Restricting control to authorized users based on unique hand-geometry signatures.
- **Synthetic Training:** Using Generative AI to improve landmark detection in low-light or high-glare conditions.
### **Accessibility & Navigation**
- **Adaptive Input:** Auto-calibrating sensitivity for users with limited ranges of motion.
- **Virtual Mouse:** Expanding gestures to control system-wide scrolling and window management.
### **Performance & Architecture**
- **Worker Thread:** Moving hand detection off Kivy's main thread (camera capture is already threaded).
- **Newer MediaPipe API:** Migrating from the legacy `mp.solutions` interface to the MediaPipe Tasks Hand Landmarker.
### **Cross-Platform Expansion**
- **OS Portability**: Replacing the Windows-only audio layer (pycaw) with agnostic libraries for macOS and Linux compatibility.
- **Mobile Edge:** Optimizing the pipeline for Android/iOS smart-home integration.
 
---
## 7. Performance (measured)
Measured on the development laptop with the built-in FPS logger (webcam 640x480, `model_complexity=0`, threaded camera reader):
 
| Metric | Result |
| :--- | :--- |
| Average FPS with a hand in view | about 22 to 28 (depends on power mode and background load) |
| FPS with no hand in view | about 27 to 30 |
| Occasional dips | 10 to 12 FPS |
| First version (before optimization) | about 15 FPS |
 
Detection and landmark drawing are the main per-frame cost, so FPS is lower while a hand is in view. Results vary with the laptop, lighting, and power mode.
 
<!-- Add a screenshot: save it as screenshots/airvolume_demo.png, then remove the comment markers around the next line.
![AirVolume running](screenshots/airvolume_demo.png)
-->
 
---
## 8. Known Limitations
- **2D angle only:** tilting or rotating the hand changes the measured angle. An open palm facing the camera gives the steadiest results.
- **Main-thread processing:** detection runs on the UI thread, so slow frames can make the interface stutter.
- **Windows only:** the audio layer uses pycaw / Windows Core Audio.
- **Legacy MediaPipe API:** requires the pinned MediaPipe version.
- **Lighting:** very bright backgrounds or low light reduce landmark accuracy.
- **App list:** target applications in the dropdown are currently hard-coded.
 
---
## 9. Repository Structure
| Path | Description |
| :--- | :--- |
| `Projectfile/` | Final application (`mainv3.py`) and `requirements.txt` |
| `M1_Webcam Input and Hand Detection Module..ipynb` | Milestone 1: webcam input and hand detection |
| `M2_Gesture Recognition and Distance Measurement Module.ipynb` | Milestone 2: gesture recognition and distance measurement |
| `M3_Volume and Mic Mapping and Control Module.ipynb` | Milestone 3: volume and microphone mapping and control |
| `M4_Volume Mapping and Control Module.ipynb`, `M4_Discrete Gesture Volume and MIC Control with GUI.ipynb` | Milestone 4: volume control and GUI integration |
| `*.pptx` | Milestone presentations |
 
The notebooks document the milestone work; the final application uses the angle-based method described in section 2.2.
 
---
## License
Released under the MIT License. See the `LICENSE` file for details.
 
