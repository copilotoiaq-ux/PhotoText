import unittest
from decimal import Decimal

from number_sum import FORMAT_ES, FORMAT_US, detect_format, extract_numbers, format_number, total


def values(text, fmt="auto"):
    return [n.value for n in extract_numbers(text, fmt)[1]]


class ExtractNumbersTest(unittest.TestCase):
    def test_formato_es(self):
        self.assertEqual(values("Total 1.234,56 y 10"), [Decimal("1234.56"), Decimal("10")])

    def test_formato_us(self):
        self.assertEqual(values("Amount 1,234.56 tax 150.00"), [Decimal("1234.56"), Decimal("150.00")])

    def test_detecta_formato(self):
        self.assertEqual(detect_format("12,50 y 3,75"), FORMAT_ES)
        self.assertEqual(detect_format("12.50 and 3.75"), FORMAT_US)
        self.assertEqual(detect_format("sin pistas 100"), FORMAT_ES)  # empate: ES

    def test_formato_forzado(self):
        self.assertEqual(values("1.500", FORMAT_ES), [Decimal("1500")])
        self.assertEqual(values("1.500", FORMAT_US), [Decimal("1.500")])

    def test_ignora_fechas_horas_y_codigos(self):
        texto = "Fecha 14/08/2026 12:40\nFactura 001-002-000123456\nRUC 0000000000001"
        self.assertEqual(values(texto), [])

    def test_ignora_numeros_pegados_a_letras(self):
        self.assertEqual(values("Codigo F401 y A4"), [])

    def test_negativos_y_cero_decimal(self):
        self.assertEqual(values("Descuento -84,56 precio 0,50"), [Decimal("-84.56"), Decimal("0.50")])

    def test_corrige_letra_o_del_ocr(self):
        self.assertEqual(values("1.522,oo y o,50"), [Decimal("1522.00"), Decimal("0.50")])

    def test_linea_de_cada_numero(self):
        _, nums = extract_numbers("a 1\nb\nc 2")
        self.assertEqual([n.line for n in nums], [1, 3])


class TotalTest(unittest.TestCase):
    def test_total_y_formato(self):
        _, nums = extract_numbers("12.500,00\n1.522,00\n450,00")
        self.assertEqual(format_number(total(nums), FORMAT_ES, 2), "14.472,00")
        self.assertEqual(format_number(total(nums), FORMAT_US, 2), "14,472.00")

    def test_total_vacio(self):
        self.assertEqual(total([]), Decimal(0))


if __name__ == "__main__":
    unittest.main()
