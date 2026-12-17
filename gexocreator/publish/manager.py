"""Decides per platform: direct post if linked, else export + reminder."""
from __future__ import annotations
import copy, datetime, hashlib, os, re
from ..core import config
from .platforms import PLATFORMS
from .direct import PUBLISHERS
from .export import export_pack, save_reminder, video_seconds, spec_checks, pack_video
from .http import AuthError, HttpError, PlatformRefused


def creds_for(pid):
    plat = PLATFORMS[pid]
    c = {f: config.get_secret(f"{pid}_{f}") for f in plat.fields}
    return c if plat.fields and all(c.values()) else None


def _digest(creds):
    """What was tried, so a rejection belongs to THESE credentials and not to the platform for ever."""
    if not creds:
        return ""
    return hashlib.sha1("\x00".join(str(creds[k]) for k in sorted(creds)).encode()).hexdigest()[:16]


def _rejections():
    return dict(config.load_settings().get("link_rejected") or {})


def _looks_like_auth_failure(err):
    """A refusal of the credentials, as opposed to a network that was not there.

    A timeout must not take the link away: the token is probably fine and the next attempt will work. Only
    what the platform says about the credentials themselves does that."""
    text = str(err or "").lower()
    return bool(re.search(r"\b401\b|\b403\b|unauthori[sz]ed|forbidden|invalid[ _-]?(token|key|password)"
                          r"|authentication", text))


def mark_rejected(pid):
    """Remember that the platform refused these credentials."""
    creds = creds_for(pid)
    if not creds:
        return
    st = config.load_settings()
    st.setdefault("link_rejected", {})[pid] = _digest(creds)
    (st.get("link_verified") or {}).pop(pid, None)
    config.save_settings(st)


def mark_verified(pid):
    """The platform accepted them: a rejection recorded for older credentials no longer applies."""
    st = config.load_settings()
    changed = (st.get("link_rejected") or {}).pop(pid, None) is not None
    creds = creds_for(pid)
    if creds:
        st.setdefault("link_verified", {})[pid] = _digest(creds)
        changed = True
    if changed:
        config.save_settings(st)


def was_rejected(pid):
    """Whether the credentials here are the ones a platform refused - for the row's sentence, not its button."""
    creds = creds_for(pid)
    return bool(creds) and _rejections().get(pid) == _digest(creds)


def can_attempt(pid):
    """Whether publishing will try the direct route: the credentials are here. Not the same question as
    "is it linked" - an unverified token is worth trying and is not worth claiming - and the promise the app
    makes about a scheduled post follows THIS, because it is what publish() will do."""
    return pid in PUBLISHERS and creds_for(pid) is not None


def will_post(pid):
    """Whether a scheduled post on this platform will really try to post: the credentials are here AND the
    platform has not refused them.

    Not the same question as can_attempt(), which is "are the credentials here" - a refused token is still
    stored, so can_attempt() says yes to an account this app's own link_state() calls "refused". The queue row
    used can_attempt(), so it promised a post on an account the rest of the app called Not linked, and the
    promise_changed sentence (which asked the same question) never fired. Measured 2026-12-17: the row said
    "post" with a refusal recorded against exactly those credentials, and the fire would have exported a pack.
    An unverified token still counts: it is worth trying and it may well post."""
    return can_attempt(pid) and link_state(pid) != "refused"


def is_linked(pid):
    """Whether this platform is linked: the credentials are here AND the platform has not refused them.

    Until 2026-12-14 this was "every credential field is a non-empty string", so a token with a typo made the
    row say Linked and its button say Direct publish. He scheduled a post believing the route worked, the
    direct post was refused, and the app quietly fell back to an export pack: the thing he believed was
    handled was not posted. A saved token nobody has tried is still a link - the row is allowed to be hopeful
    once - but a refusal takes it back until the credentials change."""
    return link_state(pid) == "linked"


def _verified():
    return dict(config.load_settings().get("link_verified") or {})


def verify(pid, creds):
    """Ask the platform whether these credentials are its own. None when there is nothing to ask.

    Best effort and short: a verification call that hangs is worse than no verification, because the man is
    standing at the dialog waiting for a tap to do something. Six seconds, and a network that was not there
    comes back as None - not as a refusal."""
    from . import direct
    fn = direct.VERIFIERS.get(pid)
    if fn is None or not creds:
        return None
    try:
        return True if fn(creds) else False
    except Exception as e:
        if _looks_like_auth_failure(e):
            return False
        return None


def link_state(pid):
    """"none" | "unverified" | "refused" | "linked" - what the row is allowed to say about this platform."""
    if pid not in PUBLISHERS:
        return "none"
    creds = creds_for(pid)
    if creds is None:
        return "none"
    digest = _digest(creds)
    if _rejections().get(pid) == digest:
        return "refused"
    if _verified().get(pid) == digest:
        return "linked"
    return "unverified"


