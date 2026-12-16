"""Identify non-song entries in setlist.fm setlists."""

import re


def is_show_element(title: str, info: str = "") -> bool:
    text = re.sub(r"\s+", " ", title or "").casefold()
    notes = (info or "").casefold()
    if re.search(r"\b(?:tape|pre[- ]?recorded|prerecorded)\b", notes):
        return True
    if re.search(r"\b(?:psa|public service|pre[- ]?record(?:ed|er)|prerecord(?:ed|er))\b", text):
        return True
    if re.search(r"\b(?:suicide|mental health)\b.*\b(?:awareness|prevention|video|message)\b", text):
        return True
    return bool(re.search(r"\b(?:video|message)\b.*\b(?:suicide|mental health)\b", text))
