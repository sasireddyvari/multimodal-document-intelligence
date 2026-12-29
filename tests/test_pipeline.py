from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw, ImageFont

from document_intelligence import Field, Page, extract, process_pdf
from document_intelligence.adapters import VisionExtractor, extract_tables, render_page, tesseract


def test_native_evidence():
    vision = Mock()
    result = extract((Page(3, 'Invoice No: A100\nTotal: 12.50', 'native'),), vision=vision)
    assert result.document_type == 'invoice'
    assert result.fields['total'].page == 3
    assert result.fields['total'].quote == 'Total: 12.50'
    assert not result.review
    vision.assert_not_called()


def test_conflicts_and_ocr():
    result = extract((Page(1, 'Invoice No: A100\nTotal: 10.00', 'ocr'),
                      Page(2, 'Total: 20.00', 'native')))
    assert 'OCR-derived' in result.review['invoice_number']
    assert result.review['total'] == 'conflicting values'
    assert 'total' not in result.fields


@pytest.mark.parametrize('proposal,accepted', [
    ({'value': '12.50', 'page': 2, 'quote': 'Amount due 12.50'}, True),
    ({'value': '999', 'page': 2, 'quote': 'Amount due 12.50'}, False),
    ({'value': '12.50', 'page': 1, 'quote': 'Amount due 12.50'}, False),
])
def test_vision_evidence(proposal, accepted):
    result = extract((Page(2, 'Invoice No: A100\nAmount due 12.50', 'native'),),
                     vision=lambda names: {'total': proposal})
    assert ('total' in result.fields) == accepted
    assert 'total' in result.review


def test_optional_missing_and_custom_schema():
    result = extract((Page(1, 'Order ABC', 'native'),),
                     fields=(Field('order', r'Order (\w+)'), Field('optional', r'X (\w+)', False)))
    assert result.fields['order'].value == 'ABC' and not result.review


def test_vision_failure():
    result = extract((Page(1, 'Invoice No: A100', 'native'),), vision=Mock(side_effect=TimeoutError))
    assert result.review['total'] == 'missing required field'


def make_pdf(path):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path))
    c.drawString(50, 750, 'Invoice No: A100')
    c.drawString(50, 730, 'Total: 12.50')
    c.showPage()
    c.save()


def test_native_pdf(tmp_path):
    path = tmp_path / 'test.pdf'
    make_pdf(path)
    ocr = Mock()
    result = process_pdf(path, ocr=ocr)
    assert result.fields['total'].value == '12.50'
    ocr.assert_not_called()
    with pytest.raises(ValueError):
        process_pdf(path, max_bytes=1)
    with pytest.raises(ValueError):
        render_page(path, 1, max_pixels=1)


def test_scanned_pdf(tmp_path):
    path = tmp_path / 'scan.pdf'
    image = Image.new('RGB', (800, 500), 'white')
    ImageDraw.Draw(image).text((30, 30), 'Invoice No: A100\nTotal: 12.50', fill='black',
                               font=ImageFont.truetype('DejaVuSans.ttf', 42))
    image.save(path, 'PDF', resolution=100)
    result = process_pdf(path, ocr=tesseract)
    assert result.fields['total'].value == '12.50'
    assert result.pages[0].source == 'ocr'
    assert 'total' in result.review


def test_table_extraction(tmp_path):
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    path = tmp_path / 'table.pdf'
    table = Table([['Item', 'Amount'], ['A', '12.50']])
    table.setStyle(TableStyle([('GRID', (0, 0), (-1, -1), 1, 'black')]))
    SimpleDocTemplate(str(path)).build([table])
    assert extract_tables(path) == [{'page': 1, 'rows': [['Item', 'Amount'], ['A', '12.50']]}]


def test_vision_adapter():
    client = Mock()
    client.chat.completions.create.return_value.choices = [Mock(message=Mock(content='{"total":{"value":"1","page":1,"quote":"1"}}'))]
    extractor = VisionExtractor(client, 'private-model', max_pages=1)
    render = Mock(return_value=Image.new('RGB', (10, 10)))
    assert extractor(('total',), (Page(1, '', 'native'), Page(2, '', 'native')), render)['total']['value'] == '1'
    render.assert_called_once_with(1)
