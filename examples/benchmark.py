from document_intelligence import Page, extract


def main():
    cases = [
        (Page(1, 'Invoice No: A100\nTotal: 12.50', 'native'), {}, 'A100'),
        (Page(1, 'Invoice No: B200\nTotal: 25.00', 'ocr'),
         {'invoice_number', 'total'}, 'B200'),
        (Page(1, 'Invoice No: C300\nTotal: 10.00\nTotal: 20.00', 'native'), {'total'}, 'C300'),
        (Page(1, 'Invoice No: D400', 'native'), {'total'}, 'D400'),
    ]
    for page, expected_review, number in cases:
        result = extract((page,))
        assert set(result.review) == set(expected_review)
        assert result.fields['invoice_number'].value == number
    print(f'Synthetic extraction and review cases passed: {len(cases)}/{len(cases)}')


if __name__ == '__main__':
    main()
