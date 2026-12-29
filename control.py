"""Recursos, costos, seguimiento, nivelación, calendario y valor ganado."""
from __future__ import annotations

# PjResourceTypes
_TIPOS = {"trabajo": 0, "material": 1, "costo": 2}
_TIPOS_INV = {v: k for k, v in _TIPOS.items()}
# PjProjectUpdate
_PJ_REPROGRAMAR = 2
# Índices de Calendar.WeekDays (1 = domingo)
DIAS = {"domingo": 1, "lunes": 2, "martes": 3, "miercoles": 4, "jueves": 5, "viernes": 6, "sabado": 7}


def indicadores(bac: float, pv: float, ev: float, ac: float) -> dict:
    """Indicadores de valor ganado. Un índice sin denominador queda en None."""
    def cociente(a, b):
        return round(a / b, 3) if b else None

    cpi = cociente(ev, ac)
    eac = round(bac * ac / ev, 2) if ev else None
    return {
        "BAC": round(bac, 2),
        "PV": round(pv, 2),
        "EV": round(ev, 2),
        "AC": round(ac, 2),
        "SV": round(ev - pv, 2),
        "CV": round(ev - ac, 2),
        "SPI": cociente(ev, pv),
        "CPI": cpi,
        "EAC": eac,
        "ETC": None if eac is None else round(eac - ac, 2),
        "VAC": None if eac is None else round(bac - eac, 2),
        "TCPI": cociente(bac - ev, bac - ac),
    }


