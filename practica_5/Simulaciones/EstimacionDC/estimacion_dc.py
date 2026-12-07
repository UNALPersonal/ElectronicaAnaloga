"""Estimacion del punto de operacion DC de los montajes de la Practica 5.

Corre un analisis .op en LTspice (modelo 2N3904_LAB, Bf = 212.58) para cada
montaje con los valores de componentes efectivamente empleados, y repite el
analisis en todas las combinaciones extremas de tolerancia de las resistencias.
Los resultados alimentan la Tabla "tab:dc_montaje" de main.tex.

Uso:
    python estimacion_dc.py

Genera en esta carpeta:
    <MONTAJE>_nominal.net   netlist con los valores nominales de cada montaje
    resultados_dc.txt       valor nominal, minimo y maximo de cada magnitud

Las corridas de las esquinas de tolerancia se hacen en una carpeta temporal.
Si LTspice no esta en la ruta por defecto, definir la variable de entorno
LTSPICE_EXE con la ruta completa a LTspice.exe.
"""

import itertools
import os
import re
import subprocess
import tempfile

LTSPICE = os.environ.get(
    "LTSPICE_EXE",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "ADI", "LTspice", "LTspice.exe"),
)
AQUI = os.path.dirname(os.path.abspath(__file__))


def paralelo(a, b):
    return a * b / (a + b)


# Cada resistencia: lista de (valor nominal en ohm, tolerancia relativa).
# Si la lista tiene dos elementos, la resistencia es el paralelo de ambas.
# Tolerancia 0 = valor fijo (por ejemplo, un valor medido).
MONTAJES = {
    # Emisor comun: RB1 = 10k (1%) || 47k (5%), RB2 = 33k (5%), RC ajustada a 20 ohm.
    "EC": dict(vcc=9.0, con_rc=True, R=dict(
        RB1=[(10e3, 0.01), (47e3, 0.05)], RB2=[(33e3, 0.05)],
        RC=[(20, 0.01)], RE=[(100, 0.01)])),
    "ECD": dict(vcc=12.0, con_rc=True, R=dict(
        RB1=[(47e3, 0.01)], RB2=[(6.8e3, 0.01)],
        RC=[(3.3e3, 0.01)], RE=[(470, 0.01)])),
    # Colector comun: RE montada de 3.2 kohm.
    "CC": dict(vcc=12.0, con_rc=False, R=dict(
        RB1=[(47e3, 0.01)], RB2=[(68e3, 0.01)], RE=[(3.2e3, 0.0)])),
}

# Cascada montada: etapa EC (Q1) = montaje EC individual alimentado a 9 V y
# etapa CC (Q2) = montaje CC individual alimentado a 12 V (fuente dual).
# C2 aisla ambas etapas en DC, por lo que cada una conserva su punto de operacion.
MONTAJES["CASC_Q1"] = dict(MONTAJES["EC"])
MONTAJES["CASC_Q2"] = dict(MONTAJES["CC"])


def netlist(nombre, r, vcc, con_rc):
    lineas = [
        f"* Punto de operacion DC estimado - montaje {nombre}",
        f"V1 vcc 0 {vcc}",
        f"RB1 vcc b {r['RB1']:.6g}",
        f"RB2 b 0 {r['RB2']:.6g}",
        f"RE e 0 {r['RE']:.6g}",
    ]
    if con_rc:
        lineas += [f"RC vcc c {r['RC']:.6g}", "Q1 c b e 0 2N3904_LAB"]
    else:
        lineas += ["Q1 vcc b e 0 2N3904_LAB"]
    lineas += [
        ".model 2N3904_LAB ako:2N3904 Bf=212.58",
        ".lib standard.bjt",
        ".op",
        ".end",
    ]
    return "\n".join(lineas) + "\n"


def correr_op(ruta_net, vcc, con_rc):
    subprocess.run([LTSPICE, "-b", "-ascii", ruta_net], check=True)
    raw = open(os.path.splitext(ruta_net)[0] + ".raw", encoding="latin-1").read()
    nombres = re.findall(r"^\t\d+\t(\S+)\t", raw, re.M)
    valores = [float(x) for x in re.findall(r"[-+]?\d\.\d+e[-+]\d+", raw.split("Values:")[1])]
    v = dict(zip(nombres, valores))
    vc = v["V(c)"] if con_rc else vcc
    return dict(VB=v["V(b)"], VE=v["V(e)"], VC=vc, VCE=vc - v["V(e)"],
                IC_mA=v["Ic(Q1)"] * 1e3, IB_uA=v["Ib(Q1)"] * 1e6)


def resistencias(espec, signos):
    """Valores de resistencia para un vector de signos (-1, 0, +1) por elemento."""
    it = iter(signos)
    r = {}
    for clave, partes in espec.items():
        vals = [val * (1 + next(it) * tol) for val, tol in partes]
        r[clave] = vals[0] if len(vals) == 1 else paralelo(*vals)
    return r


def main():
    salida = []
    with tempfile.TemporaryDirectory() as tmp:
        for nombre, m in MONTAJES.items():
            elementos = [tol for partes in m["R"].values() for _, tol in partes]
            n = len(elementos)

            r_nom = resistencias(m["R"], [0] * n)
            texto_nom = netlist(nombre, r_nom, m["vcc"], m["con_rc"])
            with open(os.path.join(AQUI, f"{nombre}_nominal.net"), "w", encoding="ascii") as f:
                f.write(texto_nom)
            ruta = os.path.join(tmp, f"{nombre}_nom.net")
            with open(ruta, "w", encoding="ascii") as f:
                f.write(texto_nom)
            nom = correr_op(ruta, m["vcc"], m["con_rc"])

            variables = [i for i, tol in enumerate(elementos) if tol > 0]
            esquinas = []
            for k, combinacion in enumerate(itertools.product([-1, 1], repeat=len(variables))):
                signos = [0] * n
                for i, s in zip(variables, combinacion):
                    signos[i] = s
                ruta = os.path.join(tmp, f"{nombre}_esq{k}.net")
                with open(ruta, "w", encoding="ascii") as f:
                    f.write(netlist(nombre, resistencias(m["R"], signos), m["vcc"], m["con_rc"]))
                esquinas.append(correr_op(ruta, m["vcc"], m["con_rc"]))

            salida.append(f"== {nombre}  (RB1 = {r_nom['RB1']:.1f} ohm, "
                          f"{len(esquinas)} combinaciones de tolerancia)")
            for q in nom:
                lo = min(e[q] for e in esquinas)
                hi = max(e[q] for e in esquinas)
                dev = max(nom[q] - lo, hi - nom[q])
                salida.append(f"  {q:6s} nominal = {nom[q]:9.4f}   min = {lo:9.4f}   "
                              f"max = {hi:9.4f}   +/- {dev:.4f}")

    texto = "\n".join(salida) + "\n"
    print(texto)
    with open(os.path.join(AQUI, "resultados_dc.txt"), "w", encoding="ascii") as f:
        f.write(texto)


if __name__ == "__main__":
    main()
