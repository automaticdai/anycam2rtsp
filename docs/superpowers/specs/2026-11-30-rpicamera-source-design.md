# rpiCamera source — design (short)

Approved 2026-11-30.

## Intent

Make Raspberry Pi CSI cameras (rpi-cm4 IMX219, rpi-zero-2 OV5647) ordinary
cameras in `config.yaml`, so `anycam2rtsp watch` and `MultiCameraClient` read
them alongside the Windows USB cameras. Each Pi runs its own MediaMTX with
the built-in `source: rpiCamera`, which uses the Pi's hardware H.264 encoder.
No ffmpeg runs on the Pi.

## Goals

- New source type `rpiCamera` with optional `mode` (sensor mode, for example
  `"1640:1232"`), `hflip` and `vflip`.
- Optional per-camera `host`. A camera without one is served by the Windows
  machine, exactly as before.
- `serve-config` renders only cameras without `host` by default, which keeps
  the Windows bundle unchanged. `serve-config --host H` renders the cameras
  whose `host == H`. If no camera matches, it errors.
- The client builds each camera's URL from its own `host`. It falls back to
  the discovered (or `--host`) Windows host. `watch` skips Windows host
  discovery when every camera has a `host`.

## Non-goals

- Linux/V4L2 webcams (next change).
- Copying files to Pis, systemd units on Pis, Windows script changes.
- Installing anycam2rtsp on a Pi. Generate `mediamtx.yml` in WSL and copy it.

## Constraints

- An rpiCamera path uses `video.width/height/fps` →
  `rpiCameraWidth/Height/FPS`, `encode.bitrate` → `rpiCameraBitrate` (integer
  bits/s, so "4M" becomes 4000000), and `encode.gop` → `rpiCameraIDRPeriod`.
  `encode.codec/preset/tune` don't apply and are ignored.
- MediaMTX v1.21.4 was verified on both Pis (2026-11-30). It needs `moq: false`
  to avoid an unused listener. Older versions reject the unknown `moq` key,
  so it's emitted only in rpiCamera (Pi) configs. The Windows bundle pins
  v1.9.3.
- `rpiCamera` is invalid with `device`. `dshow` still requires `device`.

## Approaches

1. **MediaMTX `rpiCamera` source (chosen).** No capture process to supervise.
   Hardware encoding, fits the zero-2's 512 MB.
2. ffmpeg/rpicam-vid via `runOnInit` on the Pi. Rejected: it reimplements what
   MediaMTX does natively, and it needs ffmpeg on the Pi.
3. A separate Pi-only tool. Rejected: the user wants these cameras in the
   same config and client as the Windows ones.

## Verification

Unit tests for config parsing, rendering, host filtering and per-camera URLs.
Live check: render each Pi's config in WSL, run it on that Pi, and run `watch`
against both Pis.
