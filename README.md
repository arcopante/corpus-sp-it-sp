# Corpus Español-Italiano

Aplicación web para gestionar un corpus paralelo ES↔IT, un glosario bilingüe y búsquedas en contexto.

## Características

- Corpus bidireccional ES→IT e IT→ES con categorías (general, legal, comercial, formal, técnico).
- Carga manual de entradas y traducción con IA por entrada o en lote.
- Menú de Corpus con dos vistas:
  - Añadir: alta de nuevas entradas.
  - Consultar: listado resumen con botón Ver para detalle completo de cada entrada.
- Glosario bilingüe con notas, enriquecimiento con IA y gestión completa (consulta, edición, borrado).
- Menú de Gestionar con accesos a gestionar corpus, glosario y documentos.
- Búsqueda en contexto con:
  - selección de resultado por desplegable,
  - filtro por categoría,
  - opción para mostrar solo resultados con documento vinculado,
  - vista legible con saltos de párrafo.
- Importación de documentos y conversión directa a corpus con IA.
- Soporte de archivos: TXT, PDF, DOC, DOCX, RTF y ODT.
- Soporte para proveedores de IA: OpenAI, OpenRouter y Ollama.
- Base de datos local SQLite.

## Instalación

1. Clona el repositorio:

```bash
git clone https://github.com/tu-usuario/corpus-sp-it-sp.git
cd corpus-sp-it-sp
```

2. Crea y activa un entorno virtual:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. Instala dependencias:

```bash
pip install -r requirements.txt
```

4. Configura la aplicación:

```bash
cp config.py.sample config.py
```

Edita config.py con tu proveedor/modelo de IA y, si aplica, la API key.

5. Ejecuta la aplicación:

```bash
python app.py
```

6. Abre en navegador:

http://127.0.0.1:5000

## Configuración

- Revisa config.py.sample para todas las opciones.
- También puedes usar variables de entorno.
- Para detalle de proveedores de IA, revisa AI_CONFIG.md.

## Notas sobre formatos

- DOC y RTF se procesan con textutil (herramienta nativa de macOS).
- En otros sistemas, esos formatos pueden requerir una estrategia alternativa.

## Estructura del proyecto

- app.py: servidor Flask y rutas.
- models.py: modelos SQLAlchemy.
- parser.py: extracción de texto de documentos.
- config.py / config.py.sample: configuración.
- templates/: plantillas HTML.
- static/: estilos.
- requirements.txt: dependencias Python.

## Base de datos

- Se usa SQLite para desarrollo local.
- La migración futura a MariaDB puede hacerse adaptando la URL de base de datos en la configuración.

## Preparado para GitHub

- Repositorio local git inicializado en rama main.
- Ignorados configurados para no subir entorno virtual, base de datos local, uploads y archivos temporales.
- Workflow de GitHub Actions en .github/workflows/python-ci.yml para validar instalación de dependencias y sintaxis Python en push/pull request.

Si quieres dejarlo listo para publicar (sin subir aún), puedes crear el primer commit local:

```bash
git add .
git commit -m "Initial project setup"
```

## Licencia

Proyecto bajo licencia MIT. Consulta LICENSE.
