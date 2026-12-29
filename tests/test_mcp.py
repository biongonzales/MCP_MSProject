"""Pruebas sin MS Project: usan un doble mínimo del modelo COM.

Ejecutar desde la carpeta del proyecto:  python -m pytest
"""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

import server
from control import indicadores
from proyecto import Proyecto
from revision import revisar, validar_tareas


class Dependencias(list):
    def __init__(self, tarea):
        super().__init__()
        self.tarea = tarea

    def Add(self, origen, tipo, desfase):
        dep = type("Dep", (), {"From": origen, "To": self.tarea, "Type": tipo, "Lag": desfase})()
        self.append(dep)
        origen.TaskDependencies.append(dep)


class Asignaciones(list):
    def __init__(self, recursos):
        super().__init__()
        self.recursos = recursos

    def Add(self, TaskID, ResourceID):
        nombre = self.recursos[ResourceID - 1].Name
        lista = self
        a = type("A", (), {"ResourceName": nombre, "Delete": lambda yo: lista.remove(yo)})()
        self.append(a)


class Tarea:
    def __init__(self, tareas, nombre, recursos):
        self._tareas = tareas
        self.ID = self.UniqueID = len(tareas) + 1
        self.Name, self.OutlineLevel = nombre, 1
        self.Duration, self.Milestone, self.Manual, self.Active = 480, False, True, True
        self.Start = self.Finish = datetime(2027, 1, 4)
        self.PercentComplete, self.Critical, self.TotalSlack, self.ConstraintType = 0, True, 0, 0
        self.Deadline = self.BaselineFinish = "NA"
        self.ActualStart = self.ActualFinish = "NA"
        self.BaselineDuration, self.Estimated = 0, False
        self.Cost = self.FixedCost = self.ActualCost = self.BaselineCost = 0
        self.BCWS = self.BCWP = self.ACWP = 0
        self.TaskDependencies = Dependencias(self)
        self.Assignments = Asignaciones(recursos)

    @property
    def Summary(self):
        i = self.ID
        return i < len(self._tareas) and self._tareas[i].OutlineLevel > self.OutlineLevel


class Recursos(list):
    def Add(self, nombre):
        r = type("R", (), {"Name": nombre, "ID": len(self) + 1, "Type": 0, "StandardRate": 0,
                           "MaxUnits": 1.0, "Overallocated": False, "Work": 0, "Cost": 0})()
        self.append(r)
        return r


class Tareas(list):
    def __init__(self, recursos):
        super().__init__()
        self.recursos = recursos

    def Add(self, nombre):
        t = Tarea(self, nombre, self.recursos)
        self.append(t)
        return t


class App:
    def __init__(self):
        recursos = Recursos()
        self.ActiveProject = p = type("P", (), {})()
        p.Name = p.FullName = "Prueba"
        p.Path, p.StatusDate, p.HoursPerDay = "", "NA", 8
        p.ProjectStart = p.ProjectFinish = datetime(2027, 1, 4)
        p.Resources, p.Tasks = recursos, Tareas(recursos)
        p.Calendar = type("C", (), {})()
        p.Calendar.Exceptions = type("E", (), {"Add": lambda self, **kw: None})()
        self.Projects = type("Ps", (), {"Add": lambda _: p})()

    def FileSaveAs(self, ruta):
        self.ActiveProject.FullName = ruta

    def UpdateProject(self, todo, fecha, accion):
        self.reprogramado = (todo, fecha, accion)

    def CalculateProject(self):
        # El fin simulado se mueve con la duración total.
        p = self.ActiveProject
        extra = sum(t.Duration for t in p.Tasks) / 480
        p.ProjectFinish = datetime(2027, 1, 4) + timedelta(days=extra)

    def DateDifference(self, a, b):
        return (b - a).days * 480


PLAN = [
    {"nombre": "Fase 1", "nivel": 1},
    {"nombre": "Diseño", "nivel": 2, "duracion_dias": 5, "recursos": ["Ana"]},
    {"nombre": "Obra", "nivel": 2, "duracion_dias": 10,
     "predecesoras": [{"tarea": 2, "tipo": "FS", "desfase_dias": 2}]},
    {"nombre": "Entrega", "nivel": 1, "hito": True, "predecesoras": [{"tarea": 3}]},
]


def test_crear_y_leer():
    proyecto = Proyecto(App())
    proyecto.crear_cronograma("2027-01-04", PLAN, ["2027-01-06"])
    tareas = proyecto.listar_tareas()
    assert [t["duracion_dias"] for t in tareas[1:]] == [5, 10, 0]
    assert tareas[0]["resumen"] and tareas[1]["recursos"] == ["Ana"]
    assert tareas[2]["predecesoras"] == [{"id": 2, "tipo": "FS", "desfase_dias": 2}]
    assert not any(t["manual"] for t in tareas)

    informe = revisar(tareas, "2026-12-29")
    controles = {h["control"] for h in informe["hallazgos"]}
    assert "Posposiciones (desfase positivo)" in controles
    assert "Tareas sin recursos" in controles
    assert "Tareas sin predecesora" not in controles


def test_plan_invalido_no_toca_project():
    ciclo = [
        {"nombre": "A", "duracion_dias": 1, "predecesoras": [{"tarea": 2}]},
        {"nombre": "B", "duracion_dias": 1, "predecesoras": [{"tarea": 1}]},
    ]
    assert any("ciclo" in e for e in validar_tareas(ciclo))
    app = App()
    with pytest.raises(ValueError):
        Proyecto(app).crear_cronograma("2027-01-04", ciclo)
    assert len(app.ActiveProject.Tasks) == 0


