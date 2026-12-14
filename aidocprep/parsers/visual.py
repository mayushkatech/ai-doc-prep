import hashlib
import io
import shutil
import subprocess
import tempfile
import zlib
from contextlib import contextmanager
from itertools import groupby, islice, pairwise
from pathlib import Path
from statistics import median
from struct import unpack_from
from threading import Lock
from unicodedata import category

from PIL import Image, ImageOps

from .common import ParseError, paragraphs, table
from .field_recognition import check_raster
from .pdf_geometry import bounds, union
from .recognition import REVIEW_THRESHOLD

# PDFium requires serialized access across threads.
RENDER_LOCK = Lock()


def ocr(image, options=(), *, languages="eng", directory=()):
    exe = shutil.which("tesseract")
    if not exe:
        raise ParseError("dependency", "Local OCR needs Tesseract installed on PATH.")
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "page.png"
        image.save(path, "PNG")
        try:
            # Local model directories need no Tesseract config files.
            if directory and options and options[-1] in {"tsv", "makebox"}:
                config = "tessedit_create_tsv=1" if options[-1] == "tsv" else "tessedit_create_boxfile=1"
                options = (*options[:-1], "-c", config)
            result = subprocess.run([exe, str(path), "stdout", *directory, "-l", languages, *options], check=False, capture_output=True, timeout=45)
        except subprocess.TimeoutExpired as exc:
            raise ParseError("limit", "OCR exceeded the per-image time limit.") from exc
        if result.returncode:
            raise ParseError("ocr_failed", f"Tesseract could not read the image using {languages}.")
        return result.stdout.decode("utf-8", "replace").strip()


def image_reviews(tokens, conflicts, revisions, details=None):
    from .pdf_ocr import review_fields

    readings = []
    for text, box, confidence, *_ in tokens:
        word = {"text": text, "bbox": box, "confidence": confidence}
        if details:
            word.update(details.get(box, {}))
        if box in revisions:
            word["reason"] = "revised_reading"
        elif box in conflicts:
            word["reason"] = "conflicting_readings"
        readings.append(word)
    return review_fields(readings)


def raster_table(grid, borders, rows, confidence, reviews=()):
    left, top, right, bottom = grid.bbox
    edges = [top, *borders[1:-1], bottom]
    return table(rows, bbox=grid.bbox, cell_ocr_confidence=confidence,
                 column_edges=[cell[0] for cell in grid.cells] + [right],
                 row_bboxes=[(left, a, right, b) for a, b in pairwise(edges)],
                 **({"ocr_review": reviews} if reviews else {}))


def ruled_image_tables(image, tokens, conflicts=(), revisions=(), details=None):
    """Assign OCR words to cells only when both horizontal and vertical ruling is visible."""
    from .pdf_ocr import raster_grids

    width, height = image.size
    # Vertical strokes are detected in a bounded preview. Use unscaled cell coordinates
    # and darkness profiles from the original scan when distinguishing row borders.
    preview = image.convert("L")
    preview.thumbnail((1400, 1800), Image.Resampling.LANCZOS)
    gray = image.convert("L")
    for grid in raster_grids(preview, (0, 0, width, height)):
        left, top, right, bottom = map(round, grid.bbox)
        if right-left < 48 or bottom-top < 25:
            continue
        band = gray.crop((left, top, right, bottom+1)).point(lambda v: 255 if v < 175 else 0)
        projection = band.resize((1, band.height), Image.Resampling.BOX).tobytes()
        borders = []
        for dark, ys in groupby(range(len(projection)), lambda y, pixels=projection: pixels[y] >= 211):
            if dark:
                lines = list(ys)
                borders.append(top + (lines[0] + lines[-1]) / 2)
        if len(borders) < 3:
            continue
        # The outer rule centers can lie inside the grid. Include the full
        # edge cells so no word removed from the page is lost at a border.
        borders[0], borders[-1] = grid.bbox[1], grid.bbox[3]
        inside_tokens = [t for t in tokens if center_in(t[1], grid.bbox)]
        if not inside_tokens:
            continue
        rows, confidence, reviews = [], [], []
        for row_index, (y0,y1) in enumerate(pairwise(borders)):
            row, scores = [], []
            for column, (x0,_,x1,_) in enumerate(grid.cells):
                cell = [t for t in inside_tokens if center_in(t[1], (x0,y0,x1,y1))]
                cell.sort(key=lambda t: (t[1][1],t[1][0]))
                # OCR glyphs on one baseline can have different top extents.
                lines = []
                for t in cell:
                    if not lines or t[1][1] >= max(v[1][3] for v in lines[-1]):
                        lines.append([])
                    lines[-1].append(t)
                for line in lines:
                    line.sort(key=lambda t: t[1][0])
                row.append("\n".join(" ".join(t[0] for t in line) for line in lines))
                # A score measured before correction does not describe the
                # final spelling. Keep the source location in the review.
                revised = any(t[1] in revisions for t in cell)
                scores.append(None if revised else min((t[2] for t in cell), default=None))
                marked = image_reviews((t for line in lines for t in line), conflicts, revisions, details)
                reviews.extend(dict(word, row=row_index, column=column) for word in marked.get("ocr_review", []))
            rows.append(row)
            confidence.append(scores)
        if sum(any(row) for row in rows) >= 2:
            yield raster_table(grid, borders, rows, confidence, reviews)


