import time
import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import serial

# =====================================================================
# 1. CONFIGURATION
# =====================================================================
SERIAL_PORT = "/dev/cu.usbmodem1101"
BAUD_RATE = 2000000

# --- Multi-Feature Hysteresis Thresholds (Ultra-Fast Exit Tuning) ---
VAR_MOTION_ENTER = 1.95
VAR_MOTION_EXIT = 1.65     # Much higher exit: switches back to stationary almost immediately

STD_STILL_ENTER = 0.35
STD_STILL_EXIT = 0.24

DMEAN_MOTION_ENTER = 1.40
DMEAN_MOTION_EXIT = 1.20   # Much higher exit: switches back to stationary almost immediately

ENERGY_STILL_ENTER = 435.0
ENERGY_STILL_EXIT = 420.0

OUTLIER_GATE_THRESH = 4.50
PLOT_SMOOTH_ALPHA = 0.35
FEAT_SMOOTH_ALPHA = 0.30

# =====================================================================
# 2. BUFFERS & SUBCARRIER DEFINITIONS
# =====================================================================
history_size = 50
num_subcarriers = 64
median_win_size = 5

raw_ring_buf = np.zeros((median_win_size, num_subcarriers))
smoothed_amp = np.zeros(num_subcarriers)
prev_smoothed_amp = np.zeros(num_subcarriers)
waterfall_data = np.zeros((history_size, num_subcarriers))

packet_count = 0
smoothed_variance = 0.0
smoothed_dmean = 0.0
smoothed_energy = 400.0
current_state = "EMPTY"

active_subcarriers = np.r_[9:30, 35:56]
null_subcarriers = np.r_[0:6, 31:34, 59:64]

# =====================================================================
# 3. SETUP SERIAL CONNECTION
# =====================================================================
try:
    s = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.01)
    try:
        s.set_buffer_size(rx_size=131072)
    except AttributeError:
        pass
    s.reset_input_buffer()
except serial.SerialException as e:
    raise SystemExit(f"Failed to open serial port {SERIAL_PORT}: {e}")

# =====================================================================
# 4. SETUP VISUALIZATION
# =====================================================================
plt.ion()
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.8))
fig.canvas.manager.set_window_title("Wi-Fi Motion & Presence Sensing")
plt.subplots_adjust(top=0.84, hspace=0.38, bottom=0.09)

status_banner = fig.text(
    0.27, 0.93, "WAITING FOR DATA...",
    fontsize=13, fontweight="bold", ha="center", va="center",
    bbox=dict(boxstyle="square,pad=0.5", facecolor=(0.9, 0.9, 0.9), edgecolor="none")
)

feature_banner = fig.text(
    0.73, 0.93, "Var: -- | Std: -- | dMean: -- | Energy: --",
    fontsize=11, fontweight="bold", ha="center", va="center",
    bbox=dict(boxstyle="square,pad=0.5", facecolor=(0.9, 0.9, 0.9), edgecolor="none")
)

x_indices = np.arange(1, num_subcarriers + 1)
p_line, = ax1.plot(x_indices, np.zeros(num_subcarriers), linewidth=1.8, color=(0, 0.45, 0.74))
ax1.set_title("Real-Time Despiked CSI Subcarrier Amplitude")
ax1.set_xlabel("Subcarrier Index (1-64)")
ax1.set_ylabel("Normalized Amplitude")
ax1.set_xlim(1, num_subcarriers)
ax1.set_ylim(0, 45)
ax1.grid(True)

p_img = ax2.imshow(
    waterfall_data, aspect="auto", vmin=0, vmax=45,
    extent=[1, num_subcarriers, history_size, 1], cmap="viridis"
)
ax2.set_title("CSI Waterfall History (Last 50 Packets)")
ax2.set_xlabel("Subcarrier Index (1-64)")
ax2.set_ylabel(r"Packet History (Oldest $\rightarrow$ Newest)")

fig.canvas.draw()
fig.canvas.flush_events()
last_draw_time = time.monotonic()

print("Listening for CSI data. Close the figure window to stop.")

# =====================================================================
# 5. MAIN PROCESSING LOOP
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

            packet_count += 1

            if packet_count == 1:
                raw_ring_buf[:] = csi_amp
                smoothed_amp = csi_amp.copy()
                prev_smoothed_amp = csi_amp.copy()
                waterfall_data[:] = csi_amp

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

            now = time.monotonic()
            if now - last_draw_time >= 0.05:
                if packet_count < history_size:
                    pct = round((packet_count / history_size) * 100)
                    status_banner.set_text(f"CALIBRATING ({pct}%)")
                    status_banner.set_backgroundcolor((1.0, 0.85, 0.4))
                    feature_banner.set_text("Gathering 50-packet baseline...")
                else:
                    feature_banner.set_text(
                        f"Var: {smoothed_variance:.2f} | Std: {smoothed_std:.2f} | "
                        f"dMean: {smoothed_dmean:.2f} | Energy: {smoothed_energy:.1f}"
                    )
                    if current_state == "MOVEMENT":
                        status_banner.set_text("Presence: Yes | Motion: Moving")
                        status_banner.set_backgroundcolor((1.0, 0.4, 0.4))
                    elif current_state == "STILL":
                        status_banner.set_text("Presence: Yes | Motion: Stationary")
                        status_banner.set_backgroundcolor((0.4, 0.8, 1.0))
                    else:
                        status_banner.set_text("Presence: No | Motion: Stationary")
                        status_banner.set_backgroundcolor((0.4, 1.0, 0.4))

                p_line.set_ydata(smoothed_amp)
                p_img.set_data(waterfall_data)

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