def test_herramientas_publicadas():
    nombres = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"crear_cronograma", "revisar_cronograma", "listar_tareas", "guardar_proyecto"} <= nombres


def test_dcma_14_puntos_y_restaura_el_proyecto():
    app = App()
    proyecto = Proyecto(app)
    proyecto.crear_cronograma("2027-01-04", PLAN)
    antes = [t.Duration for t in app.ActiveProject.Tasks]

    informe = proyecto.evaluar_dcma("2027-01-04", "2027-02-26", prueba_ruta_critica=True)

    r = {p["punto"]: p["resultado"] for p in informe["puntos"]}
    assert sorted(r) == list(range(1, 15))
    assert r[2] == "CUMPLE" and r[3] == "NO CUMPLE" and r[12] == "CUMPLE" and r[13] == "CUMPLE"
    assert r[11] == r[14] == "NO EVALUABLE"
    assert [t.Duration for t in app.ActiveProject.Tasks] == antes


def test_dcma_con_linea_base_incumplida():
    app = App()
    proyecto = Proyecto(app)
    proyecto.crear_cronograma("2027-01-04", PLAN)
    for t in app.ActiveProject.Tasks:
        t.BaselineFinish, t.BaselineDuration = datetime(2027, 1, 4), t.Duration
        t.Finish = datetime(2027, 1, 20)

    informe = proyecto.evaluar_dcma("2027-01-08")

    r = {p["punto"]: p["resultado"] for p in informe["puntos"]}
    assert r[11] == r[14] == r[9] == "NO CUMPLE" and r[12] == "NO EVALUABLE"


def test_inicio_a_las_08_sin_desfase_de_zona_horaria():
    app = App()
    Proyecto(app).crear_cronograma("2027-01-11", PLAN)
    p = app.ActiveProject
    # pywin32 convierte a UTC antes de entregar la fecha a Project: la hora no debe moverse.
    assert p.ProjectStart.utcoffset() == timedelta(0)
    assert p.ProjectStart.astimezone(timezone.utc).hour == 8
    assert (p.DefaultStartTime, p.DefaultFinishTime) == ("08:00", "17:00")


def test_guardar_exige_la_carpeta_elegida_por_el_usuario(tmp_path):
    proyecto = Proyecto(App())
    for ruta in ("plan", "plan.mpp", str(tmp_path), str(tmp_path / "no_existe" / "plan")):
        with pytest.raises(ValueError):
            proyecto.guardar(ruta)
    with pytest.raises(ValueError):
        proyecto.guardar()
    assert proyecto.guardar(f'"{tmp_path / "plan"}"') == str(tmp_path / "plan.mpp")


def _con_plan():
    app = App()
    proyecto = Proyecto(app)
    proyecto.crear_cronograma("2027-01-11", PLAN)
    p = app.ActiveProject
    for t in p.Tasks:
        t.Finish = datetime(2027, 1, 20)
    return app, proyecto, p


def test_recursos_y_asignaciones():
    _, proyecto, p = _con_plan()
    proyecto.definir_recurso("Luis", "trabajo", tarifa=50, capacidad_pct=200)
    proyecto.asignar_recurso(2, "Luis", dedicacion_pct=50)
    assert proyecto.listar_recursos()[-1]["capacidad_pct"] == 200
    assert p.Tasks[1].Assignments[-1].Units == 0.5
    proyecto.quitar_recurso(2, "Luis")
    assert [a.ResourceName for a in p.Tasks[1].Assignments] == ["Ana"]

    proyecto.definir_recurso("Viáticos", "costo")
    proyecto.asignar_recurso(2, "Viáticos", monto=300)
    assert p.Tasks[1].Assignments[-1].Cost == 300
    for llamada in (lambda: proyecto.asignar_recurso(2, "Viáticos", cantidad=1),
                    lambda: proyecto.definir_recurso("Viáticos", tarifa=1),
                    lambda: proyecto.asignar_recurso(1, "Ana"),
                    lambda: proyecto.asignar_recurso(2, "Nadie")):
        with pytest.raises(ValueError):
            llamada()


def test_costo_real_requiere_autorizacion():
    _, proyecto, p = _con_plan()
    p.AutoCalcCosts = True
    with pytest.raises(ValueError):
        proyecto.registrar_avance(2, avance_pct=50, costo_real=100)
    assert p.AutoCalcCosts and p.Tasks[1].PercentComplete == 0
    proyecto.registrar_avance(2, "2027-01-11", 50, costo_real=100, permitir_costo_manual=True)
    assert p.Tasks[1].ActualCost == 100 and p.Tasks[1].ActualStart.hour == 8


def test_reprogramar_y_valor_ganado():
    app, proyecto, p = _con_plan()
    proyecto.reprogramar_pendiente("2027-01-18")
    assert app.reprogramado[2] == 2 and app.reprogramado[1].hour == 8

    with pytest.raises(ValueError):
        proyecto.valor_ganado()
    proyecto.fijar_fecha_estado("2027-01-15")
    p.CurrencySymbol = "S/"
    p.ProjectSummaryTask = type("T", (), {"BaselineCost": 1000, "BCWS": 500, "BCWP": 400, "ACWP": 500})()
    informe = proyecto.valor_ganado()["proyecto"]
    assert (informe["SPI"], informe["CPI"], informe["EAC"], informe["VAC"]) == (0.8, 0.8, 1250, -250)
    assert indicadores(100, 0, 0, 0)["SPI"] is None


def test_herramientas_de_control_publicadas():
    nombres = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {"definir_recurso", "asignar_recurso", "registrar_avance", "valor_ganado",
            "nivelar_recursos", "configurar_semana_laboral"} <= nombres