def link(pid, values: dict):
    """Store the credentials and ask the platform about them, once, best effort."""
    for k, v in values.items():
        config.set_secret(f"{pid}_{k}", v)
    creds = creds_for(pid)
    verdict = verify(pid, creds)
    if verdict is True:
        mark_verified(pid)
    elif verdict is False:
        mark_rejected(pid)


def publish(project, pid, out_dir, seconds=0.0, remind_in_hours=1):
    """Returns dict(status=posted|exported, detail=...). Falls back to export on direct failure."""
    vid, vaspect = pack_video(project, pid)
    if vid and vid != project.video_path:
        # a variant rendered for this platform: post that file, and tell the platform its real shape
        project = copy.deepcopy(project)
        project.video_path, project.aspect = vid, vaspect
    if not seconds:
        seconds = video_seconds(project.video_path)
    # The shape is checked BEFORE the post, not only in the pack. Until 2026-12-14 a 16:9 project went to
    # TikTok, whose only shape is 9:16, in public and without a word: the app knew (spec_checks names it and
    # the export line has the sentence) and the direct path never asked. A post that cannot look right is not
    # a post to make; the pack and the sentence are the honest outcome, and the row's render-a-variant is the
    # way to get the shape.
    checks = spec_checks(project, pid, seconds)
    # Three checks are refusals, not warnings: a file that is not on disk, a shape the platform cannot show,
    # and a video longer than the platform allows. The last one joined them on 2026-12-15: the number was in
    # Platform.max_seconds all along, and the app posted and then reported the platform's own rejection - a
    # failure it could have saved him. A cut caption and dropped hashtags are different: they still go out,
    # shortened, so they travel back with the result instead of stopping it.
    blocked = any(c.get("kind") in ("video", "aspect", "length") for c in checks)
    uncertain = ""      # set when the publisher raised and it was not a refusal of the credentials
    if creds_for(pid) is not None and not blocked:
        # try the direct route whenever the credentials are here, even if the platform refused them last
        # time: the row already says "Not linked", and a retry costs one request rather than a silent pack
        try:
            detail = PUBLISHERS[pid](project, creds_for(pid))
            if not detail:
                # The publisher returned and named nothing: a 200 with no post in it, an empty body, a page
                # served in place of an answer. The app cannot tell whether it landed, and it will not claim a
                # post it cannot name - that is a row saying Posted with no pack in the folder, so there is
                # nothing to post by hand either. Raised into the same handler a publisher that raises gets.
                raise HttpError("the platform answered and named no post")
        except Exception as e:  # keep the user's work: fall back to export
            err = str(e)
            if not isinstance(e, PlatformRefused):
                # The publisher raised and it was not a refusal of the credentials, so the app cannot tell
                # whether the post landed. Reporting "failed" invites a second post by hand; reporting
                # "exported" invites the same thing with a pack in the hand. The honest answer is the one that
                # says so - and the pack is still made, because the work must survive whatever happened.
                uncertain = err[:200]
            elif _looks_like_auth_failure(err):
                # Recording the refusal is bookkeeping too, and it used to be the one write that failed
                # silently: on a read-only home the platform's "401" was forgotten and the row kept saying
                # "Linked" about credentials that had just been refused. The next attempt took the same
                # route, was refused the same way, and quietly exported a pack instead - twice.
                try:
                    mark_rejected(pid)
                except OSError as e:
                    checks = checks + [{"kind": "link_unrecorded", "reason": e.strerror or str(e)}]
        else:
            # Recording the verification is bookkeeping, not part of the post. It used to sit inside the try
            # above, so an unwritable settings file (read-only home, full disk) was caught by the handler that
            # means "the platform refused": the direct route was abandoned, a pack was exported, and publish
            # returned "exported" for a post that is public. He would post it again.
            try:
                mark_verified(pid)
            except OSError as e:
                checks = checks + [{"kind": "verify_unrecorded", "reason": e.strerror or str(e)}]
            # the checks travel with the post: a caption cut to fit, a video over the platform's length and a
            # hashtag dropped are all things he wrote that did not go out as written
            return {"status": "posted", "detail": detail, "checks": checks}
    else:
        err = ""
    d = export_pack(project, pid, out_dir, seconds)
    # The reminder is a convenience; the pack is the work. An unwritable reminder.ics (read-only folder, full
    # disk, a permissions change on that one file) used to raise out of publish, so the caller recorded the
    # whole item as failed while the finished pack sat in the folder - he was told the post failed and never
    # knew the thing he needed had been produced.
    try:
        ics = save_reminder(project, pid,
                            datetime.datetime.now() + datetime.timedelta(hours=remind_in_hours), out_dir)
    except OSError as e:
        ics = ""
        checks = checks + [{"kind": "reminder", "path": os.path.join(d, "reminder.ics"),
                            "reason": e.strerror or str(e)}]
    if uncertain:
        return {"status": "uncertain", "detail": uncertain, "pack": d, "reminder": ics, "error": err,
                "checks": checks + [{"kind": "post_uncertain", "reason": uncertain}]}
    return {"status": "exported", "detail": d, "reminder": ics, "error": err, "checks": checks}
