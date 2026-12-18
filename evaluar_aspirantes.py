import os
import io
import json
import time
import glob
import uuid
import socket
import asyncio
import datetime
import pymupdf
import ollama
import winocr
import pandas as pd
from pathlib import Path
from PIL import Image
from pydantic import BaseModel, Field

# ==========================================
# CARGA LIGERA DE .ENV (SIN DEPENDENCIAS EXTRA)
# ==========================================
def cargar_env_local(ruta_env=".env"):
    env_path = Path(ruta_env)
    if not env_path.exists():
        return
    for linea in env_path.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.strip()
        valor = valor.strip().strip('"').strip("'")
        if clave and clave not in os.environ:
            os.environ[clave] = valor

cargar_env_local(".env")

# ==========================================
# CONFIGURACIÓN LOCAL OPTIMIZADA (8 GB RAM)
# ==========================================
MODELO_LOCAL = os.getenv("MODELO_LOCAL", "qwen2.5:3b")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
CARPETA_EXPEDIENTES = os.getenv("CARPETA_EXPEDIENTES", "Expedientes_IPN_2026")
ARCHIVO_SALIDA_EXCEL = os.getenv("ARCHIVO_SALIDA_EXCEL", "Resultados_Evaluacion_IPN_2026_Local.xlsx")
ARCHIVO_PROGRESO_CSV = os.getenv("ARCHIVO_PROGRESO_CSV", "progreso_local.csv")
AUDIT_LOG_PATH = os.getenv("AUDIT_LOG_PATH", "logs/audit_log.jsonl")
OFFLINE_MODE = os.getenv("OFFLINE_MODE", "true").lower() in ("1", "true", "yes", "si")

