# WordLens

**Aplicación de escritorio para Windows que te ayuda a aprender vocabulario mientras ves series y películas.** Lee los subtítulos que aparecen en pantalla, saca las palabras y expresiones, las traduce según el contexto de la frase y te deja elegir cuáles guardar en tu documento de vocabulario de Word.

> **brush off** — restar importancia a
> **go ahead with** — seguir adelante con
> **deal** — acuerdo

Todo funciona en tu ordenador. La captura de pantalla, la lectura de los subtítulos y la inteligencia artificial se ejecutan en local, así que no se envía nada a internet y no cuesta dinero.

![Ventana principal de WordLens](docs/screenshot.png)

![Panel de vocabulario](docs/review.png)

## Qué hace

- **Lee los subtítulos en tiempo real.** Cada medio segundo mira la parte de arriba y la de abajo de la pantalla y reconoce el texto con el lector de texto que trae Windows. Las imágenes nunca se guardan.
- **Saca todo el vocabulario útil.** Palabras, phrasal verbs (verbos con partícula, como *give up*), expresiones hechas y lenguaje coloquial. Descarta lo que no aporta, como artículos, pronombres o nombres propios.
- **Traduce según el contexto.** *Deal* se traduce como *acuerdo* en una reunión de negocios y como *repartir* en una partida de cartas.
- **Tú decides qué se guarda.** En el panel de vocabulario aceptas (✓) o descartas (✕) cada palabra. Lo aceptado se añade a tu documento de Word y lo descartado no vuelve a aparecer.
- **No repite palabras.** Una palabra que sale 50 veces aparece una sola vez, y nunca te propone algo que ya aceptaste o descartaste.
- **Inglés y español.** Subtítulos en inglés con traducción al español, o al revés.
- **Trabaja en segundo plano.** Se queda en la bandeja del sistema (junto al reloj) y se controla con atajos de teclado desde cualquier programa.

## Descarga e instalación

Necesitas **Windows 10 u 11 de 64 bits**. Se recomiendan 16 GB de RAM.

1. Instala **[Ollama](https://ollama.com/download/windows)**, el programa gratuito que ejecuta los modelos de inteligencia artificial en tu ordenador.
2. Descarga el instalador `WordLens-Setup-1.2.0.exe` desde la sección [Releases](https://github.com/rodrimartineez/WordLens/releases) de este repositorio y ejecútalo. No hace falta ser administrador.
3. Abre **WordLens** desde el menú Inicio.

La primera vez, la app pide permiso para descargar el modelo de inteligencia artificial (unos 5 GB). Para que las traducciones salgan mejor, conviene descargar también el modelo de traducción desde una terminal:

```powershell
ollama pull gemma3:4b
```

No necesitas tener Microsoft Word. WordLens crea el documento `.docx` por su cuenta y puedes abrirlo con Word, LibreOffice o Google Docs.

## Cómo se usa

1. Al abrir WordLens por primera vez, elige dónde guardar tu documento de vocabulario y el idioma de los subtítulos.
2. Pulsa **Start session** (o `Ctrl + Shift + V`) y pon tu serie o película con subtítulos.
3. Al terminar, pulsa **Stop** (o `Ctrl + Shift + X`). WordLens termina de analizar y traducir lo que queda.
4. Revisa el panel de vocabulario y pulsa ✓ en lo que quieras guardar y ✕ en lo que no.

### YouTube en un Fire TV

Pulsa **Watch on Fire TV**: la primera vez te pide la IP del Fire TV, empieza la sesión y la ventana se esconde en la bandeja. Hace falta tener activada la **Depuración ADB** en el Fire TV y `adb.exe` (Android platform-tools) en el PC. WordLens pregunta al Fire TV qué vídeo suena y por qué segundo va, descarga los subtítulos de ese vídeo de YouTube y te los va pasando según avanzas. No hace capturas. Funciona con la app oficial de YouTube y con SmartTube; los subtítulos de Netflix, Disney+ o Prime no son públicos.

## Sin PC: la app de Fire TV

La carpeta `firetv/` es una app pequeña para el Fire Stick que hace lo mismo sin ordenador: sigue el vídeo de la app oficial de YouTube, envía las frases a la web de estudio (que extrae y traduce el vocabulario de nivel B2 o más) y arranca sola al encender la tele. Se maneja desde el móvil.

En `firetv/local.properties` van `sdk.dir`, `espikinUrl` y `tvKey` (la clave que la web acepta). Para instalarla, con la depuración ADB activada en el Fire TV:

```powershell
cd firetv; .\gradlew testDebugUnitTest assembleDebug
adb connect IP_DEL_FIRE_TV
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb shell cmd notification allow_listener com.wordlens.tv/com.wordlens.tv.ListenerService
```

El permiso de notificaciones es lo que deja a la app saber qué vídeo suena. Usa [NewPipeExtractor](https://github.com/TeamNewPipe/NewPipeExtractor) (GPL v3) para los subtítulos, así que `firetv/` se distribuye con esa licencia.

## Cómo funciona por dentro

```text
Captura de pantalla → Lectura del texto (OCR de Windows) → ¿Es un subtítulo nuevo?
  → Extracción de vocabulario (IA local) → Traducción con el contexto de la frase (IA local)
  → Revisión con ✓ / ✕ → Documento de Word
```

- **Lectura del texto.** Usa el reconocimiento de texto que trae Windows (OCR), que tarda unos 20 milisegundos por subtítulo. Antes de leer, aísla el texto blanco o amarillo para quitar el fondo del vídeo.
- **Inteligencia artificial local.** Un modelo de lenguaje detecta el vocabulario y otro (`gemma3:4b`) lo traduce. Los dos se ejecutan con Ollama y los elegí después de compararlos con otras opciones en pruebas propias. En esas pruebas el detector encuentra el 96 % del vocabulario esperado y las traducciones aciertan en torno a 9 de cada 10 casos.
- **No se pierde nada.** Los subtítulos pendientes, las palabras y tus decisiones se guardan en una pequeña base de datos local (SQLite). Si cierras la app o se apaga el ordenador, sigue donde lo dejó.
- **Escritura segura en Word.** Cada vez que guarda, comprueba que el documento ha quedado bien y hace copias de seguridad. Si tienes el documento abierto en Word, espera a que lo cierres para escribir.

**Tecnologías:** Python, Tkinter (interfaz), Ollama (modelos de IA locales), OCR de Windows, SQLite, python-docx, PyInstaller e Inno Setup (instalador) y pytest (pruebas automáticas).

## Ejecutarlo desde el código

Hace falta Python 3.10 o superior en Windows.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe main.py
```

Para pasar las pruebas automáticas (sin las que usan el modelo de IA real):

```powershell
.venv\Scripts\python.exe -m pytest -m "not llm"
```

Para generar el ejecutable y el instalador con un solo comando (necesita [Inno Setup 6](https://jrsoftware.org/isinfo.php)):

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

## Limitaciones

- Solo funciona en Windows.
- Algunas plataformas como Netflix o Disney+ protegen el vídeo y la captura sale en negro. Se soluciona desactivando la aceleración por hardware del navegador. YouTube y reproductores como VLC funcionan sin cambios.
- Al principio propone también palabras básicas. Basta con descartarlas una vez para que no vuelvan a salir.
