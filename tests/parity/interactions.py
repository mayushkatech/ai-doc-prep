"""Common interaction carriers. The format-specific writer owns layout and source labels."""

from zipfile import ZIP_STORED

from fixtures import Case, PairedCase, archive


def build(key, writer):
    mode = (int(key.split("-")[1]) - 1) % 8 + 1
    before, after = "BEFORE ledger", "AFTER ledger"
    # Entries are (feature, value) to allow target syntax and plain anchors to differ.
    def target(value):
        return (True, value)
    def anchor(value):
        return (False, value)
    original, changed = target("North47"), target("North48")
    a, b = anchor(before), anchor(after)
    if mode == 1:
        return writer([original])
    if mode == 2:
        return writer([original, changed])
    if mode == 3:
        return writer([*(anchor(f"Anchor {i:03}") for i in range(1, 161)), original])
    if mode == 4:
        return PairedCase(key, {"forward": writer([a, original, b]), "reverse": writer([b, original, a])})
    if mode == 5:
        return PairedCase(key, {"baseline": writer([a, original, b]), "changed": writer([a, changed, b])})
    if mode == 6:
        return writer([a, original, b, original])
    doc = writer([a, original, b])
    if mode == 7:
        path = "docs/target." + doc.name.rsplit(".",1)[-1]
        data = archive([("empty.txt", b"", ZIP_STORED), (path, doc.data, ZIP_STORED),
                        ("END.txt", b"End of archive", ZIP_STORED)])
        gold = {"path": path, "kind": doc.kind, "expected": doc.gold, "inner_warning": doc.warning}
        wrapper = Case(key, data, "wrapped", gold, "partial", "empty.txt (empty)", key + ".zip")
        return PairedCase(key, {"inner": doc, "archive": wrapper})
    independent = writer([a, original, b], alternate=True)
    if independent.data == doc.data:
        raise ValueError("Secondary producer lacks a representation difference: " + key)
    return PairedCase(key, {"primary": doc, "secondary": independent})
