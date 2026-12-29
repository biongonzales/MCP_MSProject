# MCP para MS Project

Permite que Claude cree, edite y revise cronogramas en **MS Project de escritorio**.

## Instalación automática

Con **Claude Code** (o la pestaña **Code** de Claude Desktop en una sesión local de su PC), escriba:

> Instala este MCP: https://github.com/biongonzales/MCP_MSProject

El asistente debe seguir [CLAUDE.md](CLAUDE.md). Un chat normal de Claude no puede ejecutar comandos en su PC; en ese caso pegue en **PowerShell**:

```powershell
irm https://raw.githubusercontent.com/biongonzales/MCP_MSProject/main/instalar.ps1 | iex
```

El mismo comando sirve para actualizar. Conserva los demás servidores MCP y guarda un respaldo de la configuración. Ejecuta código descargado de este repositorio: úselo solo si confía en él.

Las secciones de instalación manual de más abajo quedan como alternativa.

## Requisitos

- Windows con MS Project de escritorio instalado (Standard o Professional). No sirve para Project para la web ni Planner.
- Python 3.10 o superior (<https://www.python.org/downloads/>, marcando "Add Python to PATH").
- Claude Desktop o Claude Code **instalados en esa misma computadora**.

## Instalación

Todos los comandos se ejecutan en **PowerShell** (menú Inicio, escriba `PowerShell`).

### 1. Descargar

Con Git:

```powershell
git clone https://github.com/biongonzales/MCP_MSProject.git C:\mcp\msproject-mcp
```

Sin Git: en GitHub use **Code → Download ZIP** y descomprima de modo que `server.py` quede directamente en `C:\mcp\msproject-mcp`.

### 2. Instalar las dependencias

Un comando a la vez:

```powershell
cd C:\mcp\msproject-mcp
```

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\pip install -r requirements.txt
```

Debe terminar con `Successfully installed ...`. El aviso `A new release of pip is available` se puede ignorar.

### 3. Comprobar el servidor

```powershell
.venv\Scripts\python.exe -c "import server; print('Servidor OK')"
```

## Conectar con Claude Desktop

Algunas versiones tienen **Ajustes → Desarrollador → Editar configuración**; otras no muestran "Desarrollador". El bloque siguiente funciona en ambos casos: crea `claude_desktop_config.json` en la ruta clásica y en la de la app empaquetada (`Packages\Claude_*`), sin modificar archivos existentes.

**No use** `~/.claude/settings.json` (Ajustes → Code): ese archivo es de Claude Code.

```powershell
$json = @'
{
  "mcpServers": {
    "ms-project": {
      "command": "C:\\mcp\\msproject-mcp\\.venv\\Scripts\\python.exe",
      "args": ["C:\\mcp\\msproject-mcp\\server.py"]
    }
  }
}
'@
$dirs = @("$env:APPDATA\Claude")
$dirs += Get-ChildItem "$env:LOCALAPPDATA\Packages" -Filter "Claude_*" -Directory -ErrorAction SilentlyContinue | ForEach-Object { "$($_.FullName)\LocalCache\Roaming\Claude" }
foreach ($d in $dirs) {
  New-Item -ItemType Directory -Force $d | Out-Null
  $f = "$d\claude_desktop_config.json"
  if (Test-Path $f) { "Ya existe, no se modifica: $f" }
  else { Set-Content -Path $f -Value $json -Encoding ascii; "Creado: $f" }
}
```

Si responde **"Ya existe"**, abra ese archivo con `notepad "ruta"` y agregue solo la entrada `ms-project` dentro de `mcpServers`.

Cierre Claude Desktop por completo (clic derecho en el icono junto al reloj, o en la flecha `^`, → **Salir**) y vuelva a abrirlo. Abra un chat nuevo de la pestaña de chat, con MS Project abierto.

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

Claude debe preguntar la carpeta y el nombre antes de guardar un proyecto nuevo; el servidor rechaza un nombre sin ruta completa. La carpeta debe existir.

## Qué revisa

Tareas sin predecesora o sucesora, adelantos y posposiciones, vínculos distintos de Fin-Comienzo, vínculos en resúmenes, restricciones rígidas, holgura negativa o excesiva, duraciones largas, programación manual, tareas sin recursos, atrasos, fechas límite incumplidas, avance futuro, desviación frente a la línea base y ruta crítica.

Es una revisión rápida; para la evaluación formal use la sección siguiente.

## Evaluación DCMA de 14 puntos

Escriba en Claude: **"Pasa la evaluación DCMA a mi cronograma"**. Informe la fecha de estado y la fecha de fin comprometida.

Cada punto sale como CUMPLE, NO CUMPLE o NO EVALUABLE. Los puntos 11 y 14 necesitan línea base; el 13 necesita línea base o fecha comprometida.

El punto 12 añade 600 días a una tarea crítica y luego la restaura. Solo se ejecuta si usted lo autoriza; hágalo sobre una copia y no guarde durante la prueba.

No distingue las tareas de esfuerzo continuo (LOE), y los umbrales son los de uso habitual: confirme los que exija su contrato.

## Recursos, costos y seguimiento

| Para | Pida a Claude |
|---|---|
| Recursos | "Crea el recurso Ing. residente, de trabajo, a 60 por hora" |
| Asignación | "Asígnalo a la tarea 4 al 50 %" |
| Sobreasignación | "Revisa sobreasignaciones y propón cómo nivelar" |
| Línea base | "Guarda la línea base" (después de cargar costos) |
| Corte | "Fecha de estado 2027-02-15; la tarea 4 empezó el 2027-01-12 y va al 60 %" |
| Valor ganado | "Calcula el valor ganado y explícame SPI y CPI" |
| Reprogramar | "Reprograma lo pendiente desde el 2027-02-16" |
| Calendario | "Se trabaja de lunes a sábado" |

Para mejorar el plan, escriba: **"Ayúdame a mejorar mi cronograma"**.

No cubre: tablas de tasas múltiples, informes y gráficos propios de Project (curva S), campos personalizados, subproyectos ni Project Server. Eso se hace en Project.

## Herramientas

`abrir_proyecto`, `info_proyecto`, `listar_tareas`, `crear_cronograma`, `revisar_cronograma`, `evaluar_dcma`, `agregar_tarea`, `modificar_tarea`, `vincular_tareas`, `desvincular_tareas`, `eliminar_tarea`, `guardar_linea_base`, `guardar_proyecto`, `definir_recurso`, `listar_recursos`, `asignar_recurso`, `quitar_recurso`, `fijar_costo_fijo`, `fijar_fecha_estado`, `registrar_avance`, `reprogramar_pendiente`, `nivelar_recursos`, `configurar_semana_laboral`, `valor_ganado`.

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| Claude no muestra las herramientas | Revise las rutas del JSON (con `\\`) y reinicie Claude Desktop. |
| "Se necesita Windows ... pywin32" | Repita la instalación con el `pip` de `.venv`. |
| La llamada se queda esperando | Project tiene un cuadro de diálogo abierto: ciérrelo. |

## Estado de las pruebas

La lógica se probó con un simulador de MS Project (`python -m pytest`, requiere `pip install pytest`). En una PC con Windows se comprobó la instalación de dependencias, la creación de la configuración y la carga del servidor. La conexión desde Claude Desktop funcionó en esa PC. Las correcciones posteriores (hora de inicio, ruta de guardado, recursos, costos, seguimiento, valor ganado e instalador automático) están probadas solo con el simulador.
