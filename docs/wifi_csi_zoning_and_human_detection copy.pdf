# Wi-Fi CSI Room Zoning, Human Verification & Occupancy Detection Guide

This document outlines the technical feasibility, trade-offs, and implementation strategies for building a multi-zone human presence system using an ESP32-S3 and Wi-Fi Channel State Information (CSI).

---

## 1. Machine Learning for Room Zoning (Single ESP32-S3)

Using machine learning with a single ESP32-S3 link relies on **CSI fingerprinting**: mapping the unique multipath distortion profile of a room to specific spatial zones.

```mermaid
flowchart LR
    A["Raw CSI (64 Subcarriers)"] --> B["Filtering & Despiking"]
    B --> C["Feature Extraction (Variance, dMean, Doppler)"]
    C --> D["ML Model (Random Forest / MLP)"]
    D --> E{"Zone Classification"}
    E --> F["Zone 1 (Desk)"]
    E --> G["Zone 2 (Bed)"]
    E --> H["Zone 3 (Doorway)"]
    E --> I["Empty"]
```

### Advantages
1. **Zero Additional Hardware:** Operates entirely on the existing ESP32-S3 and Wi-Fi router.
2. **Non-Line-of-Sight (NLOS) Coverage:** Indirect multipath bounces off walls and ceilings allow the model to learn room perturbations even when obstacles block the direct line of sight.
3. **On-Device Inference:** The ESP32-S3 features dual-core 240 MHz Xtensa LX7 cores with **hardware vector instructions**. Using **ESP-DL** or **TensorFlow Lite for Microcontrollers**, trained models can be quantized (INT8) and executed locally with minimal latency.

### Disadvantages & Practical Challenges
1. **Environmental Brittleness:** Multipath profiles are tightly coupled to the static room layout. Moving furniture, shifting a large metal object, or opening an interior door alters the baseline, degrading accuracy until retrained.
2. **Subject Diversity:** Body mass, height, and orientation affect RF attenuation. Training requires data from multiple body types and orientations (facing toward/away from the AP).
3. **Data Collection Burden:** Training requires gathering several minutes of labeled continuous CSI recordings for every distinct zone.

### Feature Pipeline for Zoning
* **Temporal Subcarrier Variance:** Distinguishes dynamic zones from stationary zones.
* **Subcarrier Correlation Matrix:** Identifies spatial coupling across specific subcarrier groups.
* **Short-Time Fourier Transform (STFT):** Generates Doppler velocity spectrograms to identify movement toward or away from the router.

---

## 2. Human vs. Non-Human Detection

Distinguishing a human from pets, robotic vacuums, moving curtains, or fans requires verifying biological or thermal signatures.

```mermaid
flowchart TD
    A["Moving Target Detected"] --> B{"Detection Modality"}
    B --> C["Wi-Fi CSI Breathing (0.15 - 0.4 Hz)"]
    B --> D["Doppler Gait Profile"]
    B --> E["Thermal Sensor (AMG8833 I2C)"]
    C -->|Periodic chest shift| H["Human Confirmed"]
    D -->|Bipedal arm/torso signature| H
    E -->|Surface temp 30°C - 37°C| H
    C -->|No breathing rhythm| NH["Inanimate / Pet / False Alarm"]
    E -->|Ambient temperature| NH
```

### A. Wi-Fi CSI Biometrics: Respiration vs. Heartbeat
* **Respiration (Feasible):**
  * When stationary, a human chest wall expands and contracts by **5 to 12 mm** at **0.15 to 0.4 Hz** (9 to 24 breaths/min).
  * This periodic displacement introduces phase and amplitude modulation across active subcarriers.
  * Applying a digital Butterworth bandpass filter (0.1–0.5 Hz) followed by an FFT peak extractor reliably isolates human breathing. Inanimate objects (fans, curtains, robot vacuums) do not exhibit this rhythm.
