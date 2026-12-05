"""Apply rectangular clipping and default optional-content visibility in PDF layout."""

from pdfminer.pdfinterp import PDFPageInterpreter
from pdfminer.layout import LTFigure, LTImage
from pdfminer.pdftypes import PDFObjRef, dict_value, list_value
from pdfminer.psparser import PSLiteral, literal_name
from pdfminer.utils import apply_matrix_pt
from pdfplumber.page import PDFPageAggregatorWithMarkedContent
from pdfplumber.utils.exceptions import PdfminerException


class VisiblePageLayout(PDFPageAggregatorWithMarkedContent):
    clip = None
    hidden = False
    unpainted = False
    has_unpainted = False

    def render_string(self, textstate, *args, **kwargs):
        self.unpainted = textstate.render == 3
        try:
            return super().render_string(textstate, *args, **kwargs)
        finally:
            self.unpainted = False

    def render_char(self, *args, **kwargs):
        advance = super().render_char(*args, **kwargs)
        if self.hidden:
            self.cur_item._objs.pop()
        elif self.clip is not None:
            x0, y0, x1, y1 = self.cur_item._objs[-1].bbox
            left, bottom, right, top = self.clip
            if left >= right or bottom >= top or x1 <= left or x0 >= right or y1 <= bottom or y0 >= top:
                self.cur_item._objs.pop()
                return advance
        if self.unpainted and not self.hidden:
            self.cur_item._objs[-1].unpainted = True
            self.has_unpainted = True
        return advance

    def end_page(self, page):
        if self.has_unpainted:
            # OCR text overlays are intentionally unpainted. Keep their glyphs
            # over a page image and drop invisible text elsewhere.
            containers = [self.cur_item]
            images = []
            for container in containers:
                for child in container:
                    if isinstance(child, LTFigure):
                        containers.append(child)
                    elif isinstance(child, LTImage):
                        images.append(child.bbox)
            for container in containers:
                container._objs[:] = [obj for obj in container
                                      if not getattr(obj, "unpainted", False) or over_image(obj.bbox, images)]
        super().end_page(page)

    def paint_path(self, *args, **kwargs):
        if not self.hidden:
            super().paint_path(*args, **kwargs)

    def render_image(self, *args, **kwargs):
        if not self.hidden:
            super().render_image(*args, **kwargs)


def over_image(bbox, images):
    left, bottom, right, top = bbox
    x, y = (left + right) / 2, (bottom + top) / 2
    return any(a <= x <= c and b <= y <= d for a, b, c, d in images)


class VisibilityInterpreter(PDFPageInterpreter):
    def render_contents(self, *args, **kwargs):
        inherited_clip, inherited_hidden = self.device.clip, self.device.hidden
        try:
            return super().render_contents(*args, **kwargs)
        finally:
            self.device.clip = inherited_clip
            self.device.hidden = inherited_hidden

    def init_state(self, ctm):
        super().init_state(ctm)
        self.clip_stack = []
        self.marked_content = []

    def do_BMC(self, tag):
        self.marked_content.append(self.device.hidden)
        super().do_BMC(tag)

    def do_BDC(self, tag, props):
        self.marked_content.append(self.device.hidden)
        if isinstance(tag, PSLiteral) and literal_name(tag) == "OC":
            layer = props
            if isinstance(props, PSLiteral):
                layer = dict_value(self.resources.get("Properties", {})).get(literal_name(props))
            if isinstance(layer, PDFObjRef) and layer.objid in self.device.hidden_layers:
                self.device.hidden = True
        super().do_BDC(tag, props)

    def do_EMC(self):
        if self.marked_content:
            self.device.hidden = self.marked_content.pop()
        super().do_EMC()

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


def hidden_layers(catalog):
    optional = dict_value(catalog.get("OCProperties", {}))
    defaults = dict_value(optional.get("D", {}))

    def identities(entries):
        return {entry.objid for entry in list_value(entries) if isinstance(entry, PDFObjRef)}

    visible = identities(defaults.get("ON", []))
    invisible = identities(defaults.get("OFF", []))
    base_state = defaults.get("BaseState")
    if isinstance(base_state, PSLiteral) and literal_name(base_state) == "OFF":
        invisible |= identities(optional.get("OCGs", []))
    return invisible - visible


def load_visible_page(page):
    resources = page.pdf.rsrcmgr
    device = VisiblePageLayout(resources, pageno=page.page_number, laparams=page.pdf.laparams)
    try:
        device.hidden_layers = hidden_layers(page.page_obj.doc.catalog)
        VisibilityInterpreter(resources, device).process_page(page.page_obj)
    except Exception as exc:
        raise PdfminerException(exc) from exc
    page._layout = device.get_result()
