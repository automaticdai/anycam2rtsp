import yaml

from anycam2rtsp.config import (AppConfig, CameraConfig, ClientConfig, EncodeConfig,
                           ServerConfig, SourceConfig, VideoConfig)
from anycam2rtsp.mediamtx import render_mediamtx_config


def app_config(n=2):
    cams = tuple(
        CameraConfig(id=f"cam{i}",
                     source=SourceConfig(type="dshow", device=f"Camera {i}"),
                     video=VideoConfig(1920, 1080, 30),
                     encode=EncodeConfig())
        for i in range(n))
    return AppConfig(server=ServerConfig(rtsp_port=8554),
                     cameras=cams, client=ClientConfig())


def test_one_path_per_camera():
    doc = yaml.safe_load(render_mediamtx_config(app_config(3)))
    assert sorted(doc["paths"]) == ["cam0", "cam1", "cam2"]


def test_rtsp_port_comes_from_config():
    doc = yaml.safe_load(render_mediamtx_config(app_config()))
    assert doc["rtspAddress"] == ":8554"


def test_each_path_runs_its_own_ffmpeg_and_restarts_it():
    doc = yaml.safe_load(render_mediamtx_config(app_config()))
    cam0 = doc["paths"]["cam0"]
    assert "ffmpeg" in cam0["runOnInit"]
    assert '"video=Camera 0"' in cam0["runOnInit"]
    assert cam0["runOnInitRestart"] is True


def test_each_camera_publishes_to_its_own_path():
    doc = yaml.safe_load(render_mediamtx_config(app_config()))
    assert doc["paths"]["cam0"]["runOnInit"].endswith("/cam0")
    assert doc["paths"]["cam1"]["runOnInit"].endswith("/cam1")


def test_software_fallback_propagates_to_generated_commands():
    doc = yaml.safe_load(
        render_mediamtx_config(app_config(), hw_mjpeg_decode=False))
    assert "mjpeg_cuvid" not in doc["paths"]["cam0"]["runOnInit"]


def test_unused_protocols_are_disabled_but_webrtc_stays_on():
    """This system publishes and consumes RTSP only. RTMP/HLS/SRT each bind
    a fixed default port regardless of rtspAddress, so leaving them enabled
    lets an orphaned MediaMTX process squat on those ports and break the
    next instance's startup. WebRTC stays on for browser inspection."""
    doc = yaml.safe_load(render_mediamtx_config(app_config()))
    assert doc["rtmp"] is False
    assert doc["hls"] is False
    assert doc["srt"] is False
    assert doc["webrtc"] is True


import pytest

from anycam2rtsp.config import ConfigError
from anycam2rtsp.mediamtx import NoCamerasForHostError, parse_bitrate


def pi_camera(cam_id="cm4", host="192.168.0.18", mode="1640:1232"):
    return CameraConfig(
        id=cam_id, host=host,
        source=SourceConfig(type="rpiCamera", mode=mode),
        video=VideoConfig(1280, 960, 30),
        encode=EncodeConfig(bitrate="4M", gop=30))


def mixed_config(*pis):
    windows = CameraConfig(id="cam0",
                           source=SourceConfig(type="dshow", device="Cam"),
                           video=VideoConfig(), encode=EncodeConfig())
    return AppConfig(server=ServerConfig(rtsp_port=8554),
                     cameras=(windows, *pis), client=ClientConfig())


def test_parse_bitrate():
    assert parse_bitrate("4M") == 4_000_000
    assert parse_bitrate("800k") == 800_000
    assert parse_bitrate("4000000") == 4_000_000
    assert parse_bitrate("1.5M") == 1_500_000
    with pytest.raises(ConfigError):
        parse_bitrate("fast")


def test_rpicamera_path_uses_native_source():
    doc = yaml.safe_load(render_mediamtx_config(
        mixed_config(pi_camera()), host="192.168.0.18"))
    assert doc["paths"]["cm4"] == {
        "source": "rpiCamera",
        "rpiCameraWidth": 1280, "rpiCameraHeight": 960, "rpiCameraFPS": 30,
        "rpiCameraBitrate": 4000000, "rpiCameraIDRPeriod": 30,
        "rpiCameraMode": "1640:1232",
        "rpiCameraHFlip": False, "rpiCameraVFlip": False,
    }
    assert doc["moq"] is False


def test_rpicamera_without_mode_omits_the_key():
    doc = yaml.safe_load(render_mediamtx_config(
        mixed_config(pi_camera(mode=None)), host="192.168.0.18"))
    assert "rpiCameraMode" not in doc["paths"]["cm4"]


def test_default_render_skips_cameras_with_a_host():
    doc = yaml.safe_load(render_mediamtx_config(mixed_config(pi_camera())))
    assert list(doc["paths"]) == ["cam0"]
    assert "moq" not in doc


def test_host_filter_selects_only_that_hosts_cameras():
    cfg = mixed_config(pi_camera(),
                       pi_camera("zero2", "192.168.0.24", "1296:972"))
    doc = yaml.safe_load(render_mediamtx_config(cfg, host="192.168.0.24"))
    assert list(doc["paths"]) == ["zero2"]


def test_host_with_no_cameras_is_an_error():
    with pytest.raises(NoCamerasForHostError):
        render_mediamtx_config(mixed_config(pi_camera()), host="nope")
