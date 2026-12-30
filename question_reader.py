"""Find the Puffer Party question in a macOS browser window with Apple Vision."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time


def game_window(windows):
    browsers = {"Safari", "Google Chrome", "Firefox", "Microsoft Edge", "Brave Browser",
                "Arc", "Opera", "Vivaldi", "Chromium", "Orion", "Dia"}
    lobby = None
    for window in windows:
        title = window.get("kCGWindowName", "").casefold()
        if (window.get("kCGWindowLayer") == 0
                and window.get("kCGWindowOwnerName") in browsers
                and "puffer party" in title and "krillion" in title):
            if "multiplayer category game" not in title:
                return window["kCGWindowNumber"]
            if lobby is None:
                lobby = window["kCGWindowNumber"]
    return lobby


def current_window():
    import Quartz as q
    options = q.kCGWindowListOptionOnScreenOnly | q.kCGWindowListExcludeDesktopElements
    return game_window(q.CGWindowListCopyWindowInfo(options, 0))


# The pass banner may be joined to the question, split across OCR lines,
# or followed by a partial player name or arrow.
PASS_BANNER = re.compile(
    r"\b(?:pass(?:es|ing|ed)?[\W_]+(?:the[\W_]+)?puff[e3]r\b|"
    r"(?:your[\W_]+puffer|puffer[\W_]+(?:is[\W_]+)?(?:passes|passing|passed))\b)", re.I)


def strip_banner(parts):
    text = " ".join(parts)
    match = PASS_BANNER.search(text)
    if not match:
        return text
    prefix = text[:match.start()]
    # A player name often precedes the verb on a separate status line.
    # Keep the real question when Vision merges the banner into its last line.
    start = 0
    for part in parts:
        if start + len(part) >= match.start():
            break
        start += len(part) + 1
    tail = prefix[start:]
    divider = re.search(r"(?:[•·|—–]| - )\s*[^•·|—–]*$", tail)
    if divider:
        prefix = prefix[:start + divider.start()]
    elif start and tail.strip() and not tail.strip().endswith(("?", ".", "!")):
        prefix = prefix[:start]
    return prefix.rstrip(" •·|—–-…")


def card_rows(lines):
    """Read between the card's CATEGORY label and pass banner, excluding chat."""
    for label, x, y, h in lines:
        if not re.fullmatch(r"category(?:\s+\d+)?", label, re.I) or not .2 < x < .72:
            continue
        banners = [by for t, bx, by, _ in lines if .2 < bx < .72 and
                   0 < y - by < .22 and (PASS_BANNER.search(t) or
                   re.fullmatch(r"(?:the )?puffer[.!]?", t.strip(), re.I))]
        if not banners:
            continue
        bottom = max(banners)
        pieces = [(t, cx, cy, ch) for t, cx, cy, ch in lines
                  if .27 < cx < .72 and bottom + .005 < cy < y - .006]
        rows = []
        for piece in sorted(pieces, key=lambda item: -item[2]):
            if not rows or rows[-1][0][2] - piece[2] > .5 * max(piece[3], rows[-1][0][3]):
                rows.append([])
            rows[-1].append(piece)
        if rows:
            text = " ".join(t for row in rows for t, *_ in sorted(row, key=lambda item: item[1]))
            if re.match(r"^(?:name|nane|narne|what|which|give|list)\b", text, re.I):
                return [(text, .5, y - .03, h)]
    return lines