def rotated_raster_table(image):
    """Read a ruled raster label whose tall cells contain sideways print."""
    from .ocr_language import words
    from .pdf_ocr import raster_grids

    preview = image.convert("L")
    preview.thumbnail((700, 900), Image.Resampling.LANCZOS)
    if min(preview.size) < 150:
        return None
    grids = list(raster_grids(preview, (0, 0, *preview.size)))
    if len(grids) != 1:
        return None
    grid = grids[0]
    left, top, right, bottom = map(round, grid.bbox)
    rule_mask = preview.point(lambda value: 255 if value < 175 else 0)
    extent = (max(0, left-3), max(0, top-3), min(preview.width, right+4), min(preview.height, bottom+4))
    if rule_mask.crop(extent).histogram()[255] < .99 * rule_mask.histogram()[255]:
        return None
    band = rule_mask.crop((left, top, right, bottom+1))
    darkness = band.resize((1, band.height), Image.Resampling.BOX).tobytes()
    borders = []
    for dark, ys in groupby(range(len(darkness)), lambda y: darkness[y] >= 215):
        if dark:
            lines = list(ys)
            borders.append(top + (lines[0]+lines[-1])//2)
    if len(borders) < 3 or (len(borders)-1)*len(grid.cells) > 24:
        return None

    def read_cell(crop, sideways):
        turns = (90, 270) if sideways else (0,)
        candidates = []
        for angle in turns:
            sample = ImageOps.expand(crop.rotate(angle, expand=True), border=12, fill=255)
            tokens = list(words(sample, ocr, 7))
            if tokens and all(any(c.isalnum() for c in t[0]) for t in tokens):
                candidates.append((min(t[2] for t in tokens), " ".join(t[0] for t in tokens)))
        candidates.sort(reverse=True)
        if not candidates or candidates[0][0] < 82:
            return None
        if len(candidates) == 2 and candidates[0][1] != candidates[1][1] and candidates[0][0]-candidates[1][0] < 8:
            return None
        return candidates[0]

    rows, confidences, orientations = [], [], set()
    for top, bottom in pairwise(borders):
        row, scores = [], []
        for left, _, right, _ in grid.cells:
            rect = (round(left)+4, top+4, round(right)-4, bottom-4)
            if rect[0] >= rect[2] or rect[1] >= rect[3]:
                return None
            crop = preview.crop(rect)
            ink = crop.point(lambda value: 255 if value < 170 else 0).getbbox()
            if ink is None:
                row.append("")
                scores.append(None)
                continue
            crop = crop.crop(ink)
            sideways = crop.height >= 2.5 * crop.width
            result = read_cell(crop, sideways)
            if result is None:
                return None
            score, text = result
            row.append(text)
            scores.append(round(score))
            orientations.add(sideways)
        rows.append(row)
        confidences.append(scores)
    if orientations != {False, True}:
        return None
    dx, dy = image.width/preview.width, image.height/preview.height
    return map_ocr_geometry(raster_table(grid, borders, rows, confidences), dx, dy)


def image_page(image, report, *, reader=None):
    from .ocr_language import choose_reader, layout_words, recheck_identifiers, words

    if reader is None:
        reader = choose_reader(image, ocr, report)
    groups = {}
    tokens, conflicts = layout_words(image, reader)
    if not tokens and image.width > 2*image.height:
        tokens = list(words(image, reader, 7))
    tokens, punctuation_repairs = without_zero_width_colons(image, reader, tokens)
    details = {}
    tokens, revised = recheck_identifiers(image, reader, tokens, conflicts,
                                         fields=report.recognition.fields, details=details)
    punctuation_repairs.update(revised)
    tables = list(ruled_image_tables(image, tokens, conflicts, punctuation_repairs, details)) if tokens else []
    if tables:
        tokens = [t for t in tokens if not any(center_in(t[1], grid["bbox"]) for grid in tables)]
    for text, box, confidence, group in tokens:
        groups.setdefault(group, []).append((text, box, confidence))
    width, height = image.size
    blocks = []
    for tokens in groups.values():
        word_height = median(t[1][3]-t[1][1] for t in tokens)
        first, rect, score = tokens[0]
        if (len(tokens) > 4 and len(first) == 1 and not first.isalnum()
                and rect[3]-rect[1] > 1.5*word_height and tokens[1][0].isalpha()):
            crop = ImageOps.expand(image.crop(rect), border=10, fill="white")
            initial = reader(crop, ("--psm", "10"))
            if len(initial) == 1 and initial.isupper() and reader(crop, ("--psm", "13")) == initial:
                tokens[0] = (initial, rect, score)
                punctuation_repairs.add(rect)
        box = union(t[1] for t in tokens)
        a,b,c,d = box
        confidence = median(t[2] for t in tokens)
        if (a > width*.965 or c < width*.035) and c-a < width*.015 and d-b > height*.12 and confidence < 55:
            continue
        blocks.append({"type":"paragraph", "text":" ".join(t[0] for t in tokens), "bbox":box,
                       "ocr_confidence":round(confidence),
                       **image_reviews(tokens, conflicts, punctuation_repairs, details),
                       "word_height":word_height})
    if reader is not ocr:
        blocks.sort(key=lambda block: (block["bbox"][1], block["bbox"][0]))
    # Reassemble large headings split across columns by the layout engine.
    # A short inset crossing the gutter above the main body is often the deck
    # or byline. Keep the two body columns in their original paragraph order.
    tall = [p for p in blocks if p["bbox"][3]-p["bbox"][1] > .2*height]
    left = [p for p in tall if p["bbox"][2] < width*.55]
    right = [p for p in tall if p["bbox"][0] > width*.42]
    if left and right:
        l_end = max(p["bbox"][2] for p in left)
        r_start = min(p["bbox"][0] for p in right)
        body_top = min(p["bbox"][1] for p in left+right)
        body_size = median(p["word_height"] for p in left+right)
        if 0 < r_start-l_end < .12*width:
            heads = sorted((p for p in blocks if p["bbox"][3] < body_top and p["word_height"] > 1.6*body_size),
                           key=lambda p:p["bbox"][1])
            inset = [p for p in blocks if p["bbox"][0] < l_end and p["bbox"][2] > r_start
                     and body_top-body_size <= p["bbox"][1] < body_top+.16*height
                     and p["bbox"][3]-p["bbox"][1] < .13*height]
            foot = sorted((p for p in blocks if p["bbox"][1] > .95*height), key=lambda p:p["bbox"][0])
            picked = {id(p) for p in heads+inset+foot}
            merged = []
            for p in heads:
                if merged and p["bbox"][1] < merged[-1]["bbox"][3] and p["bbox"][0] >= merged[-1]["bbox"][2]:
                    merged[-1]["text"] += " " + p["text"]
                    merged[-1]["bbox"] = union([merged[-1]["bbox"],p["bbox"]])
                    if p.get("ocr_review"):
                        merged[-1].setdefault("ocr_review", []).extend(p["ocr_review"])
                else:
                    merged.append(dict(p,type="heading",level=1))
            blocks = merged + sorted(inset,key=lambda p:p["bbox"][1]) + [p for p in blocks if id(p) not in picked] + foot
    for grid in tables:
        pos = next((i for i, block in enumerate(blocks) if block["bbox"][1] > grid["bbox"][1]), len(blocks))
        blocks.insert(pos,grid)
    for block in blocks:
        block.pop("word_height", None)
        yield block


def without_zero_width_colons(image, reader, tokens):
    """Discard a disputed colon whose narrow box duplicates the preceding glyph."""
    if image.width > 1400 or image.height > 320:
        return tokens, set()
    candidates = {box: text for text, box, confidence, _ in tokens
                  if confidence < 20 and text.endswith(":") and len(text) >= 4
                  and text[:-1].isascii() and text[:-1].isalpha() and text[:-1].isupper()}
    if not candidates:
        return tokens, set()
    try:
        boxes = reader(image, ("--psm", "7", "makebox"))
    except ParseError:
        return tokens, set()
    characters = []
    for line in boxes.splitlines():
        fields = line.split()
        if len(fields) == 6:
            char, left, bottom, right, top, _ = fields
            characters.append((char, int(left), image.height-int(top), int(right), image.height-int(bottom)))
    repaired = set()
    for box, text in candidates.items():
        a, b, c, d = box
        inside = [glyph for glyph in characters if a <= glyph[1] < c and b <= glyph[2] < d]
        if "".join(glyph[0] for glyph in inside) != text:
            continue
        _, prev_left, prev_top, prev_right, prev_bottom = inside[-2]
        _, left, top, right, bottom = inside[-1]
        narrow = max(1, (prev_bottom - prev_top) // 8)
        if 0 < right-left <= narrow and prev_left <= left and right == prev_right and (top, bottom) == (prev_top, prev_bottom):
            repaired.add(box)
    return [(text[:-1] if box in repaired else text, box, score, group)
            for text, box, score, group in tokens], repaired


class BigEndianTiffFrames:
    """Decode big-endian BigTIFF directories that Pillow cannot currently open."""

    format = "TIFF"

    def __init__(self, tiff):
        self.pages = list(islice(tiff.pages, 101))
        self.n_frames = len(self.pages)

    def seek(self, index):
        self.page = self.pages[index]
        self.width, self.height = self.page.imagewidth, self.page.imagelength

    def oriented_image(self):
        import numpy as np

        page = self.page
        if (page.imagedepth != 1 or page.samplesperpixel not in {1, 3, 4}
                or page.photometric not in {0, 1, 2, 3} or page.bitspersample > 16
                or page.dtype.kind not in {"b", "u"}):
            raise OSError("Unsupported BigTIFF pixel layout.")
        pixels = page.asarray(maxworkers=1)
        if page.planarconfig == 2 and pixels.ndim == 3:
            pixels = np.moveaxis(pixels, 0, -1)
        if page.photometric == 3:
            pixels = (page.colormap.T[pixels] // 257).astype("uint8")
        elif page.photometric == 0:
            pixels = np.logical_not(pixels) if pixels.dtype.kind == "b" else (1 << page.bitspersample) - 1 - pixels
        if pixels.dtype.kind == "u" and pixels.dtype.itemsize == 2:
            pixels = (pixels // 257).astype("uint8")
        image = Image.fromarray(pixels)
        if image.mode == "RGBA" and page.extrasamples == (1,):
            image = Image.frombytes("RGBa", image.size, image.tobytes()).convert("RGBA")
        orientation = page.tags.get(274)
        if orientation is not None:
            image.getexif()[274] = orientation.value
        return ImageOps.exif_transpose(image)


def packed_bmp_with_alpha(data):
    import numpy as np

    offset, = unpack_from("<I", data, 10)
    width, signed_height, planes = unpack_from("<iiH", data, 18)
    height = abs(signed_height)
    masks = unpack_from("<IIII", data, 54)
    stride = ((width * 16 + 31) // 32) * 4
    if (width <= 0 or height == 0 or planes != 1 or offset < 70
            or offset + height * stride > len(data)):
        raise OSError("Invalid packed BMP frame.")
    if width * height > 40_000_000:
        raise ParseError("limit", "Image exceeds 40 megapixels.")
    if sum(masks) > 0xffff or sum(mask.bit_count() for mask in masks) != (masks[0] | masks[1] | masks[2] | masks[3]).bit_count():
        raise OSError("Overlapping or out-of-range BMP masks.")
    samples = np.ndarray((height, width), dtype="<u2", buffer=data, offset=offset, strides=(stride, 2))
    if signed_height > 0:
        samples = samples[::-1]
    rgba = np.empty((height, width, 4), dtype=np.uint8)
    for channel, mask in enumerate(masks):
        if channel == 3 and not mask:
            rgba[..., channel] = 255
            continue
        shift = (mask & -mask).bit_length() - 1
        if shift < 0:
            raise OSError("Missing BMP colour mask.")
        maximum = mask >> shift
        if maximum & (maximum + 1):
            raise OSError("Non-contiguous BMP channel mask.")
        values = ((samples & mask) >> shift).astype(np.uint32)
        values *= 255
        values //= maximum
        rgba[..., channel] = values
    return Image.fromarray(rgba)


def bmp_rle(data):
    """Decode skipped and wholly empty rows in a Windows RLE bitmap."""
    offset, header, width, height, planes, bits, compression, size, _, _, colors = unpack_from("<IIiiHHIIiiI", data, 10)
    count = colors or 1 << bits
    palette_start = 14 + header
    if (header < 40 or width <= 0 or height <= 0 or planes != 1 or (bits, compression) not in {(4, 2), (8, 1)}
            or count > 1 << bits or not palette_start + count * 4 <= offset < len(data)):
        raise ValueError("Invalid RLE bitmap header")
    if width * height > 40_000_000:
        raise ParseError("limit", "Image exceeds 40 megapixels.")
    end = offset + size if size else len(data)
    if end > len(data):
        raise ValueError("Truncated RLE bitmap")
    pixels = bytearray(width * height)
    x = y = 0
    while offset + 2 <= end:
        length, code = data[offset:offset+2]
        offset += 2
        if not length and code == 1:
            palette = data[palette_start:palette_start+count*4]
            image = Image.frombytes("P", (width, height), bytes(pixels), "raw", "P", 0, -1)
            image.putpalette(bytes(palette[i+channel] for i in range(0, len(palette), 4) for channel in (2, 1, 0)))
            return image
        if not length and code == 0 and y < height:
            x, y = 0, y + 1
            continue
        if not length and code == 2:
            if offset + 2 > end:
                break
            x += data[offset]
            y += data[offset+1]
            offset += 2
            if x <= width and y < height:
                continue
            break
        if length:
            values = (bytes([code >> 4, code & 15]) * ((length+1)//2))[:length] if bits == 4 else bytes([code]) * length
        else:
            length = code
            packed = (length+1)//2 if bits == 4 else length
            past = offset + packed + packed % 2
            if past > end:
                break
            raw = data[offset:offset+packed]
            offset = past
            values = bytes(item for byte in raw for item in (byte >> 4, byte & 15))[:length] if bits == 4 else raw
        if x + length > width or y >= height or max(values, default=0) >= count:
            break
        start = y * width + x
        pixels[start:start+length] = values
        x += length
    raise ValueError("Invalid or incomplete RLE bitmap")


@contextmanager
def open_image(data):
    if data.startswith(b"MM\0+\0\x08\0\0"):
        from tifffile import TiffFile

        with TiffFile(io.BytesIO(data)) as tiff:
            yield BigEndianTiffFrames(tiff)
    elif (len(data) >= 70 and data.startswith(b"BM") and data[14:18] == b"\x38\0\0\0"
          and data[28:34] == b"\x10\0\x03\0\0\0"):
        with packed_bmp_with_alpha(data) as image:
            yield image
    else:
        with Image.open(io.BytesIO(data)) as image:
            if image.format == "BMP" and image.info.get("compression") in {1, 2} and image.width * image.height <= 40_000_000:
                try:
                    image.load()
                except (OSError, ValueError):
                    with bmp_rle(data) as recovered:
                        yield recovered
                    return
            yield image


def image_elements(data, report, *, skip_solid_background=False, embedded=False):
    if data[4:8] == b"ftyp":
        try:
            from pillow_heif import register_heif_opener
        except ImportError as exc:
            raise ParseError("dependency", "Local HEIC decoding requires pillow-heif.") from exc
        register_heif_opener()
    with open_image(data) as image:
        count = getattr(image, "n_frames", 1)
        first_frame = int(image.format == "PNG" and count > 1 and bool(image.info.get("default_image")))
        count -= first_frame
        indices = range(first_frame, first_frame + min(count, 100))
        if image.format == "HEIF":
            brand_end = min(len(data), int.from_bytes(data[:4], "big"))
            brands = {data[i:i+4] for i in (8, *range(16, brand_end-3, 4))}
            if not brands.intersection({b"msf1", b"hevc", b"hevx", b"hevm", b"hevs"}):
                # libheif selects the primary item on open. Other top-level items in a
                # still collection may be alternate views rather than animation frames.
                indices, count = (image.tell(),), 1
        if count > 100:
            report.skip("Only the first 100 image frames were processed.")
        for page_number, index in enumerate(indices, 1):
            try:
                image.seek(index)
                if image.width * image.height > 40_000_000:
                    raise ParseError("limit", "Image exceeds 40 megapixels.")
                oriented = (image.oriented_image() if isinstance(image, BigEndianTiffFrames)
                            else ImageOps.exif_transpose(image))
                if oriented.mode in {"I;16","I;16B","I;16L"}:
                    # Pillow's direct 8-bit conversion clips all samples greater than 255.
                    oriented = oriented.convert("I").point(lambda value: value / 257).convert("L")
                oriented = oriented.convert("RGBA")
                aspect = image.info.get("pixel_aspect_ratio") if image.format == "HEIF" else None
                if aspect and 0 < aspect[0] != aspect[1] and aspect[1] > 0:
                    width = max(1, round(oriented.width * aspect[0] / aspect[1]))
                    if width * oriented.height > 40_000_000:
                        raise ParseError("limit", "Displayed image exceeds 40 megapixels.")
                    oriented = oriented.resize((width, oriented.height), Image.Resampling.LANCZOS)
                bg = Image.new("RGB", oriented.size, "white")
                bg.paste(oriented, mask=oriented.getchannel("A"))
                if skip_solid_background or not embedded:
                    extrema = bg.getextrema()
                    solid = all(lo == hi for lo, hi in extrema)
                    if skip_solid_background and count == 1 and solid:
                        return
                    blank = solid
                    if not embedded and image.format == "WEBP" and count > 1 and min(lo for lo, _ in extrema) >= 235:
                        # Lossy animation can leave a near-white patch where a prior frame had ink.
                        near_white = sum(bg.convert("L").histogram()[250:])
                        blank |= near_white >= .995 * bg.width * bg.height
                    if blank and not embedded and not any(f.min_occurrences for f in report.recognition.fields):
                        report.skip(f"No OCR text on image frame {page_number}.")
                        continue
                if report.recognition.mode == "off":
                    report.skip(f"OCR disabled for image frame {page_number}.")
                    yield {"type": "image", "text": "", "page": page_number, "pixel_size": list(bg.size),
                           "ocr_status": "disabled"}
                    continue
                if report.recognition.custom:
                    elements = list(report.recognition.blocks(bg))
                else:
                    elements = read_scan(bg, report, image_fallback=True)
                if not elements and embedded and not report.recognition.custom:
                    from .photo_ocr import photo_elements
                    elements = photo_elements(bg)
                elements = check_raster(elements, bg, report, ocr)
                if not elements:
                    regions = None
                    if embedded and not report.recognition.custom:
                        from .photo_ocr import graphic_regions
                        regions = graphic_regions(bg)
                    if regions is not None:
                        yield {"type":"image", "text":"", "page":page_number, "pixel_size":list(bg.size),
                               "image_sha256":hashlib.sha256(data).hexdigest(),
                               "ocr_status":"no_text_recognized" if regions else "no_text_detected",
                               **({"unrecognized_regions":regions} if regions else {})}
                        continue
                    report.skip(f"No OCR text on image frame {page_number}.")
                for el in elements:
                    yield dict(el, page=page_number, method="ocr")
            except (ValueError, OSError) as exc:
                if count == 1:
                    raise
                report.skip(f"Skipped image frame {index + 1}: {exc}")


def render_regions(page):
    resolution = min(175, 72 * 3000 / max(page.width, page.height))
    with RENDER_LOCK:
        return page.to_image(resolution=resolution)


def visible_content(page):
    """CroppedPage retains raster and glyph boxes that only touch the crop boundary."""
    def has_area(obj):
        return obj["x0"] < obj["x1"] and obj["top"] < obj["bottom"]

    images = list(dict.fromkeys(bounds(obj) for obj in page.images if has_area(obj)))
    chars = any(has_area(char) for char in page.chars)
    # Vertical and horizontal vector strokes can paint ink with a zero-area box.
    content = bool(images or chars or page.lines or page.rects or page.curves)
    return images, chars, content


def visible_tables(page):
    from pdfplumber.table import Table
    from pdfplumber.utils import calculate_area, get_bbox_overlap

    tables = page.find_tables()
    if page.cropbox == page.mediabox:
        return tables
    # Find the ruled cells before cropping: a cut through a cell can remove its
    # closing border. Extract characters only from the visible part of each cell.
    result = []
    for table in tables:
        cells = []
        for cell in table.cells:
            overlap = get_bbox_overlap(cell, page.cropbox)
            if overlap and calculate_area(overlap) > 0:
                cells.append(overlap)
        if cells:
            result.append(Table(page, cells))
    return result


def contains_box(outer, inner):
    return (outer[0] <= inner[0] and outer[1] <= inner[1]
            and inner[2] <= outer[2] and inner[3] <= outer[3])


def outside_cells(page, line, cells):
    """Keep visible glyphs that pdfplumber's half-open cell bounds did not claim."""
    from pdfminer.layout import LTChar

    chars, boxes, pieces = [], [], []
    left, top, right, bottom = page.cropbox
    for obj in line:
        if isinstance(obj, LTChar):
            box = bounds(page.process_object(obj))
            x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if not (left <= x < right and top <= y < bottom):
                continue
            if any(a <= x < c and b <= y < d for a, b, c, d in cells):
                continue
            chars.append(obj)
            boxes.append(box)
        # Preserve spaces inserted by PDFMiner between glyphs.
        pieces.append(obj.get_text())
    return "".join(pieces).strip(), chars, union(boxes) if boxes else None


def full_page_scan(page):
    if (len(page.images) != 1 or page.cropbox != page.mediabox
            or set(page.objects) - {"figure", "image"}):
        return None
    source = page.images[0]
    if any(abs(a-b) > .01 for a, b in zip(bounds(source), page.bbox)):
        return None
    width, height = source["srcsize"]
    if min(width, height) <= 0:
        return None
    if abs(width / height - page.width / page.height) > .01 * page.width / page.height:
        return None
    # OCR the single scan at its sampling density, preserving the displayed orientation.
    return 72 * min(width / page.width, 12000 / max(page.width, page.height),
                    (4200**2 / (page.width*page.height)) ** .5)


def enhance_faint_lines(image):
    """Deepen pale ink on white paper without changing neighboring dark lines."""
    gray = image.convert("L")
    _, ink_rows = gray.point(lambda value: 255 if value < 240 else 0).getprojection()
    output = None
    for occupied, indices in groupby(range(gray.height), ink_rows.__getitem__):
        if not occupied:
            continue
        rows = list(indices)
        if len(rows) < 4:
            continue
        box = (0, rows[0], gray.width, rows[-1]+1)
        band = gray.crop(box)
        low, high = band.getextrema()
        if 100 <= low <= 215 and high >= 245 and sum(band.histogram()[245:]) >= .75 * band.width * band.height:
            if output is None:
                output = image.copy()
            output.paste(ImageOps.autocontrast(band), box)
    return output


def lighten_reversed_bands(image):
    gray = image.convert("L")
    edges = [gray.crop((x,0,x+1,gray.height)).tobytes() for x in (0,gray.width-1)]
    histogram = gray.histogram()
    area = gray.width * gray.height
    if sum(histogram[:60]) > .8 * area and sum(histogram[200:]) > .001 * area:
        horizontal = [gray.crop((0, y, gray.width, y + 1)).tobytes() for y in (0, gray.height - 1)]
        if all(sum(value < 55 for value in edge) >= .95 * len(edge) for edge in [*edges, *horizontal]):
            # Dark insets on a negative print are part of the background too.
            return ImageOps.invert(gray).point(lambda value: min(255, round(value * 255 / 200))).convert("RGB")
    if sum(histogram[245:]) < .5 * area:
        return image
    dark = [max(a,b) < 55 for a,b in zip(*edges)]
    changed = None
    for occupied, indices in groupby(range(gray.height),dark.__getitem__):
        if not occupied:
            continue
        ys = list(indices)
        if len(ys) < 12:
            continue
        box = (0,ys[0],gray.width,ys[-1]+1)
        band = gray.crop(box)
        if sum(band.histogram()[:60]) < .80 * band.width * band.height or band.getextrema()[1] < 200:
            continue
        if changed is None:
            changed = image.copy()
        changed.paste(ImageOps.autocontrast(ImageOps.invert(band)), box)
    return changed if changed is not None else image


def scan_blocks(bitmap, report, *, image_fallback=False, native_raster=False):
    from .ocr_language import choose_reader
    from .pdf_ocr import raster_grids
    from .photo_ocr import photo_elements, photographed
    from .scan_layout import paper_surface, separated_layout

    if photographed(bitmap):
        _, shaded = paper_surface(bitmap)
        if not shaded:
            photo = photo_elements(bitmap, enhance=native_raster, line_reader=ocr)
            if photo:
                return photo
    if native_raster:
        bitmap = lighten_reversed_bands(bitmap)
    enhanced = enhance_faint_lines(bitmap)
    if enhanced is not None:
        bitmap = enhanced
    # Use the image reader where its language, cell or reverse-video analysis
    # applies. The PDF reader handles ordinary columns, panels and fine print.
    reader = choose_reader(bitmap, ocr, report)
    preview = bitmap.convert("L")
    preview.thumbnail((1400, 1800), Image.Resampling.LANCZOS)
    dark_band = preview.resize((1, preview.height), Image.Resampling.BOX).getextrema()[0] < 60
    use_image_layout = reader is not ocr or dark_band
    ruled = any(raster_grids(preview, (0, 0, *bitmap.size)))
    if not use_image_layout and not ruled:
        items = separated_layout(bitmap, reader, report.recognition.fields)
        if not items and image_fallback:
            items = list(image_page(bitmap, report, reader=reader))
    else:
        items = list(image_page(bitmap, report, reader=reader))
        if not use_image_layout and not any(item["type"] == "table" for item in items):
            items = separated_layout(bitmap, reader, report.recognition.fields) or (items if image_fallback else [])
    return items


def map_ocr_geometry(block, sx=1, sy=1, x=0, y=0):
    """Map every OCR coordinate together. Cached image readings stay in pixels."""
    def transform(box):
        a, b, c, d = box
        return (x + a*sx, y + b*sy, x + c*sx, y + d*sy)

    item = dict(block, bbox=transform(block["bbox"]))
    if "ocr_review" in block:
        item["ocr_review"] = [dict(word, bbox=transform(word["bbox"])) for word in block["ocr_review"]]
    if "ocr_field_checks" in block:
        item["ocr_field_checks"] = [
            dict(check, readings=[dict(word, bbox=transform(word["bbox"])) if "bbox" in word else word
                                  for word in check["readings"]])
            for check in block["ocr_field_checks"]]
    if "row_bboxes" in block:
        item["row_bboxes"] = [transform(box) for box in block["row_bboxes"]]
    if "column_edges" in block:
        item["column_edges"] = [x + edge*sx for edge in block["column_edges"]]
    return item


def read_scan(bitmap, report, *, image_fallback=False):
    from .scan_layout import scan_bands

    bands = scan_bands(bitmap)
    result = []
    for start, end in bands:
        part = bitmap.crop((0,start,bitmap.width,end)) if len(bands)>1 else bitmap
        items = scan_blocks(part, report, image_fallback=image_fallback or len(bands)>1, native_raster=image_fallback)
        if not items:
            return []
        result.extend(map_ocr_geometry(item, y=start) if start else item for item in items)
    return result


def scan_elements(page, resolution, report):
    with RENDER_LOCK:
        rendered = page.to_image(resolution=resolution, antialias=True)
    bitmap = rendered.original
    x, y, right, bottom = rendered.bbox
    sx, sy = (right - x) / bitmap.width, (bottom - y) / bitmap.height
    items = list(report.recognition.blocks(bitmap)) if report.recognition.custom else read_scan(bitmap, report)
    if not items and not report.recognition.custom:
        return  # Allow the PDF layout fallback to run before counting required fields.
    for item in check_raster(items, bitmap, report, ocr):
        yield map_ocr_geometry(item, sx, sy, x, y)


def check_pdf_fields(items, rendered, report):
    """The PDF layout reader returns points. Recheck only raster-backed OCR items."""
    if not report.recognition.fields:
        return items
    x, y, right, bottom = rendered.bbox
    bitmap = rendered.original
    sx, sy = (right-x)/bitmap.width, (bottom-y)/bitmap.height
    pixels = [map_ocr_geometry(item, 1/sx, 1/sy, -x/sx, -y/sy) for item in items]
    return [map_ocr_geometry(item, sx, sy, x, y) for item in check_raster(pixels, bitmap, report, ocr)]


def _region_pixels(rendered, bbox):
    left, top = rendered.bbox[:2]
    x0, y0, x1, y1 = bbox
    scale = rendered.scale
    rect = (max(0, int((x0-left)*scale)), max(0, int((y0-top)*scale)),
            min(rendered.original.width, int((x1-left)*scale)),
            min(rendered.original.height, int((y1-top)*scale)))
    if rect[0] < rect[2] and rect[1] < rect[3]:
        return rect


def _isolate_scan_regions(rendered, image_boxes, native_lines):
    """Keep the mixed-page OCR crops and the single layout retry on the same raster ink."""
    # This rendering is private to this page's OCR. Preserve page coordinates
    # while excluding printed PDF labels both outside and over an image.
    bitmap = rendered.original
    with Image.new("1", bitmap.size, 255) as hide:
        for box in image_boxes:
            if rect := _region_pixels(rendered, box):
                hide.paste(0, rect)
        for box, _, unpainted in native_lines:
            if not unpainted and (rect := _region_pixels(rendered, box)):
                hide.paste(255, rect)
        bitmap.paste("white", (0, 0, *bitmap.size), hide)


def region_elements(rendered, bbox, cache, report, *, table_only=False):
    rect = _region_pixels(rendered, bbox)
    if rect is None:
        return
    left, top = rendered.bbox[:2]
    scale = rendered.scale
    with rendered.original.crop(rect) as crop:
        key = (crop.size, hashlib.sha256(crop.tobytes()).digest(), table_only)
        if key not in cache:
            if len(cache) >= 1024:
                del cache[next(iter(cache))]
            if report.recognition.custom:
                cache[key] = list(report.recognition.blocks(crop))
            else:
                ruled = rotated_raster_table(crop)
                cache[key] = [ruled] if ruled else ([] if table_only else list(image_page(crop, report)))
        for block in cache[key]:
            item = map_ocr_geometry(block, 1/scale, 1/scale, left + rect[0]/scale, top + rect[1]/scale)
            yield dict(item, method="ocr")


def center_in(bbox, container):
    x0, y0, x1, y1 = bbox
    a, b, c, d = container
    # Assign a word centered on a shared grid edge to exactly one cell.
    return a <= (x0 + x1) / 2 < c and b <= (y0 + y1) / 2 < d


def native_line_covers(block, native_lines):
    """A searchable line and its rendered glyphs describe one physical occurrence."""
    left, top, right, bottom = block["bbox"]
    area = (right - left) * (bottom - top)
    if area <= 0:
        return False
    for (x0, y0, x1, y1), text, overlay in native_lines:
        width = max(0, min(right, x1) - max(left, x0))
        height = max(0, min(bottom, y1) - max(top, y0))
        overlap = width * height
        if overlap >= .85 * area and (
            block["text"].casefold() in text.casefold()
            or (block.get("ocr_confidence", 100) < REVIEW_THRESHOLD and overlap >= .60 * (x1-x0) * (y1-y0))
        ):
            return True
        # Scanners can stretch the invisible text to approximate the printed line.
        # Require the entire line to match before accepting overlap of the smaller box.
        if (overlay and width and height
                and width >= .8 * min(right - left, x1 - x0)
                and height >= .65 * min(bottom - top, y1 - y0)
                and " ".join(block["text"].casefold().split()) == " ".join(text.casefold().split())):
            return True
    return False


def flate_streams(page):
    # PDFMiner discards compressed bytes during parsing and tolerates decode errors.
    from pdfminer.pdftypes import resolve1

    for entry in page.page_obj.contents:
        stream = resolve1(entry)
        if getattr(stream, "rawdata", None) and not stream.decipher:
            filters = [getattr(f, "name", None) for f, _ in stream.get_filters()]
            if filters in (["FlateDecode"], ["Fl"]):
                yield stream, stream.rawdata


def damaged_empty_stream(streams):
    for stream, raw in streams:
        if stream.data == b"":
            decoder = zlib.decompressobj()
            try:
                decoder.decompress(raw, 1)
            except zlib.error:
                return True
            if not decoder.eof:
                return True
    return False


def repair_fragmented_text(page, items, glyphs):
    """Reassemble neighboring native boxes when punctuation was painted separately."""
    from pdfplumber.utils import extract_text

    punctuation = {i for i, item in enumerate(items)
                   if item["text"].strip() and all(category(c).startswith("P") or c.isspace() for c in item["text"])}
    if not punctuation:
        return items
    parents = list(range(len(items)))

    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    active = []
    for i in sorted(range(len(items)), key=lambda k: items[k]["bbox"][1]):
        left, top, right, _ = items[i]["bbox"]
        active = [j for j in active if items[j]["bbox"][3] > top + 1]
        for j in active:
            a, _, b, _ = items[j]["bbox"]
            # Bridge a word-sized gap, while keeping separate columns independent.
            gap = min(glyphs[i][0].height, glyphs[j][0].height) if glyphs[i] and glyphs[j] else 0
            if max(left - b, a - right) <= gap:
                parents[root(i)] = root(j)
        active.append(i)
    groups = {}
    for i in range(len(items)):
        groups.setdefault(root(i), []).append(i)
    result = []
    for indices in groups.values():
        if len(indices) > 1 and punctuation.intersection(indices) and all(
                glyphs[i] and all(c.upright for c in glyphs[i]) for i in indices):
            chars = [page.process_object(c) for i in indices for c in glyphs[i]]
            chars.sort(key=lambda c: (c["top"], c["x0"], c["text"]))
            result.append((indices[0], {"type": "paragraph", "text": extract_text(chars),
                                       "bbox": union([items[i]["bbox"] for i in indices])}))
        else:
            result.extend((i, items[i]) for i in indices)
    return [item for _, item in sorted(result, key=lambda pair: pair[0])]


def pdf_text_boxes(layout):
    from pdfminer.layout import LTFigure, LTTextBox, LTTextBoxVertical

    upright = [box for box in layout if isinstance(box, LTTextBox) and not isinstance(box, LTTextBoxVertical)]
    margin = [box for box in layout if isinstance(box, LTTextBoxVertical)]
    if margin:
        upright.sort(key=lambda box: (-box.y1, box.x0))

    # PDFMiner appends form figures after its top-level text boxes, even when
    # the form's painting position precedes those boxes on the page.
    figures = [obj for obj in layout if isinstance(obj, LTFigure)]
    form_boxes = []
    while figures:
        figure = figures.pop()
        for child in figure:
            if isinstance(child, LTTextBox):
                form_boxes.append(child)
            elif isinstance(child, LTFigure):
                figures.append(child)
    for box in sorted(form_boxes, key=lambda box: (-box.y1, box.x0)):
        position = next((i for i, before in enumerate(upright) if before.y1 < box.y1), len(upright))
        upright.insert(position, box)
    return [*upright, *margin]


def pdf(data, report):
    import pdfplumber
    from pdfminer.layout import LTChar
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    from pdfplumber.utils import calculate_area, get_bbox_overlap
    from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException

    from .pdf_layout import NativeLine, native_layout
    from .pdf_visibility import load_visible_page

    try:
        document = pdfplumber.open(io.BytesIO(data), laparams={"boxes_flow": 0.5, "all_texts": True, "detect_vertical": True})
    except (PDFPasswordIncorrect, PdfminerException) as exc:
        if not isinstance(exc, PDFPasswordIncorrect) and not isinstance(exc.__context__, PDFPasswordIncorrect):
            raise
        raise ParseError("encrypted", "This PDF requires a password.", "pdf") from exc
    with document:
        interactive = any(k in document.doc.catalog for k in ("AcroForm", "Outlines"))
        previous_table = None
        # Exact rendered pixels account for scaling, clipping and overlays.
        ocr_cache = {}
        for page in document.pages:
            interactive |= "Annots" in page.page_obj.attrs
            number = page.page_number
            try:
                compressed = list(flate_streams(page))
                load_visible_page(page)
                tables = visible_tables(page)
                cropped = page.cropbox != page.mediabox
                # Use one rendered area for text, raster and vector recognition decisions.
                visible_page = page.crop(page.cropbox, strict=False) if cropped else page
                image_boxes, has_chars, has_content = visible_content(visible_page)
                if not has_chars and image_boxes and report.recognition.mode != "off":
                    resolution = full_page_scan(page)
                    if report.recognition.custom and resolution is None:
                        resolution = min(175, 72 * 3000 / max(page.width, page.height))
                    scanned = list(scan_elements(page, resolution, report)) if resolution else []
                    if not scanned and not report.recognition.custom:
                        with RENDER_LOCK:
                            rendered = page.to_image(resolution=min(300, 72 * 4200 / max(page.width, page.height)),
                                                     antialias=True)
                        if len(page.images) == 1 and not (page.lines or page.rects or page.curves):
                            scanned = list(region_elements(rendered, bounds(page.images[0]), ocr_cache, report, table_only=True))
                        if not scanned:
                            bitmap = rendered.original
                            from .ocr_language import choose_reader
                            from .pdf_ocr import scanned_page
                            scanned = scanned_page(visible_page, bitmap, tables, choose_reader(bitmap, ocr, report), report)
                        scanned = check_pdf_fields(scanned, rendered, report)
                    if not scanned:
                        report.skip(f"No readable content on PDF page {number}.")
                        yield {"type": "page", "text": "", "page": number, "page_status": "no_readable_text"}
                    for item in scanned:
                        yield {"method": "ocr", **item, "page": number}
                    previous_table = None
                    continue
                regions = [t.bbox for t in tables]
                # A ragged grid can leave free text inside its outer rectangle.
                full_grids = [region for found, region in zip(tables, regions)
                              if sum(map(calculate_area, found.cells)) == calculate_area(region)]
                native_lines = []
                lines = []
                left, top = page.mediabox[:2]
                for group, box in enumerate(pdf_text_boxes(page.layout)):
                    for line in box:
                        bbox = (line.x0 + left, page.height - line.y1 + top,
                                line.x1 + left, page.height - line.y0 + top)
                        if cropped and not get_bbox_overlap(bbox, page.cropbox):
                            continue
                        text = line.get_text().strip()
                        if not text:
                            continue
                        chars = [c for c in line if isinstance(c, LTChar)]
                        overlay = bool(chars) and all(getattr(c, "unpainted", False) for c in chars)
                        native_lines.append((bbox, text, overlay))
                        # Only split lines at crop or grid edges. Ordinary interior
                        # lines already belong to the ruled table in their entirety.
                        if any(contains_box(region, bbox) for region in full_grids):
                            continue
                        cells = [cell for found, region in zip(tables, regions) if get_bbox_overlap(bbox, region)
                                 for cell in found.cells if get_bbox_overlap(bbox, cell)]
                        if cells or (cropped and not contains_box(page.cropbox, bbox)):
                            text, chars, bbox = outside_cells(page, line, cells)
                            if not text:
                                continue
                        lines.append(NativeLine(group, text, bbox, chars))
                items, glyphs, extras = native_layout(lines, regions)
                items = repair_fragmented_text(page, items, glyphs)
                if not items and not tables and not extras and has_chars and not native_lines:
                    items.extend(paragraphs(visible_page.extract_text() or ""))
                for found in tables:
                    rows = [[str(c or "") for c in r] for r in found.extract()]
                    if not rows or (cropped and not any(cell.strip() for row in rows for cell in row)):
                        continue
                    extras.append(table(rows, bbox=found.bbox))
                last_table = None
                extras.sort(key=lambda item: (item["bbox"][1], item["bbox"][0]))
                for i, item in enumerate(extras, 1):
                    item["table_ref"] = f"p{number}-t{i}"
                    header = item["rows"][0]
                    if (previous_table and header == previous_table[0] and
                            item["bbox"][1] < page.height * .3):
                        item["possible_continuation_of"] = previous_table[1]
                    if item["bbox"][3] > page.height * .7:
                        last_table = (header, item["table_ref"])
                previous_table = last_table
                if not has_chars and has_content:
                    # Vector outlines can contain readable lettering even without PDF text objects.
                    image_boxes = [page.cropbox]
                rendered = None
                ocr_locations = set()
                if image_boxes and report.recognition.mode == "off":
                    report.skip(f"OCR disabled for page content on PDF page {number}.")
                    image_boxes = []
                for box in image_boxes:
                    try:
                        if rendered is None:
                            rendered = render_regions(page)
                            if has_chars and report.recognition.fields:
                                _isolate_scan_regions(rendered, image_boxes, native_lines)
                        for el in region_elements(rendered, box, ocr_cache, report):
                            location = (el["text"], tuple(round(v) for v in el["bbox"]))
                            if location not in ocr_locations and not native_line_covers(el, native_lines):
                                extras.append(el)
                                ocr_locations.add(location)
                    except (ValueError, OSError, RuntimeError, MalformedPDFException) as exc:
                        report.skip(f"Page {number}: skipped OCR region {tuple(round(x) for x in box)}: {exc}")
                if rendered is not None and report.recognition.fields:
                    raster = [e for e in extras if e.get("method") == "ocr"]
                    extras = [e for e in extras if e.get("method") != "ocr"]
                    extras.extend(check_pdf_fields(raster, rendered, report))
                for extra in sorted(extras, key=lambda e: e["bbox"][1]):
                    pos = next((i for i, e in enumerate(items) if e.get("bbox") and e["bbox"][1] > extra["bbox"][1]), len(items))
                    items.insert(pos, extra)
                if not items:
                    state = "blank"
                    if has_content:
                        state = "no_readable_text"
                        report.skip(f"No readable content on PDF page {number}.")
                    elif damaged_empty_stream(compressed):
                        state = "unreadable"
                        report.skip(f"Unreadable content stream on PDF page {number}.")
                    yield {"type": "page", "text": "", "page": number, "page_status": state}
                for item in items:
                    yield dict(item, page=number)
            except (ValueError, OSError, RuntimeError, IndexError, KeyError, PdfminerException, MalformedPDFException) as exc:
                previous_table = None
                report.skip(f"Skipped PDF page {number}: {exc}")
                yield {"type": "page", "text": "", "page": number, "page_status": "unreadable"}
            finally:
                page.close()
        if interactive:
            from .pdf_metadata import pdf_metadata
            yield from pdf_metadata(data, report)
