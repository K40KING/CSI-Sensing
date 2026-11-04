import glob
import os
import sys
import time
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import serial
from scipy.signal import butter, sosfiltfilt

# =====================================================================
# 1. CONFIGURATION & AUTO-PORT DISCOVERY
# =====================================================================
def get_serial_port():
    discovered = glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/cu.usbserial*")
    if discovered:
        return sorted(discovered)[0]
    return "/dev/cu.usbmodem101"

SERIAL_PORT = get_serial_port()
BAUD_RATE = 921600

# --- Multi-Feature Hysteresis Thresholds ---
VAR_MOTION_ENTER = 2.20
VAR_MOTION_EXIT = 1.70
STD_STILL_ENTER = 0.35
STD_STILL_EXIT = 0.22
DMEAN_MOTION_ENTER = 1.45
DMEAN_MOTION_EXIT = 1.15
ENERGY_STILL_ENTER = 435.0
ENERGY_STILL_EXIT = 415.0

OUTLIER_GATE_THRESH = 4.50
PLOT_SMOOTH_ALPHA = 0.35
FEAT_SMOOTH_ALPHA = 0.30

# =====================================================================
# 2. BUFFERS & SUBCARRIER DEFINITIONS
# =====================================================================
history_size = 20
num_subcarriers = 64
median_win_size = 3

raw_ring_buf = np.zeros((median_win_size, num_subcarriers))
smoothed_amp = np.zeros(num_subcarriers)
prev_smoothed_amp = np.zeros(num_subcarriers)
waterfall_data = np.zeros((history_size, num_subcarriers))

# Active & Null subcarriers (20 MHz OFDM standard)
active_subcarriers = np.r_[9:30, 35:56]
null_subcarriers = np.r_[0:6, 31:34, 59:64]

packet_count = 0
smoothed_variance = 0.0
smoothed_dmean = 0.0
smoothed_energy = 400.0
current_state = "EMPTY"
people_count = 0

# --- RESPIRATION / BIOMEDICAL VITAL SIGNS BUFFER (UT Dallas iBioRFCASL) ---
# 15-second rolling buffer for 0.15 - 0.45 Hz (9 - 27 BPM) breathing extraction
RESP_BUFFER_SEC = 14.0
resp_timestamps = []
resp_amplitudes = []
filtered_resp_wave = np.zeros(100)
resp_time_axis = np.linspace(-RESP_BUFFER_SEC, 0, 100)

current_bpm = 0.0
human_verified = False
resp_snr = 0.0

# =====================================================================
# 3. SETUP SERIAL CONNECTION
# =====================================================================
print(f"Connecting to ESP32-S3 on {SERIAL_PORT} @ {BAUD_RATE} baud...")
try:
    s = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.01)
    s.dtr = True
    try:
        s.set_buffer_size(rx_size=131072)
    except AttributeError:
        pass
    s.reset_input_buffer()
except serial.SerialException as e:
    raise SystemExit(f"Failed to open serial port {SERIAL_PORT}: {e}")

# =====================================================================
# 4. SETUP 3-PANEL BIOMEDICAL VISUALIZATION
# =====================================================================
plt.ion()
fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 8.2))
fig.canvas.manager.set_window_title("Wi-Fi CSI Biomedical Radar: Vital Signs & Human Verification")
plt.subplots_adjust(top=0.88, hspace=0.45, bottom=0.08)

# Top Status Banners
status_banner = fig.text(
    0.28, 0.94, "WAITING FOR DATA...",
    fontsize=12, fontweight="bold", ha="center", va="center",
    bbox=dict(boxstyle="square,pad=0.5", facecolor=(0.9, 0.9, 0.9), edgecolor="none")
)

vitals_banner = fig.text(
    0.74, 0.94, "Human: Initializing...",
    fontsize=12, fontweight="bold", ha="center", va="center",
    bbox=dict(boxstyle="square,pad=0.5", facecolor=(0.92, 0.92, 0.92), edgecolor="none")
)

# Panel 1: Live Subcarrier Spectrum
x_indices = np.arange(1, num_subcarriers + 1)
p_line, = ax1.plot(x_indices, np.zeros(num_subcarriers), linewidth=1.8, color=(0, 0.45, 0.74))
ax1.set_title("Real-Time CSI Subcarrier Amplitude Profile")
ax1.set_xlabel("OFDM Subcarrier Index (1-64)")
ax1.set_ylabel("Normalized Amplitude")
ax1.set_xlim(1, num_subcarriers)
ax1.set_ylim(0, 45)
ax1.grid(True, linestyle="--", alpha=0.5)

