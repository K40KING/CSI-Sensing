# PulseSpace: Privacy-Preserving Study Space Occupancy via RF Channel State Information (CSI)

**Target Competition:** Verizon Smart Campus Competition | UT Dallas  
**Core Technologies:** 5G / Wi-Fi RF Sensing (ISAC), Edge Computing (Verizon MEC), Micro-Doppler & Biometrics  
**Working Prototype:** ESP32-S3 IoT Node + Real-Time Biomedical CSI Signal Processing Pipeline  

---

### 1. Executive Summary & Problem Statement
On university campuses like UT Dallas, finding an open desk or study pod during peak hours is a daily frustration. While centralized libraries use turnstiles to track overall building occupancy, **decentralized study areas**—such as the glass study pods in ECSW, the JSOM atrium alcoves, the Sciences Building lounges, and engineering hallway tables—have **zero occupancy visibility**. Students routinely waste 15 to 30 minutes walking between floors and buildings just to find an available seat with an electrical outlet.

---

### 2. Why Conventional Solutions Fail
* **Optical Cameras / Computer Vision:** Installing cameras in quiet study corners creates severe student privacy concerns. They also require expensive wiring, high-bandwidth streaming, and continuous cloud GPU processing.
* **PIR (Motion Sensors) & Pressure Mats:** PIR sensors fail because students sit stationary for hours while studying, causing motion detectors to falsely report the desk as vacant. Pressure mats are fragile, vandalism-prone, and cannot distinguish a human from a heavy backpack placed on a chair.

---

### 3. The Proposed Solution: "The Network as a Radar"
**PulseSpace** transforms existing campus wireless networks into a contactless, non-invasive environmental sensor using **Channel State Information (CSI)**:

1. **100% Privacy-Preserving:** Operates entirely on physical radio-frequency (RF) multipath reflections. No optical lenses, no microphones, and zero personally identifiable information (PII).
2. **Biological Human Verification (Respiration Monitoring):** When a student sits quietly at a desk, their chest expands and contracts by 5–12 mm at 0.15–0.45 Hz (9–27 breaths/min). PulseSpace applies zero-phase bandpass filtering and spectral peak extraction to detect this minute biological rhythm, definitively distinguishing a living, breathing human from an empty chair or an inanimate object.
3. **Micro-Zoning & Crowd Counting:** By analyzing subcarrier variance and covariance eigenvalue dispersion across the 52 OFDM subcarriers, the system zones an open lounge into distinct study desks and outputs real-time seat availability (`Vacant` vs. `Occupied`).

---

### 4. Strategic Alignment with Verizon 5G & Edge Infrastructure
* **Integrated Sensing & Communications (ISAC):** The flagship frontier of 5G-Advanced and 6G is using communications infrastructure as radar. PulseSpace demonstrates a commercial campus application for ISAC.
* **Verizon 5G Multi-Access Edge Computing (MEC):** High-frequency RF channel state packets are processed locally at the campus edge using lightweight ML models (PCA / Random Forest / TFLite), delivering sub-second vacancy updates to student mobile widgets with zero external cloud bandwidth cost.

---

### 5. Proof-of-Concept & Current Status (Working Hardware)
Unlike purely theoretical pitches, **PulseSpace has a validated working prototype**:
* **Firmware:** ESP32-S3 station connected directly to UT Dallas's enterprise network (`CometNet` via 802.1X EAP), capturing raw 64-subcarrier CSI frames at high baud rates over native USB-Serial/JTAG.
* **Software:** A real-time 3-panel dashboard extracting live subcarrier profiles, 50-packet waterfall spectrograms, and sinusoidal chest respiration waveforms displaying verified human breaths per minute (BPM).

---

### 6. Specific Discussion Questions for the Mentor
1. **5G Network Integration:** What is the best path to demonstrate the transition from our 2.4 GHz Wi-Fi prototype to Verizon’s 5G Ultra-Wideband / Private 5G testbed on campus?
2. **Campus Scalability:** What architecture would you recommend for aggregating edge occupancy data across multiple campus buildings (e.g., MQTT over Private 5G to a student-facing API)?
3. **Evaluation Metrics:** For the Verizon competition panel, what operational metrics (e.g., student time saved, facility HVAC energy reduction, infrastructure cost per desk) resonate most strongly with the judges?

