"""Lógica pura (sin MS Project): validación de cronogramas nuevos y revisión de calidad.

La revisión se inspira en la evaluación DCMA de 14 puntos, con umbrales ajustables.
"""
from __future__ import annotations

from datetime import date

TIPOS_VINCULO = ("FS", "SS", "FF", "SF")


def validar_tareas(tareas: list[dict]) -> list[str]:
    """Valida la definición de un cronograma antes de escribirlo en Project."""
    errores: list[str] = []
    n = len(tareas)
    if n == 0:
        return ["La lista de tareas está vacía."]

    niveles = []
    for i, t in enumerate(tareas, 1):
        if not str(t.get("nombre", "")).strip():
            errores.append(f"Tarea {i}: falta el nombre.")
        nivel = t.get("nivel", 1)
        anterior = niveles[-1] if niveles else 0
        if not isinstance(nivel, int) or nivel < 1 or nivel > anterior + 1:
            errores.append(f"Tarea {i}: nivel {nivel!r} inválido (máximo permitido: {anterior + 1}).")
            nivel = anterior + 1
        niveles.append(nivel)

    es_resumen = [i + 1 < n and niveles[i + 1] > niveles[i] for i in range(n)]

    grafo: dict[int, list[int]] = {i: [] for i in range(1, n + 1)}
    for i, t in enumerate(tareas, 1):
        duracion = t.get("duracion_dias")
        if es_resumen[i - 1]:
            if duracion is not None:
                errores.append(f"Tarea {i}: es de resumen, no lleva duración.")
        elif not t.get("hito") and (duracion is None or duracion < 0):
            errores.append(f"Tarea {i}: falta 'duracion_dias' (o márquela como hito).")

        for p in t.get("predecesoras") or []:
            ref = p.get("tarea")
            tipo = p.get("tipo", "FS")
            if not isinstance(ref, int) or not 1 <= ref <= n or ref == i:
                errores.append(f"Tarea {i}: predecesora {ref!r} no existe o es ella misma.")
                continue
            if tipo not in TIPOS_VINCULO:
                errores.append(f"Tarea {i}: tipo de vínculo {tipo!r} inválido ({', '.join(TIPOS_VINCULO)}).")
            if es_resumen[i - 1] or es_resumen[ref - 1]:
                errores.append(f"Tarea {i}: no vincule tareas de resumen (vínculo {ref} -> {i}).")
            grafo[ref].append(i)

    ciclo = _buscar_ciclo(grafo)
    if ciclo:
        errores.append("Hay un ciclo de dependencias: " + " -> ".join(map(str, ciclo)))
    return errores


def _buscar_ciclo(grafo: dict[int, list[int]]) -> list[int] | None:
    estado: dict[int, int] = {}
    for inicio in grafo:
        if estado.get(inicio):
            continue
        estado[inicio] = 1
        pila = [(inicio, iter(grafo[inicio]))]
        while pila:
            nodo, hijos = pila[-1]
            hijo = next(hijos, None)
            if hijo is None:
                estado[nodo] = 2
                pila.pop()
            elif estado.get(hijo) == 1:
                camino = [n for n, _ in pila]
                return camino[camino.index(hijo):] + [hijo]
            elif not estado.get(hijo):
                estado[hijo] = 1
                pila.append((hijo, iter(grafo[hijo])))
    return None