# Panel 2: Waterfall History
p_img = ax2.imshow(
    waterfall_data, aspect="auto", vmin=0, vmax=45,
    extent=[1, num_subcarriers, history_size, 1], cmap="viridis"
)
ax2.set_title("CSI Waterfall Spectrogram (Time $\\rightarrow$ Packets)")
ax2.set_xlabel("Subcarrier Index (1-64)")
ax2.set_ylabel("Packet History (Old $\\rightarrow$ New)")

# Panel 3: Live Sinusoidal Respiration Waveform (UTD iBioRFCASL)
p_resp, = ax3.plot(resp_time_axis, filtered_resp_wave, linewidth=2.2, color="#008080")
ax3.set_title("Extracted Chest Respiration Waveform (0.15 - 0.45 Hz Band)")
ax3.set_xlabel("Time History (Seconds)")
ax3.set_ylabel("Chest Oscillation (a.u.)")
ax3.set_xlim(-RESP_BUFFER_SEC, 0)
ax3.set_ylim(-1.5, 1.5)
ax3.grid(True, linestyle="--", alpha=0.5)

fig.canvas.draw()
fig.canvas.flush_events()
last_draw_time = time.monotonic()

print("\n" + "=" * 65)
print(" Wi-Fi CSI Biomedical Radar Initialized")
print(f" Port: {SERIAL_PORT} @ {BAUD_RATE} baud")
print(" Modality: Respiration Frequency Extraction (0.15 - 0.45 Hz)")
print(" Target: Contactless Human Identification vs. Inanimate Movement")
print("=" * 65 + "\n")