def category(lines):
    # Vision coordinates are normalized, with the origin at bottom left.
    ordered = sorted(card_rows(lines), key=lambda line: -line[2])
    if any(text.casefold() == "quick play" for text, *_ in ordered):
        return ""
    for text, x, y, height in ordered:
        text = re.sub(r"^[^\w]*(?:nane|narne|name)\b", "Name", text, flags=re.I)
        if re.match(r"^Name an answer and pass", text, re.I):
            continue
        if not re.match(r"^(?:name\s+(?!is\b|tag\b)|what\s+|which\s+|give\s+|list\s+)", text, re.I):
            continue
        if not 0.15 < x < 0.85 or y > 0.92:
            continue
        parts = [text]
        # Vision sometimes splits the final qualifier into a separate box on the same row.
        for fragment, fx, fy, fh in sorted(ordered, key=lambda line: line[1]):
            if (x < fx < min(.9, x + .4) and abs(fy - y) < height * .4
                    and .75 < fh / height < 1.35 and re.match(
                        r"^(?:that|who|which|with|in|from|of|starting|beginning|ending|on|at|to|for|you|the letter)\b",
                        fragment, re.I)):
                parts.append(fragment)
        for other, cx, cy, h in ordered:
            if cy >= y - height * 0.55:
                continue
            if y - cy > height * 2.2:
                break
            if abs(cx - x) > 0.19 or not 0.62 < h / height < 1.45:
                continue
            if re.match(r"^(?:category \d|round \d|send answer|your (?:answer|puffer)|pass the puffer|waiting for|\d+\s*$|someone is up|answers?\s*$)", other, re.I):
                break
            if parts[-1].endswith("?"):
                break
            parts.append(other)
            y = cy
        question = strip_banner(parts)
        if re.search(r"\bcountry (?:that |which )?(?:borders|bordering)$", question, re.I):
            continue
        if re.search(r"\bmusician (?:who|that)(?: has)?(?: passed)?$", question, re.I):
            continue
        if re.search(r"\benglish word(?: (?:containing|contains|including|that contains|starting|ending))?[?.!]*$", question, re.I):
            continue
        if re.fullmatch(r"(?:name|give|list) (?:a|an|the|something|someone|a type of)", question, re.I):
            continue
        if re.search(r"\b(?:that|which|with|from|the|an|of|in|to|a type of|starting|beginning|ending|the letter)$", question, re.I) and not re.search(r"with (?:the letter )?[a-z]$", question, re.I):
            continue
        if len(question.split()) >= 3:
            return question
    return ""


def recognize(data, report=None):
    import Vision, Quartz, Foundation
    import objc
    with objc.autorelease_pool():
        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRevision_(2)
        request.setUsesCPUOnly_(True)
        request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        source = Quartz.CGImageSourceCreateWithData(data, None)
        image = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None) if source else None
        if image is None:
            raise RuntimeError("Could not decode captured image")
        handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, Foundation.NSDictionary.dictionary())
        ok, error = handler.performRequests_error_([request], None)
        if not ok:
            raise RuntimeError(str(error))
        lines = []
        for result in request.results():
            matches = result.topCandidates_(1)
            if matches:
                box = result.boundingBox()
                lines.append((str(matches[0].string()).strip(),
                              box.origin.x + box.size.width / 2,
                              box.origin.y + box.size.height / 2, box.size.height))
        question = category(lines)
        if report and not question:
            lobby = any("quick play" in line[0].casefold() for line in lines)
            report("Lobby detected. Join a game to see suggestions." if lobby else
                   "Watching Puffer Party · Waiting for a readable question")
        return question


def scans(report=None, stopped=None):
    import Quartz
    if not Quartz.CGPreflightScreenCaptureAccess() and not Quartz.CGRequestScreenCaptureAccess():
        raise RuntimeError("Allow your terminal app (Terminal or VS Code) in System Settings > "
                           "Privacy & Security > Screen & System Audio Recording, then quit "
                           "and reopen that app and run the command again.")
    previous = None
    last_status = None

    def notify(message):
        nonlocal last_status
        if report and last_status != message:
            report(message)
        last_status = message

    with TemporaryDirectory() as folder:
        path = Path(folder) / "question.png"
        while not (stopped and stopped()):
            window = current_window()
            if (window or 0) != previous:
                print("Watching Puffer Party for a category." if window else
                      "Waiting for a visible Puffer Party tab in Safari or Chrome.", flush=True)
                previous = window or 0
            if not window:
                notify("Select the Puffer Party tab and keep the window visible.")
                time.sleep(1)
                yield ""
                continue
            capture = subprocess.run(["/usr/sbin/screencapture", "-x", "-o", f"-l{window}", str(path)],
                                     capture_output=True)
            try:
                if current_window() != window:
                    continue
                if capture.returncode or not path.exists():
                    notify("Capture failed. Retrying… Check Screen Recording access.")
                    time.sleep(1)
                    yield ""
                    continue
                data = path.read_bytes()
            finally:
                path.unlink(missing_ok=True)
            try:
                text = recognize(data, notify)
            except (RuntimeError, ValueError, OSError) as exc:
                notify(f"Text recognition failed. Retrying… {exc}")
                text = ""
            if text:
                last_status = None
            yield text
            time.sleep(0.10 if text else 0.25)


def changes(readings):
    recent = []
    last = ""
    for text in readings:
        key = " ".join(text.casefold().split()).rstrip("?.! ")
        if key in recent and key != last and any(c.isalpha() for c in key):
            last = key
            yield text
        recent = [*recent[-1:], key]


def questions(report=None, stopped=None):
    yield from changes(scans(report, stopped))
