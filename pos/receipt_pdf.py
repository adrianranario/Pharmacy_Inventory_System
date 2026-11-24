"""Build a print-ready PDF receipt at the exact thermal paper width (58 mm).

The page height is calculated from the sale's items, so receipts with any number
of medicines print as one continuous strip instead of being split into pages.
"""

from io import BytesIO

from django.contrib.staticfiles import finders
from django.utils import formats
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

MM = 72.0 / 25.4
PAGE_WIDTH_MM = 58
SIDE_MARGIN_MM = 4          # Clears the unprintable edge on 58 mm roll paper.
TOP_MARGIN_MM = 2
BOTTOM_MARGIN_MM = 2

MUTED = HexColor('#475569')
DARK = HexColor('#111827')
RULE = HexColor('#9ca3af')
ACCENT = HexColor('#15803d')

FONT_FILES = [
    (r'C:\Windows\Fonts\segoeui.ttf', r'C:\Windows\Fonts\seguisb.ttf'),
    (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\arialbd.ttf'),
    (r'C:\Windows\Fonts\tahoma.ttf', r'C:\Windows\Fonts\tahomabd.ttf'),
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
    ('/Library/Fonts/Arial.ttf', '/Library/Fonts/Arial Bold.ttf'),
]

_font_cache = None


def mm(value):
    return value * MM


def _fonts():
    """Return (regular font, bold font, currency symbol), registering once."""
    global _font_cache
    if _font_cache is not None:
        return _font_cache

    from pathlib import Path

    registered = pdfmetrics.getRegisteredFontNames()
    for regular_path, bold_path in FONT_FILES:
        if not Path(regular_path).is_file():
            continue
        try:
            if 'Receipt' not in registered:
                pdfmetrics.registerFont(TTFont('Receipt', regular_path))
            if 'Receipt-Bold' not in registered:
                bold_source = bold_path if Path(bold_path).is_file() else regular_path
                pdfmetrics.registerFont(TTFont('Receipt-Bold', bold_source))
            _font_cache = ('Receipt', 'Receipt-Bold', '\u20b1')
            return _font_cache
        except Exception:
            continue

    # Built-in fonts cannot encode the peso sign, so use a readable prefix.
    _font_cache = ('Helvetica', 'Helvetica-Bold', 'PHP ')
    return _font_cache


def _logo_reader():
    """Load the logo as a small PNG so the 8000px source is not embedded."""
    path = finders.find('images/pmslogo.png')
    if not path:
        return None
    try:
        from PIL import Image

        with Image.open(path) as image:
            image.thumbnail((256, 256))
            buffer = BytesIO()
            image.save(buffer, format='PNG')
            buffer.seek(0)
        # ImageReader keeps a reference to the buffer, so it stays alive while drawing.
        return ImageReader(buffer)
    except Exception:
        return None


class _Layout:
    """Collect fixed-height rows, then draw them top-down on a sized page."""

    def __init__(self, width):
        self.width = width
        self.rows = []
        self.height = 0.0

    def add(self, height, drawable):
        self.rows.append((height, drawable))
        self.height += height

    def space(self, amount_mm):
        self.add(mm(amount_mm), None)

    def text(self, value, size, *, bold=False, align='left', color=None, after=0):
        regular, bold_font, _ = _fonts()
        font = bold_font if bold else regular
        leading = size * 1.3
        for line in simpleSplit(str(value), font, size, self.width):
            self.add(leading, ('text', line, font, size, align, color))
        if after:
            self.space(after)

    def rule(self, *, dashed=False, after=0):
        self.add(mm(1.2), ('rule', dashed))
        if after:
            self.space(after)

    def image(self, reader, size_mm, after=0):
        self.add(mm(size_mm) + mm(after), ('image', reader, mm(size_mm)))

    def draw(self, canvas_obj, top, left):
        regular, _, _ = _fonts()
        y = top
        for height, drawable in self.rows:
            bottom = y - height
            if drawable is not None:
                kind = drawable[0]
                if kind == 'text':
                    _, line, font, size, align, color = drawable
                    text_width = pdfmetrics.stringWidth(line, font, size)
                    if align == 'center':
                        x = (self.width - text_width) / 2
                    elif align == 'right':
                        x = self.width - text_width
                    else:
                        x = 0
                    canvas_obj.setFillColor(color or DARK)
                    canvas_obj.setFont(font, size)
                    canvas_obj.drawString(left + x, bottom + (height - size) / 2, line)
                elif kind == 'rule':
                    dashed = drawable[1]
                    canvas_obj.setStrokeColor(RULE)
                    canvas_obj.setLineWidth(0.5)
                    if dashed:
                        canvas_obj.setDash(2, 2)
                    line_y = bottom + height / 2
                    canvas_obj.line(left, line_y, left + self.width, line_y)
                    canvas_obj.setDash()
                elif kind == 'image':
                    _, reader, size = drawable
                    x = left + (self.width - size) / 2
                    canvas_obj.drawImage(reader, x, bottom, width=size, height=size,
                                         mask='auto', preserveAspectRatio=True, anchor='c')
                elif kind == 'pair':
                    _, label_line, value_line, font, size, is_total = drawable
                    baseline = bottom + (height - size) / 2
                    canvas_obj.setFillColor(ACCENT if is_total else DARK)
                    canvas_obj.setFont(regular, size)
                    canvas_obj.drawString(left, baseline, label_line)
                    value_width = pdfmetrics.stringWidth(value_line, font, size)
                    canvas_obj.setFont(font, size)
                    canvas_obj.drawString(left + self.width - value_width, baseline,
                                          value_line)
            y = bottom


def build_receipt_pdf(sale):
    """Return the PDF bytes for a Sale, sized exactly 58mm wide."""
    _, _, money = _fonts()
    layout = _Layout(mm(PAGE_WIDTH_MM - 2 * SIDE_MARGIN_MM))

    reader = _logo_reader()
    if reader is not None:
        layout.image(reader, 7, after=1)

    layout.text('PHARMACY IMS', 10, bold=True, align='center', after=0.5)
    layout.text('Official Receipt', 7, align='center', after=1)
    layout.text(f'OR No. {sale.or_number}', 7.5, bold=True, align='center')
    layout.text(f'Ref. {sale.invoice_number}', 7, align='center')
    layout.text(formats.date_format(sale.sale_date, 'M d, Y h:i A'), 7,
                align='center', after=1)

    layout.rule(after=1)

    for item in sale.items.all():
        layout.text(item.medicine_name, 8, bold=True)
        layout.text(f'Batch {item.batch}', 7, color=MUTED)
        detail = (f'{item.quantity} x {money}{item.unit_price:.2f} = '
                  f'{money}{item.line_total:.2f}')
        layout.text(detail, 7, align='right', after=1)
        layout.rule(dashed=True, after=1)

    layout.rule(after=1)

    totals = [
        ('Subtotal', f'{money}{sale.subtotal:.2f}', False),
        ('Discount', f'{money}{sale.discount:.2f}', False),
        ('Total', f'{money}{sale.total:.2f}', True),
        ('Amount paid', f'{money}{sale.amount_paid:.2f}', False),
        ('Change', f'{money}{sale.change:.2f}', False),
        ('Payment method', sale.get_payment_method_display(), False),
    ]
    left_width = layout.width * 0.52
    regular, bold_font, _ = _fonts()
    for label, value, is_total in totals:
        size = 9 if is_total else 7.5
        font = bold_font if is_total else regular
        label_lines = simpleSplit(label, regular, size, left_width)
        value_lines = simpleSplit(value, font, size, layout.width - left_width)
        for index in range(max(len(label_lines), len(value_lines))):
            label_line = label_lines[index] if index < len(label_lines) else ''
            value_line = value_lines[index] if index < len(value_lines) else ''
            layout.add(size * 1.3, ('pair', label_line, value_line, font, size, is_total))
        layout.space(0.4)

    layout.rule(after=1)

    cashier = sale.sold_by.username if sale.sold_by else '\u2014'
    layout.text(f'Cashier: {cashier}', 7, align='center')
    layout.text('Thank you for your purchase. Keep this receipt for '
                'returns and warranty.', 7, bold=True, align='center', after=1)

    page_height = mm(TOP_MARGIN_MM) + layout.height + mm(BOTTOM_MARGIN_MM)
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(mm(PAGE_WIDTH_MM), page_height),
                        pageCompression=1)
    pdf.setTitle(f'Receipt {sale.or_number}')
    layout.draw(pdf, page_height - mm(TOP_MARGIN_MM), mm(SIDE_MARGIN_MM))
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