class Control:
    """Se combina con Proyecto, que aporta el acceso a COM."""

    # ---------- recursos ----------

    @staticmethod
    def _recurso(p, nombre: str):
        return next((r for r in p.Resources if r is not None and r.Name == nombre), None)

    def definir_recurso(
        self,
        nombre: str,
        tipo: str | None = None,
        tarifa: float | None = None,
        tarifa_extra: float | None = None,
        costo_por_uso: float | None = None,
        capacidad_pct: float | None = None,
        unidad_material: str | None = None,
    ) -> str:
        if tipo is not None and tipo not in _TIPOS:
            raise ValueError(f"Tipo inválido: use {', '.join(_TIPOS)}.")
        for valor in (tarifa, tarifa_extra, costo_por_uso, capacidad_pct):
            if valor is not None and valor < 0:
                raise ValueError("Tarifas, costos y capacidad no pueden ser negativos.")
        p = self._activo(self.app)
        r = self._recurso(p, nombre)
        nuevo = r is None
        if nuevo:
            r = p.Resources.Add(nombre)
        clase = _TIPOS[tipo] if tipo is not None else r.Type
        if clase != _TIPOS["trabajo"] and (tarifa_extra is not None or capacidad_pct is not None):
            raise ValueError("Tarifa extra y capacidad solo aplican a recursos de trabajo.")
        if clase == _TIPOS["costo"] and (tarifa is not None or costo_por_uso is not None):
            raise ValueError("Un recurso de costo no tiene tarifa: indique el monto al asignarlo.")
        if tipo is not None:
            r.Type = clase
        if tarifa is not None:
            r.StandardRate = tarifa
        if tarifa_extra is not None:
            r.OvertimeRate = tarifa_extra
        if costo_por_uso is not None:
            r.CostPerUse = costo_por_uso
        if capacidad_pct is not None:
            r.MaxUnits = capacidad_pct / 100
        if unidad_material is not None:
            r.MaterialLabel = unidad_material
        return f"Recurso '{nombre}' {'creado' if nuevo else 'actualizado'}."

    def listar_recursos(self) -> list[dict]:
        app = self.app
        p = self._activo(app)
        app.CalculateProject()
        return [
            {
                "nombre": r.Name,
                "tipo": _TIPOS_INV[r.Type],
                "tarifa": str(r.StandardRate),
                "capacidad_pct": round(float(r.MaxUnits) * 100, 1) if r.Type == 0 else None,
                "sobreasignado": bool(r.Overallocated),
                "trabajo_horas": round(float(r.Work) / 60, 2) if r.Type == 0 else None,
                "costo": float(r.Cost),
            }
            for r in p.Resources if r is not None
        ]

    def asignar_recurso(
        self,
        id_tarea: int,
        recurso: str,
        dedicacion_pct: float | None = None,
        cantidad: float | None = None,
        monto: float | None = None,
    ) -> str:
        app = self.app
        p = self._activo(app)
        t = self._tarea(p, id_tarea)
        if t.Summary:
            raise ValueError("No asigne recursos a tareas de resumen.")
        r = self._recurso(p, recurso)
        if r is None:
            raise ValueError(f"No existe el recurso '{recurso}': créelo antes con definir_recurso.")
        dato = {0: ("dedicacion_pct", dedicacion_pct), 1: ("cantidad", cantidad), 2: ("monto", monto)}
        sobran = [n for tipo, (n, v) in dato.items() if tipo != r.Type and v is not None]
        if sobran:
            raise ValueError(f"'{recurso}' es de tipo {_TIPOS_INV[r.Type]}: no admite {', '.join(sobran)}.")
        nombre_dato, valor = dato[r.Type]
        if valor is not None and valor <= 0:
            raise ValueError(f"{nombre_dato} debe ser mayor que cero.")
        a = next((a for a in t.Assignments if a.ResourceName == recurso), None)
        if a is None:
            t.Assignments.Add(TaskID=t.ID, ResourceID=r.ID)
            a = next(a for a in t.Assignments if a.ResourceName == recurso)
        if valor is not None:
            if r.Type == 0:
                a.Units = valor / 100
            elif r.Type == 1:
                a.Units = valor
            else:
                a.Cost = valor
        app.CalculateProject()
        return (f"'{recurso}' asignado a la tarea {id_tarea}. Duración actual: "
                f"{round(float(t.Duration) / self._min_dia(p), 2)} días; fin: {t.Finish:%Y-%m-%d}.")

    def quitar_recurso(self, id_tarea: int, recurso: str) -> str:
        app = self.app
        p = self._activo(app)
        t = self._tarea(p, id_tarea)
        for a in list(t.Assignments):
            if a.ResourceName == recurso:
                a.Delete()
                app.CalculateProject()
                return f"'{recurso}' retirado de la tarea {id_tarea}."
        raise ValueError(f"La tarea {id_tarea} no tiene asignado '{recurso}'.")

    def fijar_costo_fijo(self, id_tarea: int, monto: float) -> str:
        if monto < 0:
            raise ValueError("El monto no puede ser negativo.")
        app = self.app
        p = self._activo(app)
        self._tarea(p, id_tarea).FixedCost = monto
        app.CalculateProject()
        return f"Costo fijo de la tarea {id_tarea} actualizado."

    # ---------- seguimiento ----------

    def fijar_fecha_estado(self, fecha: str) -> str:
        app = self.app
        p = self._activo(app)
        p.StatusDate = self._a_fecha(fecha, 17)
        app.CalculateProject()
        return f"Fecha de estado: {fecha}."

    def registrar_avance(
        self,
        id_tarea: int,
        inicio_real: str | None = None,
        avance_pct: int | None = None,
        fin_real: str | None = None,
        trabajo_real_horas: float | None = None,
        costo_real: float | None = None,
        permitir_costo_manual: bool = False,
    ) -> str:
        app = self.app
        p = self._activo(app)
        t = self._tarea(p, id_tarea)
        if t.Summary:
            raise ValueError("Registre el avance en las subtareas, no en el resumen.")
        if avance_pct is not None and not 0 <= avance_pct <= 100:
            raise ValueError("El avance debe estar entre 0 y 100.")
        if fin_real and avance_pct not in (None, 100):
            raise ValueError("Con fin real, la tarea está al 100 %.")
        inicio = self._a_fecha(inicio_real, 8) if inicio_real else None
        fin = self._a_fecha(fin_real, 17) if fin_real else None
        if costo_real is not None and p.AutoCalcCosts:
            if not permitir_costo_manual:
                raise ValueError(
                    "Project calcula el costo real automáticamente. Para escribirlo a mano hay que "
                    "desactivar ese cálculo en todo el proyecto: pida autorización al usuario y "
                    "repita con permitir_costo_manual=true."
                )
            p.AutoCalcCosts = False

        if inicio is not None:
            t.ActualStart = inicio
        if avance_pct is not None:
            t.PercentComplete = avance_pct
        if trabajo_real_horas is not None:
            t.ActualWork = round(trabajo_real_horas * 60)
        if costo_real is not None:
            t.ActualCost = costo_real
        if fin is not None:
            t.ActualFinish = fin
        app.CalculateProject()
        return f"Avance de la tarea {id_tarea} registrado ({t.PercentComplete} %)."

    def reprogramar_pendiente(self, desde: str) -> str:
        app = self.app
        p = self._activo(app)
        antes = p.ProjectFinish
        app.UpdateProject(True, self._a_fecha(desde, 8), _PJ_REPROGRAMAR)
        app.CalculateProject()
        return f"Trabajo pendiente reprogramado desde {desde}. Fin: {antes:%Y-%m-%d} -> {p.ProjectFinish:%Y-%m-%d}."

    # ---------- nivelación y calendario ----------

    def nivelar(self, deshacer: bool = False) -> dict:
        app = self.app
        p = self._activo(app)
        antes = p.ProjectFinish
        if deshacer:
            app.LevelingClear(True)
        else:
            app.LevelNow(True)
        app.CalculateProject()
        return {
            "fin_antes": f"{antes:%Y-%m-%d}",
            "fin_despues": f"{p.ProjectFinish:%Y-%m-%d}",
            "sobreasignados": [r.Name for r in p.Resources if r is not None and r.Overallocated],
        }

    def configurar_semana(self, dias_laborables: list[str], inicio: str = "08:00",
                          fin_manana: str = "12:00", inicio_tarde: str = "13:00",
                          fin: str = "17:00") -> str:
        desconocidos = [d for d in dias_laborables if d not in DIAS]
        if desconocidos or not dias_laborables:
            raise ValueError(f"Días válidos (sin tildes): {', '.join(DIAS)}.")
        horas = (inicio, fin_manana, inicio_tarde, fin)
        if any(len(h) != 5 or h[2] != ":" for h in horas) or not inicio < fin_manana <= inicio_tarde < fin:
            raise ValueError("Horas en formato HH:MM y en orden.")
        app = self.app
        p = self._activo(app)
        for nombre, indice in DIAS.items():
            dia = p.Calendar.WeekDays(indice)
            dia.Working = nombre in dias_laborables
            if nombre in dias_laborables:
                dia.Shift1.Start, dia.Shift1.Finish = inicio, fin_manana
                dia.Shift2.Start, dia.Shift2.Finish = inicio_tarde, fin
        app.CalculateProject()
        return "Semana laboral actualizada en el calendario del proyecto."

    # ---------- valor ganado ----------

    def valor_ganado(self) -> dict:
        app = self.app
        p = self._activo(app)
        app.CalculateProject()
        if not hasattr(p.StatusDate, "strftime"):
            raise ValueError("Defina primero la fecha de estado (fijar_fecha_estado).")
        total = p.ProjectSummaryTask
        if not float(total.BaselineCost):
            raise ValueError(
                "No hay línea base con costos: cargue recursos y costos y luego guarde la línea base."
            )

        def calcular(t) -> dict:
            return indicadores(float(t.BaselineCost), float(t.BCWS), float(t.BCWP), float(t.ACWP))

        desviadas = []
        for t in self._tareas(p):
            if t.Summary or not t.Active:
                continue
            i = calcular(t)
            if any(v is not None and v < 0.95 for v in (i["SPI"], i["CPI"])):
                desviadas.append({"id": t.ID, "nombre": t.Name, **i})
        desviadas.sort(key=lambda x: x["SV"] + x["CV"])
        return {
            "fecha_estado": f"{p.StatusDate:%Y-%m-%d}",
            "moneda": p.CurrencySymbol,
            "proyecto": calcular(total),
            "tareas_con_desviacion": desviadas,
        }
