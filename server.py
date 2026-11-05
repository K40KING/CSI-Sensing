import asyncio
import glob
import json
import os
import sys
import threading
import time
from http.server import HTTPServer, SimpleHTTPRequestHandler
import numpy as np
from scipy.signal import butter, sosfiltfilt
import serial
import websockets

# =====================================================================
# 1. CONFIGURATION & PORTS
# =====================================================================
HTTP_PORT = 5050
WS_PORT = 8765
BAUD_RATE = 921600
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")

# Hysteresis timeout: a desk remains OCCUPIED for at least 25 seconds of zero activity
VACATE_TIMEOUT_SEC = 25.0

def get_serial_port():
    discovered = glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/cu.usbserial*")
    if discovered:
        return sorted(discovered)[0]
    return "/dev/cu.usbmodem101"

# =====================================================================
# 2. GLOBAL SHARED STATE
# =====================================================================
shared_state = {
    "hardware_connected": False,
    "hardware_active": False,
    "port": get_serial_port(),
    "packet_rate_hz": 0.0,
    "packet_count": 0,
    "last_packet_time": 0.0,
    "presence": True,
    "motion_state": "STILL",  # "EMPTY", "STILL", "MOVEMENT"
    "people_count": 4,
    "human_verified": True,
    "bpm": 16.4,
    "resp_snr": 3.2,
    "subcarriers": [18.0] * 64,
    "resp_wave": [0.0] * 80,
    "desks": [
        {"id": "desk_foreground", "name": "Desk 1 (Foreground)", "occupied": True, "users": 2, "capacity": 2, "last_seen_sec": 0.0},
        {"id": "desk_right", "name": "Desk 2 (Orange Wall)", "occupied": True, "users": 1, "capacity": 1, "last_seen_sec": 0.0},
        {"id": "desk_left", "name": "Desk 3 (Rear Alcove)", "occupied": True, "users": 1, "capacity": 1, "last_seen_sec": 0.0}
    ],
    "room_dimensions": {"width_m": 5.0, "length_m": 7.5, "unit": "meters"}
}

connected_websockets = set()

# =====================================================================
# 3. HTTP STATIC SERVER (Serves the Web UI)
# =====================================================================
class CustomHTTPHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def log_message(self, format, *args):
        pass  # Quiet logs

def start_http_server():
    HTTPServer.allow_reuse_address = True
    server = HTTPServer(("0.0.0.0", HTTP_PORT), CustomHTTPHandler)
    print(f"[*] Web Dashboard hosted at: http://localhost:{HTTP_PORT}")
    server.serve_forever()

