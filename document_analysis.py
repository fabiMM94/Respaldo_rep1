import time
import fitz
import re
import google.generativeai as genai
from google.api_core.exceptions import (
    ResourceExhausted,
    DeadlineExceeded,
    Aborted,
)  # Puedes usar solo ResourceExhausted si lo prefieres
from google.api_core.exceptions import (
    ResourceExhausted,
    DeadlineExceeded,
    InternalServerError,
)
from pathlib import Path
import json


class PdfHandler:
    extension_list = []

    def __init__(self):
        self.url_pattern = re.compile(r"https?://[^\s<>\")']+", re.IGNORECASE)
        self.urls_blacklist = [
            "https://www.coordinador.cl/wp",
            "http://www.coordinador.cl/",
            "http://www.engie.cl/",
            "http://www.naturgy.com/",
            "http://www.barrickchile.com/",
            "http://www.atlasrenewableenergy.com/",
            "http://www.cerrodominador.com/",
            "mailto",
        ]
        self.incomplete_endings = (
            "?usp=shari",
            "?usp=sha",
            "?usp=shar",
            "?usp=s",
            "/drive/folders",
            "/file/d",
            "tenergia365-",
        )

    def get_pdf_links(self, pdf_path) -> list[str] | None:
        with fitz.open(pdf_path) as doc:
            for page_num, page in enumerate(doc, start=1):
                links = [link["uri"] for link in page.get_links() if "uri" in link]
                text_urls = self.url_pattern.findall(page.get_text())
                urls = list(dict.fromkeys(links + text_urls)) or None

        if urls:
            urls = [s for s in urls if not any(sub in s for sub in self.urls_blacklist)]
            urls = [url for url in urls if not url.endswith(self.incomplete_endings)]
        return urls

    def extract_text_from_pdf(self, pdf_path: Path) -> str:
        text = ""
        with fitz.open(pdf_path) as doc:
            for page in doc:
                text += page.get_text("text")
        return text.strip()

    def get_pdf_paths_from_folder(folder_path: str | Path) -> list[Path]:
        """Recibe una carpeta y devuelve una lista con las rutas de todos los PDFs que contiene."""
        folder = Path(folder_path)

        if not folder.exists():
            raise FileNotFoundError(f"La carpeta no existe: {folder}")

        if not folder.is_dir():
            raise NotADirectoryError(f"No es una carpeta válida: {folder}")

        pdf_paths = []

        for file in folder.iterdir():
            if file.is_file() and file.suffix.lower() == ".pdf":
                pdf_paths.append(file)

        return pdf_paths


class AIHandler:

    ai_analysis = {
        "AiExtensionRequest": False,
        "AiModelSubmission": False,
        "AiDifferentTopic": False,
    }

    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash"):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(model_name)

    def ai_run_classification_prompt(self, text: str) -> str:  # ask_ia antiguo
        if not text.strip():
            return "⚠️ El PDF no contiene texto legible."

        prompt = f"""
        Clasifica este texto en una categoría:

        1. Prórroga → solicita más plazo, prórroga, estiman o proponen nuevas fechas.
        2. Documentación → adjunta o envía archivos, documentos o enlaces.
        3. Otro → cualquier otro caso.

        Responde solo con 1, 2 o 3.
        Texto:
        {text}
        """
        start = time.time()
        response = self.model.generate_content(prompt)
        elapsed = time.time() - start
        print(f"⏱ Tiempo de respuesta: {elapsed:.2f} segundos")

        return response.text

    def ai_run_classification_prompt2(self, text: str) -> str:
        if not text.strip():
            print("⚠️ El PDF no contiene texto legible.")
            return None

        prompt = f"""
        Clasifica el texto segun estas opciones:

        Categorías:
        1. Prórroga → el texto solicita más plazo, prórroga o nuevas fechas.
        2. Documentación → adjunta o envía archivos, documentos o enlaces.
        3. Otro → (incluye consultas técnicas, aclaraciones, comentarios, dudas o explicaciones sobre el modelo; NO cuenta como entrega del modelo).

        Reglas:
        - Responde SOLO con: 1, 2, 3 o 1,2
        - No permitas combinaciones como: 1,3 — 2,3 — 1,2,3
        - Si solo adjuntan aclaraciones o preguntas (NO el modelo EMT/EMTP), debe ser 3.

        Texto:
        {text}
        """

        start = time.time()
        response = self.model.generate_content(prompt)
        elapsed = time.time() - start
        print(f"⏱ Response time: {elapsed:.2f} seg")

        response_text = response.text.strip()
        return response_text

    def ai_run_pdf_classification(self, pdf_path: Path) -> str:  # classify_pdf antiguo
        pdf = PdfHandler()
        text = pdf.extract_text_from_pdf(pdf_path)
        result = self.ai_run_classification_prompt2(text)
        # return self.get_option_text(result.strip())
        result = self.ai_classification_to_analysis(result)
        return result

    def ai_run_full_letter_classification(
        self, pdf_file_path: Path
    ) -> str:  # process_single_pdf antiguo

        correlative = pdf_file_path.stem
        print(f"■■ Gemini analysis in {correlative}")
        # --- LÓGICA DE REINTENTO PARA CADA CARTA ---
        Tries = 0
        while True:
            try:
                # output_text = self.classify_pdf(pdf_file_path)
                output_text = self.ai_run_pdf_classification(pdf_file_path)
                print("✅ Clasification:", output_text)
                return output_text
            except ResourceExhausted as e:
                # Este error suele indicar que se superó el límite por minuto (código 429)
                print(f"\n🚨 LÍMITE ALCANZADO en {correlative}.")
                wait_time = 61
                print(f"⏳ Waiting {wait_time} seg before star again...")
                Tries = Tries + 1
                if Tries < 2:
                    time.sleep(wait_time)
                    # Después de la espera, el bucle 'while True' reintentará la misma carta.
                    continue
                else:
                    print("Muchos intentos realizados, el programa se cerrará")
                    exit()
            except DeadlineExceeded as e:
                #  Otros errores modelo no existe, error interno 500, etc
                # Guardamos el avance y DETENEMOS el proceso por completo.
                print(f"\n❌ ERROR FATAL de la IA para {correlative}: {e}")
                raise  # Detiene todo el bucle 'for' y salta al 'except' externo

    # ----------------------------------------------

    def ai_classification_to_analysis(self, result_text: str) -> dict:
        """
        Convierte la respuesta del modelo (ej: '1', '1,2', '3')
        en un diccionario booleano con los tres flags.
        """
        if not result_text:
            # No hay texto legible en el PDF
            return {
                "AiExtensionRequest": False,
                "AiModelSubmission": False,
                "AiDifferentTopic": False,
            }

        categories = [int(x.strip()) for x in result_text.split(",")]

        return {
            "AiExtensionRequest": 1 in categories,
            "AiModelSubmission": 2 in categories,
            "AiDifferentTopic": 3 in categories,
        }


if __name__ == "__main__":
    import database as db
    import server_directories
    from inputs import InputData

    pdf = PdfHandler()
    db_conn = db.DatabaseConnection()
    dir = server_directories.Directories()
    letters_folder = dir.ReceivedMsg_folder_path

    msgs = db_conn.get_all_msgs()

    for row in msgs:

        if row["PdfInnerLink"] == None and row["Confidential"] != True:
            for letter in letters_folder.glob("*.pdf"):
                if row["Correlative"] == letter.stem:
                    msg_id = db_conn.get_MsgID_by_correlative(letter.stem)
                    url = pdf.get_pdf_links(letter)
                    if url:
                        db_conn.update_record_PdfInnerLink(msg_id, url[0])
                        print(f"✅ PDF link updated for MsgID {msg_id}: {url[0]}")
        if (
            row["AiExtensionRequest"] == None
            or row["AiModelSubmission"] == None
            or row["AiDifferentTopic"] == None
        ):
            for letter in letters_folder.glob("*.pdf"):
                if row["Correlative"] == letter.stem:
                    msg_id = db_conn.get_MsgID_by_correlative(letter.stem)
                    ai = AIHandler(InputData().API_key)
                    ia_result = ai.ai_run_full_letter_classification(letter)
                    db_conn.update_record_ai_analysis(msg_id, ia_result)
                    print(f"✅ AI analysis updated for MsgID {msg_id}: {ia_result}")

    # Convert letter to ASCII for AI analysis
    # Extract all web links from pdf
    # db_conn.update_ai_letter_status()
