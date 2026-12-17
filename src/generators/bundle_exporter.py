import os
import json
import shutil
from datetime import datetime

from src.utils.helpers import sanitizar_nombre_archivo
from src.generators.api_generator import generar_script_unificado
from src.generators.dom_generator import (
    generar_script_automatizacion_dom,
    generar_lista_selectores_json,
    generar_reporte_selectores_txt,
)


def generar_reporte_apis_txt(peticiones_seleccionadas, nombre_archivo="reporte_apis.txt"):
    """
    Genera un reporte legible en texto plano con el detalle de las peticiones HTTP capturadas.
    """
    lineas = []
    lineas.append("=" * 75)
    lineas.append("                REPORTE DE PETICIONES API CAPTURADAS")
    lineas.append("=" * 75)
    lineas.append("")

    for idx, pet in enumerate(peticiones_seleccionadas):
        metodo = pet.get("metodo", "GET")
        status = pet.get("status", "")
        url = pet.get("url", "")
        lineas.append(f"Petición {idx + 1}: [{metodo}] (Status {status})")
        lineas.append(f"  - URL: {url}")

        payload = pet.get("payload_enviado")
        if payload:
            payload_str = str(payload)
            if len(payload_str) > 500:
                payload_str = payload_str[:497] + "..."
            lineas.append(f"  - Payload: {payload_str}")

        captura_ref = pet.get("captura_relativa") or pet.get("screenshot_path")
        if captura_ref:
            lineas.append(f"  - Captura de pantalla: {captura_ref}")

        lineas.append("-" * 75)
        lineas.append("")

    contenido = "\n".join(lineas)
    dir_padre = os.path.dirname(nombre_archivo)
    if dir_padre:
        os.makedirs(dir_padre, exist_ok=True)
    with open(nombre_archivo, "w", encoding="utf-8") as f:
        f.write(contenido)
    return contenido


