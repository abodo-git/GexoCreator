"""البطاقة العربية على الشاشة: لم تُقرأ على بكسلات قبل الآن.

الواجهة العربية تُبنى من نفس الشيفرة، لكن كل سطر فيها أطول أو أقصر من الإنجليزي، والسطر الذي يلتف
يترك كلمة وحيدة في آخره ويُخرج الزر من الشاشة. هذا الاختبار يفتح بطاقة الصوت المنتهي بالعربية عند 360
ويقيس: كل سطر عرض في سطر واحد، والزر داخل الشاشة.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from .harness import seed_project

MODELS = {"models": [{"name": "models/gemini-3.8-flash"},
                     {"name": "models/gemini-3.8-flash-tts"},
                     {"name": "models/gemini-3.8-flash-lite-tts"}]}


class _Stub(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps(MODELS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.dumps({"error": {"code": 500, "message": "no call expected"}}).encode()
        self.send_response(500)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def stub(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/v1beta/models"
    monkeypatch.setenv("GEXO_GEMINI_BASE", base + "/")
    monkeypatch.setenv("GEXO_GEMINI_MODELS_URL", base)
    yield srv
    srv.shutdown()


def test_the_arabic_spent_voice_card_fits_at_360(app_factory, stub):
    import time as _t
    voice = "gemini-3.8-flash-tts"

    def seed(home):
        os.makedirs(os.path.join(home, "secrets"), exist_ok=True)
        with open(os.path.join(home, "secrets", "gemini_key"), "w") as f:
            f.write("stub-key")
        with open(os.path.join(home, "settings.json"), "w") as f:
            json.dump({"ui_lang": "ar", "text_model": "", "tts_model": "",
                       "tts_bench": {voice: _t.time() + 3600}}, f)
        return seed_project(home, title="مشروع صوت منتهي", stage="script", voice_model=voice)

    a = app_factory(seed=seed, lang="ar", size={"width": 360, "height": 800})
    a.click_label("مشروع صوت منتهي")
    a.click_label("متابعة")
    assert a.wait_for_text("لا طلبات متبقية", timeout=40) or a.wait_for_text("التحويل إلى", timeout=10), \
        a.texts()[:600]

    a.page.wait_for_timeout(1500)
    nodes = [n for n in a.nodes() if n["label"]]
    texts = " ".join(n["label"] for n in nodes)
    print("\nSCREEN:", texts[:1200])
    print("\nLABELS:", [(n["label"][:40], n["h"]) for n in nodes][:40])
    # كل سطر عرض حاضر بالضبط كما هو في القاموس، وعلى سطر واحد: سطر ملتف يقارب ضعف ارتفاع سطر واحد،
    # وغياب السطر يجعل أي قياس عليه بلا معنى، فلا يُمرَّر الاختبار بلا سطور.
    from gexocreator.core.errors import ERR
    words = ERR["ar"]
    lines = [words["switch_lead"], "gemini-3.8-flash-lite-tts", words["switch_cost_one"],
             words["switch_cap_unknown"], words["switch_maybe_has_one"]]
    # معرّف الموديل يصل محاطاً بمحارف العزل ثنائي الاتجاه (U+2066/U+2069) ليبقى لاتينياً سليماً
    # داخل سطر عربي؛ تُنزع هنا قبل المطابقة، وإلا قاس الاختبار محارف التحكم لا السطر.
    clean = lambda s: s.strip().strip("\u2066\u2069\u200e\u200f")
    by_label = {clean(n["label"]): n for n in nodes}
    for line in lines:
        assert line in by_label, f"سطر عرض غائب عن الشاشة: {line!r} — {list(by_label)[:20]}"
        assert by_label[line]["h"] <= 26, f"سطر عرض ملتف ({by_label[line]['h']}px): {line!r}"
    btn = next((n for n in a.nodes(role="button") if "تحويل" in n["label"]), None)
    assert btn, [n["label"] for n in a.nodes(role="button")]
    assert btn["h"] <= 56, f"زر التحويل {btn['h']}px، أي أن نصه التف"
    assert btn["y"] + btn["h"] <= 800, f"الزر خارج الشاشة: y={btn['y']} h={btn['h']}"
    a.shot("/downloads/ar_spent_voice_360.png")
