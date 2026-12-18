# Plan de Hardware y Diseño Local — Agente de Evaluación de Aspirantes

## 1. Problema, Afirmación de Localidad y Perfil de Máquina

### Situación, brecha, impacto y necesidad
La evaluación de expedientes de aspirantes a cargos directivos (Currículum Vitae y propuesta de plan de trabajo) y la conformación de ternas (mujeres y hombres) involucran información sensible, criterios estructurados de evaluación y trazabilidad. Procesar estos documentos en servicios externos en la nube puede exponer información confidencial, generar costos recurrentes por volumen de páginas/OCR o depender de conectividad a internet. Se requiere un agente capaz de extraer texto (incluyendo páginas escaneadas mediante OCR), evaluar bajo una rúbrica de 100 puntos con esquema estructurado y generar rankings y ternas de manera local y auditable.

### Afirmación de localidad
* **Tipo de arquitectura:** **Local-first / offline-capable** (ejecución de evaluación y clasificación en máquina local en `127.0.0.1`, usando datos sintéticos/anonimizados para pruebas y demostración).
* **Nota de alcance:** Un modelo local por sí solo no garantiza soberanía completa ni "100% privacidad" si existen dependencias externas, salidas sin control o ausencia de gobernanza. En este proyecto, los expedientes de prueba son sintéticos/anonimizados y el servicio de inferencia se vincula a `127.0.0.1:11434`.

### Perfil de hardware de la máquina
* **CPU:** Intel(R) Core(TM) i5-10210U @ 1.60 GHz (4 núcleos físicos / 8 hilos lógicos).
* **Memoria RAM:** 7.82 GB disponibles en el sistema (~8 GB nominales).
* **GPU / Aceleración:** Intel(R) UHD Graphics integrada (1 GB reportado en `AdapterRAM`; sin GPU dedicada de alta VRAM).
* **Sistema operativo y entorno:** Windows con entorno virtual Python (`.venv`) y runtime local (`Ollama`).

---

## 2. Arquitectura: Sistema Actual vs. Propuesto y Recorrido de Solicitud

### Comparativa
* **Sistema actual (`evaluar_aspirantes.py` base):** Lee PDFs desde `Expedientes_IPN_2026/Mujeres` y `Expedientes_IPN_2026/Hombres`, extrae texto con PyMuPDF y recurre a `winocr` cuando una página tiene menos de 50 caracteres, recorta el texto a `MAX_CARACTERES = 16000`, invoca `ollama.chat` con `qwen2.5:3b` (`temperature=0.1`, `num_ctx=6144`) bajo esquema Pydantic (`EvaluacionAspirante`), recalcula `puntaje_total_100` sumando los 4 rubros y exporta `progreso_local.csv` y `Resultados_Evaluacion_IPN_2026_Local.xlsx` (`TOP_6_FINALISTAS`, `Ranking_Mujeres`, `Ranking_Hombres`).
* **Sistema propuesto (adecuado a Unidad 5):** Mantiene el procesamiento local en `127.0.0.1`, incorpora variables configurables vía `.env` / `.env.example`, registra un log de auditoría estructurado en JSON (`logs/audit_log.jsonl`), documenta políticas bloqueadas vs. ajustables y añade trazabilidad de pruebas (incluyendo desconexión de red y caso fallido/ajustado).

### Diagrama del flujo propuesto
```text
[PDFs Sintéticos: Mujeres / Hombres]
               │
               ▼
[Extracción: PyMuPDF + fallback winocr (100 DPI)]
               │
               ▼
[Recorte controlado: MAX_CARACTERES (16,000)]
               │
               ▼
[Agente Evaluador Local -> Ollama (127.0.0.1:11434)]
  Modelo: qwen2.5:3b (Q4_K_M) | num_ctx: 6144 | temp: 0.1
               │
               ▼
[Validación Pydantic + Recálculo Determinista de Puntaje]
               │
               ├──► [progreso_local.csv]
               ├──► [Resultados_Evaluacion_IPN_2026_Local.xlsx: Ternas Top 3 M / Top 3 H]
               └──► [logs/audit_log.jsonl: Auditoría, latencia y estado]