def exportar_paquete_completo(
    carpeta_destino,
    modo,
    items_seleccionados,
    elementos_involucrados=None,
    opciones=None,
    rutas_videos=None,
    ruta_trace=None,
):
    """
    Exporta todos los artefactos de una sesión en una única carpeta estructurada:
    - Código Python generado (.py)
    - Datos estructurados en JSON (.json) y catálogo de elementos involucrados (modo DOM)
    - Reporte legible en texto plano (.txt)
    - Capturas de pantalla de cada paso (capturas/*.png)
    - Video(s) de la sesión (video/*.webm)
    - Traza de Playwright (trace.zip)
    - Resumen de la exportación (resumen_exportacion.txt)

    Retorna un diccionario con el inventario de archivos generados y métricas.
    """
    opciones = opciones or {}
    es_api = "APIs" in (modo or "")

    incluir_codigo = opciones.get("incluir_codigo", True)
    incluir_json = opciones.get("incluir_json", True)
    incluir_elementos_json = opciones.get("incluir_elementos_json", not es_api)
    incluir_txt = opciones.get("incluir_txt", True)
    incluir_video = opciones.get("incluir_video", True)
    incluir_trace = opciones.get("incluir_trace", True)
    incluir_capturas = opciones.get("incluir_capturas", True)

    carpeta_destino = os.path.abspath(carpeta_destino)
    os.makedirs(carpeta_destino, exist_ok=True)

    archivos_generados = []
    advertencias = []
    total_capturas = 0
    total_videos = 0
    incluyo_trace = False

    # Preparamos copias de los ítems para enriquecerlos con rutas relativas sin mutar los originales
    items_export = []
    for item in items_seleccionados:
        copia = dict(item)
        items_export.append(copia)

    # 1. Copiar capturas de pantalla primero para poder enlazar su ruta relativa en JSON y TXT
    if incluir_capturas:
        capturas_validas = [
            (idx, item)
            for idx, item in enumerate(items_export)
            if item.get("screenshot_path") and os.path.exists(item.get("screenshot_path"))
        ]
        if capturas_validas:
            dir_capturas = os.path.join(carpeta_destino, "capturas")
            os.makedirs(dir_capturas, exist_ok=True)
            for idx, item in capturas_validas:
                origen = item["screenshot_path"]
                ext = os.path.splitext(origen)[1] or ".png"
                if es_api:
                    etiqueta_tipo = sanitizar_nombre_archivo(item.get("metodo", "api"), max_len=12, fallback="api")
                    ultimo_seg = item.get("url", "").split("?")[0].rstrip("/").split("/")[-1]
                    etiqueta_desc = sanitizar_nombre_archivo(ultimo_seg, max_len=28, fallback="")
                else:
                    etiqueta_tipo = sanitizar_nombre_archivo(item.get("tipo_accion", "paso"), max_len=16, fallback="paso")
                    etiqueta_desc = sanitizar_nombre_archivo(item.get("descriptor_legible", ""), max_len=30, fallback="")

                sufijo = f"_{etiqueta_desc}" if etiqueta_desc else ""
                nombre_shot = f"paso_{idx + 1:02d}_{etiqueta_tipo}{sufijo}{ext}"
                destino_shot = os.path.join(dir_capturas, nombre_shot)
                try:
                    shutil.copy2(origen, destino_shot)
                    rel_path = f"capturas/{nombre_shot}"
                    item["captura_relativa"] = rel_path
                    archivos_generados.append(rel_path)
                    total_capturas += 1
                except Exception as ex:
                    advertencias.append(f"No se pudo copiar la captura del paso #{idx + 1}: {ex}")

    # Limpiamos claves puramente internas en las copias JSON (manteniendo toda la metadata útil)
    items_json_limpios = []
    for item in items_export:
        copia_json = {k: v for k, v in item.items() if k != "step_uid"}
        items_json_limpios.append(copia_json)

    # 2. Generar código Python
    if incluir_codigo:
        try:
            if es_api:
                ruta_py = os.path.join(carpeta_destino, "flujo_unificado.py")
                generar_script_unificado(
                    items_export,
                    nombre_archivo=ruta_py,
                    parametrizar=opciones.get("parametrizar", True),
                )
                archivos_generados.append("flujo_unificado.py")
            else:
                ruta_py = os.path.join(carpeta_destino, "automatizacion_dom.py")
                generar_script_automatizacion_dom(
                    items_export,
                    nombre_archivo=ruta_py,
                    parametrizar=opciones.get("parametrizar", True),
                    storage_state=opciones.get("storage_state", ""),
                    incluir_trace=opciones.get("incluir_trace_en_codigo", False),
                    incluir_video=opciones.get("incluir_video_en_codigo", False),
                    incluir_screenshots=opciones.get("incluir_screenshots_en_codigo", False),
                    modo_resiliente=opciones.get("modo_resiliente", True),
                    http_user=opciones.get("http_user", ""),
                    http_password=opciones.get("http_password", ""),
                )
                archivos_generados.append("automatizacion_dom.py")
        except Exception as ex:
            advertencias.append(f"Error generando el script Python: {ex}")

    # 3. Exportar JSON de acciones / peticiones
    if incluir_json:
        try:
            if es_api:
                nombre_json = "peticiones_api.json"
                ruta_json = os.path.join(carpeta_destino, nombre_json)
                with open(ruta_json, "w", encoding="utf-8") as f:
                    json.dump(items_json_limpios, f, indent=4, ensure_ascii=False)
            else:
                nombre_json = "selectores_capturados.json"
                ruta_json = os.path.join(carpeta_destino, nombre_json)
                generar_lista_selectores_json(items_json_limpios, nombre_archivo=ruta_json)
            archivos_generados.append(nombre_json)
        except Exception as ex:
            advertencias.append(f"Error exportando archivo JSON principal: {ex}")

    # 4. Exportar JSON de elementos involucrados (modo DOM)
    if (not es_api) and incluir_elementos_json and elementos_involucrados:
        try:
            indices_originales = {item.get("original_index") for item in items_export if "original_index" in item}
            elementos_filtrados = []
            for elem in elementos_involucrados:
                pasos_elem = elem.get("pasos_asociados", [])
                if not indices_originales or any(p in indices_originales for p in pasos_elem):
                    elementos_filtrados.append(elem)
            if not elementos_filtrados:
                elementos_filtrados = list(elementos_involucrados)

            ruta_elem_json = os.path.join(carpeta_destino, "elementos_involucrados.json")
            with open(ruta_elem_json, "w", encoding="utf-8") as f:
                json.dump(elementos_filtrados, f, indent=4, ensure_ascii=False)
            archivos_generados.append("elementos_involucrados.json")
        except Exception as ex:
            advertencias.append(f"Error exportando catálogo de elementos: {ex}")

    # 5. Exportar reporte legible (.txt)
    if incluir_txt:
        try:
            if es_api:
                nombre_txt = "reporte_apis.txt"
                generar_reporte_apis_txt(items_export, nombre_archivo=os.path.join(carpeta_destino, nombre_txt))
            else:
                nombre_txt = "reporte_selectores.txt"
                generar_reporte_selectores_txt(items_export, nombre_archivo=os.path.join(carpeta_destino, nombre_txt))
            archivos_generados.append(nombre_txt)
        except Exception as ex:
            advertencias.append(f"Error generando reporte de texto: {ex}")

    # 6. Copiar video(s) de la sesión
    if incluir_video and rutas_videos:
        videos_existentes = [v for v in rutas_videos if v and os.path.exists(v) and os.path.getsize(v) > 0]
        if videos_existentes:
            dir_video = os.path.join(carpeta_destino, "video")
            os.makedirs(dir_video, exist_ok=True)
            for idx_v, ruta_v in enumerate(videos_existentes, 1):
                ext = os.path.splitext(ruta_v)[1] or ".webm"
                nombre_v = f"grabacion_sesion{ext}" if len(videos_existentes) == 1 else f"grabacion_sesion_{idx_v}{ext}"
                destino_v = os.path.join(dir_video, nombre_v)
                try:
                    shutil.copy2(ruta_v, destino_v)
                    archivos_generados.append(f"video/{nombre_v}")
                    total_videos += 1
                except Exception as ex:
                    advertencias.append(f"No se pudo copiar el video '{os.path.basename(ruta_v)}': {ex}")

    # 7. Copiar traza de Playwright (trace.zip)
    if incluir_trace and ruta_trace and os.path.exists(ruta_trace):
        try:
            destino_trace = os.path.join(carpeta_destino, "trace.zip")
            shutil.copy2(ruta_trace, destino_trace)
            archivos_generados.append("trace.zip")
            incluyo_trace = True
        except Exception as ex:
            advertencias.append(f"No se pudo copiar la traza trace.zip: {ex}")

    # 8. Generar archivo resumen / índice de la exportación
    try:
        ahora_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        resumen_lineas = [
            "=" * 72,
            "        RESUMEN DE EXPORTACIÓN - PLAYWRIGHT API CAPTURER",
            "=" * 72,
            f"Fecha y hora      : {ahora_str}",
            f"Modo de captura   : {modo}",
            f"URL objetivo      : {opciones.get('url_objetivo') or '<No especificada>'}",
            f"Elementos/Pasos   : {len(items_export)}",
            f"Capturas incluidas: {total_capturas}",
            f"Videos incluidos  : {total_videos}",
            f"Traza incluida    : {'Sí (trace.zip)' if incluyo_trace else 'No'}",
            "",
            "ARCHIVOS GENERADOS EN ESTA CARPETA:",
        ]
        for arch in archivos_generados:
            resumen_lineas.append(f"  - {arch}")
        resumen_lineas.append("  - resumen_exportacion.txt")

        if advertencias:
            resumen_lineas.append("")
            resumen_lineas.append("ADVERTENCIAS:")
            for adv in advertencias:
                resumen_lineas.append(f"  ! {adv}")

        resumen_lineas.append("")
        resumen_lineas.append("CÓMO USAR LOS ARCHIVOS:")
        if es_api and incluir_codigo:
            resumen_lineas.append("  • Ejecutar flujo API : python flujo_unificado.py")
        elif (not es_api) and incluir_codigo:
            resumen_lineas.append("  • Ejecutar script RPA: python automatizacion_dom.py")
        if incluyo_trace:
            resumen_lineas.append("  • Abrir traza visual : playwright show-trace trace.zip")
        if total_capturas > 0:
            resumen_lineas.append("  • Revisar evidencia  : Abrir carpeta capturas/")
        if total_videos > 0:
            resumen_lineas.append("  • Ver grabación      : Abrir carpeta video/")

        ruta_resumen = os.path.join(carpeta_destino, "resumen_exportacion.txt")
        with open(ruta_resumen, "w", encoding="utf-8") as f:
            f.write("\n".join(resumen_lineas) + "\n")
        archivos_generados.append("resumen_exportacion.txt")
    except Exception as ex:
        advertencias.append(f"No se pudo escribir resumen_exportacion.txt: {ex}")

    return {
        "carpeta": carpeta_destino,
        "archivos_generados": archivos_generados,
        "total_capturas": total_capturas,
        "total_videos": total_videos,
        "incluyo_trace": incluyo_trace,
        "advertencias": advertencias,
    }
