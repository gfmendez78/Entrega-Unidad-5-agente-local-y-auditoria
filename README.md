# Agente Local de Evaluación de Expedientes (`qwen2.5:3b` + Ollama)

Agente local-first en Python para extraer texto (con respaldo OCR mediante `winocr` y `PyMuPDF`) de expedientes en PDF (CV y Plan de Trabajo), evaluarlos bajo una rúbrica de 100 puntos con validación estructurada en Pydantic y consolidar rankings y ternas en CSV y Excel con trazabilidad en JSONL.

## 1. Estructura del Proyecto
- `evaluar_aspirantes.py`: Script principal de extracción OCR, inferencia local con Ollama, validación Pydantic, recálculo determinista de puntajes, exportación CSV/Excel y auditoría JSONL.
- `Expedientes_IPN_2026/Mujeres` y `Expedientes_IPN_2026/Hombres`: Carpetas con expedientes PDF sintéticos / anonimizados por categoría.
- `logs/audit_log.jsonl`: Bitácora estructurada en formato JSON Lines (una entrada JSON por evento) con `run_id`, estado del puerto `127.0.0.1:11434`, latencias, puntajes y errores.
- `progreso_local.csv`: Respaldo incremental de expedientes evaluados para reanudar ejecuciones sin repetir trabajo completado.
- `Resultados_Evaluacion_IPN_2026_Local.xlsx`: Libro Excel con las hojas `TOP_6_FINALISTAS`, `Ranking_Mujeres` y `Ranking_Hombres`.
- `HARDWARE_PLAN.md`: Especificación de hardware, arquitectura local y justificación de decisiones/limitaciones.
- `SOVEREIGNTY.md`: Políticas de soberanía de datos, conectividad local, gobernanza y auditoría.
- `requirements.txt` y `sbom.cdx.json`: Dependencias del proyecto y Bill of Materials (SBOM).
- `.env.example` y `.gitignore`: Plantilla de variables de entorno y reglas de exclusión para Git.

## 2. Requisitos y Preparación del Entorno
1. **Entorno virtual y dependencias:**
   ```powershell
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt