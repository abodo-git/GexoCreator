"""A failing browser test leaves a picture behind, named after the test."""
import os
import pytest

from .harness import LAST_PAGE, _chrome, app_page, app_factory, boot_count  # noqa: F401  (pytest needs the fixtures in the conftest namespace)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    page = item.funcargs.get("app_page") or (LAST_PAGE[-1] if LAST_PAGE else None)
    if page is None:
        return
    out = os.path.join(os.path.dirname(__file__), "failures", f"{item.name}.png")
    try:
        page.shot(out)
        report.sections.append(("browser screenshot", out))
        print(f"\n[browser] the screen that failed: {out}")
    except Exception:
        pass


def pytest_sessionfinish(session, exitstatus):
    """Leave the boot count where the runner asked for it, so a boot's share of a file's cost is measurable."""
    out = os.environ.get("GEXO_BOOT_COUNT")
    if not out:
        return
    try:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(str(boot_count()))
    except OSError:
        pass