# =====================================================================
# 5. MAIN REAL-TIME PROCESSING LOOP
# =====================================================================
try:
    while plt.fignum_exists(fig.number):
        try:
            if s.in_waiting > 16384:
                while s.in_waiting > 1024:
                    s.readline()

            raw_bytes = s.readline()
            if not raw_bytes:
                fig.canvas.flush_events()
                continue

            data_line = raw_bytes.decode("utf-8", errors="ignore").strip()

            if not (data_line.startswith("CSI,") or data_line.startswith("CSI_DATA")):
                continue

            idx1 = data_line.find("[")
            idx2 = data_line.find("]")
            if idx1 == -1 or idx2 == -1 or idx2 <= idx1:
                continue

            csi_raw = np.fromstring(data_line[idx1 + 1 : idx2], dtype=float, sep=",")
            if csi_raw.size != 128:
                continue

            csi_imag = csi_raw[0::2]
            csi_real = csi_raw[1::2]
            csi_amp = np.hypot(csi_real, csi_imag)
            csi_amp[null_subcarriers] = 0.0

            pkt_mean = np.mean(csi_amp[active_subcarriers])
            if pkt_mean > 1.0:
                csi_amp = (csi_amp / pkt_mean) * 20.0
            else:
                continue

            now = time.monotonic()
            packet_count += 1

            if packet_count == 1:
                raw_ring_buf[:] = csi_amp
                smoothed_amp = csi_amp.copy()
                prev_smoothed_amp = csi_amp.copy()
                waterfall_data[:] = csi_amp

            # Despiking & Outlier Gating
            if packet_count > median_win_size:
                pkt_diff = np.median(np.abs(csi_amp[active_subcarriers] - smoothed_amp[active_subcarriers]))
                if pkt_diff > OUTLIER_GATE_THRESH:
                    csi_amp = 0.90 * smoothed_amp + 0.10 * csi_amp

            raw_ring_buf[:-1, :] = raw_ring_buf[1:, :]
            raw_ring_buf[-1, :] = csi_amp

            med_amp = np.median(raw_ring_buf, axis=0)
            prev_smoothed_amp = smoothed_amp.copy()
            smoothed_amp = (1.0 - PLOT_SMOOTH_ALPHA) * smoothed_amp + PLOT_SMOOTH_ALPHA * med_amp

            waterfall_data[:-1, :] = waterfall_data[1:, :]
            waterfall_data[-1, :] = smoothed_amp

            # Append to rolling respiration buffer
            resp_timestamps.append(now)
            resp_amplitudes.append(smoothed_amp[active_subcarriers].copy())

            # Maintain window duration
            while resp_timestamps and (now - resp_timestamps[0] > RESP_BUFFER_SEC):
                resp_timestamps.pop(0)
                resp_amplitudes.pop(0)

            # --- MOTION & OCCUPANCY STATE ESTIMATION ---
            subcarrier_vars = np.var(waterfall_data[:, active_subcarriers], axis=0, ddof=1)
            raw_variance = float(np.median(subcarrier_vars))
            raw_dmean = float(np.mean(np.abs(smoothed_amp[active_subcarriers] - prev_smoothed_amp[active_subcarriers])))
            raw_energy = float(np.mean(smoothed_amp[active_subcarriers] ** 2))

            if packet_count >= history_size:
                if packet_count == history_size:
                    smoothed_variance = raw_variance
                    smoothed_dmean = raw_dmean
                    smoothed_energy = raw_energy
                else:
                    smoothed_variance = (1.0 - FEAT_SMOOTH_ALPHA) * smoothed_variance + FEAT_SMOOTH_ALPHA * raw_variance
                    smoothed_dmean = (1.0 - FEAT_SMOOTH_ALPHA) * smoothed_dmean + FEAT_SMOOTH_ALPHA * raw_dmean
                    smoothed_energy = (1.0 - FEAT_SMOOTH_ALPHA) * smoothed_energy + FEAT_SMOOTH_ALPHA * raw_energy

                smoothed_std = float(np.sqrt(smoothed_variance))

                is_moving_enter = (smoothed_variance > VAR_MOTION_ENTER) or (smoothed_dmean > DMEAN_MOTION_ENTER)
                is_moving_exit = (smoothed_variance < VAR_MOTION_EXIT) and (smoothed_dmean < DMEAN_MOTION_EXIT)
                is_still_enter = (smoothed_std > STD_STILL_ENTER) or (smoothed_energy > ENERGY_STILL_ENTER)
                is_still_exit = (smoothed_std < STD_STILL_EXIT) and (smoothed_energy < ENERGY_STILL_EXIT)

                if current_state == "EMPTY":
                    if is_moving_enter:
                        current_state = "MOVEMENT"
                    elif is_still_enter:
                        current_state = "STILL"
                elif current_state == "STILL":
                    if is_moving_enter:
                        current_state = "MOVEMENT"
                    elif is_still_exit:
                        current_state = "EMPTY"
                elif current_state == "MOVEMENT":
                    if is_still_exit:
                        current_state = "EMPTY"
                    elif is_moving_exit:
                        current_state = "STILL"

                # People count estimate
                if current_state == "EMPTY":
                    people_count = 0
                elif current_state == "STILL":
                    people_count = 1
                else:
                    active_matrix = waterfall_data[:, active_subcarriers]
                    centered = active_matrix - np.mean(active_matrix, axis=0)
                    try:
                        _, s_vals, _ = np.linalg.svd(centered, full_matrices=False)
                        eig_vals = (s_vals ** 2) / (history_size - 1)
                        total_dispersion = float(np.sum(eig_vals[:4]))
                        people_count = 2 if total_dispersion > 60.0 else 1
                    except Exception:
                        people_count = 1

            # -----------------------------------------------------------------
            # RESPIRATION & HUMAN VERIFICATION ENGINE (iBioRFCASL Method)
            # -----------------------------------------------------------------
            n_buffered = len(resp_timestamps)
            if n_buffered >= 12 and (now - resp_timestamps[0] >= 3.0):
                times = np.array(resp_timestamps)
                amps = np.array(resp_amplitudes)  # shape (N, 42)

                # 1. Resample to uniform 10 Hz time grid
                t_uniform = np.linspace(times[0], times[-1], int((times[-1] - times[0]) * 10))
                fs = 10.0  # 10 Hz sampling rate

                # 2. Extract sensitive subcarrier stream via PCA across subcarrier variations
                centered_amps = amps - np.mean(amps, axis=0)
                try:
                    _, _, vt = np.linalg.svd(centered_amps, full_matrices=False)
                    # 1st principal component captures common-mode chest expansion
                    pc1_raw = np.dot(centered_amps, vt[0, :])
                    pc1_interp = np.interp(t_uniform, times, pc1_raw)

                    # 3. Butterworth Zero-Phase Bandpass Filter: 0.15 - 0.45 Hz (9 - 27 BPM)
                    sos = butter(2, [0.15, 0.45], btype="bandpass", fs=fs, output="sos")
                    filtered_wave = sosfiltfilt(sos, pc1_interp)

                    # Normalize for visual display
                    w_std = np.std(filtered_wave)
                    if w_std > 1e-4:
                        disp_wave = filtered_wave / (w_std * 2.5)
                        disp_wave = np.clip(disp_wave, -1.4, 1.4)
                    else:
                        disp_wave = np.zeros_like(filtered_wave)

                    # Update display buffer (last 100 points)
                    if len(disp_wave) >= 100:
                        filtered_resp_wave = disp_wave[-100:]
                    else:
                        filtered_resp_wave = np.pad(disp_wave, (100 - len(disp_wave), 0), "edge")

                    # 4. FFT Power Spectrum for Peak Frequency
                    N_fft = len(filtered_wave)
                    fft_vals = np.abs(np.fft.rfft(filtered_wave))
                    freqs = np.fft.rfftfreq(N_fft, d=1.0 / fs)

                    # Focus search in respiratory physiological band [0.15, 0.45] Hz
                    resp_mask = (freqs >= 0.15) & (freqs <= 0.45)
                    noise_mask = (freqs > 0.45) & (freqs <= 1.2)

                    if np.any(resp_mask):
                        sub_freqs = freqs[resp_mask]
                        sub_fft = fft_vals[resp_mask]

                        peak_idx = np.argmax(sub_fft)
                        peak_freq = sub_freqs[peak_idx]
                        peak_power = sub_fft[peak_idx]

                        # Calculate Respiration Peak-to-Noise Ratio (SNR)
                        noise_floor = np.mean(sub_fft) + 1e-6
                        resp_snr = float(peak_power / noise_floor)

                        # Decision criteria: If SNR >= 2.0 and not during intense full-body movement
                        if resp_snr >= 2.0 and current_state != "EMPTY" and smoothed_variance < 3.8:
                            human_verified = True
                            current_bpm = peak_freq * 60.0
                        else:
                            human_verified = False

                except Exception as e:
                    pass

            # -----------------------------------------------------------------
            # UPDATE DISPLAY (20 FPS Max)
            # -----------------------------------------------------------------
            if now - last_draw_time >= 0.05:
                if packet_count < history_size:
                    pct = round((packet_count / history_size) * 100)
                    status_banner.set_text(f"CALIBRATING BASELINE ({pct}%)")
                    status_banner.set_backgroundcolor((1.0, 0.85, 0.4))
                    vitals_banner.set_text("Buffering vital signs window...")
                else:
                    # Status & Motion Banner
                    if current_state == "MOVEMENT":
                        status_text = f"Motion: Moving | Count: {people_count}"
                        status_banner.set_backgroundcolor((1.0, 0.45, 0.45))
                    elif current_state == "STILL":
                        status_text = f"Motion: Stationary | Count: {people_count}"
                        status_banner.set_backgroundcolor((0.45, 0.75, 1.0))
                    else:
                        status_text = "Presence: No | Count: 0"
                        status_banner.set_backgroundcolor((0.45, 0.95, 0.45))
                    status_banner.set_text(status_text)

                    # Human Verification & Respiration Banner (UTD iBioRFCASL)
                    if current_state == "EMPTY":
                        vitals_banner.set_text("Human: None Detected (Empty Room)")
                        vitals_banner.set_backgroundcolor((0.92, 0.92, 0.92))
                    elif human_verified:
                        vitals_banner.set_text(f"Human: VERIFIED | Breathing: {current_bpm:.1f} BPM")
                        vitals_banner.set_backgroundcolor((0.40, 0.92, 0.65))  # Bright Green/Cyan
                    elif current_state == "MOVEMENT":
                        vitals_banner.set_text("Human: Moving (Gross Motion)")
                        vitals_banner.set_backgroundcolor((1.0, 0.80, 0.40))
                    else:
                        vitals_banner.set_text("Human: Analyzing Vitals...")
                        vitals_banner.set_backgroundcolor((0.92, 0.92, 0.92))

                # Update Plots
                p_line.set_ydata(smoothed_amp)
                p_img.set_data(waterfall_data)
                p_resp.set_ydata(filtered_resp_wave)

                fig.canvas.draw_idle()
                fig.canvas.flush_events()
                last_draw_time = time.monotonic()

        except Exception as e:
            if not plt.fignum_exists(fig.number):
                break
            print(f"Serial read warning: {e}")

except KeyboardInterrupt:
    print("\nStopped by user.")
finally:
    if s.is_open:
        s.close()
    plt.close("all")
    print("Serial connection closed cleanly.")
