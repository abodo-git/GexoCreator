"""Opening a file on the phone: the launcher is a coroutine, and an unawaited one is silence.

Page.launch_url is async in the pinned Flet version. Passing it to open_path as a plain callable meant
the call returned a coroutine nobody ran: no launch, no exception, and therefore no "could not open it"
dialog either. The user taps Open folder and nothing at all happens, on the one platform where the file
is otherwise unreachable.
"""
import asyncio

import pytest

from gexocreator.ui.app import launcher, open_path


class FakePage:
    """Just the two things the launcher uses: a coroutine to launch with, and a task runner."""

    def __init__(self):
        self.scheduled = []

    async def launch_url(self, url):
        return url

    def run_task(self, handler, *args, **kwargs):
        self.scheduled.append((handler, args, kwargs))
        asyncio.run(handler(*args, **kwargs))


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setenv("ANDROID_ROOT", "/system")
    return FakePage()


def test_the_phone_launcher_is_scheduled_instead_of_dropped(tmp_path, phone):
    target = tmp_path / "clip.mp4"
    target.write_bytes(b"x")
    open_path(str(target), opener=launcher(phone))
    assert phone.scheduled, "the launcher was called and nothing was scheduled, so nothing would open"
    handler, args, _ = phone.scheduled[0]
    assert handler == phone.launch_url and args == ("file://" + str(target),)


def test_a_synchronous_opener_still_opens(tmp_path, phone):
    target = tmp_path / "clip.mp4"
    target.write_bytes(b"x")
    seen = []
    open_path(str(target), opener=seen.append)
    assert seen == ["file://" + str(target)]


def test_a_missing_file_is_still_an_error(tmp_path, phone):
    with pytest.raises(FileNotFoundError):
        open_path(str(tmp_path / "gone.mp4"), opener=launcher(phone))


def test_passing_the_async_launcher_straight_through_opens_nothing(tmp_path, phone):
    """The shape this app had: the coroutine is created, nobody runs it, and nothing reports a failure.

    This is the defect, kept as a check so the launcher cannot be removed again without a red test.
    """
    target = tmp_path / "clip.mp4"
    target.write_bytes(b"x")
    with pytest.warns(RuntimeWarning, match="never awaited"):
        open_path(str(target), opener=phone.launch_url)
    assert phone.scheduled == [], "the unawaited launcher was somehow run; this test is no longer the defect"
