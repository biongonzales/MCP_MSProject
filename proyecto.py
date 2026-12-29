"""Acceso a MS Project de escritorio mediante automatización COM (solo Windows)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

from control import Control
from dcma import evaluar
from revision import TIPOS_VINCULO, validar_tareas

# Constantes de la enumeración PjTaskLinkType
_VINCULO = {"FF": 0, "FS": 1, "SF": 2, "SS": 3}
_VINCULO_INV = {v: k for k, v in _VINCULO.items()}
# PjConstraint
_RESTRICCIONES = ("ASAP", "ALAP", "MSO", "MFO", "SNET", "SNLT", "FNET", "FNLT")
_PJ_DIARIO = 1
_PJ_NO_GUARDAR = 0


def _conectar_com():
    try:
        import pythoncom
        import win32com.client
    except ImportError as e:
        raise RuntimeError(
            "Se necesita Windows con MS Project de escritorio y pywin32 (pip install pywin32)."
        ) from e
    pythoncom.CoInitialize()
    app = win32com.client.Dispatch("MSProject.Application")
    app.Visible = True
    return app


def _fecha(valor) -> str | None:
    """Project devuelve 'NA' cuando no hay fecha."""
    return valor.strftime("%Y-%m-%d") if hasattr(valor, "strftime") else None


def _a_datetime(texto: str, hora: int = 8) -> datetime:
    d = date.fromisoformat(texto)
    # pywin32 pasa las fechas a UTC antes de entregarlas a COM y trata las que no
    # tienen zona como hora local. Marcarlas como UTC conserva la hora escrita.
    return datetime(d.year, d.month, d.day, hora, tzinfo=timezone.utc)


class Proyecto(Control):
    _a_fecha = staticmethod(lambda texto, hora: _a_datetime(texto, hora))

    def __init__(self, app=None):
        self._app = app

    @property
    def app(self):
        # Sin caché: el objeto COM pertenece al hilo que lo creó.
        return self._app if self._app is not None else _conectar_com()

    def _activo(self, app):
        try:
            p = app.ActiveProject
        except Exception as e:
            raise RuntimeError("No hay ningún proyecto abierto en MS Project.") from e
        if p is None:
            raise RuntimeError("No hay ningún proyecto abierto en MS Project.")
        return p

    @staticmethod
    def _min_dia(p) -> float:
        return float(p.HoursPerDay) * 60

    @staticmethod
    def _tareas(p):
        # Las filas en blanco llegan como None.
        return (t for t in p.Tasks if t is not None)

    def _tarea(self, p, id_tarea: int):
        for t in self._tareas(p):
            if t.ID == id_tarea:
                return t
        raise ValueError(f"No existe la tarea con ID {id_tarea}.")

    # ---------- lectura ----------

    def info(self) -> dict:
        p = self._activo(self.app)
        return {
            "nombre": p.Name,
            "ruta": p.FullName,
            "inicio": _fecha(p.ProjectStart),
            "fin": _fecha(p.ProjectFinish),
            "fecha_estado": _fecha(p.StatusDate),
            "horas_por_dia": p.HoursPerDay,
            "tareas": sum(1 for _ in self._tareas(p)),
            "recursos": [r.Name for r in p.Resources if r is not None],
        }

    def listar_tareas(self) -> list[dict]:
        p = self._activo(self.app)
        md = self._min_dia(p)
        salida = []
        for t in self._tareas(p):
            predecesoras = [
                {
                    "id": d.From.ID,
                    "tipo": _VINCULO_INV[d.Type],
                    "desfase_dias": round(float(d.Lag) / md, 2),
                }
                for d in t.TaskDependencies
                if d.To.UniqueID == t.UniqueID
            ]
            salida.append({
                "id": t.ID,
                "nombre": t.Name,
                "nivel": t.OutlineLevel,
                "resumen": bool(t.Summary),
                "hito": bool(t.Milestone),
                "activa": bool(t.Active),
                "manual": bool(t.Manual),
                "duracion_dias": round(float(t.Duration) / md, 2),
                "inicio": _fecha(t.Start),
                "fin": _fecha(t.Finish),
                "avance_pct": t.PercentComplete,
                "critica": bool(t.Critical),
                "holgura_total_dias": round(float(t.TotalSlack) / md, 2),
                "restriccion": _RESTRICCIONES[t.ConstraintType],
                "fecha_limite": _fecha(t.Deadline),
                "fin_linea_base": _fecha(t.BaselineFinish),
                "duracion_linea_base_dias": (
                    round(float(t.BaselineDuration) / md, 2) if _fecha(t.BaselineFinish) else None
                ),
                "inicio_real": _fecha(t.ActualStart),
                "fin_real": _fecha(t.ActualFinish),
                "recursos": [a.ResourceName for a in t.Assignments],
                "costo": float(t.Cost),
                "costo_fijo": float(t.FixedCost),
                "costo_real": float(t.ActualCost),
                "costo_linea_base": float(t.BaselineCost),
                "predecesoras": predecesoras,
            })
        return salida

    # ---------- DCMA ----------

    def evaluar_dcma(
        self,
        fecha_estado: str | None = None,
        fecha_compromiso: str | None = None,
        prueba_ruta_critica: bool = False,
    ) -> dict:
        app = self.app
        p = self._activo(app)
        md = self._min_dia(p)
        app.CalculateProject()
        estado = fecha_estado or _fecha(p.StatusDate)
        avisos = []
        if not estado:
            estado = date.today().isoformat()
            avisos.append("El proyecto no tiene fecha de estado: se usó la fecha de hoy.")
        tareas = self.listar_tareas()

        compromiso = fecha_compromiso
        if not compromiso:
            compromiso = max((t["fin_linea_base"] for t in tareas if t["fin_linea_base"]), default=None)
        cpl = holgura = None
        fin = _fecha(p.ProjectFinish)
        if compromiso and fin:
            def dias(a: str, b: str) -> float:
                # Días laborables entre dos cierres de jornada, con signo.
                signo = 1 if a <= b else -1
                a, b = sorted((a, b))
                return signo * float(app.DateDifference(_a_datetime(a, 17), _a_datetime(b, 17))) / md

            cpl = dias(estado, fin)
            holgura = dias(fin, compromiso)

        prueba = self._probar_ruta_critica(app, p, tareas, md) if prueba_ruta_critica else None
        informe = evaluar(tareas, estado, cpl, holgura, prueba)
        informe["avisos"] = avisos
        return informe

    def _probar_ruta_critica(self, app, p, tareas: list[dict], md: float) -> dict:
        """Añade 600 días a una tarea crítica, mide el fin y restaura la duración."""
        candidata = next((t for t in tareas
                          if t["activa"] and t["critica"] and not t["resumen"] and not t["hito"]
                          and not t["manual"] and t["avance_pct"] == 0), None)
        if candidata is None:
            return {"motivo": "No hay una tarea crítica, automática y sin iniciar para la prueba."}
        t = self._tarea(p, candidata["id"])
        duracion, estimada, fin_antes = t.Duration, t.Estimated, p.ProjectFinish
        try:
            t.Duration = duracion + round(600 * md)
            app.CalculateProject()
            movido = float(app.DateDifference(fin_antes, p.ProjectFinish)) / md
        finally:
            t.Duration = duracion
            t.Estimated = estimada
            app.CalculateProject()
        if p.ProjectFinish != fin_antes:
            raise RuntimeError(
                "La prueba de ruta crítica no restauró la fecha de fin. "
                "Cierre el proyecto SIN guardar y vuelva a abrirlo."
            )
        return {"tarea": f"{candidata['id']}. {candidata['nombre']}",
                "desplazamiento_dias": round(movido, 1)}

    # ---------- archivo ----------

    def abrir(self, ruta: str) -> dict:
        archivo = Path(ruta).expanduser()
        if not archivo.is_file():
            raise ValueError(f"No existe el archivo: {archivo}")
        app = self.app
        app.FileOpenEx(str(archivo.resolve()))
        return self.info()

    def guardar(self, ruta: str | None = None, sobrescribir: bool = False) -> str:
        app = self.app
        p = self._activo(app)
        if ruta:
            # Al copiar una ruta desde Windows suele venir entre comillas.
            destino = Path(ruta.strip().strip('"')).expanduser()
            # Un nombre suelto acabaría en Documentos sin que el usuario lo eligiera.
            if not destino.is_absolute():
                raise ValueError(
                    "Falta la carpeta. Pregunte al usuario dónde guardar y envíe la ruta "
                    "completa, por ejemplo C:\\cronogramas\\plan.mpp"
                )
            if destino.is_dir():
                raise ValueError(f"{destino} es una carpeta: pregunte al usuario el nombre del archivo.")
            if not destino.parent.is_dir():
                raise ValueError(f"No existe la carpeta {destino.parent}. Confirme la ruta con el usuario.")
            if destino.suffix.lower() != ".mpp":
                destino = destino.with_name(destino.name + ".mpp")
            if destino.exists() and not sobrescribir:
                raise ValueError(f"{destino} ya existe. Use sobrescribir=true si desea reemplazarlo.")
            app.DisplayAlerts = False
            try:
                app.FileSaveAs(str(destino))
            finally:
                app.DisplayAlerts = True
        else:
            if not p.Path:
                raise ValueError(
                    "El proyecto nunca se ha guardado: pregunte al usuario en qué carpeta y con qué nombre."
                )
            app.FileSave()
        return p.FullName

    def guardar_linea_base(self) -> str:
        app = self.app
        p = self._activo(app)
        if any(_fecha(t.BaselineFinish) for t in self._tareas(p)):
            raise ValueError("Ya existe una línea base; no se sobrescribe desde aquí.")
        app.BaselineSave(All=True)
        return "Línea base guardada."

    # ---------- creación y edición ----------

    def crear_cronograma(
        self,
        fecha_inicio: str,
        tareas: list[dict],
        feriados: list[str] | None = None,
    ) -> dict:
        errores = validar_tareas(tareas)
        if errores:
            raise ValueError("Cronograma no creado:\n- " + "\n- ".join(errores))
        inicio = _a_datetime(fecha_inicio)
        dias_libres = [_a_datetime(f, 0) for f in feriados or []]

        app = self.app
        p = app.Projects.Add()
        p.NewTasksCreatedAsManual = False
        p.DefaultStartTime = "08:00"
        p.DefaultFinishTime = "17:00"
        p.ProjectStart = inicio
        for dia in dias_libres:
            p.Calendar.Exceptions.Add(Type=_PJ_DIARIO, Start=dia, Finish=dia)

        creadas = []
        for datos in tareas:
            t = p.Tasks.Add(datos["nombre"])
            t.Manual = False
            t.OutlineLevel = datos.get("nivel", 1)
            creadas.append(t)

        md = self._min_dia(p)
        for datos, t in zip(tareas, creadas):
            if not t.Summary:
                if datos.get("hito"):
                    t.Duration = 0
                    t.Milestone = True
                else:
                    t.Duration = round(datos["duracion_dias"] * md)
            for pred in datos.get("predecesoras") or []:
                self._vincular(t, creadas[pred["tarea"] - 1], pred.get("tipo", "FS"),
                               pred.get("desfase_dias", 0), md)
            for nombre in datos.get("recursos") or []:
                self._asignar(p, t, nombre)

        app.CalculateProject()
        return self.info()

    @staticmethod
    def _vincular(sucesora, predecesora, tipo: str, desfase_dias: float, md: float) -> None:
        sucesora.TaskDependencies.Add(predecesora, _VINCULO[tipo], round(desfase_dias * md))

    @staticmethod
    def _asignar(p, tarea, nombre: str) -> None:
        recurso = next((r for r in p.Resources if r is not None and r.Name == nombre), None)
        if recurso is None:
            recurso = p.Resources.Add(nombre)
        if any(a.ResourceName == nombre for a in tarea.Assignments):
            return
        tarea.Assignments.Add(TaskID=tarea.ID, ResourceID=recurso.ID)

    def agregar_tarea(
        self,
        nombre: str,
        duracion_dias: float,
        antes_de_id: int | None = None,
        nivel: int | None = None,
    ) -> int:
        app = self.app
        p = self._activo(app)
        if antes_de_id is None:
            t = p.Tasks.Add(nombre)
        else:
            self._tarea(p, antes_de_id)
            t = p.Tasks.Add(nombre, antes_de_id)
        t.Manual = False
        if nivel is not None:
            t.OutlineLevel = nivel
        t.Duration = round(duracion_dias * self._min_dia(p))
        app.CalculateProject()
        return t.ID

    def modificar_tarea(
        self,
        id_tarea: int,
        nombre: str | None = None,
        duracion_dias: float | None = None,
        avance_pct: int | None = None,
        fecha_limite: str | None = None,
        automatica: bool | None = None,
        recursos_a_agregar: list[str] | None = None,
    ) -> str:
        app = self.app
        p = self._activo(app)
        t = self._tarea(p, id_tarea)
        if t.Summary and (duracion_dias is not None or avance_pct is not None):
            raise ValueError("No se cambia duración ni avance de una tarea de resumen.")
        if avance_pct is not None and not 0 <= avance_pct <= 100:
            raise ValueError("El avance debe estar entre 0 y 100.")
        limite = _a_datetime(fecha_limite, 17) if fecha_limite else None

        if nombre is not None:
            t.Name = nombre
        if automatica is not None:
            t.Manual = not automatica
        if duracion_dias is not None:
            t.Duration = round(duracion_dias * self._min_dia(p))
        if avance_pct is not None:
            t.PercentComplete = avance_pct
        if limite is not None:
            t.Deadline = limite
        for recurso in recursos_a_agregar or []:
            self._asignar(p, t, recurso)
        app.CalculateProject()
        return f"Tarea {id_tarea} actualizada."

    def vincular(self, id_predecesora: int, id_sucesora: int, tipo: str = "FS",
                 desfase_dias: float = 0) -> str:
        if tipo not in TIPOS_VINCULO:
            raise ValueError(f"Tipo inválido: use {', '.join(TIPOS_VINCULO)}.")
        app = self.app
        p = self._activo(app)
        pred = self._tarea(p, id_predecesora)
        suc = self._tarea(p, id_sucesora)
        self._vincular(suc, pred, tipo, desfase_dias, self._min_dia(p))
        app.CalculateProject()
        return f"Vínculo {id_predecesora} -> {id_sucesora} ({tipo}) creado."

    def desvincular(self, id_predecesora: int, id_sucesora: int) -> str:
        app = self.app
        p = self._activo(app)
        suc = self._tarea(p, id_sucesora)
        for d in list(suc.TaskDependencies):
            if d.From.ID == id_predecesora and d.To.UniqueID == suc.UniqueID:
                d.Delete()
                app.CalculateProject()
                return f"Vínculo {id_predecesora} -> {id_sucesora} eliminado."
        raise ValueError("Ese vínculo no existe.")

    def eliminar_tarea(self, id_tarea: int) -> str:
        app = self.app
        p = self._activo(app)
        t = self._tarea(p, id_tarea)
        if t.Summary:
            raise ValueError("Es una tarea de resumen: borrarla eliminaría sus subtareas. Hágalo en Project.")
        nombre = t.Name
        t.Delete()
        app.CalculateProject()
        return f"Tarea '{nombre}' eliminada."
