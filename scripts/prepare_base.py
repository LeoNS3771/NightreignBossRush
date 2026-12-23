"""
Prepara a base limpa (work/clean) a partir de um regulation.bin ORIGINAL do jogo.
Use depois de uma atualização do Nightreign:
    python scripts/prepare_base.py "C:\\caminho\\do\\jogo\\regulation.bin"
Depois rode build.bat de novo.
"""
import shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WITCHY = ROOT / "tools" / "witchy" / "WitchyBND.exe"


def main():
    if len(sys.argv) < 2:
        print("uso: prepare_base.py caminho\\regulation.bin")
        sys.exit(1)
    src = Path(sys.argv[1])
    tmp = ROOT / "work" / "base_tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    shutil.copy2(src, tmp / "regulation.bin")
    shutil.copy2(src, ROOT / "original" / "regulation.bin")
    subprocess.run([str(WITCHY), "--passive", str(tmp / "regulation.bin")], capture_output=True)
    unpacked = tmp / "regulation-bin"
    if not unpacked.exists():
        print("ERRO: não consegui desempacotar", src)
        sys.exit(1)
    params = sorted(unpacked.glob("*.param"))
    subprocess.run([str(WITCHY), "--passive"] + [str(p) for p in params], capture_output=True)
    need = ["PlayAreaCreateCommonParam", "SpEffectParam", "HeroStatusParam", "CharaInitParam"]
    missing = [n for n in need if not (unpacked / f"{n}.param.xml").exists()]
    if missing:
        print("ERRO: não consegui converter:", missing)
        sys.exit(1)
    clean = ROOT / "work" / "clean"
    if clean.exists():
        shutil.rmtree(clean)
    shutil.move(str(unpacked), str(clean))
    shutil.rmtree(tmp)
    print("Base pronta em", clean)
    # scripts de evento (somente leitura dos arquivos do jogo)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import bhd_extract
    ev = ROOT / "work" / "gamefiles"
    if ev.exists():
        shutil.rmtree(ev)
    bhd_extract.extract(src.parent, ev, ["/event/", "/map/mapstudio/m60_"])
    # textos do jogo (nomes em português) -> catalogo/
    import catalog
    catalog.extract_msgs(src.parent)
    catalog.generate()


if __name__ == "__main__":
    main()
