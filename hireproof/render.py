"""Render the one page profile.

The page is a single static file with the profile JSON embedded, so it opens from
disk, works on GitHub Pages with no backend, and can be diffed in git.
"""

import json
import os

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "template.html")
COMPARE_TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "compare.html")


def render(profile, template_path=None):
    with open(template_path or TEMPLATE, encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps(profile, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("__PROFILE_JSON__", payload)


def render_compare(left, right, template_path=None):
    """Two profiles side by side: the same artifacts read against two resumes."""
    with open(template_path or COMPARE_TEMPLATE, encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps({"left": left, "right": right}, ensure_ascii=False).replace("</", "<\\/")
    return html.replace("__COMPARE_JSON__", payload)


def render_to_file(profile, out_path, template_path=None):
    html = render(profile, template_path)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path
