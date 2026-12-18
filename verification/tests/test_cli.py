import io, json, os, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

from verification.cli import main
from verification.datasets import DATASETS
from verification.manifiesto import sha256_archivo
from verification.model import ResultadoRecompute


def _manifiesto(ruta):
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)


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

    def test_offline_de_objeto_usa_los_chequeos(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--offline", "--dataset", "grafo"]), 0)
        self.assertIn("grafo:", buf.getvalue())
        self.assertNotIn("chequeos de objeto pendientes", buf.getvalue())

    def test_offline_sin_manifiesto_es_no_ejecutado(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("verification.cli.MANIFIESTOS_DIR", d):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(main(["--offline", "--dataset", "grafo"]), 0)
        self.assertIn("no ejecutado", buf.getvalue())

    def test_offline_manifiesto_desactualizado_es_falla(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "grafo.json"), "w", encoding="utf-8") as archivo:
                json.dump(
                    {
                        "dataset": "www/datos/grafo.json",
                        "sha256_dato": "0" * 64,
                        "resumen": {"estados": {}},
                        "motivos": {},
                    },
                    archivo,
                )
            with mock.patch("verification.cli.MANIFIESTOS_DIR", d):
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(main(["--offline", "--dataset", "grafo"]), 1)

    def test_write_manifest_de_objeto_guarda_hash_y_checks(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("verification.cli.MANIFIESTOS_DIR", d):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--dataset", "grafo", "--write-manifest"]), 0)
            manifiesto = _manifiesto(os.path.join(d, "grafo.json"))
        self.assertEqual(manifiesto["dataset"], "www/datos/grafo.json")
        self.assertEqual(manifiesto["sha256_dato"], sha256_archivo("www/datos/grafo.json"))
        self.assertTrue(manifiesto["checks"])
        self.assertTrue(
            all(check["resultado"] == "ok" for check in manifiesto["checks"])
        )

    def test_write_manifest_requiere_dataset(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--write-manifest"]), 2)

    def test_write_manifest_solo_para_objetos(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--dataset", "ande", "--write-manifest"]), 2)

    def test_reclamos_con_local_sources_incluye_el_recuento(self):
        resultado = ResultadoRecompute("N3-recuento-reclamos", {"total"}, [])
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("verification.cli.MANIFIESTOS_DIR", d), \
                mock.patch(
                    "verification.cli.verificar_reclamos", return_value=resultado
                ) as recuento:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(
                        [
                            "--dataset",
                            "reclamos",
                            "--local-sources",
                            "X",
                            "--write-manifest",
                        ]
                    ),
                    0,
                )
            manifiesto = _manifiesto(os.path.join(d, "reclamos.json"))
        recuento.assert_called_once()
        self.assertIn(
            "N3-recuento-reclamos", [check["id"] for check in manifiesto["checks"]]
        )

    def test_reclamos_con_discrepancias_sale_1(self):
        resultado = ResultadoRecompute(
            "N3-recuento-reclamos",
            set(),
            [{"campo": "total", "publicado": 1, "recalculado": 2}],
        )
        with mock.patch("verification.cli.verificar_reclamos", return_value=resultado):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(
                        [
                            "--offline",
                            "--dataset",
                            "reclamos",
                            "--local-sources",
                            "X",
                        ]
                    ),
                    1,
                )

    def test_write_manifest_no_escribe_si_hay_fallas(self):
        resultado = ResultadoRecompute(
            "N3-recuento-reclamos",
            set(),
            [{"campo": "total", "publicado": 1, "recalculado": 2}],
        )
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("verification.cli.MANIFIESTOS_DIR", d), \
                mock.patch("verification.cli.verificar_reclamos", return_value=resultado):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(
                        [
                            "--dataset",
                            "reclamos",
                            "--local-sources",
                            "X",
                            "--write-manifest",
                        ]
                    ),
                    1,
                )
            self.assertFalse(os.path.exists(os.path.join(d, "reclamos.json")))
