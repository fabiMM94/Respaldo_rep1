import datetime as dt
from datetime import datetime
import time
from pathlib import Path
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.remote.webelement import WebElement
import logging
from server_directories import *
from queries_and_logs import *
from inputs import InputData
from database import DatabaseConnection
import urllib3
from selenium.webdriver.support import expected_conditions as EC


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

        # 🔧 Fixes the Chrome GCM/DEPRECATED_ENDPOINT warning
        self.chrome_options.add_argument(
            "--disable-features=OptimizationGuideModelDownloading"
        )

        # 🔧 Removes the typical ChromeDriver console logging
        self.chrome_options.add_experimental_option(
            "excludeSwitches", ["enable-logging"]
        )


class EmtpWebScrapper:
    signin_url = "https://correspondencia.coordinador.cl/login?next=%2Fcorrespondencia%2Fshow%2Frecibido%2F681a3bf43563574dd6dd83ad"
    search_url = "https://correspondencia.coordinador.cl/correspondencia/busqueda"

    black_list_sent_msg = []
    black_list_received_msg = []
    from document_analysis import PdfHandler, AIHandler

    ai = AIHandler(InputData().API_key)
    pdf = PdfHandler()

    def __init__(self):
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        # self.driver = webdriver.Chrome(options=Options())
        # self.wait = WebDriverWait(self.driver, 10)
        # self.session = requests.Session()
        # self.df_Msg = None

        self.driver = None  # will be created in run()
        self.wait = None  # will be created after driver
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

    def save_msg_pdf(
        self, msg_record: RecordData, db_conn: DatabaseConnection, enable_AI: bool
    ) -> None:
        self.transfer_cookies_to_session()
        response = self.session.get(msg_record.Msg["PdfUrl"], verify=False)

        if response.status_code == 200:
            pdf_filename = f"{msg_record.Msg['ExternalMsgID']}.pdf"
            pdf_filepath = Directories().ReceivedMsg_folder_path / pdf_filename
            with open(pdf_filepath, "wb") as f:
                f.write(response.content)
            return pdf_filepath

    def save_msg_annex(self, annex_record: RecordData) -> None:
        self.transfer_cookies_to_session()
        response = self.session.get(annex_record.MsgAnnex["FileUrl"], verify=False)

        if response.status_code == 200:
            msg_annex_filename = annex_record.MsgAnnex["FileName"]
            msg_annex_parent_folder: Path = Directories().MsgAnnex_folder_path / str(
                annex_record.MsgAnnex["MsgAnnexID"]
            )
            msg_annex_filepath = msg_annex_parent_folder / msg_annex_filename

            msg_annex_parent_folder.mkdir(parents=True, exist_ok=True)
            with open(msg_annex_filepath, "wb") as f:
                f.write(response.content)

    def get_data_by_answers_and_kw(
        self, db_conn, logs: LogStructures, inputs: InputData, enable_AI: bool = False
    ) -> None:

        key_words = inputs.key_words
        source_ids = inputs.correlatives
        initial_date = inputs.initial_date
        final_date = inputs.final_date

        self.black_list_sent_msg = inputs.black_list_sent_msg
        self.black_list_received_msg = inputs.black_list_received_msg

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

        self.loop_through_answers(db_conn, logs, enable_AI, source_ids)
        self.loop_through_keywords(
            db_conn, logs, enable_AI, initial_date, final_date, key_words
        )

    def loop_through_answers(
        self,
        db_conn: DatabaseConnection,
        logs: LogStructures,
        enable_AI: bool = False,
        source_ids: list[str] = [],
    ) -> None:

        for source_id in source_ids:
            if source_id in self.black_list_sent_msg:
                logging.info(
                    f"⚠️ Message {source_id} is in the sent messages blacklist, skipping."
                )
                continue
            self.driver.get(
                f"https://correspondencia.coordinador.cl/correspondencia/busqueda?query=+{source_id}&period=&doc_type=E"
            )

            # link = self.driver.find_element(By.LINK_TEXT, source_id) #  Para presionar link rapido
            link = self.wait.until(  # Para esperar que el link sea clickeable
                EC.element_to_be_clickable(
                    (
                        By.XPATH,
                        f"//table[contains(@class, 'table-hover')]"
                        f"//td[1]/a[normalize-space(text())='{source_id}']",
                    )
                )
            )

            link.click()
            self.transfer_cookies_to_session()  # Accept cookies by default

            answer_ids, answer_urls = self.get_ids_and_urls_from_letter()
            self.loop_through_ids_urls(
                db_conn, logs, answer_ids, answer_urls, enable_AI
            )

    def loop_through_keywords(
        self,
        db_conn: DatabaseConnection,
        logs: LogStructures,
        enable_AI: bool = False,
        initial_date: dt.date | None = None,
        final_date: dt.date | None = None,
        key_words: list[str] = [],
    ) -> None:

        for kw in key_words:
            search_ids = []
            search_urls = []

            if initial_date and final_date:
                d_i, m_i, y_i = initial_date.day, initial_date.month, initial_date.year
                d_f, m_f, y_f = final_date.day, final_date.month, final_date.year
                search_url = f"https://correspondencia.coordinador.cl/correspondencia/busqueda?query={kw}&period={d_i:02}%2F{m_i:02}%2F{y_i}+-+{d_f:02}%2F{m_f:02}%2F{y_f}&doc_type=R"
            else:
                search_url = f"https://correspondencia.coordinador.cl/correspondencia/busqueda?query={kw}&period=&doc_type=R"

            self.driver.get(search_url)
            search_pages = self.get_last_page_number()

            for page in range(search_pages):
                page_ids, page_urls = self.get_ids_and_urls_from_kw()
                search_ids.extend(page_ids)
                search_urls.extend(page_urls)
                self.go_to_nextpage()

            self.loop_through_ids_urls(
                db_conn, logs, search_ids, search_urls, enable_AI
            )

    def loop_through_ids_urls(
        self,
        db_conn: DatabaseConnection,
        logs: LogStructures,
        ids: list[str],
        urls: list[str],
        enable_AI: bool = False,
    ) -> None:
        for id, url in zip(ids, urls):
            if id in self.black_list_received_msg:
                logging.info(
                    f"⚠️ Message {id} is in the received messages blacklist, skipping."
                )
                continue
            if db_conn.Msg_record_exists(input_str=id):
                logging.info(f"⚠️ Message {id} already exists in database, skipping.")
                continue
            else:
                logging.info(f"✅ Processing message {id}...")
                self.driver.get(url)
                self.transfer_cookies_to_session()

                msg_record, annex_records, replies_to_records = (
                    self.get_individual_data(id, url)
                )

                # Insert Msg record and save Msg's pdf file into Directories().Msg_folder_path
                msg_record.Msg["SenderID"] = db_conn.get_id_reuc_by_name(
                    msg_record.Msg["SenderName"]
                )
                msg_record.Msg["MsgID"] = db_conn.insert_Msg_record(msg_record)
                msg_record.Msg["RegisteredDate"] = datetime.now()
                # logs.add_msg_entry(msg_record) # lo muevo hacia abajo
                if msg_record.Msg["PdfUrl"]:
                    pdf_filepath = self.save_msg_pdf(msg_record, db_conn, enable_AI)
                    self.analyze_doc(pdf_filepath, db_conn, enable_AI, msg_record)

                logs.add_msg_entry(msg_record)

                # Insert each MsgAnnex record and save annex files into Directories().MsgAnnex_folder_path
                for annex_record in annex_records:
                    annex_record.MsgAnnex["MsgID"] = msg_record.Msg["MsgID"]
                    annex_record.MsgAnnex["MsgAnnexID"] = (
                        db_conn.insert_MsgAnnex_record(annex_record)
                    )

                    logs.add_msg_annex_entry(annex_record)
                    self.save_msg_annex(annex_record)

                # Insert each MsgRepliesTo record
                for replies_to_record in replies_to_records:
                    replies_to_record.MsgRepliesTo["MsgID"] = msg_record.Msg["MsgID"]
                    replies_to_record.MsgRepliesTo["RepliesToMsgID"] = (
                        db_conn.get_MsgID_by_correlative(
                            replies_to_record.MsgRepliesTo["RepliesToExternalMsgID"]
                        )
                    )
                    replies_to_record.MsgRepliesTo["MsgRepliesToID"] = (
                        db_conn.insert_MsgRepliesTo_record(replies_to_record)
                    )
                    logs.add_msg_replies_to_entry(replies_to_record)

    def analyze_doc(
        self,
        pdf_filepath,
        db_conn: DatabaseConnection,
        enable_AI,
        msg_record: RecordData,
    ) -> None:
        if msg_record.Msg["Confidential"] == False and enable_AI == True:
            ai_result = self.ai.ai_run_full_letter_classification(pdf_filepath)
            msg_record.Msg["AiExtensionRequest"] = ai_result["AiExtensionRequest"]
            msg_record.Msg["AiModelSubmission"] = ai_result["AiModelSubmission"]
            msg_record.Msg["AiDifferentTopic"] = ai_result["AiDifferentTopic"]
            db_conn.update_record_ai_analysis(
                msg_record.Msg["MsgID"], ai_result
            )  # update_record_ai_analysis

        pdfinnerlink = self.pdf.get_pdf_links(pdf_filepath)
        if pdfinnerlink:
            msg_record.Msg["PdfLink"] = pdfinnerlink[0]
            db_conn.update_record_PdfInnerLink(msg_record.Msg["MsgID"], pdfinnerlink[0])
            print(
                f"🌐 PdfLink is updated for msg_id {msg_record.Msg["MsgID"]}"
            )  # update_record_PdfInnerLink

    def get_individual_data(
        self, id: str, url: str
    ) -> tuple[RecordData, list[RecordData], list[RecordData]]:

        msg_record = RecordData()
        annex_records: list[RecordData] = []
        replies_to_records: list[RecordData] = []

        msg_record.Msg["ExternalMsgID"] = id
        msg_record.Msg["Url"] = url

        (
            msg_record.Msg["MsgDate"],
            msg_record.Msg["SenderName"],
            msg_record.Msg["PdfUrl"],
            msg_record.Msg["Confidential"],
            msg_record.Msg["ResponseRequired"],
            attach_fields,
            replies_to,
        ) = self.get_fields_from_individual_letter()

        for attach in attach_fields:
            attach_file_name = (
                attach.text.strip().replace("Descargar Anexo ", "").strip()
            )
            attach_file_url = attach.get_attribute("href")

            annex_record = RecordData()
            annex_record.MsgAnnex["FileName"] = attach_file_name
            annex_record.MsgAnnex["FileUrl"] = attach_file_url
            annex_record.MsgAnnex["ExternalMsgID"] = id
            annex_records.append(annex_record)

        for replied_id in replies_to:
            replies_to_record = RecordData()
            replies_to_record.MsgRepliesTo["ExternalMsgID"] = id
            replies_to_record.MsgRepliesTo["RepliesToExternalMsgID"] = replied_id
            replies_to_records.append(replies_to_record)

        return msg_record, annex_records, replies_to_records

    def get_fields_from_individual_letter(
        self,
    ) -> tuple[datetime, str, str, bool, bool, list[WebElement], list[str]]:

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

        confidential = self.is_confidential()

        if confidential:
            pdf_url = None
        else:
            pdf_document = self.driver.find_element(By.ID, "download_file")
            pdf_url = pdf_document.get_attribute("href")

        date = datetime.strptime(date_field.text.strip(), "%d/%m/%Y %H:%M:%S")
        company_name = company_field.text.strip()
        response_required = self.is_response_required(response_required)

        replies_to = self.get_replies_to()

        return (
            date,
            company_name,
            pdf_url,
            confidential,
            response_required,
            attach_fields,
            replies_to,
        )

    def get_ids_and_urls_from_letter(self) -> tuple[list[str], list[str]]:
        # obtiene id y url de una carta que tiene muchos links de respondido por
        answer_ids = []
        answer_urls = []

        url_web_element = self.driver.find_elements(
            By.XPATH, "//a[span[@class='fa fa-envelope-o']]"
        )
        for element in url_web_element:
            correlativo = element.text.strip()
            url = element.get_attribute("href")

            answer_ids.append(correlativo)
            answer_urls.append(url)

        return answer_ids, answer_urls

    def get_ids_and_urls_from_kw(self) -> tuple[list[str], list[str]]:
        # obtiene id y url de la pagina de busqueda
        page_ids = []
        page_urls = []

        result_rows = self.driver.find_elements(
            By.CSS_SELECTOR, "table.table-hover tbody tr"
        )
        if not result_rows:
            return page_ids, page_urls

        for row in result_rows:
            cells = row.find_elements(By.TAG_NAME, "td")
            correlativo_element = cells[0].find_element(By.TAG_NAME, "a")
            row_id = correlativo_element.text.strip()
            row_url = correlativo_element.get_attribute("href")

            page_ids.append(row_id)
            page_urls.append(row_url)

        return page_ids, page_urls

    def get_last_page_number(self):
        last_page_link = self.driver.find_element(
            By.XPATH,
            "//ul[@class='pagination']/li[position()=last()-1]/a[not(contains(text(), '&raquo;'))]",
        )
        last_page = last_page_link.text.strip()
        return int(last_page)

    def is_response_required(self, response_required: str) -> bool | None:
        if response_required == "No requiere respuesta":
            return False
        elif response_required == "Sí requiere respuesta":
            return True
        else:
            return None

    def get_replies_to(self) -> list[str] | None:
        try:
            elements = self.driver.find_elements(
                By.XPATH,
                "//dt[contains(text(), 'Responde a:')]/following-sibling::dd//a",
            )

            if not elements:
                return []  # no encontró nada

            replies = [el.text.strip() for el in elements if el.text.strip()]

            return replies if replies else []
        except Exception as e:
            print(f"Error en get_replies_to: {e}")
            return []

    def is_confidential(self) -> bool:
        try:
            alert = self.driver.find_element(By.CSS_SELECTOR, ".alert.alert-warning")
            if "confidencial" in alert.text.lower():
                return True
        except:
            return False

    def run(
        self,
        db_conn: DatabaseConnection,
        logs: LogStructures,
        inputs: InputData = InputData(),
    ) -> None:

        timestamp = datetime.now().strftime("%Y.%m.%d_%Hh%Mm%Ss")
        log_file_path = Directories().logs_files_path / f"{timestamp} Log.txt"
        FlushFileHandler.setup_logging(log_file_path)

        # 1) Build Chrome options
        weboptions = WebConfig()
        weboptions.set_options()

        # 2) Create the driver using YOUR custom options
        self.driver = webdriver.Chrome(options=weboptions.chrome_options)
        self.wait = WebDriverWait(self.driver, 10)

        # 3) Start the scraping process
        self.start_chrome()
        self.go_search_url()

        inputs.correlatives.extend(db_conn.get_sent_MsgIDs())
        inputs.remove_duplicates()

        self.get_data_by_answers_and_kw(db_conn, logs, inputs, True)


if __name__ == "__main__":
    scrapper = EmtpWebScrapper()
    db_conn = DatabaseConnection()

    scrapper.run(db_conn, logs=None)
