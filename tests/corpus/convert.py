"""Normalise CBM prg Studio listings for petcat before making the disk image."""
import re


def convert(remap=None, repeat=False, question=False, lower=True, extra=None):
    """Build a text normaliser for one listing.

    remap:   petcat code -> replacement text (case-insensitive names)
    repeat:  expand `{down*25}` style repeats
    question:`?` at the start of a statement becomes `print`
    extra:   a function applied to the final text (str -> str)
    """
    remap = {k.lower(): v for k, v in (remap or {}).items()}

    def run(data):
        text = data.decode("utf-8").replace("\r\n", "\n")
        if lower:
            text = text.lower()
        if repeat:
            text = re.sub(r"\{([a-z0-9 -]+)\*(\d+)\}",
                          lambda m: ("{" + m[1] + "}") * int(m[2]), text)
        if question:
            text = re.sub(r"(?m)^(\s*(?:\d+\s+)*)\?", r"\1print", text)
        for code, value in remap.items():
            text = text.replace("{" + code + "}", value)
        if extra:
            text = extra(text)
        return text.encode("utf-8")
    return run
