"""Servidor MCP para crear y revisar cronogramas en MS Project."""
from __future__ import annotations

from typing import Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from proyecto import Proyecto
from revision import revisar

mcp = FastMCP(
    "ms-project",
    instructions=(
        "Actúe como asistente de planificación y control sobre MS Project de escritorio. Hable en "
        "el idioma del usuario. Cuando pida ayuda con un cronograma: lea tareas y recursos, "
        "revíselo, explique los problemas en lenguaje sencillo, proponga mejoras ordenadas por "
        "impacto (qué cambiar, por qué y qué efecto tiene) y aplique solo las que apruebe. Tras "
        "cambiar algo, informe cómo quedaron el fin, la ruta crítica y el costo. No invente "
        "duraciones, tarifas ni avances: pídalos o márquelos como supuestos por validar. "
        "Orden recomendado: alcance y tareas, vínculos, recursos y costos, nivelación, línea "
        "base, y en cada corte fecha de estado, avance, valor ganado y reprogramación. "
        "Antes de editar, lea las "
        "tareas. Pida confirmación al usuario antes de eliminar o sobrescribir. Los cambios no "
        "se escriben en disco hasta llamar a guardar. Antes de guardar un proyecto por primera "
        "vez o con otro nombre, pregunte al usuario la carpeta y el nombre del archivo y espere "
        "su respuesta: nunca elija la ruta por su cuenta."
    ),
)
proyecto = Proyecto()

Tipo = Literal["FS", "SS", "FF", "SF"]


class Predecesora(BaseModel):
    tarea: int = Field(description="Posición (desde 1) de la predecesora en la lista de tareas")
    tipo: Tipo = "FS"
    desfase_dias: float = 0


class Tarea(BaseModel):
    nombre: str
    nivel: int = Field(1, description="Nivel de la EDT; 1 es el superior")
    duracion_dias: float | None = Field(None, description="Días laborables; omitir en resúmenes")
    hito: bool = False
    predecesoras: list[Predecesora] = []
    recursos: list[str] = []


@mcp.tool()
def abrir_proyecto(ruta: str) -> dict:
    """Abre un archivo .mpp."""
    return proyecto.abrir(ruta)


@mcp.tool()
def info_proyecto() -> dict:
    """Datos generales del proyecto activo."""
    return proyecto.info()


@mcp.tool()
def listar_tareas() -> list[dict]:
    """Todas las tareas con fechas, holgura, recursos y predecesoras."""
    return proyecto.listar_tareas()


@mcp.tool()
def crear_cronograma(fecha_inicio: str, tareas: list[Tarea], feriados: list[str] | None = None) -> dict:
    """Crea un proyecto nuevo. Fechas en formato AAAA-MM-DD. No lo guarda en disco.

    Al terminar, pregunte al usuario en qué carpeta y con qué nombre quiere guardarlo.
    """
    return proyecto.crear_cronograma(fecha_inicio, [t.model_dump() for t in tareas], feriados)


@mcp.tool()
def revisar_cronograma(
    fecha_estado: str | None = None,
    dias_duracion_larga: float = 44,
    dias_holgura_alta: float = 44,
) -> dict:
    """Control de calidad del proyecto activo (inspirado en DCMA 14 puntos) y ruta crítica."""
    estado = fecha_estado or proyecto.info()["fecha_estado"]
    return revisar(proyecto.listar_tareas(), estado, dias_duracion_larga, dias_holgura_alta)


@mcp.tool()
def evaluar_dcma(
    fecha_estado: str | None = None,
    fecha_compromiso: str | None = None,
    prueba_ruta_critica: bool = False,
) -> dict:
    """Evaluación DCMA de 14 puntos del proyecto activo. Fechas en AAAA-MM-DD.

    fecha_compromiso es el fin contractual (para CPLI); si se omite se usa la línea base.
    prueba_ruta_critica (punto 12) alarga temporalmente una tarea y la restaura: active
    solo si el usuario lo autoriza. Presente los 14 puntos en una tabla, sin contar como
    cumplido ningún punto NO EVALUABLE.
    """
    return proyecto.evaluar_dcma(fecha_estado, fecha_compromiso, prueba_ruta_critica)


@mcp.prompt()
def evaluacion_dcma() -> str:
    """Pasa la evaluación DCMA de 14 puntos al cronograma abierto."""
    return (
        "Pasa la evaluación DCMA de 14 puntos al cronograma abierto en MS Project. Antes, "
        "pregúntame la fecha de estado, la fecha de fin comprometida y si autorizas la prueba "
        "de ruta crítica. Presenta una tabla con los 14 puntos (valor, umbral y resultado) y "
        "luego las correcciones por prioridad. No cambies nada sin mi aprobación."
    )


@mcp.tool()
def agregar_tarea(nombre: str, duracion_dias: float, antes_de_id: int | None = None,
                  nivel: int | None = None) -> int:
    """Agrega una tarea y devuelve su ID. Si se inserta, los ID posteriores cambian."""
    return proyecto.agregar_tarea(nombre, duracion_dias, antes_de_id, nivel)


@mcp.tool()
def modificar_tarea(
    id_tarea: int,
    nombre: str | None = None,
    duracion_dias: float | None = None,
    avance_pct: int | None = None,
    fecha_limite: str | None = None,
    automatica: bool | None = None,
    recursos_a_agregar: list[str] | None = None,
) -> str:
    """Modifica una tarea existente. Solo cambia los campos indicados."""
    return proyecto.modificar_tarea(id_tarea, nombre, duracion_dias, avance_pct, fecha_limite,
                                    automatica, recursos_a_agregar)


