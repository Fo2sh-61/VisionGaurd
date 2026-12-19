"""T015 — CameraSource: validation never raises on failure, webcam & RTSP."""

from tracking.camera_source import CameraSource


def test_webcam_validate_returns_bool_and_message():
    cam = CameraSource(
        source_type="webcam", source_value=0, display_name="Test Webcam"
    )
    ok, err = cam.validate()
    # If no webcam is attached, ok=False with a non-empty error string — but
    # it MUST be a tuple of (bool, str) and MUST NOT raise.
    assert isinstance(ok, bool)
    assert isinstance(err, str)


def test_invalid_rtsp_returns_false_with_message():
    cam = CameraSource(
        source_type="ip_camera",
        source_value="rtsp://0.0.0.0:554/invalid",
        display_name="Bad Cam",
    )
    ok, err = cam.validate()
    assert ok is False
    assert len(err) > 0


def test_display_name_required():
    import pytest

    with pytest.raises(ValueError):
        CameraSource(source_type="webcam", source_value=0, display_name="")


def test_rtsp_url_required_for_ip_camera():
    import pytest

    with pytest.raises(ValueError):
        CameraSource(
            source_type="ip_camera",
            source_value="http://not-rtsp",
            display_name="Bad",
        )
