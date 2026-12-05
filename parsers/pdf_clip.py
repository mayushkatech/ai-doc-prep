"""Preserve explicit rectangular clipping for PDF text glyphs."""

from pdfminer.pdfinterp import PDFPageInterpreter
from pdfminer.utils import apply_matrix_pt
from pdfplumber.page import PDFPageAggregatorWithMarkedContent
from pdfplumber.utils.exceptions import PdfminerException


class ClippedTextLayout(PDFPageAggregatorWithMarkedContent):
    clip = None

    def render_char(self, *args, **kwargs):
        advance = super().render_char(*args, **kwargs)
        if self.clip is not None:
            x0, y0, x1, y1 = self.cur_item._objs[-1].bbox
            left, bottom, right, top = self.clip
            if left >= right or bottom >= top or x1 <= left or x0 >= right or y1 <= bottom or y0 >= top:
                self.cur_item._objs.pop()
        return advance


class RectangularClipInterpreter(PDFPageInterpreter):
    def render_contents(self, *args, **kwargs):
        inherited = self.device.clip
        try:
            return super().render_contents(*args, **kwargs)
        finally:
            self.device.clip = inherited

    def init_state(self, ctm):
        super().init_state(ctm)
        self.clip_stack = []

    def do_q(self):
        super().do_q()
        self.clip_stack.append(self.device.clip)

    def do_Q(self):
        super().do_Q()
        if self.clip_stack:
            self.device.clip = self.clip_stack.pop()

    def do_W(self):
        # Preserve prior behavior for curved and compound clipping paths.
        segments = [code for code, *_ in self.curpath]
        if segments != ['m', 'l', 'l', 'l', 'h']:
            return
        points = [apply_matrix_pt(self.ctm, (x, y)) for _, x, y in self.curpath[:4]]
        xs, ys = zip(*points)
        left, right = min(xs), max(xs)
        bottom, top = min(ys), max(ys)
        if set(points) != {(left, bottom), (left, top), (right, bottom), (right, top)}:
            return
        if self.device.clip is not None:
            previous_left, previous_bottom, previous_right, previous_top = self.device.clip
            left, bottom = max(previous_left, left), max(previous_bottom, bottom)
            right, top = min(previous_right, right), min(previous_top, top)
        self.device.clip = (left, bottom, right, top)

    do_W_a = do_W


def load_page_with_clipping(page):
    resources = page.pdf.rsrcmgr
    device = ClippedTextLayout(resources, pageno=page.page_number, laparams=page.pdf.laparams)
    try:
        RectangularClipInterpreter(resources, device).process_page(page.page_obj)
    except Exception as exc:
        raise PdfminerException(exc) from exc
    page._layout = device.get_result()
