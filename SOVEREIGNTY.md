# Soberanía de Datos, Gobernanza y Auditoría — Agente Local de Evaluación

## 1. Principio de Soberanía de Datos
Este proyecto está diseñado para operar de forma **local-first**, manteniendo los expedientes evaluados, los textos extraídos, los puntajes generados y los registros de auditoría dentro del equipo local del usuario sin enviar información a APIs externas ni servicios en la nube.

- **Datos de entrada:** Se utilizan expedientes sintéticos / anonimizados organizados en `Expedientes_IPN_2026/Mujeres` y `Expedientes_IPN_2026/Hombres`, evitando la exposición de datos personales reales no autorizados.
- **Inferencia local:** El modelo `qwen2.5:3b` (`Q4_K_M`) se ejecuta localmente a través de Ollama en el equipo del usuario.
- **Resultados y trazabilidad:** Los archivos intermedios (`progreso_local.csv`), los reportes finales (`Resultados_Evaluacion_IPN_2026_Local.xlsx`) y los eventos de auditoría (`logs/audit_log.jsonl`) permanecen en el entorno local.

## 2. Exposición de Red y Control de Conectividad
- **Endpoint local:** La comunicación con el motor de inferencia se orienta al loopback local (`http://127.0.0.1:11434`).
- **Verificación de estado:** En cada ejecución, `evaluar_aspirantes.py` verifica si el puerto `127.0.0.1:11434` está activo y registra este estado junto con `OFFLINE_MODE` en `logs/audit_log.jsonl`.
- **Prueba sin conexión:** El flujo puede ejecutarse desconectando la red (Wi-Fi / modo avión) una vez descargado el modelo local y preparadas las dependencias en el entorno virtual.

## 3. Políticas Bloqueadas vs. Políticas Ajustables

### Políticas bloqueadas (no modificables en operación normal)
- **Evaluación estricta en JSON con esquema Pydantic (`EvaluacionAspirante`):** Toda salida del modelo debe validarse contra el esquema estructurado antes de incorporarse a los resultados.
- **Límites deterministas de la rúbrica (0–100 pts):** Cada rubro se acota estrictamente a su máximo oficial (`puntaje_academico_25` <= 25, `puntaje_gestion_30` <= 30, `puntaje_plan_trabajo_30` <= 30, `puntaje_identidad_docencia_15` <= 15) y `puntaje_total_100` se recalcula como la suma exacta de los cuatro rubros.
- **Registro de auditoría append-only:** Cada ejecución y evaluación escribe eventos estructurados en `logs/audit_log.jsonl` con marca de tiempo UTC, `run_id`, estado, latencia y resultado/error.
- **Exclusión de secretos y artefactos pesados en Git:** `.env`, entornos virtuales y archivos sensibles/pesados quedan excluidos mediante `.gitignore` (se provee `.env.example` con valores no sensibles).

### Políticas ajustables (configurables por entorno o parámetros)
- `MODELO_LOCAL` (por defecto `qwen2.5:3b`).
- `OLLAMA_HOST` (por defecto `http://127.0.0.1:11434`).
- `MAX_CARACTERES` (por defecto `16000`), `NUM_CTX` (por defecto `6144`) y `TEMPERATURE` (por defecto `0.1`), ajustables según memoria disponible y latencia observada.
- `CARPETA_EXPEDIENTES`, `ARCHIVO_SALIDA_EXCEL`, `ARCHIVO_PROGRESO_CSV`, `AUDIT_LOG_PATH` y `OFFLINE_MODE`.

## 4. Transparencia de Cadena de Suministro y Limitaciones
- **Dependencias y SBOM:** Las librerías del entorno se documentan en `requirements.txt` y el inventario de componentes en `sbom.cdx.json`.
- **Limitaciones reales de hardware y disco:** La ejecución se realiza en un equipo con procesador Intel Core i5-10210U (4 núcleos / 8 hilos), 7.82 GB de RAM y ~0.69 GB de espacio libre en `C:`. Esta restricción de almacenamiento impidió completar la descarga/instalación de entornos pesados tipo `torch` + OpenVINO (`Errno 28`), y la inferencia en CPU con OCR muestra latencias elevadas (por ejemplo, `330.59 s` en una evaluación registrada).
- **Supervisión humana:** Los rankings y ternas (`TOP_6_FINALISTAS`, `Ranking_Mujeres`, `Ranking_Hombres`) son un apoyo analítico local y no sustituyen la revisión humana del comité evaluador.