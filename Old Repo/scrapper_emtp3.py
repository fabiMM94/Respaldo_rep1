import datetime as dt
from datetime import datetime
import time
import pandas as pd
from pathlib import Path
import requests
from selenium import webdriver  # type: ignore
from selenium.webdriver.common.by import By  # type: ignore
from selenium.webdriver.support.ui import WebDriverWait  # type: ignore
from selenium.webdriver.chrome.options import Options  # type: ignore
from tkinter import Tk, filedialog
from selenium.webdriver.remote.webelement import WebElement  # type: ignore
import logging
import os

# import fitz  # PyMuPDF
import fitz  # type: ignore # PyMuPDF
import re
import google.generativeai as genai  # type: ignore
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

# ResourceExhausted es el error más común para cuotas/límites.
# APIError ya no existe en el paquete genai actual, ResourceExhausted y otros la reemplazan.


# ------------------------------------------------------------------------------------------------------
class FlushFileHandler(logging.FileHandler):
    def __init__(self, filename, mode="a", encoding=None, delay=False, errors=None):
        super().__init__(filename, mode, encoding, delay, errors)

    def emit(self, record):
        super().emit(record)
        self.flush()

    @classmethod
    def setup_logging(cls, log_path):
        logging.basicConfig(
            level=logging.INFO,
            format="%(message)s",
            handlers=[
                cls(log_path, mode="w", encoding="utf-8"),
                logging.StreamHandler(),
            ],
        )


class WebConfig:
    def __init__(self):
        self.chrome_options = Options()

    def set_options(self):
        self.chrome_options.add_argument("--window-size=800,650")
        self.chrome_options.add_argument("--disable-popup-blocking")
        self.chrome_options.add_argument("--disable-extensions-file-access-check")
        self.chrome_options.add_argument("--allow-running-insecure-content")


class DirectoryHandler:
    def __init__(self):
        pass

    def select_file(self, file_path=None, message_title=None) -> Path | None:
        root = Tk()
        root.withdraw()
        while not file_path:
            selected_file = filedialog.askopenfilename(title=message_title)
            if selected_file != "":
                file_path = selected_file
            else:
                break
        root.destroy()
        self.file_selected = Path(file_path) if file_path else None
        return self.file_selected

    def select_folder(self, folder=None, message_title=None) -> Path | None:
        root = Tk()
        root.withdraw()
        while not folder:
            selected_folder = filedialog.askdirectory(title=message_title)
            if selected_folder != "":
                folder = selected_folder
        root.destroy()
        self.root_folder = Path(folder) if folder else None
        return self.root_folder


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


