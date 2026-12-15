from pathlib import Path
from uuid import uuid4
import unittest

from openpyxl import Workbook, load_workbook
from app.converter import convert


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path("runtime/tests") / uuid4().hex
        self.folder.mkdir(parents=True)

    def tearDown(self):
        for file in self.folder.iterdir():
            file.unlink()
        self.folder.rmdir()

    def test_csv_preserves_identifiers_and_formula_as_text(self):
        source = self.folder / 'input.csv'
        source.write_text('id;valor\n0001;=1+1\n', encoding='utf-8')
        output = self.folder / 'output.xlsx'
        result = convert(source, output, 'csv_to_xlsx', ';', 0)
        workbook = load_workbook(output)
        self.assertEqual(workbook.active['A2'].value, '0001')
        self.assertEqual(workbook.active['B2'].data_type, 's')
        self.assertEqual(result['rows'], 1)
        workbook.close()

    def test_validation_reports_missing_and_duplicate(self):
        source = self.folder / 'input.csv'
        source.write_text('id;produto\n1;Caneta\n1;Caneta\n2;\n', encoding='utf-8')
        output = self.folder / 'issues.xlsx'
        result = convert(source, output, 'validate', ';', 0)
        self.assertEqual(result['issues'], 2)
        workbook = load_workbook(output)
        records = list(workbook['Ocorrências'].values)
        self.assertEqual(records[0], ('linha', 'coluna', 'problema'))
        self.assertEqual(records[1], (3, '*', 'Linha duplicada'))
        self.assertEqual(records[2], (4, 'produto', 'Valor vazio'))
        self.assertEqual(workbook['Resumo']['B4'].value, 2)
        workbook.close()

    def test_validation_without_issues(self):
        source = self.folder / 'input.csv'
        source.write_text('id;produto\n1;Caneta\n', encoding='utf-8')
        output = self.folder / 'issues.xlsx'
        result = convert(source, output, 'validate', ';', 0)
        self.assertEqual(result['issues'], 0)
        workbook = load_workbook(output)
        self.assertEqual(workbook['Ocorrências'].max_row, 1)
        self.assertEqual(workbook['Resumo']['B5'].value, 'Nenhuma ocorrência encontrada')
        workbook.close()

    def test_excel_selects_sheet_and_neutralizes_formula(self):
        source = self.folder / 'input.xlsx'
        workbook = Workbook()
        workbook.active.append(['unused'])
        sheet = workbook.create_sheet('Target')
        sheet.append(['id', 'value'])
        sheet.append(['001', '=1+1'])
        workbook.save(source)
        output = self.folder / 'output.csv'
        convert(source, output, 'xlsx_to_csv', ';', 1)
        self.assertIn("001;'=1+1", output.read_text(encoding='utf-8-sig'))
        with self.assertRaises(ValueError):
            convert(source, output, 'xlsx_to_csv', ';', 9)

    def test_formatting_does_not_extend_data(self):
        source = self.folder / 'formatted.xlsx'
        book = Workbook()
        ws = book.active
        ws.append(['id', 'produto'])
        ws['A3'] = '0001'
        ws['XFD1048576'].number_format = '0.00'
        book.save(source)
        from app.converter import read_table
        self.assertEqual(read_table(source, ';'), (['id', 'produto'], [['', ''], ['0001', '']]))
        ws['A50002'] = 'fora do limite'
        book.save(source)
        with self.assertRaisesRegex(ValueError, 'Limite'):
            read_table(source, ';')

    def test_pdf_preview_uses_saved_values_and_real_header(self):
        from app.converter import prepare
        source = self.folder / 'titles.xlsx'
        book = Workbook()
        book.active.append(['Instruções'])
        book.active.append(['Produto', 'Valor', 'Código'])
        book.active.append(['Flores', '=1+2', '001'])
        book.save(source)
        headers, rows, metrics = prepare(source, ';', 0, {'pdf': True})
        self.assertEqual(metrics['header_row'], 2)
        self.assertEqual(headers[0], 'Produto')
        self.assertEqual(rows, [['Flores', '', '001']])
        self.assertEqual(prepare(source, ';', 0, {'pdf': True, 'header': 1})[0][0], 'Instruções')

    def test_pdf_is_created(self):
        source = self.folder / 'input.xlsx'
        workbook = Workbook()
        workbook.active.append(['Produto', 'Valor'])
        workbook.active.append(['Caderno', '10.00'])
        workbook.save(source)
        output = self.folder / 'output.pdf'
        convert(source, output, 'xlsx_to_pdf', ';', 0)
        self.assertTrue(output.read_bytes().startswith(b'%PDF'))


if __name__ == '__main__':
    unittest.main()