# 16,000 caracteres (~2,500 palabras): cubre CV y Plan de Trabajo sin saturar los 8 GB de RAM
MAX_CARACTERES = int(os.getenv("MAX_CARACTERES", "16000"))
NUM_CTX = int(os.getenv("NUM_CTX", "6144"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.1"))

os.environ.setdefault("OLLAMA_HOST", OLLAMA_HOST)

# ==========================================
# ESTRUCTURA DE SALIDA (RÚBRICA OBJETIVA)
# ==========================================
class EvaluacionAspirante(BaseModel):
    nombre_completo: str = Field(description="Nombre completo del aspirante según el expediente.")
    grado_maximo_estudios: str = Field(description="Grado académico máximo comprobado (Doctorado, Maestría, Licenciatura) e institución.")
    pertenece_snii: str = Field(description="Indicar si pertenece al SNII (Nivel I, II, III, Emérito) o No especificado.")
    experiencia_directiva_resumen: str = Field(description="Resumen de los principales cargos directivos o de gestión ocupados dentro o fuera del IPN.")
    puntaje_academico_25: int = Field(description="Entero de 0 a 25. Evalúa grado académico, investigación, SNII, patentes y producción científica.")
    puntaje_gestion_30: int = Field(description="Entero de 0 a 30. Evalúa experiencia directiva, administración institucional, manejo de recursos y liderazgo.")
    puntaje_plan_trabajo_30: int = Field(description="Entero de 0 a 30. Evalúa viabilidad, claridad diagnóstica, innovación y cobertura (NMS, NS, Posgrado) del plan de trabajo.")
    puntaje_identidad_docencia_15: int = Field(description="Entero de 0 a 15. Evalúa trayectoria docente, formación politécnica y compromiso con la comunidad.")
    puntaje_total_100: int = Field(description="Suma exacta de los cuatro rubros anteriores (máximo 100).")
    fortalezas_principales: str = Field(description="3 puntos clave que hacen destacar a este perfil.")
    areas_oportunidad_o_riesgos: str = Field(description="Debilidades detectadas, falta de experiencia en algún nivel o generalidades en su plan.")
    sintesis_ejecutiva: str = Field(description="Veredicto breve de 3 líneas sobre su idoneidad para la Dirección General del IPN.")

PROMPT_SISTEMA = """
Actúa como un comité técnico evaluador imparcial y riguroso encargado de analizar las candidaturas a la Dirección General del Instituto Politécnico Nacional (IPN).

Analiza el texto extraído mediante OCR del expediente del aspirante (Currículum Vitae y Plan de Trabajo) y evalúalo estrictamente bajo esta rúbrica de 100 puntos:

1. Trayectoria Académica y Científica (0 a 25 pts):
   - Doctorado (hasta 10 pts), Maestría (hasta 6 pts).
   - Pertenencia al SNII, publicaciones indexadas, desarrollos tecnológicos o patentes (hasta 15 pts).

2. Experiencia Directiva y Gestión Institucional (0 a 30 pts):
   - Cargos de Dirección de Escuela/Centro, Secretaría, Coordinación General o Dirección General en el IPN o instituciones equivalentes (hasta 20 pts).
   - Evidencia de gestión presupuestal, administrativa, vinculación o resolución de conflictos (hasta 10 pts).

3. Calidad y Viabilidad del Plan de Trabajo (0 a 30 pts):
   - Diagnóstico realista de la situación actual del IPN (hasta 8 pts).
   - Propuestas concretas, medibles e innovadoras para Nivel Medio Superior, Superior y Posgrado (hasta 14 pts).
   - Estrategias de vinculación, internacionalización y bienestar estudiantil (hasta 8 pts).

4. Identidad Politécnica y Trayectoria Docente (0 a 15 pts):
   - Antigüedad frente a grupo, formación de recursos humanos y arraigo institucional (hasta 15 pts).

Sé objetivo y crítico. Asegúrate de que 'puntaje_total_100' sea exactamente la suma de los 4 puntajes individuales. Responde únicamente en español siguiendo el esquema JSON solicitado.
"""

# ==========================================
# AUDITORÍA Y VERIFICACIÓN DE RED LOCAL
# ==========================================
def verificar_puerto_local(host="127.0.0.1", puerto=11434, timeout=1.5):
    try:
        with socket.create_connection((host, puerto), timeout=timeout):
            return True
    except OSError:
        return False

def registrar_auditoria(evento: dict):
    log_file = Path(AUDIT_LOG_PATH)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    registro = {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        **evento,
    }
    with log_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")

async def ocr_imagen_windows(img_pil):
    resultado = await winocr.recognize_pil(img_pil, lang="es")
    return resultado.text

def extraer_texto_con_ocr(ruta_pdf):
    texto_completo = []
    caracteres_acumulados = 0

    with pymupdf.open(ruta_pdf) as doc:
        num_paginas = len(doc)
        for i, pagina in enumerate(doc):
            if caracteres_acumulados >= MAX_CARACTERES:
                break

            print(f"P{i+1}", end=".", flush=True)
            texto_pagina = pagina.get_text("text").strip()

            if len(texto_pagina) < 50:
                pix = pagina.get_pixmap(dpi=100)
                img_pil = Image.open(io.BytesIO(pix.tobytes("png")))
                texto_pagina = asyncio.run(ocr_imagen_windows(img_pil)).strip()

            if texto_pagina:
                bloque = f"--- PÁGINA {i+1} ---\n{texto_pagina}"
                texto_completo.append(bloque)
                caracteres_acumulados += len(bloque)

    return "\n".join(texto_completo), num_paginas

def guardar_excel(resultados):
    if not resultados:
        return
    df_total = pd.DataFrame(resultados)
    df_total.to_csv(ARCHIVO_PROGRESO_CSV, index=False, encoding="utf-8-sig")

    if "puntaje_total_100" not in df_total.columns or "genero" not in df_total.columns:
        return

    df_validos = df_total[df_total["puntaje_total_100"] >= 0]
    df_mujeres = df_validos[df_validos["genero"] == "Mujeres"].sort_values(by="puntaje_total_100", ascending=False)
    df_hombres = df_validos[df_validos["genero"] == "Hombres"].sort_values(by="puntaje_total_100", ascending=False)

    top_3_mujeres = df_mujeres.head(3)
    top_3_hombres = df_hombres.head(3)
    df_top6 = pd.concat([top_3_mujeres, top_3_hombres], ignore_index=True)

    try:
        with pd.ExcelWriter(ARCHIVO_SALIDA_EXCEL, engine="openpyxl") as writer:
            df_top6.to_excel(writer, sheet_name="TOP_6_FINALISTAS", index=False)
            df_mujeres.to_excel(writer, sheet_name="Ranking_Mujeres", index=False)
            df_hombres.to_excel(writer, sheet_name="Ranking_Hombres", index=False)
    except PermissionError:
        print(" [AVISO: Cierra el Excel para actualizarlo]", end="")

def procesar_expedientes_local():
    run_id = str(uuid.uuid4())[:8]
    puerto_ok = verificar_puerto_local("127.0.0.1", 11434)

    registrar_auditoria({
        "run_id": run_id,
        "evento": "inicio_ejecucion",
        "modelo": MODELO_LOCAL,
        "ollama_host": OLLAMA_HOST,
        "loopback_127_0_0_1_11434_activo": puerto_ok,
        "offline_mode_configurado": OFFLINE_MODE,
        "max_caracteres": MAX_CARACTERES,
        "num_ctx": NUM_CTX,
        "temperature": TEMPERATURE,
    })

    if not puerto_ok:
        print(f"AVISO: No se detectó servicio escuchando en 127.0.0.1:11434 ({OLLAMA_HOST}).")

    resultados = []
    procesados_exitosos = set()

    if os.path.exists(ARCHIVO_PROGRESO_CSV):
        try:
            df_previo = pd.read_csv(ARCHIVO_PROGRESO_CSV)
            df_ok = df_previo[df_previo["puntaje_total_100"] >= 0]
            resultados = df_ok.to_dict(orient="records")
            procesados_exitosos = set(df_ok["archivo_origen"].tolist())
            if procesados_exitosos:
                print(f"Recuperados {len(procesados_exitosos)} expedientes ya evaluados.")
        except Exception:
            pass

    generos = ["Mujeres", "Hombres"]

    for genero in generos:
        ruta_busqueda = os.path.join(CARPETA_EXPEDIENTES, genero, "*.pdf")
        archivos_pdf = sorted(glob.glob(ruta_busqueda))

        print(f"\n==========================================")
        print(f"EVALUANDO {genero.upper()} ({len(archivos_pdf)} expedientes)")
        print(f"==========================================")

        for idx, ruta_pdf in enumerate(archivos_pdf, 1):
            nombre_archivo = os.path.basename(ruta_pdf)

            if nombre_archivo in procesados_exitosos:
                print(f"[{idx}/{len(archivos_pdf)}] [OMITIDO - YA EVALUADO]: {nombre_archivo}")
                registrar_auditoria({
                    "run_id": run_id,
                    "evento": "expediente_omitido",
                    "genero": genero,
                    "archivo_origen": nombre_archivo,
                    "modelo": MODELO_LOCAL,
                    "latencia_s": 0.0,
                })
                continue

            inicio_tiempo = time.time()
            print(f"[{idx}/{len(archivos_pdf)}] {nombre_archivo} -> OCR: ", end="", flush=True)

            try:
                texto_pdf, total_paginas = extraer_texto_con_ocr(ruta_pdf)

                if len(texto_pdf.strip()) < 100:
                    duracion = round(time.time() - inicio_tiempo, 2)
                    print(f" Ilegible ({total_paginas} págs).")
                    resultados.append({
                        "genero": genero,
                        "archivo_origen": nombre_archivo,
                        "nombre_completo": nombre_archivo,
                        "puntaje_total_100": -2,
                        "sintesis_ejecutiva": f"No se pudo extraer texto legible ({total_paginas} páginas)."
                    })
                    guardar_excel(resultados)
                    registrar_auditoria({
                        "run_id": run_id,
                        "evento": "evaluacion_expediente",
                        "estado": "ilegibible_ocr",
                        "genero": genero,
                        "archivo_origen": nombre_archivo,
                        "paginas_pdf": total_paginas,
                        "modelo": MODELO_LOCAL,
                        "latencia_s": duracion,
                        "puntaje_total_100": -2,
                    })
                    continue

                print(" Evaluando IA...", end=" ", flush=True)
                texto_recortado = texto_pdf[:MAX_CARACTERES]

                respuesta = ollama.chat(
                    model=MODELO_LOCAL,
                    messages=[
                        {"role": "system", "content": PROMPT_SISTEMA},
                        {"role": "user", "content": f"Evalúa el siguiente expediente:\n\n{texto_recortado}"}
                    ],
                    format=EvaluacionAspirante.model_json_schema(),
                    options={
                        "temperature": TEMPERATURE,
                        "num_ctx": NUM_CTX,
                    }
                )

                datos_json = EvaluacionAspirante.model_validate_json(respuesta.message.content).model_dump()

                # Limita cada rubro a su rango oficial antes de sumar
                p_acad = max(0, min(25, int(datos_json["puntaje_academico_25"])))
                p_gest = max(0, min(30, int(datos_json["puntaje_gestion_30"])))
                p_plan = max(0, min(30, int(datos_json["puntaje_plan_trabajo_30"])))
                p_doc = max(0, min(15, int(datos_json["puntaje_identidad_docencia_15"])))

                datos_json["puntaje_academico_25"] = p_acad
                datos_json["puntaje_gestion_30"] = p_gest
                datos_json["puntaje_plan_trabajo_30"] = p_plan
                datos_json["puntaje_identidad_docencia_15"] = p_doc
                suma_real = p_acad + p_gest + p_plan + p_doc

                datos_json["puntaje_total_100"] = suma_real
                datos_json["genero"] = genero
                datos_json["archivo_origen"] = nombre_archivo
                resultados.append(datos_json)

                duracion = round(time.time() - inicio_tiempo, 2)
                print(f"OK ({duracion}s) -> Puntaje: {suma_real}/100")

                guardar_excel(resultados)
                registrar_auditoria({
                    "run_id": run_id,
                    "evento": "evaluacion_expediente",
                    "estado": "ok",
                    "genero": genero,
                    "archivo_origen": nombre_archivo,
                    "paginas_pdf": total_paginas,
                    "caracteres_enviados": len(texto_recortado),
                    "modelo": MODELO_LOCAL,
                    "latencia_s": duracion,
                    "puntaje_total_100": suma_real,
                })

            except Exception as e:
                duracion = round(time.time() - inicio_tiempo, 2)
                print(f"\n   ERROR en {nombre_archivo}: {e}")
                resultados.append({
                    "genero": genero,
                    "archivo_origen": nombre_archivo,
                    "nombre_completo": nombre_archivo,
                    "puntaje_total_100": -1,
                    "sintesis_ejecutiva": f"Error local: {str(e)}"
                })
                guardar_excel(resultados)
                registrar_auditoria({
                    "run_id": run_id,
                    "evento": "evaluacion_expediente",
                    "estado": "error",
                    "genero": genero,
                    "archivo_origen": nombre_archivo,
                    "modelo": MODELO_LOCAL,
                    "latencia_s": duracion,
                    "detalle_error": str(e),
                })

    registrar_auditoria({
        "run_id": run_id,
        "evento": "fin_ejecucion",
        "total_registros_acumulados": len(resultados),
        "archivo_excel": ARCHIVO_SALIDA_EXCEL,
        "audit_log": AUDIT_LOG_PATH,
    })

    print("\n" + "="*50)
    print("¡ANÁLISIS LOCAL COMPLETADO!")
    print(f"Resultados guardados en: {ARCHIVO_SALIDA_EXCEL}")
    print(f"Log de auditoría en: {AUDIT_LOG_PATH}")
    print("="*50)

if __name__ == "__main__":
    procesar_expedientes_local()