class WebBrowser:
    signin_url = "https://correspondencia.coordinador.cl/login?next=%2Fcorrespondencia%2Fshow%2Frecibido%2F681a3bf43563574dd6dd83ad"
    search_url = "https://correspondencia.coordinador.cl/correspondencia/busqueda"
    annex_black_list = ["DE07068-25"]

    def __init__(self):
        self.driver = webdriver.Chrome(options=Options())
        self.wait = WebDriverWait(self.driver, 10)
        self.session = requests.Session()
        self.df_Msg = None

    def start_chrome(self):
        self.open_web_page(self.signin_url)
        input("Press ENTER after signing in: ")
        logging.info("✓ Correct logic, continuing with the process...")
        pass

    def go_search_url(self):
        self.open_web_page(self.search_url)

    def open_web_page(self, url) -> bool:
        try:
            logging.info(f"🌐 Opening page: {url}")
            self.driver.get(url)
            time.sleep(2)  # Wait for page to load
            return True
        except Exception as e:
            logging.info(f"❌ Error opening page: {e}")
            return False

    def transfer_cookies_to_session(self):
        """Transfer cookies from Selenium to requests session for authenticated downloads"""
        try:
            selenium_cookies = self.driver.get_cookies()
            for cookie in selenium_cookies:
                self.session.cookies.set(cookie["name"], cookie["value"])
            # logging.info("✓ Cookies transferred successfully")
        except Exception as e:
            logging.info(f"⚠️ Error transferring cookies: {e}")

    def go_to_nextpage(self) -> None:
        active_page_element = self.driver.find_element(
            By.XPATH, "//li[@class='active']/a"
        )
        current_page = active_page_element.text.strip()
        last_page_link = self.driver.find_element(
            By.XPATH,
            "//ul[@class='pagination']/li[position()=last()-1]/a[not(contains(text(), '&raquo;'))]",
        )
        last_page = last_page_link.text.strip()
        next_page = int(current_page) + 1

        logging.info(f"Processing page {current_page}")
        if int(last_page) == int(current_page):
            logging.info("You are in the last page")
        else:
            next_page_link = self.driver.find_element(
                By.XPATH, f"//ul[@class='pagination']/li/a[text()='{next_page}']"
            )
            next_page_link.click()

    def get_page_ids_and_urls(self, option: int) -> tuple[list[str], list[str]]:
        page_ids = []
        page_urls = []

        if (
            option == 1
        ):  # obtiene id y url de una carta que tiene muchos links de respondido por
            url_web_element = self.driver.find_elements(
                By.XPATH, "//a[span[@class='fa fa-envelope-o']]"
            )
            for element in url_web_element:
                correlativo = element.text.strip()
                page_ids.append(correlativo)
                url = element.get_attribute("href")
                if self.check_if_id_in_Msg(
                    correlativo=correlativo, df_Msg_table=self.df_Msg
                ):
                    continue
                else:
                    page_ids.append(correlativo)
                    page_urls.append(url)
            return page_ids, page_urls

        elif option == 2:  # obtiene id y url de la pagina de busqueda
            result_rows = self.driver.find_elements(
                By.CSS_SELECTOR, "table.table-hover tbody tr"
            )
            if not result_rows:
                logging.info("⚠️ No se encontraron resultados en la tabla")
                return page_ids, page_urls

            for row in result_rows:
                cells = row.find_elements(By.TAG_NAME, "td")
                correlativo_element = cells[0].find_element(By.TAG_NAME, "a")
                row_id = correlativo_element.text.strip()
                row_url = correlativo_element.get_attribute("href")

                if self.check_if_id_in_Msg(
                    correlativo=row_id, df_Msg_table=self.df_Msg
                ):
                    continue
                else:
                    page_ids.append(row_id)
                    page_urls.append(row_url)
            print(page_ids)
            return page_ids, page_urls

    def get_individual_data(
        self, folder: Path, save_attachments: bool, by: str
    ) -> tuple[str, datetime, str, dict, str]:

        attach_dict = {"Correlativo": [], "Anexo": []}
        links_dict = {"Correlativo": [], "Enlace": []}

        (letter_id, date, company, response_required, attach_fields) = (
            self.get_fields_from_individual_letter()
        )

        confidential = self.check_confidential()
        logging.info(f"■ Checking letter {letter_id}, from {by}")

        attachments = []
        count = 1
        N_attachs = len(attach_fields)
        for attach in attach_fields:
            # verificar que attachments exista
            attach_file_name = attach.text.strip()  # obtener file_name del attachment
            attach_file_url = attach.get_attribute("href")
            attach_dict["Correlativo"].append(letter_id)
            attach_name_fixed = attach_file_name.replace("Descargar Anexo", "").strip()
            attach_dict["Anexo"].append(attach_name_fixed)

            if save_attachments and (letter_id not in self.annex_black_list):
                self.transfer_cookies_to_session()
                response = self.session.get(attach_file_url, verify=False)
                if response.status_code == 200:
                    attach_name_fixed = attach_file_name.replace(
                        "Descargar Anexo", ""
                    ).strip()
                    saving_folder = folder / letter_id
                    logging.info(
                        f"Download attachment {count}/{N_attachs}: {attach_name_fixed}"
                    )
                    Path(saving_folder).mkdir(exist_ok=True)
                    with open(saving_folder / attach_name_fixed, "wb") as f:
                        f.write(response.content)
                    attachments.append(attach_name_fixed)
                    count = count + 1

        flag_saved_pdf = False
        try:
            pdf_document = self.driver.find_element(By.ID, "download_file")
            pdf_document_url = pdf_document.get_attribute("href")
            self.transfer_cookies_to_session()
            response_pdf = self.session.get(pdf_document_url, verify=False)

            if response_pdf.status_code == 200:
                pdf_filename = f"{letter_id}.pdf"
                pdf_filepath = folder / pdf_filename
                logging.info(f"Download PDF {pdf_filename}")
                folder.mkdir(parents=True, exist_ok=True)
                with open(pdf_filepath, "wb") as f:
                    f.write(response_pdf.content)

            flag_saved_pdf = True
        except:
            try:
                alert = self.driver.find_element(
                    By.CSS_SELECTOR, ".alert.alert-warning"
                )
                logging.info(f"⚠️ The letter {letter_id} is confidential")
            except:
                logging.info(
                    f" ✕ It was not possible to download the letter {letter_id}"
                )
        letter_responde = ""
        ai = IAHandler(api_key="AIzaSyAw7Fc1_6yi65sH4Ef8Niqc3SGSydND1vs")
        ai_result = ""
        if flag_saved_pdf:
            handler = PdfHandler()
            links: list = handler.get_pdf_links(pdf_filepath)
            letter_responde = ""  # handler.get_letter_response(pdf_filepath)
            if links:
                for link in links:
                    links_dict["Correlativo"].append(letter_id)
                    links_dict["Enlace"].append(link)
            ai_result = ai.process__pdf_with_AI(pdf_file_path=pdf_filepath)

        return (
            letter_id,
            date,
            company,
            attach_dict,
            confidential,
            links_dict,
            letter_responde,
            response_required,
            ai_result,
        )

    def get_fields_from_individual_letter(
        self,
    ) -> tuple[WebElement, WebElement, WebElement, list[WebElement]]:

        letter_id_field = self.driver.find_element(
            By.XPATH, "//dt[contains(text(), 'Nº Envío')]/following-sibling::dd"
        )
        date_field = self.driver.find_element(
            By.XPATH, "//dt[contains(text(), 'Fecha Envío:')]/following-sibling::dd"
        )
        company_field = self.driver.find_element(
            By.XPATH, "//dt[contains(text(), 'Empresa:')]/following-sibling::dd"
        )
        response_required = self.driver.find_element(
            By.XPATH,
            "//dt[contains(text(), 'Requiere respuesta:')]/following-sibling::dd",
        ).text

        self.driver.execute_script(
            "window.scrollTo(0, document.body.scrollHeight);"
        )  # Scroll hasta el final de la pagina
        time.sleep(1)
        attach_fields = self.driver.find_elements(
            By.XPATH,
            "//a[contains(@href, '/cartas/download_anexos/') or contains(text(), 'Descargar Anexo')]",
        )

        letter_id = letter_id_field.text.strip()
        date = datetime.strptime(date_field.text.strip(), "%d/%m/%Y %H:%M:%S")
        company = company_field.text.strip()
        response_required = self.check_response_required(response_required)

        return letter_id, date, company, response_required, attach_fields

    def get_last_page_number(self):
        last_page_link = self.driver.find_element(
            By.XPATH,
            "//ul[@class='pagination']/li[position()=last()-1]/a[not(contains(text(), '&raquo;'))]",
        )
        last_page = last_page_link.text.strip()
        return int(last_page)

    def check_if_id_in_Msg(self, correlativo: str, df_Msg_table: pd.DataFrame):  # NUEVO
        Msg_ids = list(df_Msg_table["ExternalID"])
        if correlativo in Msg_ids:
            return True
        else:
            return False

    def set_Msg_table(self, df_Msg_table: pd.DataFrame) -> pd.DataFrame:  # Nuevo
        self.df_Msg = df_Msg_table

    def get_data_by_answers_and_kw(
        self,
        source_ids: str | list[str] = None,
        key_words: str | list[str] = None,
        initial_date: datetime = None,
        final_date: datetime = None,
        save_attachs: bool = False,
        folder: Path = None,
    ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:

        if isinstance(source_ids, str):
            source_ids = [source_ids]
        elif isinstance(source_ids, list):
            pass
        elif not source_ids:
            source_ids = []
        else:
            exit()

        if isinstance(key_words, str):
            key_words = [key_words]
        elif isinstance(key_words, list):
            pass
        elif not key_words:
            key_words = []
        else:
            exit()

        if initial_date and not final_date:
            final_date = dt.date.today()
        elif not initial_date and final_date:
            initial_date = dt.date(1980, 1, 1)
        elif initial_date and final_date:
            pass
        elif not initial_date and not final_date:
            initial_date = dt.date(1980, 1, 1)
            final_date = dt.date.today()
        else:
            logging.info("Wrong formats entered for dates.")
            exit()

        letters = {
            "Correlativo": [],
            "Fecha": [],
            "Empresa": [],
            "Anexos": [],
            "Enlaces": [],
            "Confidencial": [],
            "RequiereRespuesta": [],
            "Envía Modelo": [],
            "Solicita Prórroga": [],
            "Otra Respuesta": [],
        }
        attachments = {"Correlativo": [], "Anexo": []}
        replies_to = {"Correlativo": [], "Responde_a": []}
        links = {"Correlativo": [], "Enlace": []}

        for source_id in source_ids:
            logging.info("============================================")
            logging.info(f"Analyzing the letter {source_id}")
            logging.info("============================================")
            answer_ids = []
            answer_urls = []

            source_url = f"https://correspondencia.coordinador.cl/correspondencia/busqueda?query=+{source_id}&period=&doc_type=E"  # Type=E : Enviada por el CEN
            self.driver.get(source_url)
            # tbody = self.driver.find_element(By.TAG_NAME, "tbody")
            # link = tbody.find_element(By.LINK_TEXT, source_id)
            link = self.driver.find_element(By.LINK_TEXT, source_id)
            link.click()
            self.transfer_cookies_to_session()

            answer_ids, answer_urls = self.get_page_ids_and_urls(1)
            # agrego a diccionario de responde a
            replies_to["Correlativo"].extend(answer_ids)
            replies_to["Responde_a"].extend([source_id] * len(answer_ids))

            # buscar respuestas a source_id (por ahora siempre cartas enviadas)
            # hacer un get de todas las respuestas (answer_ids, answer_url)
            logging.info(" ■ ■ Letters checking process started....■ ■")
            for id, url in zip(answer_ids, answer_urls):
                if id not in letters["Correlativo"]:

                    self.driver.get(url)
                    by = f"answers to letter {source_id}"
                    (
                        letter_id,
                        date,
                        company,
                        attach_dict,
                        confidential,
                        links_dict,
                        letter_responde,
                        response_required,
                        ai_result,
                    ) = self.get_individual_data(folder, save_attachs, by)
                    envia_modelo, solicita_prorroga, otra_respuesta = (
                        self.get_AI_response_flags(ai_result)
                    )

                    letters["Correlativo"].append(letter_id)
                    letters["Fecha"].append(date)
                    letters["Empresa"].append(company)
                    letters["Anexos"].append(len(attach_dict["Anexo"]))
                    letters["Enlaces"].append(len(links_dict["Enlace"]))
                    letters["Confidencial"].append(confidential)
                    letters["RequiereRespuesta"].append(response_required)
                    letters["Envía Modelo"].append(envia_modelo)
                    letters["Solicita Prórroga"].append(solicita_prorroga)
                    letters["Otra Respuesta"].append(otra_respuesta)

                    attachments["Correlativo"].extend(attach_dict["Correlativo"])
                    attachments["Anexo"].extend(attach_dict["Anexo"])

                    links["Correlativo"].extend(links_dict["Correlativo"])
                    links["Enlace"].extend(links_dict["Enlace"])

        for kw in key_words:
            search_ids = []
            search_urls = []
            logging.info("============================================")
            logging.info(f"Analyzing the keyword {kw}")
            logging.info("============================================")
            # search_pages = 2  # para pequeña prueba

            if initial_date and final_date:
                d_i, m_i, y_i = initial_date.day, initial_date.month, initial_date.year
                d_f, m_f, y_f = final_date.day, final_date.month, final_date.year
                search_url = f"https://correspondencia.coordinador.cl/correspondencia/busqueda?query={kw}&period={d_i:02}%2F{m_i:02}%2F{y_i}+-+{d_f:02}%2F{m_f:02}%2F{y_f}&doc_type=R"
            else:
                search_url = f"https://correspondencia.coordinador.cl/correspondencia/busqueda?query={kw}&period=&doc_type=R"

            self.driver.get(search_url)
            search_pages = self.get_last_page_number()
            # hacer método para extraer toda las páginas de la búsqueda
            for page in range(search_pages):
                # hacer un get de todos los resultados (answer_ids, answer_url)
                page_ids, page_urls = self.get_page_ids_and_urls(2)
                search_ids.extend(page_ids)
                search_urls.extend(page_urls)
                self.go_to_nextpage()

            logging.info(" ■ ■ Letters checking process started....■ ■")

            for id, url in zip(search_ids, search_urls):
                if id not in letters["Correlativo"]:
                    self.driver.get(url)
                    by = f"keyword {kw}"
                    (
                        letter_id,
                        date,
                        company,
                        attach_dict,
                        confidential,
                        links_dict,
                        letter_responde,
                        response_required,
                        ai_result,
                    ) = self.get_individual_data(folder, save_attachs, by)
                    envia_modelo, solicita_prorroga, otra_respuesta = (
                        self.get_AI_response_flags(ai_result)
                    )
                    replies_to_text = self.get_replies_to()

                    letters["Correlativo"].append(letter_id)
                    letters["Fecha"].append(date)
                    letters["Empresa"].append(company)
                    letters["Anexos"].append(len(attach_dict["Anexo"]))
                    letters["Enlaces"].append(len(links_dict["Enlace"]))
                    letters["Confidencial"].append(confidential)
                    letters["RequiereRespuesta"].append(response_required)
                    letters["Envía Modelo"].append(envia_modelo)
                    letters["Solicita Prórroga"].append(solicita_prorroga)
                    letters["Otra Respuesta"].append(otra_respuesta)

                    attachments["Correlativo"].extend(attach_dict["Correlativo"])
                    attachments["Anexo"].extend(attach_dict["Anexo"])

                    links["Correlativo"].extend(links_dict["Correlativo"])
                    links["Enlace"].extend(links_dict["Enlace"])

                    replies_to["Correlativo"].append(id)
                    replies_to["Responde_a"].append(replies_to_text)

        letters = pd.DataFrame(letters)
        # Convertir columnas a booleano
        bool_columns = ["Envía Modelo", "Solicita Prórroga", "Otra Respuesta"]
        for col in bool_columns:
            letters[col] = letters[col].astype(bool)
        logging.info("============================================")
        logging.info(" Process Finished ")
        logging.info("============================================")

        return (
            letters,
            pd.DataFrame(attachments),
            pd.DataFrame(replies_to),
            pd.DataFrame(links),
        )

    def check_confidential(self):
        try:
            alert = self.driver.find_element(By.CSS_SELECTOR, ".alert.alert-warning")
            if "confidencial" in alert.text.lower():
                return True
        except:
            return False

    def check_response_required(self, response_required: str):
        if response_required == "No requiere respuesta":
            return False
        elif response_required == "Sí requiere respuesta":
            response_required == True
            return True
        else:
            return ""

    def get_replies_to(self) -> str:
        try:
            element = self.driver.find_element(
                By.XPATH,
                "//dt[contains(text(), 'Responde a:')]/following-sibling::dd//a",
            )
            text = element.text.strip()
            return str(text)
        except:
            return ""

    def get_AI_response_flags(self, output_text):
        if output_text == "Envía modelo":
            envia_modelo = True
            solicita_prorroga = False
            otra_respuesta = False
        elif output_text == "Solicita Prórroga":
            envia_modelo = False
            solicita_prorroga = True
            otra_respuesta = False
        else:
            envia_modelo = False
            solicita_prorroga = False
            otra_respuesta = True
        return envia_modelo, solicita_prorroga, otra_respuesta


class CsvHandler:
    def __init__(self):
        pass

    def create_all_output_csv(
        self,
        root_folder: Path,
        df_letters: pd.DataFrame,
        df_attachments: pd.DataFrame,
        df_replies_to: pd.DataFrame,
        df_urls: pd.DataFrame,
    ):
        self.create_letter_csv(root_folder, df_letters)
        self.create_attach_csv(root_folder, df_attachments)
        self.create_resplies_to_csv(root_folder, df_replies_to)
        self.create_url_csv(root_folder, df_urls)

    def create_letter_csv(self, root_folder: Path, letters: pd.DataFrame):
        letter_file = root_folder / "cartas.csv"
        self.combine_csv(old_csv_file=letter_file, new_data=letters)

    def create_attach_csv(self, root_folder: Path, attachments: pd.DataFrame):
        attach_file = root_folder / "adjunto.csv"
        self.combine_csv(old_csv_file=attach_file, new_data=attachments)

    def create_url_csv(self, root_folder: Path, urls: pd.DataFrame):
        url_file = root_folder / "enlaces.csv"
        self.combine_csv(
            old_csv_file=url_file, new_data=urls, column="Enlace", drop_duplicates=1
        )

    def create_resplies_to_csv(self, root_folder: Path, replies_to: pd.DataFrame):
        replies_to_file = root_folder / "responde_a.csv"
        self.combine_csv(
            old_csv_file=replies_to_file,
            new_data=replies_to,
            column="Correlativo",
            drop_duplicates=1,
        )

    def combine_csv(self, old_csv_file, new_data, column=None, drop_duplicates=0):
        if old_csv_file.exists():
            old_data_file = pd.read_csv(old_csv_file, encoding="utf-8-sig")
            combined_file = pd.concat([old_data_file, new_data], ignore_index=True)
        else:
            combined_file = new_data
        if drop_duplicates == 1:
            combined_file = combined_file.drop_duplicates(subset=[column])
        combined_file.to_csv(
            old_csv_file, index=False, encoding="utf-8-sig", lineterminator="\n"
        )


class IAHandler:
    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash"):
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(model_name)

    def ask_ia(self, text: str) -> str:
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

    def classify_pdf(self, pdf_path: Path) -> str:
        pdf = PdfHandler()
        text = pdf.extract_text_from_pdf(pdf_path)
        result = self.ask_ia(text)
        return self.get_response_text(result.strip())

    def process_folder_with_ia3(
        self, root_folder: Path, letter_csv: Path
    ) -> pd.DataFrame:
        print("----------------------------------------------")
        print("Comienza el analisis de la iA utilizando Gemini")
        print("----------------------------------------------")
        pdf = PdfHandler()
        pdf_files = list(root_folder.glob("*.pdf"))
        df_letter = pd.read_csv(letter_csv)

        output_csv_path = root_folder / "cartas.csv"

        try:
            for pdf_file in pdf_files:
                correlative = pdf_file.stem
                condition = df_letter["Correlativo"] == correlative

                # Omitir cartas ya revisadas
                if not self.is_empty_response(df_letter, correlative, condition):
                    print(f"La carta {correlative} ya está revisada.")
                    continue  # Pasar a la siguiente carta

                # --- LÓGICA DE REINTENTO PARA CADA CARTA ---
                Tries = 0
                while True:
                    print(f"Analizando: {pdf_file.name}")

                    try:
                        output_text = self.classify_pdf(pdf_file)
                        print("Clasificación:", output_text)
                        self.fill_dataframe_response(df_letter, condition, output_text)
                        break  # ¡Éxito! Pasa a la siguiente carta en el bucle

                    except ResourceExhausted as e:
                        # Este error suele indicar que se superó el límite por minuto (código 429)
                        print(f"\n🚨 LÍMITE ALCANZADO en {correlative}.")
                        print("💾 Guardando el avance CSV antes de  la pausa")
                        df_letter.to_csv(
                            output_csv_path, index=False, encoding="utf-8-sig"
                        )
                        wait_time = 61
                        print(
                            f"⏳ Esperando {wait_time} segundos antes de reintentar..."
                        )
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

            # Si el bucle 'for' termina sin errores, guarda el resultado final
            print("\n✅ Proceso de análisis completado con éxito. Guardando CSV final.")
            df_letter.to_csv(output_csv_path, index=False, encoding="utf-8-sig")

        except Exception:
            # Bloque de guardado de emergencia. Se ejecuta si se llama a 'raise' en cualquier momento.
            print(
                "\n💾 Guardando el avance del CSV final antes de detener el proceso..."
            )
            df_letter.to_csv(output_csv_path, index=False, encoding="utf-8-sig")
            print("💾 Avance guardado en:", output_csv_path)
            print("🛑 Proceso detenido debido a un error grave o de cuota diaria.")
            print(f"el correlativo {pdf_file} da error")
            raise  # Propaga la excepción para notificar al código llamador

        return df_letter

    def process__pdf_with_AI(self, pdf_file_path: Path) -> pd.DataFrame:
        correlative = pdf_file_path.stem
        print(f"■■ Gemini Analisis in {correlative}")
        # --- LÓGICA DE REINTENTO PARA CADA CARTA ---
        Tries = 0
        while True:
            try:
                output_text = self.classify_pdf(pdf_file_path)
                print("✅ Clasificación:", output_text)
                return output_text
            except ResourceExhausted as e:
                # Este error suele indicar que se superó el límite por minuto (código 429)
                print(f"\n🚨 LÍMITE ALCANZADO en {correlative}.")
                wait_time = 61
                print(f"⏳ Esperando {wait_time} segundos antes de reintentar...")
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

    def get_response_text(self, option: str) -> str:
        if option == "1":
            return "Solicita Prórroga"
        elif option == "2":
            return "Envía modelo"
        elif option == "3":
            return "Otra Respuesta"

    def is_empty_response(
        self, df_letter: pd.DataFrame, correlative: str, condition: pd.Series
    ):

        a = df_letter.loc[condition, "Envía Modelo"].iloc[0]
        b = df_letter.loc[condition, "Solicita Prórroga"].iloc[0]
        c = df_letter.loc[condition, "Otra Respuesta"].iloc[0]
        if pd.isna(a) == True and pd.isna(b) == True and pd.isna(c) == True:
            print(f"\nSe revisara con iA la carta {correlative}")
            return True
        else:
            # print(f"La carta {correlative} esta revisada")
            return False

    def fill_dataframe_response(
        self,
        df_letter: pd.DataFrame,
        condition: pd.Series,
        output_text: str,
    ):
        df_letter["Envía Modelo"] = df_letter["Envía Modelo"].astype("boolean")
        df_letter["Solicita Prórroga"] = df_letter["Solicita Prórroga"].astype(
            "boolean"
        )
        df_letter["Otra Respuesta"] = df_letter["Otra Respuesta"].astype("boolean")
        if output_text == "Envía modelo":
            df_letter.loc[condition, "Envía Modelo"] = True
            df_letter.loc[condition, "Solicita Prórroga"] = False
            df_letter.loc[condition, "Otra Respuesta"] = False
        elif output_text == "Solicita Prórroga":
            df_letter.loc[condition, "Envía Modelo"] = False
            df_letter.loc[condition, "Solicita Prórroga"] = True
            df_letter.loc[condition, "Otra Respuesta"] = False
        else:
            df_letter.loc[condition, "Envía Modelo"] = False
            df_letter.loc[condition, "Solicita Prórroga"] = False
            df_letter.loc[condition, "Otra Respuesta"] = True
