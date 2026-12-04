"""Hardware decoding must fall back to software: tested with a generated GIF (no hardware codec)."""

from PIL import Image

from pixel2glyph.core.decoder import VideoDecoder, hardware_devices


def make_gif(path):
    frames = [Image.new("RGB", (16, 16), (60 * i, 20, 20)) for i in range(4)]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=100)


def test_hardware_devices_is_a_tuple_of_names():
    devices = hardware_devices()
    assert isinstance(devices, tuple)
    assert all(isinstance(name, str) for name in devices)


def test_software_decoding_reports_no_hardware(tmp_path):
    path = tmp_path / "clip.gif"
    make_gif(path)
    with VideoDecoder(path) as decoder:
        assert decoder.info.hw_decoder is None
        assert len(list(decoder.frames())) >= 1


def test_hardware_request_falls_back_to_software(tmp_path):
    path = tmp_path / "clip.gif"
    make_gif(path)
    with VideoDecoder(path, hw=True) as decoder:
        assert decoder.info.hw_decoder is None  # a GIF cannot be decoded in hardware
        frames = list(decoder.frames())
    assert len(frames) >= 1
    assert frames[0].image.shape == (16, 16, 3)
    assert [f.time for f in frames] == sorted(f.time for f in frames)
