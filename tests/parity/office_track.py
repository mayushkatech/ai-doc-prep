"""Office campaign cases. The source facts are frozen before either reader runs."""

import office_track_sheets as sheets
import office_track_word as word
import office_track_slides as slides
import office_track_wpd as wpd
import office_track_msg as msg
import office_track_doc as doc


def ids():
    return sheets.ids() | word.ids() | slides.ids() | wpd.ids() | msg.ids() | doc.ids()


def build(key):
    return (doc if key.startswith("DOC-") else msg if key.startswith("MSG-") else wpd if key.startswith("WPD-") else word if key in word.ids() else slides if key in slides.ids() else sheets).build(key)


def check(case, elements, reference):
    return (doc if case.kind=="office-doc" else msg if case.kind == "office-msg" else wpd if case.kind == "office-wpd" else word if case.kind == "office-word" else slides if case.kind == "office-slide" else sheets).check(case, elements, reference)
