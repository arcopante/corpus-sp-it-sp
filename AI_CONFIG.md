# Configuración de IA

La aplicación soporta múltiples proveedores de IA para traducciones. Las configuraciones se definen en `config.py` con valores por defecto, pero se pueden sobrescribir con variables de entorno.

## Proveedores Soportados

### OpenAI
- `AI_PROVIDER=openai`
- `AI_MODEL=gpt-4` (o gpt-3.5-turbo, etc.)
- `AI_API_KEY=tu_clave_openai` (o usa `OPENAI_API_KEY` para compatibilidad)

### OpenRouter
- `AI_PROVIDER=openrouter`
- `AI_MODEL=meta-llama/llama-3.2-3b-instruct` (elige el modelo deseado de OpenRouter)
- `AI_API_KEY=tu_clave_openrouter`

### Ollama (local)
- `AI_PROVIDER=ollama`
- `AI_MODEL=llama3.2:3b` (modelo descargado en Ollama)
- No requiere `AI_API_KEY` (Ollama corre localmente)

## Configuración

Edita `config.py` para cambiar los valores por defecto, o configura variables de entorno antes de ejecutar la app.

Ejemplo para OpenAI:
```bash
export AI_PROVIDER=openai
export AI_MODEL=gpt-4
export AI_API_KEY=sk-...
```

Ejemplo para Ollama:
```bash
export AI_PROVIDER=ollama
export AI_MODEL=llama3.2:3b
```

Asegúrate de que Ollama esté corriendo en `http://localhost:11434` si usas ese proveedor.

## Otras Configuraciones

En `config.py` también puedes configurar:
- `SECRET_KEY`: Clave secreta para sesiones Flask.
- `DEBUG`: Modo debug (True/False).
- `PORT`: Puerto del servidor.
- `DATABASE_URL`: URL de la base de datos.
- `UPLOAD_FOLDER`: Carpeta para uploads.
- `MAX_CONTENT_LENGTH`: Tamaño máximo de archivos.

## Notas
- Si no se configura `AI_PROVIDER`, por defecto usa `openai`.
- Si no se configura `AI_MODEL`, por defecto usa `gpt-4`.
- La app verifica automáticamente si la clave API es necesaria para el proveedor seleccionado.