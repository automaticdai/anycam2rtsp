# rpiCamera Source Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let `config.yaml` describe Raspberry Pi CSI cameras (`source.type: rpiCamera`) on their own hosts, render a per-host `mediamtx.yml` for them, and have the client read each camera from its own host.

**Architecture:** The camera config gains an optional `host` and a new source type. `render_mediamtx_config` filters cameras by host and emits `source: rpiCamera` paths (no ffmpeg) for Pi cameras. The client resolves each camera's URL from `camera.host`, falling back to the Windows host.

**Tech Stack:** Python 3.12+, PyYAML, pytest; MediaMTX v1.21.4 on the Pis.

**Spec:** `docs/superpowers/specs/2026-11-30-rpicamera-source-design.md`

## Global Constraints

- Cameras without `host` must render and connect exactly as before. All 103 existing unit tests stay green, unchanged.
- rpiCamera mapping: `video.width/height/fps` → `rpiCameraWidth/Height/FPS`; `encode.bitrate` → `rpiCameraBitrate` (int bits/s); `encode.gop` → `rpiCameraIDRPeriod`; `source.mode` → `rpiCameraMode`; `hflip/vflip` → `rpiCameraHFlip/VFlip`. `codec/preset/tune` are ignored.
- `moq: false` is emitted only when the rendered config contains an rpiCamera path. MediaMTX v1.9.3 (Windows) rejects the unknown key.
- No commits until the user approves (repo rule: commit only when asked). Work on branch `feat/rpicamera-source`.

## Review Focus

- `host` set on a dshow camera with plain `serve-config`: the camera is skipped, not rendered for Windows. Covered by Task 2 `test_default_render_skips_cameras_with_a_host`.
- `serve-config --host X` with a typo: it must error, not write an empty `paths:` file that starts a camera-less server. Covered by Task 2 `test_host_with_no_cameras_is_an_error`.
- `bitrate: 4M` vs `"4000000"` vs `800k` vs garbage. Covered by Task 2 `test_parse_bitrate`.
- `watch` with only Pi cameras on a machine where `ip route` gives a useless gateway: discovery must be skipped. Covered by Task 3 `test_watch_skips_discovery_when_every_camera_has_a_host`.
- `device:` given for an rpiCamera, `mode:` given for dshow: this is a config error, not silently ignored. Covered by Task 1.

---

### Task 1: Config — `host` and `rpiCamera` source

**Files:**
- Modify: `src/anycam2rtsp/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `SourceConfig(type: str, device: str | None = None, mode: str | None = None, hflip: bool = False, vflip: bool = False)`; `CameraConfig.host: str | None = None` (new last field, default None); `VALID_SOURCE_TYPES = {"dshow", "lavfi", "rpiCamera"}`.

- [ ] **Step 1: Write failing tests** in `tests/test_config.py` (reuse the file's existing YAML-writing helper):
  - `test_loads_rpicamera_with_host_and_mode`: camera `{id: cm4, host: 192.168.0.18, source: {type: rpiCamera, mode: "1640:1232", hflip: true}}` → `cam.host == "192.168.0.18"`, `cam.source.mode == "1640:1232"`, `cam.source.hflip is True`, `cam.source.vflip is False`.
  - `test_host_defaults_to_none`: an existing dshow camera → `cam.host is None`.
  - `test_rejects_device_on_rpicamera`: `ConfigError` matching `"rpiCamera"`.
  - `test_rejects_rpicamera_options_on_dshow`: dshow with `mode: "1:1"` → `ConfigError` matching `"mode"`.
  - `test_rejects_unknown_source_key`: `source: {type: rpiCamera, mdoe: x}` → `ConfigError` matching `"mdoe"`.
  - `test_rejects_empty_host`: `host: ""` → `ConfigError`.
- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_config.py -q`. Expected: the 6 new tests FAIL.
- [ ] **Step 3: Implement.** Build `SourceConfig` through `_construct` so unknown keys are rejected. Validate per type: `device` is only for dshow; `mode/hflip/vflip` only for rpiCamera. `host` must be a non-empty string when present.
- [ ] **Step 4:** Run `.venv/bin/python -m pytest tests -m "not integration" -q`. Expected: all pass.

### Task 2: Rendering — rpiCamera paths and host filtering

