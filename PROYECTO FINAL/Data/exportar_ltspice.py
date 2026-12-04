"""Convierte las exportaciones de LTspice (File > Export data as text) en
archivos .dat de columnas simples que pgfplots puede leer en main.tex.

Entradas (en esta carpeta):
  Amplificador2_2.txt  -> .tran con .step param a (time, V(vout))
  Amplificador2_3.txt  -> .ac (Freq., V(vout) en formato (dB, grados))

Salidas:
  tran_<a>.dat  columnas: t_ms  vout_mV   (una por cada paso de a)
  ac_vout.dat   columnas: f_Hz  mag_dB  fase_deg (fase desenvuelta, sin saltos de 360)

Uso:  python exportar_ltspice.py
"""
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def leer_pasos(nombre):
    pasos, actual = {}, None
    for linea in (AQUI / nombre).read_text(encoding="latin-1").splitlines():
        if linea.startswith("Step Information"):
            actual = re.search(r"A=(\S+)", linea).group(1)
            pasos[actual] = []
        elif actual is not None and "\t" in linea:
            pasos[actual].append(linea.split("\t"))
    return pasos


def exportar_tran():
    for paso, filas in leer_pasos("Amplificador2_2.txt").items():
        with open(AQUI / f"tran_{paso}.dat", "w", encoding="ascii") as f:
            f.write("t_ms vout_mV\n")
            for t, v in filas:
                f.write(f"{float(t) * 1e3:.6f} {float(v) * 1e3:.5f}\n")


def exportar_ac():
    # Todos los pasos dan la misma respuesta AC (AC 1 no depende de a): se usa el primero.
    filas = next(iter(leer_pasos("Amplificador2_3.txt").values()))
    patron = re.compile(r"\(([-+\d.eE]+)dB,([-+\d.eE]+)")
    with open(AQUI / "ac_vout.dat", "w", encoding="ascii") as f:
        f.write("f_Hz mag_dB fase_deg\n")
        for frec, valor in filas:
            db, fase = (float(x) for x in patron.match(valor).groups())
            if fase > 0:  # la fase cruza -180 grados cerca de 4 kHz
                fase -= 360.0
            f.write(f"{float(frec):.6e} {db:.5f} {fase:.4f}\n")


if __name__ == "__main__":
    exportar_tran()
    exportar_ac()
    print("Archivos .dat generados en", AQUI)
