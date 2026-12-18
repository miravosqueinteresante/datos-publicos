import os, sys
_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _root not in sys.path:
    sys.path.insert(0, _root)
from connectors.yacyreta import connector
from connectors.yacyreta.curados import CURADOS
from verification.fuentes import evidencia_url
from verification.pipeline import verificar_y_publicar
OUT = os.path.join("www", "datos", "yacyreta-indicadores.json")
def main():
    print("Yacyretá connector: descubriendo anuales y meses EBY...")
    try:
        annuals = connector.extract_annuals()
        print(f"  {len(annuals)} anuales EBY parseados")
    except Exception as e:
        print(f"  EBY annual fetch fallo: {e}")
        annuals = []
    try:
        months = connector.extract_months()
        print(f"  {len(months)} meses EBY parseados")
    except Exception as e:
        print(f"  EBY fetch fallo: {e}, usando curados")
        months = []
    recs = []
    if months or annuals:
        norm = connector.normalize(months, annuals)
        recs = connector.build(norm)
    recs += CURADOS
    urls = sorted({r["url"] for r in recs if r.get("url")})
    manifiesto = verificar_y_publicar(
        "yacyreta", recs, OUT, fuentes=[evidencia_url(u) for u in urls]
    )
    print(f"Yacyretá connector: {len(recs)} indicadores -> {OUT}")
    for check in manifiesto["checks"]:
        print(f"  {check['id']}: {check['resultado']}")
    print(f"  estados: {manifiesto['resumen']['estados']}")
if __name__ == "__main__":
    main()
