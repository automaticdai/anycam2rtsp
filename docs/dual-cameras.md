# Saved dual-camera setup

`config.dual.yaml` is the reusable configuration: `cam0` is the Logitech C920
and `cam1` is the Logitech BRIO, both configured for 1920×1080 at 30 fps with
NVENC H.264 encoding. MJPEG decoding uses the CPU.

The same settings are saved in the local `config.yaml` and in
`D:\anycam2rtsp-windows\config.yaml`. The generated Windows
`mediamtx.yml` is also ready to use.

To start both cameras next time, run in Windows PowerShell:

```powershell
cd D:\anycam2rtsp-windows
.\start.ps1
```

Leave that window running. Preview the cameras on Windows at
<http://localhost:8889/cam0> and <http://localhost:8889/cam1>.

To monitor both streams from the repository in WSL:

```bash
.venv/bin/anycam2rtsp watch -c config.dual.yaml
```

After editing the Windows camera configuration, regenerate before starting:

```powershell
.\generate.ps1 -NoHwMjpeg
.\start.ps1
```

Keep the Windows configuration and `config.dual.yaml` in sync when changing
camera IDs or the RTSP port. Avoid `-Reconfigure` when reusing this setup:
device discovery may assign different camera IDs.