**Files:**
- Modify: `src/anycam2rtsp/mediamtx.py`, `src/anycam2rtsp/cli.py` (`serve-config`)
- Test: `tests/test_mediamtx.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: Task 1 `CameraConfig.host`, `SourceConfig.mode/hflip/vflip`.
- Produces: `parse_bitrate(value: str) -> int`; `render_mediamtx_config(config, *, hw_mjpeg_decode=True, host: str | None = None) -> str`; `write_mediamtx_config(..., host: str | None = None)`; a `NoCamerasForHostError(ConfigError)` raised when the filter selects nothing; CLI `serve-config --host H`.

- [ ] **Step 1: Write failing tests:**
  - `test_parse_bitrate`: `"4M"→4_000_000`, `"800k"→800_000`, `"4000000"→4_000_000`, `"1.5M"→1_500_000`. `"fast"` raises `ConfigError`.
  - `test_rpicamera_path_uses_native_source`: rendering with `host="192.168.0.18"` for a cm4 camera (mode `1640:1232`, video 1280x960@30, bitrate `4M`, gop 30) gives path `cm4 == {"source": "rpiCamera", "rpiCameraWidth": 1280, "rpiCameraHeight": 960, "rpiCameraFPS": 30, "rpiCameraBitrate": 4000000, "rpiCameraIDRPeriod": 30, "rpiCameraMode": "1640:1232", "rpiCameraHFlip": False, "rpiCameraVFlip": False}`, no `runOnInit`, and `doc["moq"] is False`.
  - `test_rpicamera_without_mode_omits_the_key`: `"rpiCameraMode" not in path`.
  - `test_default_render_skips_cameras_with_a_host`: a config with dshow `cam0` (no host) plus `cm4` (host) gives paths `== ["cam0"]` and `"moq" not in doc`.
  - `test_host_filter_selects_only_that_hosts_cameras`: two Pis' cameras; `host="192.168.0.24"` gives only that Pi's path.
  - `test_host_with_no_cameras_is_an_error`: raises `NoCamerasForHostError`.
  - `tests/test_cli.py::test_serve_config_host_flag_writes_pi_config`: `main(["serve-config", "-c", cfg, "-o", out, "--host", "192.168.0.18"])` returns 0 and the written YAML has only `cm4`. With `--host nope` it returns 2.
- [ ] **Step 2:** Run the two test files. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** Filter with `cam.host == host` (where `host=None` selects cameras without a host). Branch per camera: rpiCamera → native-source dict, otherwise the existing `runOnInit` path. Add `"moq": False` only if any rendered camera is rpiCamera. Update the `serve-config` print to say "run on <host>: mediamtx <file>" when `--host` is given.
- [ ] **Step 4:** Run `.venv/bin/python -m pytest tests -m "not integration" -q`. Expected: all pass.

### Task 3: Client — per-camera host

**Files:**
- Modify: `src/anycam2rtsp/client.py`, `src/anycam2rtsp/cli.py` (`_watch`)
- Test: `tests/test_client.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: Task 1 `CameraConfig.host`.
- Produces: `MultiCameraClient(config, host: str | None, ...)`, which raises `ValueError` at construction if a camera has no `host` and `host` is None. `_url(camera: CameraConfig) -> str`.

- [ ] **Step 1: Write failing tests:**
  - `test_camera_host_overrides_the_default_host`: cameras `cam0` (no host) and `cm4` (host `192.168.0.18`), `host="172.30.64.1"`. The opener receives `rtsp://172.30.64.1:8554/cam0` and `rtsp://192.168.0.18:8554/cm4`.
  - `test_default_host_may_be_none_when_every_camera_has_one`: this constructs and starts without error.
  - `test_missing_default_host_is_an_error_when_a_camera_needs_it`: raises `ValueError` matching `"cam0"`.
  - `tests/test_cli.py::test_watch_skips_discovery_when_every_camera_has_a_host`: monkeypatch `discover_windows_host` to raise, and patch `MultiCameraClient` to a stub that records `host` and raises `KeyboardInterrupt` on enter. `watch` returns 0 and the stub received `host=None`.
- [ ] **Step 2:** Run the two test files. Expected: the new tests FAIL.
- [ ] **Step 3: Implement.** `_watch` discovers the host only when `args.host` is unset and some camera has no `host`. The "connecting to" line lists the distinct hosts.
- [ ] **Step 4:** Run `.venv/bin/python -m pytest tests -m "not integration" -q`, then `-m integration`. Expected: all pass (103 + new unit tests; 5 integration).

### Task 4: Docs, example config, live check

**Files:**
- Create: `config.pi.example.yaml` (cm4 `192.168.0.18` mode `1640:1232`; zero-2 `192.168.0.24` mode `1296:972`; both 1280x960@30, `bitrate: 4M`, `gop: 30`)
- Modify: `README.md` (a short "Raspberry Pi CSI cameras" section: config fields, `serve-config --host`, copy to the Pi, run `./mediamtx mediamtx.yml`, MediaMTX ≥ v1.21 on the Pi, camera exclusivity)

- [ ] **Step 1:** Confirm `load_config("config.pi.example.yaml")` loads (one-liner).
- [ ] **Step 2: Live check.** For each Pi: `anycam2rtsp serve-config -c config.pi.example.yaml -o /tmp/<pi>.yml --host <ip>`, then copy it to `~/mediamtx/anycam.yml`. Stop `mediamtx-preview` if it's running, and start the new config as transient unit `anycam2rtsp-test` (same `systemd-run --user` form as the preview, with `$HOME` paths). Then run `anycam2rtsp watch -c config.pi.example.yaml --interval 2` for ~10 s. Expected: both cameras `ok`, frames climbing, `reconnects=0`. Stop the test units afterwards and restore nothing else.
- [ ] **Step 3:** Ask the user whether to commit (branch `feat/rpicamera-source`, message without any Co-Authored-By trailer, per the user's standing rule).