def revisar(
    tareas: list[dict],
    fecha_estado: str | None = None,
    dias_duracion_larga: float = 44,
    dias_holgura_alta: float = 44,
) -> dict:
    """Revisa un cronograma ya leído. `tareas` es la salida de Proyecto.listar_tareas()."""
    hoy = fecha_estado or date.today().isoformat()
    activas = [t for t in tareas if t.get("activa", True)]
    hojas = [t for t in activas if not t["resumen"]]
    pendientes = [t for t in hojas if t["avance_pct"] < 100]

    sucesoras: dict[int, int] = {}
    vinculos = []
    for t in activas:
        for p in t["predecesoras"]:
            sucesoras[p["id"]] = sucesoras.get(p["id"], 0) + 1
            vinculos.append((p, t))

    hallazgos: list[dict] = []

    def agregar(control: str, severidad: str, elementos: list, recomendacion: str) -> None:
        if elementos:
            hallazgos.append({
                "control": control,
                "severidad": severidad,
                "cantidad": len(elementos),
                "elementos": elementos,
                "recomendacion": recomendacion,
            })

    def ref(t: dict) -> str:
        return f"{t['id']}. {t['nombre']}"

    sin_pred = [t for t in pendientes if not t["predecesoras"]]
    sin_suc = [t for t in pendientes if not sucesoras.get(t["id"])]
    # Se admite una tarea de inicio y una de cierre sin vínculo.
    agregar("Tareas sin predecesora", "alta", [ref(t) for t in sin_pred] if len(sin_pred) > 1 else [],
            "Vincule cada tarea a lo que la habilita; solo el inicio del proyecto queda libre.")
    agregar("Tareas sin sucesora", "alta", [ref(t) for t in sin_suc] if len(sin_suc) > 1 else [],
            "Toda tarea debe alimentar otra o el hito de fin.")
    agregar("Adelantos (desfase negativo)", "media",
            [f"{p['id']} -> {t['id']}" for p, t in vinculos if p["desfase_dias"] < 0],
            "Reemplace el adelanto dividiendo la tarea predecesora.")
    agregar("Posposiciones (desfase positivo)", "baja",
            [f"{p['id']} -> {t['id']}" for p, t in vinculos if p["desfase_dias"] > 0],
            "Represente la espera como una tarea explícita cuando sea posible.")

    no_fs = [f"{p['id']} -> {t['id']} ({p['tipo']})" for p, t in vinculos if p["tipo"] != "FS"]
    if vinculos and len(no_fs) / len(vinculos) > 0.10:
        agregar("Más del 10 % de vínculos no son Fin-Comienzo", "media", no_fs,
                "Prefiera Fin-Comienzo salvo que el solape sea real.")

    agregar("Vínculos en tareas de resumen", "media",
            [ref(t) for t in activas if t["resumen"] and (t["predecesoras"] or sucesoras.get(t["id"]))],
            "Vincule las subtareas, no los resúmenes.")
    agregar("Restricciones rígidas de fecha", "media",
            [f"{ref(t)} [{t['restriccion']}]" for t in pendientes
             if t["restriccion"] in ("MSO", "MFO", "SNLT", "FNLT")],
            "Use fecha límite (deadline) en lugar de fijar fechas.")
    agregar("Holgura negativa", "alta",
            [f"{ref(t)} ({t['holgura_total_dias']} d)" for t in pendientes if t["holgura_total_dias"] < 0],
            "El plan no cumple una fecha comprometida: comprima, solape o renegocie.")
    agregar("Holgura excesiva", "baja",
            [ref(t) for t in pendientes if t["holgura_total_dias"] > dias_holgura_alta],
            "Suele indicar sucesoras faltantes.")
    agregar("Duración muy larga", "media",
            [ref(t) for t in pendientes if t["duracion_dias"] > dias_duracion_larga],
            "Descomponga en paquetes de trabajo controlables.")
    agregar("Programación manual", "alta", [ref(t) for t in hojas if t["manual"]],
            "Cambie a programación automática para que las dependencias muevan las fechas.")
    agregar("Tareas sin recursos", "media",
            [ref(t) for t in pendientes if not t["hito"] and not t["recursos"]],
            "Asigne responsable o recurso.")
    agregar("Tareas atrasadas", "alta",
            [f"{ref(t)} (fin {t['fin']})" for t in pendientes if t["fin"] and t["fin"] < hoy],
            "Actualice el avance y reprograme el trabajo restante.")
    agregar("Fechas límite incumplidas", "alta",
            [f"{ref(t)} (límite {t['fecha_limite']})" for t in pendientes
             if t["fecha_limite"] and t["fin"] and t["fin"] > t["fecha_limite"]],
            "Revise la secuencia o los recursos de la cadena que llega a esta tarea.")
    agregar("Avance registrado en el futuro", "media",
            [ref(t) for t in hojas if t["avance_pct"] > 0 and t["inicio"] and t["inicio"] > hoy],
            "Corrija el avance o la fecha de estado.")
    agregar("Desviación frente a la línea base", "alta",
            [f"{ref(t)} (base {t['fin_linea_base']}, actual {t['fin']})" for t in hojas
             if t["fin_linea_base"] and t["fin"] and t["fin"] > t["fin_linea_base"]],
            "Explique la desviación y defina recuperación.")

    if hojas and not any(t["fin_linea_base"] for t in hojas):
        agregar("Sin línea base", "media", ["Proyecto completo"],
                "Guarde una línea base cuando el plan esté aprobado.")

    orden = {"alta": 0, "media": 1, "baja": 2}
    hallazgos.sort(key=lambda h: orden[h["severidad"]])
    return {
        "fecha_estado": hoy,
        "total_tareas": len(activas),
        "tareas_no_resumen": len(hojas),
        "vinculos": len(vinculos),
        "ruta_critica": [ref(t) for t in pendientes if t["critica"]],
        "hallazgos": hallazgos,
    }
