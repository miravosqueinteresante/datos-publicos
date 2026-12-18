import io, json, os, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

from verification.cli import main
from verification.datasets import DATASETS, DatasetSpec
from verification.manifiesto import sha256_json
from verification.model import ResultadoRecompute


def _manifiesto(ruta):
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)


def _registro_itaipu(indicador, valor):
    """Registro sintético de Itaipú que pasa N1 (schema completo del maestro)."""
    return {
        "id": f"itaipu-{indicador}-2020",
        "entidad": "Itaipú",
        "indicador": indicador,
        "valor": valor,
        "unidad": "GWh",
        "fecha_inicio": "2020-01-01",
        "fecha_fin": "2020-12-31",
        "fuente": "ONS",
        "url": "https://example.test/ons.csv",
        "fecha_extraccion": "2020-12-31",
        "metodo_extraccion": "csv",
        "estado_verificacion": "verificado",
    }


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
        with open("www/datos/grafo.json", encoding="utf-8") as archivo:
            self.assertEqual(manifiesto["sha256_dato"], sha256_json(json.load(archivo)))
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

    def test_en_linea_itaipu_descarga_csv_y_ejecuta_n3(self):
        with open(
            "verification/fixtures/itaipu_ons.csv", encoding="utf-8"
        ) as archivo:
            csv_text = archivo.read()
        registros = [
            _registro_itaipu("generacion_total", 2.0),
            _registro_itaipu("generacion_sector_60hz", 1.2),
            _registro_itaipu("generacion_sector_50hz", 0.8),
            _registro_itaipu("suministro_brasil", 1.4),
            _registro_itaipu("suministro_paraguay", 0.6),
        ]
        buf = io.StringIO()
        with mock.patch(
            "verification.cli.cargar", return_value=(DATASETS["itaipu"], registros)
        ), mock.patch(
            "verification.cli.descargar_csv", return_value=csv_text
        ) as descarga, redirect_stdout(buf):
            self.assertEqual(main(["--dataset", "itaipu"]), 0)
        descarga.assert_called_once()
        self.assertIn("itaipu: ok", buf.getvalue())

    def test_en_linea_itaipu_sin_red_es_no_ejecutado(self):
        buf = io.StringIO()
        with mock.patch(
            "verification.cli.descargar_csv", side_effect=OSError("sin red")
        ), redirect_stdout(buf):
            self.assertEqual(main(["--dataset", "itaipu"]), 0)
        self.assertIn("no ejecutado", buf.getvalue())
        self.assertIn("sin red", buf.getvalue())

    def test_en_linea_con_falla_bloqueante_sale_1(self):
        registros = [{"id": "repetido"}, {"id": "repetido"}]
        with mock.patch(
            "verification.cli.cargar",
            return_value=(DATASETS["ande-mvp"], registros),
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--dataset", "ande-mvp"]), 1)

    def test_offline_no_descarga_ni_ejecuta_n3(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("verification.cli.MANIFIESTOS_DIR", d), \
                mock.patch("verification.cli.descargar_csv") as descarga, \
                mock.patch("verification.cli.verificar_reclamos") as recuento, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--offline", "--dataset", "itaipu"]), 0)
        descarga.assert_not_called()
        recuento.assert_not_called()

    def test_offline_ejecuta_invariantes_en_registros(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("verification.cli.MANIFIESTOS_DIR", d), \
                mock.patch("verification.cli.invariantes", return_value=[]) as inv, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--offline", "--dataset", "itaipu"]), 0)
        inv.assert_called_once()

    def test_offline_detecta_json_de_registros_modificado(self):
        with tempfile.TemporaryDirectory() as d:
            datos = os.path.join(d, "itaipu.json")
            with open(datos, "w", encoding="utf-8") as archivo:
                json.dump([], archivo)
            base = os.path.join(d, "verificacion")
            os.makedirs(base)
            manifiesto = {
                "dataset": datos,
                "sha256_dato": sha256_json([]),
                "resumen": {"registros": 0, "estados": {}},
                "motivos": {},
            }
            with open(
                os.path.join(base, "itaipu.json"), "w", encoding="utf-8"
            ) as archivo:
                json.dump(manifiesto, archivo)
            spec = DatasetSpec("itaipu", datos, "registros")
            with open(datos, "w", encoding="utf-8") as archivo:
                json.dump([{"id": "x", "valor": 1}], archivo)
            with mock.patch("verification.cli.cargar", return_value=(spec, [])), \
                    mock.patch("verification.cli.MANIFIESTOS_DIR", base), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--offline", "--dataset", "itaipu"]), 1)

    def test_offline_registros_sin_manifiesto_no_bloquea(self):
        buf = io.StringIO()
        with tempfile.TemporaryDirectory() as d, \
                mock.patch("verification.cli.MANIFIESTOS_DIR", d):
            with redirect_stdout(buf):
                self.assertEqual(main(["--offline", "--dataset", "itaipu"]), 0)
        self.assertIn("no ejecutado", buf.getvalue())

    def test_en_linea_reclamos_sin_fuentes_locales_es_no_ejecutado(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["--dataset", "reclamos"]), 0)
        self.assertIn("no ejecutado", buf.getvalue())