* **Heartbeat (Not Viable on 2.4 GHz ESP32):**
  * Chest displacement from cardiac pulsation is microscopic (**0.1 to 0.5 mm**).
  * At 2.4 GHz ($\lambda = 125\text{ mm}$), the signal-to-noise ratio in multipath environments is insufficient to isolate cardiac pulses reliably. (Reliable heartbeat sensing requires 60 GHz mmWave radar).

### B. Thermal / Infrared Sensor Fusion (Recommended Verification)
To guarantee human verification without relying exclusively on RF modeling:
* **Passive Infrared (PIR) Sensor (~$1):** Detects 8–14 µm body heat, but only during active movement (fails when a person is sitting still).
* **Thermopile Array (Panasonic AMG8833, ~$12–$15):**
  * $8 \times 8$ (64-pixel) infrared array connected to the ESP32-S3 over **I2C**.
  * Measures contactless surface temperatures across a $60^\circ$ viewing angle.
  * Verifies if the object in a zone has a thermal signature between **$30^\circ\text{C}$ and $37^\circ\text{C}$ ($86^\circ\text{F} - 98^\circ\text{F}$)**.

---

## 3. Object Shape Detection & Chair Occupancy

### A. Object Shape Reconstruction
* **Physical Limitation:** A single 20 MHz channel at 2.4 GHz has a range resolution of $\approx 15\text{ meters}$ and a wavelength of $12.5\text{ cm}$. 
* **Conclusion:** Optical-style 3D shape reconstruction or object boundary recognition (e.g., distinguishing the silhouette of a table vs. a chair) is **not physically possible** with standard Wi-Fi CSI.

### B. Chair Occupancy Detection (High Feasibility)
While the chair itself cannot be visually imaged, **whether a person is sitting on a specific chair** is one of the most reliable CSI use cases:

```
[Standing] ---> [Downward Torso Velocity: Negative Doppler Shift] ---> [Seated: Static Blockage + 0.2 Hz Respiration]
```

1. **State Transition (Sitting Down):**
   * Sitting involves downward torso movement from $\approx 1.5\text{ m}$ to $\approx 0.8\text{ m}$, generating a distinct 1.0–1.5 second negative Doppler shift profile.
2. **Path Blockage Fingerprint:**
   * Because the human body consists predominantly of water, seating occludes specific multipath rays traveling through that coordinate.
   * This creates a permanent, repeatable attenuation notch on specific subcarrier indices.
3. **Breathing Modulation:**
   * Once seated, gross body motion stops, but chest respiration continues to oscillate on the occluded subcarriers, confirming that the chair is occupied by a living human rather than an inanimate object.

---

## 4. Implementation Comparison Matrix

| Approach | Hardware Needed | Est. Cost | Room Setup Effort | Reliability |
| :--- | :--- | :--- | :--- | :--- |
| **CSI + Machine Learning** | 1x ESP32-S3 (Current) | $0 | High (Data collection per room) | Medium (Breaks if layout changes) |
| **CSI Multi-Node Mesh** | 3x ESP32-S3 | ~$12 | Medium (Corner node placement) | High (Geometric link intersection) |
| **CSI + Thermal (AMG8833)** | 1x ESP32-S3 + Thermal sensor | ~$15 | Low (Sensor mounted on S3) | Very High (Thermal ground truth) |
| **mmWave Radar (LD2450)** | 1x ESP32-S3 + HLK-LD2450 | ~$7 | Low (Direct UART configuration) | Pinpoint ($X,Y$ multi-target tracking) |

---

## 5. Suggested Roadmap

1. **Phase 1 (Data Collection Mode):** Update `csi_visualizer.py` to append labeled CSI packets (`zone_desk`, `zone_bed`, `empty`) into a CSV file.
2. **Phase 2 (Respiration Filter):** Implement a 0.1–0.4 Hz bandpass filter over stationary subcarriers to test breathing extraction.
3. **Phase 3 (Model Training):** Train a lightweight classifier in Python (`scikit-learn` or PyTorch) to predict the active zone from rolling CSI windows.
4. **Phase 4 (Sensor Augmentation):** (Optional) Interface an AMG8833 I2C thermal sensor or mmWave radar to handle human verification.

