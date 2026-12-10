"""The one browser test whose whole job is to boot the app, so a boot can be measured.

The runner needs to know what a boot costs before it can decide whether a file's whole run fits a shard's
timeout: a file that measures 85.0s against an 85s timeout is not a fit, because it will pay a boot again
when it runs. Rather than invent a margin, the record measures one - this test - and the runner reads it.
"""


def test_the_app_boots_and_publishes_its_semantics_tree(app_page):
    nodes = app_page.page.query_selector_all("flt-semantics")
    assert len(nodes) > 5, f"the app booted but published {len(nodes)} semantics nodes"
