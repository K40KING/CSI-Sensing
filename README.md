# CSI-Sensing

ESP-IDF firmware and a Python visualization client for Wi-Fi CSI-based motion and presence sensing.

## Firmware

`main/app_main.c` connects an ESP32-class device to Wi-Fi, captures CSI frames, and prints them over UART at a high baud rate.

```sh
idf.py menuconfig
idf.py build
idf.py -p PORT flash monitor
```

Set the enterprise Wi-Fi SSID, username, and password in menuconfig. Do not commit generated `sdkconfig` files containing credentials.

## Python visualization

`csi_visualizer.py` reads CSI frames from a serial port and plots signal features and movement state.

```sh
python3 -m pip install matplotlib numpy pyserial
python3 csi_visualizer.py
```

Update `SERIAL_PORT`, `BAUD_RATE`, and detection thresholds near the top of the script as needed.
