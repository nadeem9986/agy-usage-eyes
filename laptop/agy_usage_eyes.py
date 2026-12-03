#!/usr/bin/env python3
"""Antigravity (agy) status line script -> ESP32 RoboEyes.

agy runs this script and pipes a JSON payload to stdin. We:
  1. save the latest payload to a file (so you can look at it),
  2. work out how much quota is USED (the tightest Gemini bucket),
  3. send that percent to the ESP32:  http://<host>/usage?used=NN
  4. print one short line for agy's status bar.

Only the Python standard library is used. Nothing here talks to Google.

Usage:
  agy_usage_eyes.py                     normal mode (reads JSON on stdin)
  agy_usage_eyes.py --dump              show the quota part of the last saved payload
  agy_usage_eyes.py --dump < file.json  same, for a payload you give it
  agy_usage_eyes.py --send 65           send "65% used" to the ESP32 (test the eyes)
Options: --host IP  --match REGEX  --bucket ID  --quiet
Env:     AGY_EYES_HOST, AGY_EYES_MATCH (default "gemini"), AGY_EYES_BUCKET
"""
import argparse, json, os, re, sys, time, urllib.request

STATE_DIR = os.path.expanduser(os.environ.get("AGY_EYES_DIR", "~/.cache/agy-usage-eyes"))
PAYLOAD_FILE = os.path.join(STATE_DIR, "last_payload.json")
SENT_FILE = os.path.join(STATE_DIR, "last_sent.json")
RESEND_AFTER_S = 60      # re-send the same number at most this often
HTTP_TIMEOUT_S = 1.5     # agy kills status line scripts after 5 s


def read_json_text(text):
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def buckets(payload):
    """Return list of (bucket_id, info) for quota entries that have remaining_fraction."""
    q = payload.get("quota")
    out = []
    if not isinstance(q, dict):
        return out
    for bid, info in q.items():
        if not isinstance(info, dict) or info.get("disabled"):
            continue
        rf = info.get("remaining_fraction")
        if isinstance(rf, (int, float)) and not isinstance(rf, bool):
            out.append((str(bid), info))
    return out


def pick(payload, match, bucket_id):
    """Choose the buckets that count, return (used_percent or None, chosen list)."""
    bs = buckets(payload)
    if bucket_id:
        chosen = [b for b in bs if b[0] == bucket_id]
    else:
        rx = re.compile(match, re.I) if match else None
        chosen = [b for b in bs if rx and rx.search(b[0])]
        if not chosen:  # unknown names: fall back to every bucket
            chosen = bs
    if not chosen:
        return None, []
    used = max((1.0 - max(0.0, min(1.0, info["remaining_fraction"]))) * 100.0 for _, info in chosen)
    return round(used, 1), chosen


def fmt_reset(info):
    s = info.get("reset_in_seconds")
    if not isinstance(s, (int, float)) or s < 0:
        return ""
    s = int(s)
    if s >= 86400:
        return "%dd%dh" % (s // 86400, (s % 86400) // 3600)
    if s >= 3600:
        return "%dh%02dm" % (s // 3600, (s % 3600) // 60)
    return "%dm" % max(1, s // 60)


def short_bucket_name(bid):
    return re.sub(r"[^A-Za-z0-9]+", " ", bid).strip()[:18]


def status_text(used, chosen):
    if used is None:
        return "quota: n/a"
    # show the tightest bucket's reset
    tight = max(chosen, key=lambda b: 1 - b[1]["remaining_fraction"])
    r = fmt_reset(tight[1])
    return "eyes: %d%% used%s" % (round(used), (" (resets " + r + ")") if r else "")


def send(host, used):
    url = "http://%s/usage?used=%s" % (host, ("%.1f" % used))
    with urllib.request.urlopen(url, timeout=HTTP_TIMEOUT_S) as r:
        return r.read().decode("utf-8", "replace")


def throttled(used):
    try:
        with open(SENT_FILE) as f:
            last = json.load(f)
        return last.get("used") == used and time.time() - last.get("t", 0) < RESEND_AFTER_S
    except Exception:
        return False


def remember_sent(used):
    try:
        with open(SENT_FILE, "w") as f:
            json.dump({"used": used, "t": time.time()}, f)
    except Exception:
        pass


def save_payload(text):
    try:
        os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
        fd = os.open(PAYLOAD_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text)
    except Exception:
        pass


def dump(payload, match, bucket_id):
    print("Quota part of the payload:")
    print(json.dumps(payload.get("quota"), indent=2) if "quota" in payload else "  (no 'quota' field found)")
    print("\nOther useful fields: plan_tier=%r model=%r agent_state=%r version=%r" % (
        payload.get("plan_tier"), (payload.get("model") or {}).get("id"), payload.get("agent_state"), payload.get("version")))
    print("Top-level fields:", ", ".join(sorted(payload.keys())))
    used, chosen = pick(payload, match, bucket_id)
    print("\nBuckets with remaining_fraction:", [b[0] for b in buckets(payload)] or "none")
    print("Buckets counted (match=%r bucket=%r): %s" % (match, bucket_id, [b[0] for b in chosen] or "none"))
    print("Used percent that would be sent:", used)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dump", action="store_true")
    ap.add_argument("--send", type=float, metavar="PERCENT")
    ap.add_argument("--host", default=os.environ.get("AGY_EYES_HOST", ""))
    ap.add_argument("--match", default=os.environ.get("AGY_EYES_MATCH", "gemini"))
    ap.add_argument("--bucket", default=os.environ.get("AGY_EYES_BUCKET", ""))
    ap.add_argument("--quiet", action="store_true", help="print nothing for agy's status bar")
    a = ap.parse_args()

    if a.send is not None:
        if not a.host:
            sys.exit("Set the ESP32 address: --host 192.168.x.x or AGY_EYES_HOST")
        print(send(a.host, a.send))
        return

    if a.dump:
        if sys.stdin.isatty():
            try:
                text = open(PAYLOAD_FILE).read()
            except OSError:
                sys.exit("No saved payload yet at %s. Start agy with the status line set up and send one message." % PAYLOAD_FILE)
        else:
            text = sys.stdin.read()
        dump(read_json_text(text), a.match, a.bucket)
        return

    text = sys.stdin.read()
    save_payload(text)
    payload = read_json_text(text)
    used, chosen = pick(payload, a.match, a.bucket)
    if used is not None and a.host and not throttled(used):
        try:
            send(a.host, used)
            remember_sent(used)
        except Exception:
            pass  # ESP32 off or unreachable: never break agy's status bar
    if not a.quiet:
        print(status_text(used, chosen))


if __name__ == "__main__":
    main()