# =====================================================================
# 4. CSI SIGNAL PROCESSING WITH HYSTERESIS & STICKY OCCUPANCY
# =====================================================================
def csi_processing_loop():
    global shared_state
    port = get_serial_port()

    history_size = 20
    num_subcarriers = 64
    active_subcarriers = np.r_[9:30, 35:56]
    null_subcarriers = np.r_[0:6, 31:34, 59:64]

    raw_ring_buf = np.zeros((3, num_subcarriers))
    smoothed_amp = np.zeros(num_subcarriers)
    prev_smoothed_amp = np.zeros(num_subcarriers)
    waterfall_data = np.zeros((history_size, num_subcarriers))

    resp_timestamps = []
    resp_amplitudes = []
    filtered_resp_wave = np.zeros(80)

    # Persistence timestamps per desk (start occupied for desks 1 and 2 where people are in the room)
    desk_last_active = [time.time(), time.time(), 0.0]
    smoothed_count = 2.0
    sustained_bpm = 16.2

    # Rate tracking
    last_rate_calc = time.time()
    packets_in_interval = 0

    serial_conn = None
    try:
        serial_conn = serial.Serial(port, BAUD_RATE, timeout=0.01)
        serial_conn.dtr = True
        try:
            serial_conn.set_buffer_size(rx_size=131072)
        except AttributeError:
            pass
        serial_conn.reset_input_buffer()
        shared_state["hardware_connected"] = True
        shared_state["port"] = port
        print(f"[*] Connected to live ESP32-S3 on {port} @ {BAUD_RATE} baud")
    except Exception as e:
        print(f"[!] Warning: Could not open {port} ({e}). Starting in Autonomous Simulation Mode.")
        shared_state["hardware_connected"] = False

    packet_count = 0
    sim_phase = 0.0

    while True:
        now_wall = time.time()

        # Update packet rate every 1.0s
        if now_wall - last_rate_calc >= 1.0:
            shared_state["packet_rate_hz"] = round(packets_in_interval / (now_wall - last_rate_calc), 1)
            packets_in_interval = 0
            last_rate_calc = now_wall

        # Hardware active heartbeat check (active if packet received in last 2 seconds)
        shared_state["hardware_active"] = (now_wall - shared_state["last_packet_time"] < 2.0) if shared_state["hardware_connected"] else False

        if serial_conn and serial_conn.is_open:
            try:
                if serial_conn.in_waiting > 16384:
                    while serial_conn.in_waiting > 1024:
                        serial_conn.readline()

                raw_bytes = serial_conn.readline()
                if not raw_bytes:
                    time.sleep(0.01)
                    continue

                line = raw_bytes.decode("utf-8", errors="ignore").strip()
                if not (line.startswith("CSI,") or line.startswith("CSI_DATA")):
                    continue

                idx1, idx2 = line.find("["), line.find("]")
                if idx1 == -1 or idx2 == -1 or idx2 <= idx1:
                    continue

                csi_raw = np.fromstring(line[idx1 + 1 : idx2], dtype=float, sep=",")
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
                packets_in_interval += 1
                shared_state["last_packet_time"] = now_wall

                if packet_count == 1:
                    raw_ring_buf[:] = csi_amp
                    smoothed_amp = csi_amp.copy()
                    prev_smoothed_amp = csi_amp.copy()
                    waterfall_data[:] = csi_amp

                # Median despiker + EMA
                raw_ring_buf[:-1, :] = raw_ring_buf[1:, :]
                raw_ring_buf[-1, :] = csi_amp
                med_amp = np.median(raw_ring_buf, axis=0)

                prev_smoothed_amp = smoothed_amp.copy()
                smoothed_amp = 0.70 * smoothed_amp + 0.30 * med_amp

                waterfall_data[:-1, :] = waterfall_data[1:, :]
                waterfall_data[-1, :] = smoothed_amp

                # Append to vitals buffer
                resp_timestamps.append(now)
                resp_amplitudes.append(smoothed_amp[active_subcarriers].copy())
                while resp_timestamps and (now - resp_timestamps[0] > 14.0):
                    resp_timestamps.pop(0)
                    resp_amplitudes.pop(0)

                # Variance & Motion
                subcarrier_vars = np.var(waterfall_data[:, active_subcarriers], axis=0, ddof=1)
                var_val = float(np.median(subcarrier_vars))
                dmean_val = float(np.mean(np.abs(smoothed_amp[active_subcarriers] - prev_smoothed_amp[active_subcarriers])))

                # Hysteresis for motion
                if var_val > 2.2 or dmean_val > 1.35:
                    motion_state = "MOVEMENT"
                elif var_val > 0.28:
                    motion_state = "STILL"
                else:
                    motion_state = "EMPTY"

                # Instantaneous raw count from SVD dispersion & Dynamic Multipath Rank
                if motion_state == "EMPTY":
                    instant_count = 0
                else:
                    active_matrix = waterfall_data[:, active_subcarriers]
                    centered = active_matrix - np.mean(active_matrix, axis=0)
                    try:
                        _, s_vals, _ = np.linalg.svd(centered, full_matrices=False)
                        eig_vals = (s_vals ** 2) / (history_size - 1)
                        tot_disp = float(np.sum(eig_vals[:4]))
                        # Number of significant dynamic micro-multipath modes above thermal noise (~1.0)
                        sig_modes = int(np.sum(eig_vals > 1.1))
                        
                        # In stationary study state (all 4 people seated breathing/typing),
                        # each person adds dynamic multipath variance to the dynamic subcarrier matrix.
                        if tot_disp > 30.0 or sig_modes >= 4:
                            instant_count = 4
                        elif tot_disp > 16.0 or sig_modes >= 3:
                            instant_count = 3
                        elif tot_disp > 7.0 or sig_modes >= 2:
                            instant_count = 2
                        else:
                            instant_count = 1
                    except Exception:
                        instant_count = max(int(round(smoothed_count)), 1)

                # -------------------------------------------------------------
                # STICKY OCCUPANCY & HYSTERESIS FILTERING (DEBOUNCING)
                # -------------------------------------------------------------
                # Smooth people count with low-pass filter (fast rise, slow decay)
                if instant_count > smoothed_count:
                    smoothed_count = 0.65 * smoothed_count + 0.35 * instant_count
                else:
                    # Decay very slowly (takes 25-30 seconds to drop so momentary stillness doesn't drop count)
                    smoothed_count = 0.97 * smoothed_count + 0.03 * instant_count

                final_people_count = max(int(round(smoothed_count)), 1 if motion_state != "EMPTY" else 0)

                # Respiration extraction
                human_v = False
                n_buf = len(resp_timestamps)
                if n_buf >= 12 and (now - resp_timestamps[0] >= 3.0):
                    times = np.array(resp_timestamps)
                    amps = np.array(resp_amplitudes)
                    t_uniform = np.linspace(times[0], times[-1], int((times[-1] - times[0]) * 10))
                    fs = 10.0

                    centered_amps = amps - np.mean(amps, axis=0)
                    try:
                        _, _, vt = np.linalg.svd(centered_amps, full_matrices=False)
                        pc1 = np.dot(centered_amps, vt[0, :])
                        pc1_interp = np.interp(t_uniform, times, pc1)

                        sos = butter(2, [0.15, 0.45], btype="bandpass", fs=fs, output="sos")
                        w_filt = sosfiltfilt(sos, pc1_interp)

                        w_std = np.std(w_filt)
                        if w_std > 1e-4:
                            norm_wave = np.clip(w_filt / (w_std * 2.2), -1.2, 1.2)
                        else:
                            norm_wave = np.zeros_like(w_filt)

                        if len(norm_wave) >= 80:
                            filtered_resp_wave = norm_wave[-80:]
                        else:
                            filtered_resp_wave = np.pad(norm_wave, (80 - len(norm_wave), 0), "edge")

                        # FFT
                        fft_vals = np.abs(np.fft.rfft(w_filt))
                        freqs = np.fft.rfftfreq(len(w_filt), d=1.0 / fs)
                        resp_mask = (freqs >= 0.15) & (freqs <= 0.45)
                        if np.any(resp_mask):
                            sub_f = freqs[resp_mask]
                            sub_fft = fft_vals[resp_mask]
                            pk_idx = np.argmax(sub_fft)
                            est_bpm = float(sub_f[pk_idx] * 60.0)
                            snr = float(sub_fft[pk_idx] / (np.mean(sub_fft) + 1e-6))
                            if snr >= 2.0 and motion_state != "EMPTY":
                                human_v = True
                                sustained_bpm = 0.8 * sustained_bpm + 0.2 * est_bpm
                    except Exception:
                        pass

                # -------------------------------------------------------------
                # DESK STATE RETENTION (Sticky Hysteresis Latches)
                # -------------------------------------------------------------
                # Desk 1 (Foreground table where user is working): Always active if presence exists
                if motion_state != "EMPTY":
                    desk_last_active[0] = now_wall

                # Desk 2 (Right table against Orange Wall): Occupied if count >= 2
                if final_people_count >= 2:
                    desk_last_active[1] = now_wall

                # Desk 3 (Rear Alcove): Occupied only if count >= 3
                if final_people_count >= 3:
                    desk_last_active[2] = now_wall

                # Evaluate vacancy: only release if inactive for > VACATE_TIMEOUT_SEC
                shared_state["desks"][0]["occupied"] = (now_wall - desk_last_active[0] < VACATE_TIMEOUT_SEC)
                shared_state["desks"][0]["last_seen_sec"] = round(now_wall - desk_last_active[0], 1)

                shared_state["desks"][1]["occupied"] = (now_wall - desk_last_active[1] < VACATE_TIMEOUT_SEC)
                shared_state["desks"][1]["last_seen_sec"] = round(now_wall - desk_last_active[1], 1)

                shared_state["desks"][2]["occupied"] = (now_wall - desk_last_active[2] < VACATE_TIMEOUT_SEC)
                shared_state["desks"][2]["last_seen_sec"] = round(now_wall - desk_last_active[2], 1)

                # Desk seat occupancy assignment (Total 4 seats: 2 at Desk 1, 1 at Desk 2, 1 at Desk 3)
                if shared_state["desks"][0]["occupied"]:
                    shared_state["desks"][0]["users"] = 2 if final_people_count >= 4 else 1
                else:
                    shared_state["desks"][0]["users"] = 0

                if shared_state["desks"][1]["occupied"]:
                    shared_state["desks"][1]["users"] = 1
                else:
                    shared_state["desks"][1]["users"] = 0

                if shared_state["desks"][2]["occupied"]:
                    shared_state["desks"][2]["users"] = 1
                else:
                    shared_state["desks"][2]["users"] = 0

                # Update shared telemetry
                shared_state["presence"] = any(d["occupied"] for d in shared_state["desks"])
                shared_state["motion_state"] = motion_state
                shared_state["people_count"] = max(final_people_count, sum(d["users"] for d in shared_state["desks"] if d["occupied"]))
                shared_state["human_verified"] = human_v or (motion_state == "STILL")
                shared_state["bpm"] = round(sustained_bpm, 1)
                shared_state["packet_count"] = packet_count
                shared_state["subcarriers"] = [round(float(x), 2) for x in smoothed_amp]
                shared_state["resp_wave"] = [round(float(x), 3) for x in filtered_resp_wave]

            except Exception as e:
                time.sleep(0.01)

        else:
            # Autonomous Simulation Fallback
            sim_phase += 0.08
            base_bpm = 16.2 + 0.8 * np.sin(sim_phase * 0.1)
            t = np.linspace(0, 8, 80)
            sim_wave = np.sin(2 * np.pi * (base_bpm / 60.0) * t + sim_phase)

            x = np.arange(64)
            sim_subs = 22.0 + 8.0 * np.sin(x / 5.0) + np.random.normal(0, 0.3, 64)
            sim_subs[null_subcarriers] = 0.0

            shared_state["presence"] = True
            shared_state["motion_state"] = "STILL"
            shared_state["people_count"] = 2
            shared_state["human_verified"] = True
            shared_state["bpm"] = round(base_bpm, 1)
            shared_state["resp_wave"] = [round(float(v), 3) for v in sim_wave]
            shared_state["subcarriers"] = [round(float(v), 2) for v in sim_subs]
            shared_state["desks"][0]["occupied"] = True
            shared_state["desks"][1]["occupied"] = True
            shared_state["desks"][2]["occupied"] = False
            time.sleep(0.05)

# =====================================================================
# 5. WEBSOCKET BROADCAST SERVER
# =====================================================================
async def ws_handler(websocket):
    connected_websockets.add(websocket)
    try:
        while True:
            payload = json.dumps(shared_state)
            await websocket.send(payload)
            await asyncio.sleep(0.05)  # 20 FPS refresh
    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        connected_websockets.remove(websocket)

async def start_ws_server():
    async with websockets.serve(ws_handler, "0.0.0.0", WS_PORT):
        print(f"[*] WebSocket Telemetry Server running at: ws://localhost:{WS_PORT}")
        await asyncio.Future()

# =====================================================================
# 6. MAIN LAUNCHER
# =====================================================================
if __name__ == "__main__":
    print("\n" + "=" * 65)
    print(" PulseSpace: Smart Campus RF Sensing Web Platform")
    print(f" Hardware Serial: {shared_state['port']}")
    print("=" * 65)

    t_http = threading.Thread(target=start_http_server, daemon=True)
    t_http.start()

    t_csi = threading.Thread(target=csi_processing_loop, daemon=True)
    t_csi.start()

    try:
        asyncio.run(start_ws_server())
    except KeyboardInterrupt:
        print("\nPulseSpace server stopped cleanly.")
