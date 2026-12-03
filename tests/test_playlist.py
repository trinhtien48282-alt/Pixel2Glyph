"""Playlist order, navigation and folder scanning."""

from pathlib import Path

from pixel2glyph.playback.playlist import Playlist, scan_folder

SUFFIXES = (".mp4", ".mkv")


def test_empty_playlist_has_nothing_to_play():
    playlist = Playlist()
    assert playlist.current is None
    assert not playlist.has_next and not playlist.has_previous
    assert playlist.next() is None and playlist.previous() is None


def test_set_selects_first_and_navigation_stops_at_ends():
    playlist = Playlist()
    playlist.set([Path("a.mp4"), Path("b.mp4"), Path("c.mp4")])
    assert playlist.current == Path("a.mp4")
    assert playlist.previous() is None
    assert playlist.next() == Path("b.mp4")
    assert playlist.next() == Path("c.mp4")
    assert playlist.next() is None
    assert playlist.current == Path("c.mp4")
    assert playlist.previous() == Path("b.mp4")


def test_add_makes_first_item_current_only():
    playlist = Playlist()
    playlist.add(Path("a.mp4"))
    playlist.add(Path("b.mp4"))
    assert playlist.current == Path("a.mp4")
    assert len(playlist) == 2
    assert playlist.has_next


def test_set_replaces_previous_items():
    playlist = Playlist()
    playlist.set([Path("a.mp4"), Path("b.mp4")])
    playlist.next()
    playlist.set([Path("z.mp4")])
    assert playlist.items == [Path("z.mp4")]
    assert playlist.current == Path("z.mp4")


def test_scan_folder_filters_suffixes_and_sorts_naturally(tmp_path):
    for name in ("clip10.mp4", "clip2.mp4", "Clip1.MKV", "notes.txt", "photo.png"):
        (tmp_path / name).write_bytes(b"x")
    (tmp_path / "sub.mp4").mkdir()  # a directory is not a file
    names = [p.name for p in scan_folder(tmp_path, SUFFIXES)]
    assert names == ["Clip1.MKV", "clip2.mp4", "clip10.mp4"]