@mcp.tool()
def vincular_tareas(id_predecesora: int, id_sucesora: int, tipo: Tipo = "FS",
                    desfase_dias: float = 0) -> str:
    """Crea una dependencia entre dos tareas."""
    return proyecto.vincular(id_predecesora, id_sucesora, tipo, desfase_dias)


@mcp.tool()
def desvincular_tareas(id_predecesora: int, id_sucesora: int) -> str:
    """Elimina una dependencia."""
    return proyecto.desvincular(id_predecesora, id_sucesora)


@mcp.tool()
def eliminar_tarea(id_tarea: int) -> str:
    """Elimina una tarea que no sea de resumen. Confirmar antes con el usuario."""
    return proyecto.eliminar_tarea(id_tarea)


TipoRecurso = Literal["trabajo", "material", "costo"]


@mcp.tool()
def definir_recurso(nombre: str, tipo: TipoRecurso | None = None, tarifa: float | None = None,
                    tarifa_extra: float | None = None, costo_por_uso: float | None = None,
                    capacidad_pct: float | None = None, unidad_material: str | None = None) -> str:
    """Crea o actualiza un recurso. tarifa: por hora (trabajo) o por unidad (material)."""
    return proyecto.definir_recurso(nombre, tipo, tarifa, tarifa_extra, costo_por_uso,
                                    capacidad_pct, unidad_material)


@mcp.tool()
def listar_recursos() -> list[dict]:
    """Recursos con tarifa, capacidad, sobreasignación, trabajo y costo."""
    return proyecto.listar_recursos()


@mcp.tool()
def asignar_recurso(id_tarea: int, recurso: str, dedicacion_pct: float | None = None,
                    cantidad: float | None = None, monto: float | None = None) -> str:
    """Asigna o ajusta un recurso existente: dedicacion_pct (trabajo), cantidad (material)
    o monto (costo). Puede cambiar la duración según el tipo de tarea."""
    return proyecto.asignar_recurso(id_tarea, recurso, dedicacion_pct, cantidad, monto)


@mcp.tool()
def quitar_recurso(id_tarea: int, recurso: str) -> str:
    """Retira un recurso de una tarea. Confirmar antes con el usuario."""
    return proyecto.quitar_recurso(id_tarea, recurso)


@mcp.tool()
def fijar_costo_fijo(id_tarea: int, monto: float) -> str:
    """Define el costo fijo de una tarea."""
    return proyecto.fijar_costo_fijo(id_tarea, monto)


@mcp.tool()
def fijar_fecha_estado(fecha: str) -> str:
    """Define la fecha de corte del seguimiento (AAAA-MM-DD)."""
    return proyecto.fijar_fecha_estado(fecha)


@mcp.tool()
def registrar_avance(id_tarea: int, inicio_real: str | None = None, avance_pct: int | None = None,
                     fin_real: str | None = None, trabajo_real_horas: float | None = None,
                     costo_real: float | None = None, permitir_costo_manual: bool = False) -> str:
    """Registra datos reales informados por el usuario. permitir_costo_manual desactiva el
    cálculo automático de costos del proyecto: usar solo con su autorización."""
    return proyecto.registrar_avance(id_tarea, inicio_real, avance_pct, fin_real,
                                     trabajo_real_horas, costo_real, permitir_costo_manual)


@mcp.tool()
def reprogramar_pendiente(desde: str) -> str:
    """Mueve el trabajo no realizado a partir de una fecha. Confirmar antes con el usuario."""
    return proyecto.reprogramar_pendiente(desde)


@mcp.tool()
def nivelar_recursos(deshacer: bool = False) -> dict:
    """Nivela sobreasignaciones (puede retrasar el fin) o, con deshacer, quita la nivelación.
    Confirmar antes con el usuario."""
    return proyecto.nivelar(deshacer)


@mcp.tool()
def configurar_semana_laboral(dias_laborables: list[str], inicio: str = "08:00",
                              fin_manana: str = "12:00", inicio_tarde: str = "13:00",
                              fin: str = "17:00") -> str:
    """Días (lunes ... sabado, domingo, sin tildes) y horario del calendario del proyecto."""
    return proyecto.configurar_semana(dias_laborables, inicio, fin_manana, inicio_tarde, fin)


@mcp.tool()
def valor_ganado() -> dict:
    """PV, EV, AC, SV, CV, SPI, CPI, EAC, ETC, VAC y TCPI a la fecha de estado."""
    return proyecto.valor_ganado()


@mcp.prompt()
def asistente_cronograma() -> str:
    """Asistente que ayuda a mejorar el cronograma abierto."""
    return (
        "Ayúdame a mejorar el cronograma abierto en MS Project. Primero léelo y revísalo "
        "(tareas, recursos, revisión de calidad y, si hay línea base, valor ganado). Luego dime "
        "en lenguaje sencillo qué está bien, qué está mal y las mejoras ordenadas por impacto. "
        "Pregúntame lo que falte y no cambies nada sin mi aprobación."
    )


@mcp.tool()
def guardar_linea_base() -> str:
    """Guarda la línea base, solo si aún no existe."""
    return proyecto.guardar_linea_base()


@mcp.tool()
def guardar_proyecto(ruta: str | None = None, sobrescribir: bool = False) -> str:
    """Guarda el proyecto; con `ruta` hace 'Guardar como' .mpp.

    `ruta` es la ruta completa que indicó el usuario. Si no la ha indicado, pregúntesela
    antes de llamar: no proponga Documentos ni otra carpeta como valor por defecto.
    """
    return proyecto.guardar(ruta, sobrescribir)


if __name__ == "__main__":
    mcp.run()
