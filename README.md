<div align="center">

# Dalia

<img src="./assets/icon.png" alt="Dalia" width="112" height="112">

**Skins de League of Legends desde la selección de campeón.**

</div>

Dalia queda en la bandeja del sistema, agrega sus menús al cliente de League y aplica la skin que elegís cuando carga la partida. Solo vos ves la skin.

## Qué hace

- **Skins y chromas** desde la selección de campeón.
- **Aparecer desconectado** para tus amigos, en League y en el cliente de Riot.
- **Aceptar partidas automáticamente**, un segundo después de que aparecen.
- **Cliente limpio**: sin noticias, sin las pestañas de otros juegos y con la sala despejada.
- **Fondo animado** en el inicio, la sala y la lista de amigos. Queda quieto durante la partida.
- **Cliente ligero** y opción de cerrar el cliente mientras jugás.

## Descargar

1. Bajá `Dalia_Setup.exe` de la [última versión](https://github.com/1721freud-cmd/Dalia/releases/latest).
2. Abrilo y seguí los pasos. Trae todo lo necesario.

Windows puede mostrar un aviso de "editor desconocido", porque el instalador no está firmado.

## Uso

1. Abrí **Dalia** desde el menú Inicio (pide permisos de administrador) y dejala abierta mientras jugás.
2. En la selección de campeón, pasá el mouse por la skin que querés.
3. Las opciones están en la pestaña **DALIA** del cliente, al lado de **LOL**.

Si algo falla: clic derecho en el ícono de la bandeja y **Diagnose Dalia startup**. Ver [docs/troubleshooting.md](docs/troubleshooting.md).

## Compilar

    python scripts/build_pyinstaller.py

El programa queda en `dist/Dalia/`.

## Legal

Licencia MIT: ver [LICENSE](LICENSE). Dalia no está avalado por Riot Games ni afiliado a Riot Games. Riot no permite skins personalizadas que reproduzcan las suyas: usalo bajo tu responsabilidad.
