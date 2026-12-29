"""Evaluación DCMA de 14 puntos (lógica pura, sin MS Project)."""
from __future__ import annotations

CUMPLE, NO_CUMPLE, NO_EVALUABLE = "CUMPLE", "NO CUMPLE", "NO EVALUABLE"
_RIGIDAS = ("MSO", "MFO", "SNLT", "FNLT")
_MAX_ELEMENTOS = 30


def _ref(t: dict) -> str:
    return f"{t['id']}. {t['nombre']}"


def evaluar(
    tareas: list[dict],
    fecha_estado: str,
    cpl_dias: float | None = None,
    holgura_fin_dias: float | None = None,
    prueba_ruta_critica: dict | None = None,
) -> dict:
    """`tareas` es la salida de Proyecto.listar_tareas(). Fechas en AAAA-MM-DD.

    cpl_dias: días laborables desde la fecha de estado hasta el fin pronosticado.
    holgura_fin_dias: fin comprometido menos fin pronosticado, en días laborables.
    """
    activas = [t for t in tareas if t["activa"]]
    hojas = [t for t in activas if not t["resumen"]]
    trabajo = [t for t in hojas if not t["hito"]]
    incompletas = [t for t in hojas if t["avance_pct"] < 100]
    con_duracion = [t for t in incompletas if not t["hito"]]
    ids_incompletas = {t["id"] for t in incompletas}

    vinculos = [(p, t) for t in activas for p in t["predecesoras"]]
    # Los puntos 2 a 4 miran los vínculos que todavía condicionan trabajo pendiente.
    pendientes = [(p, t) for p, t in vinculos if t["id"] in ids_incompletas]
    con_sucesora = {p["id"] for p, _ in vinculos}

    puntos: list[dict] = []

    def agregar(n, nombre, resultado, valor, umbral, elementos=(), nota=""):
        elementos = list(elementos)
        puntos.append({
            "punto": n, "nombre": nombre, "resultado": resultado, "valor": valor,
            "umbral": umbral, "cantidad": len(elementos),
            "elementos": elementos[:_MAX_ELEMENTOS], "nota": nota,
        })

    def porcentaje(n, nombre, elementos, total, maximo, nota=""):
        umbral = f"<= {maximo} %"
        if not total:
            agregar(n, nombre, NO_EVALUABLE, None, umbral, nota="No hay elementos que evaluar.")
            return
        pct = 100 * len(elementos) / total
        agregar(n, nombre, CUMPLE if pct <= maximo else NO_CUMPLE,
                f"{pct:.1f} % ({len(elementos)} de {total})", umbral, elementos, nota)

    # 1. Lógica: se admite una tarea inicial sin predecesora y una final sin sucesora.
    sin_pred = [t for t in incompletas if not t["predecesoras"]]
    sin_suc = [t for t in incompletas if t["id"] not in con_sucesora]
    inicial = min(sin_pred, key=lambda t: (t["inicio"] or "", t["id"]), default=None)
    final = max(sin_suc, key=lambda t: (t["fin"] or "", t["id"]), default=None)
    abiertas = {t["id"] for t in sin_pred if t is not inicial} | {t["id"] for t in sin_suc if t is not final}
    porcentaje(1, "Lógica", [_ref(t) for t in incompletas if t["id"] in abiertas], len(incompletas), 5)

    adelantos = [f"{p['id']} -> {t['id']}" for p, t in pendientes if p["desfase_dias"] < 0]
    agregar(2, "Adelantos (leads)", NO_CUMPLE if adelantos else CUMPLE, len(adelantos), "0", adelantos)

    porcentaje(3, "Posposiciones (lags)",
               [f"{p['id']} -> {t['id']}" for p, t in pendientes if p["desfase_dias"] > 0],
               len(pendientes), 5)

    porcentaje(4, "Tipos de relación (no Fin-Comienzo)",
               [f"{p['id']} -> {t['id']} ({p['tipo']})" for p, t in pendientes if p["tipo"] != "FS"],
               len(pendientes), 10, "Equivale a exigir al menos 90 % de vínculos Fin-Comienzo.")

    porcentaje(5, "Restricciones rígidas",
               [f"{_ref(t)} [{t['restriccion']}]" for t in incompletas if t["restriccion"] in _RIGIDAS],
               len(incompletas), 5)

    porcentaje(6, "Holgura alta (> 44 días)",
               [_ref(t) for t in incompletas if t["holgura_total_dias"] > 44], len(incompletas), 5)

    negativas = [f"{_ref(t)} ({t['holgura_total_dias']} d)" for t in incompletas
                 if t["holgura_total_dias"] < 0]
    agregar(7, "Holgura negativa", NO_CUMPLE if negativas else CUMPLE, len(negativas), "0", negativas)

    def duracion(t):
        base = t["duracion_linea_base_dias"]
        return t["duracion_dias"] if base is None else base

    porcentaje(8, "Duración alta (> 44 días)",
               [_ref(t) for t in con_duracion if duracion(t) > 44], len(con_duracion), 5)

    invalidas = []
    for t in hojas:
        motivos = []
        if t["inicio_real"] and t["inicio_real"] > fecha_estado:
            motivos.append("inicio real en el futuro")
        if t["fin_real"] and t["fin_real"] > fecha_estado:
            motivos.append("fin real en el futuro")
        if t["avance_pct"] < 100:
            if not t["inicio_real"] and t["inicio"] and t["inicio"] < fecha_estado:
                motivos.append("inicio pronosticado ya pasado")
            if t["fin"] and t["fin"] < fecha_estado:
                motivos.append("fin pronosticado ya pasado")
        if motivos:
            invalidas.append(f"{_ref(t)}: {', '.join(motivos)}")
    agregar(9, "Fechas inválidas", NO_CUMPLE if invalidas else CUMPLE, len(invalidas), "0", invalidas)

    porcentaje(10, "Recursos (tareas sin recurso)",
               [_ref(t) for t in con_duracion if not t["recursos"]], len(con_duracion), 0,
               "DCMA no fija umbral; aquí se exige que toda tarea tenga recurso.")

    hay_base = any(t["fin_linea_base"] for t in trabajo)
    debidas = [t for t in trabajo if t["fin_linea_base"] and t["fin_linea_base"] <= fecha_estado]
    if not hay_base:
        sin_base = "El proyecto no tiene línea base."
        agregar(11, "Tareas incumplidas", NO_EVALUABLE, None, "<= 5 %", nota=sin_base)
    else:
        porcentaje(11, "Tareas incumplidas",
                   [f"{_ref(t)} (base {t['fin_linea_base']})" for t in debidas
                    if (t["fin_real"] or t["fin"] or "") > t["fin_linea_base"]],
                   len(debidas), 5)

    nombre12 = "Prueba de ruta crítica"
    if prueba_ruta_critica and "desplazamiento_dias" in prueba_ruta_critica:
        d = prueba_ruta_critica["desplazamiento_dias"]
        agregar(12, nombre12, CUMPLE if d >= 594 else NO_CUMPLE,
                f"el fin se movió {d:g} días al añadir 600", "el fin se mueve ~600 días",
                nota=f"Tarea usada: {prueba_ruta_critica['tarea']}")
    else:
        motivo = (prueba_ruta_critica or {}).get("motivo", "No se ejecutó (requiere autorización).")
        agregar(12, nombre12, NO_EVALUABLE, None, "el fin se mueve ~600 días", nota=motivo)

    if cpl_dias and cpl_dias > 0 and holgura_fin_dias is not None:
        cpli = (cpl_dias + holgura_fin_dias) / cpl_dias
        agregar(13, "CPLI (índice de longitud de ruta crítica)",
                CUMPLE if cpli >= 0.95 else NO_CUMPLE, round(cpli, 2), ">= 0.95")
    else:
        agregar(13, "CPLI (índice de longitud de ruta crítica)", NO_EVALUABLE, None, ">= 0.95",
                nota="Falta una fecha de fin comprometida (o línea base) o el proyecto ya terminó.")

    previstas = len(debidas) + sum(1 for t in trabajo if not t["fin_linea_base"])
    if hay_base and debidas:
        completadas = sum(1 for t in trabajo if t["avance_pct"] >= 100)
        bei = completadas / previstas
        agregar(14, "BEI (índice de ejecución de línea base)",
                CUMPLE if bei >= 0.95 else NO_CUMPLE, round(bei, 2), ">= 0.95")
    else:
        agregar(14, "BEI (índice de ejecución de línea base)", NO_EVALUABLE, None, ">= 0.95",
                nota="Sin línea base o sin tareas que debieran haber terminado a la fecha.")

    cuenta = {r: sum(1 for p in puntos if p["resultado"] == r)
              for r in (CUMPLE, NO_CUMPLE, NO_EVALUABLE)}
    return {"fecha_estado": fecha_estado, "resumen": cuenta, "puntos": puntos}
