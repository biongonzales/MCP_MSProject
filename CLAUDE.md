# MCP para MS Project

## Si el usuario pide instalar este MCP

Aplica cuando el usuario escribe algo como "instala https://github.com/biongonzales/MCP_MSProject".

1. Necesita poder ejecutar comandos **en su PC Windows** (Claude Code, o la pestaña Code de Claude Desktop en una sesión local). En un chat normal o en la nube no puede instalar: dele el comando del README para que lo pegue en PowerShell.
2. Antes de ejecutar, explique que el script descarga este repositorio, crea un entorno de Python (instala Python con winget si falta) y agrega `ms-project` a la configuración de Claude.
3. Ejecute en PowerShell:
   `irm https://raw.githubusercontent.com/biongonzales/MCP_MSProject/main/instalar.ps1 | iex`
4. Revise la salida, informe cualquier error y pida cerrar Claude Desktop con "Salir" y abrirlo otra vez.

## Desarrollo

Pruebas sin MS Project: `python -m pytest`. No dar por probado en MS Project real lo que solo pasó con el simulador.
