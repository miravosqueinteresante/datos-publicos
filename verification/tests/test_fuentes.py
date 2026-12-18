import os, tempfile, unittest
from verification.fuentes import evidencia_url, evidencia_contenido, evidencia_local

SHA_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

class TestFuentes(unittest.TestCase):
    def test_url_ok(self):
        e = evidencia_url("https://x/y", fetcher=lambda u: b"abc")
        self.assertEqual(e["http"], 200)
        self.assertEqual(e["sha256"], SHA_ABC)
        self.assertEqual(e["bytes"], 3)

    def test_url_error_no_lanza(self):
        def roto(u): raise TimeoutError("timeout")
        e = evidencia_url("https://x/y", fetcher=roto)
        self.assertIn("TimeoutError", e["error"])
        self.assertNotIn("sha256", e)

    def test_contenido(self):
        self.assertEqual(evidencia_contenido("https://x/y", b"abc")["sha256"], SHA_ABC)

    def test_local(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "f.pdf")
            with open(p, "wb") as f:
                f.write(b"abc")
            e = evidencia_local(p)
            self.assertEqual(e["archivo"], "f.pdf")
            self.assertEqual(e["sha256"], SHA_ABC)

    def test_local_error_no_filtra_ruta(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "no-existe.pdf")
            e = evidencia_local(p)
            self.assertIn("FileNotFoundError", e["error"])
            self.assertNotIn(os.path.basename(d), e["error"])
            self.assertEqual(e["archivo"], "no-existe.pdf")
            self.assertNotIn("sha256", e)
