# MCP para MS Project

Permite que Claude cree, edite y revise cronogramas en **MS Project de escritorio**.

## Requisitos

- Windows con MS Project de escritorio instalado (Standard o Professional). No sirve para Project para la web ni Planner.
- Python 3.10 o superior (<https://www.python.org/downloads/>, marcando "Add Python to PATH").
- Claude Desktop o Claude Code **instalados en esa misma computadora**.

## Instalación

1. Descomprima la carpeta en `C:\mcp\msproject-mcp`.
2. En PowerShell, ejecute:

```powershell
cd C:\mcp\msproject-mcp
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## Conectar con Claude Desktop

En Claude Desktop: **Configuración → Desarrollador → Editar configuración**. Agregue en `claude_desktop_config.json` (si ya hay otros servidores, añada solo la entrada `ms-project`):

```json
{
  "mcpServers": {
    "ms-project": {
      "command": "C:\\mcp\\msproject-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\mcp\\msproject-mcp\\server.py"]
    }
  }
}
```

Cierre Claude Desktop por completo (también desde el icono junto al reloj) y vuelva a abrirlo.

## Conectar con Claude Code

```powershell
claude mcp add ms-project -- C:\mcp\msproject-mcp\.venv\Scripts\python.exe C:\mcp\msproject-mcp\server.py
```

## Primera prueba

Haga la prueba con una **copia** de un cronograma, no con el original.

- "Abre `C:\cronogramas\obra_copia.mpp` y revísalo."
- "Crea un cronograma para implementar un sistema de calidad, desde el 2027-01-11, con fases, hitos y responsables. Muéstrame la lista antes de crearlo."
- "Vincula la tarea 5 con la 8 y dime cómo cambia la ruta crítica."
- "Guárdalo como `C:\cronogramas\plan_v1.mpp`."

## Qué revisa

Tareas sin predecesora o sucesora, adelantos y posposiciones, vínculos distintos de Fin-Comienzo, vínculos en resúmenes, restricciones rígidas, holgura negativa o excesiva, duraciones largas, programación manual, tareas sin recursos, atrasos, fechas límite incumplidas, avance futuro, desviación frente a la línea base y ruta crítica.

Es una revisión rápida; para la evaluación formal use la sección siguiente.

## Evaluación DCMA de 14 puntos

Escriba en Claude: **"Pasa la evaluación DCMA a mi cronograma"**. Informe la fecha de estado y la fecha de fin comprometida.

Cada punto sale como CUMPLE, NO CUMPLE o NO EVALUABLE. Los puntos 11 y 14 necesitan línea base; el 13 necesita línea base o fecha comprometida.

El punto 12 añade 600 días a una tarea crítica y luego la restaura. Solo se ejecuta si usted lo autoriza; hágalo sobre una copia y no guarde durante la prueba.

No distingue las tareas de esfuerzo continuo (LOE), y los umbrales son los de uso habitual: confirme los que exija su contrato.

## Herramientas

`abrir_proyecto`, `info_proyecto`, `listar_tareas`, `crear_cronograma`, `revisar_cronograma`, `evaluar_dcma`, `agregar_tarea`, `modificar_tarea`, `vincular_tareas`, `desvincular_tareas`, `eliminar_tarea`, `guardar_linea_base`, `guardar_proyecto`.

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| Claude no muestra las herramientas | Revise las rutas del JSON (con `\\`) y reinicie Claude Desktop. |
| "Se necesita Windows ... pywin32" | Repita la instalación con el `pip` de `.venv`. |
| La llamada se queda esperando | Project tiene un cuadro de diálogo abierto: ciérrelo. |

## Estado de las pruebas

La lógica se probó con un simulador de MS Project (`python -m pytest`, requiere `pip install pytest`). **Aún no se ha probado contra un MS Project real.**
