"""Tree serialization shared by the Part A render job and the Part B harness.

Playwright's AI-mode aria snapshot gives every node a reference (ref=eN) that actions can target, and with boxes=True
each node's box in viewport coordinates (relative to the current scroll position). The whole-page tree is that snapshot with the boxes removed. The visible-screen
tree keeps only nodes whose box intersects the current viewport, plus the ancestors of kept nodes; child lines that
carry no box of their own (a link's /url, a text run) follow their parent."""
import re

BOX = re.compile(r" \[box=(-?[\d.]+),(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)\]")


def strip_boxes(text):
    return BOX.sub("", text)


def visible_only(text, vw, vh):
    sx = sy = 0
    lines = text.split("\n")
    keep = [False] * len(lines)
    depth = [len(l) - len(l.lstrip(" ")) for l in lines]
    own = [None] * len(lines)
    for i, l in enumerate(lines):
        m = BOX.search(l)
        if m:
            x, y, w, h = map(float, m.groups())
            own[i] = w > 0 and h > 0 and x < sx + vw and x + w > sx and y < sy + vh and y + h > sy
    # lines without a box follow the nearest ancestor that has one
    stack = []
    for i in range(len(lines)):
        while stack and depth[stack[-1]] >= depth[i]:
            stack.pop()
        if own[i] is None:
            anc = next((own[j] for j in reversed(stack) if own[j] is not None), False)
            own[i] = anc if any(own[j] is not None for j in stack) else False
        stack.append(i)
    # keep visible lines and their ancestors
    stack = []
    for i in range(len(lines)):
        while stack and depth[stack[-1]] >= depth[i]:
            stack.pop()
        if own[i]:
            keep[i] = True
            for j in stack:
                keep[j] = True
        stack.append(i)
    return strip_boxes("\n".join(l for l, k in zip(lines, keep) if k))


CURSOR = re.compile(r" \[cursor=[a-z-]+\]")


def harness_text(text):
    """The harness's tree text: the AI-mode snapshot without boxes or cursor marks, keeping the element references the
    actions need. This is the closest form to the plain snapshot text of the 6 December harness that still lets the
    model act on references; the plain text and this form are both counted in Part A."""
    return CURSOR.sub("", BOX.sub("", text))
