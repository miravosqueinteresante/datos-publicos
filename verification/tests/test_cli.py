import io, unittest
from contextlib import redirect_stdout
from verification.cli import main
from verification.datasets import DATASETS

class TestCLI(unittest.TestCase):
    def test_registro_de_ocho_datasets(self):
        self.assertEqual(sorted(DATASETS), sorted([
            "ande", "ande-mvp", "itaipu", "yacyreta",
            "reclamos", "arbolado", "emergencia", "grafo"]))

    def test_offline_sobre_el_repo_no_falla(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--offline"]), 0)
        self.assertIn("ande", buf.getvalue())

    def test_dataset_desconocido_sale_2(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--offline", "--dataset", "inexistente"]), 2)
