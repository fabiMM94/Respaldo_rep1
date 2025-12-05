from access2 import AccessHandler
from scrapper_emtp3 import *
from datetime import date
import sys
import logging

# --------------- ON / OFF
On_Scrapper = True
On_save_CSV = True
On_update_access = True
# -------------------------------Inputs--------------------------------
correlatives = []  # DE01370-23
key_words = ["EMTP"]  # ""EMTP""
black_list = ["DE07068-25", "DE07065-25"]
initial_date = date(2025, 5, 5)
final_date = date.today()

# ------------------------- Classes and Blacklist----------------------
dir = DirectoryHandler()
pdf = PdfHandler()
weboptions = WebConfig()
browser = WebBrowser()
# opt = OptionHandler()
csv = CsvHandler()
ia = IAHandler(api_key="AIzaSyAw7Fc1_6yi65sH4Ef8Niqc3SGSydND1vs")
browser.annex_black_list = black_list
access = AccessHandler()
# ------------------------------- Actions ------------------------------


# Open access database
#   - Load relevant tables into datraframes (Msg, MsgAnnex, MsgRepliesTo)
#   - Maintain acccess database opened so it's asked every time for an existing /non_existing record
# Run Scrapper
#   - Related IDs (correlativo whitelist). the scrapper searches for letters answearing the entered ID
#   - Searches for letters that contain any of the keywords
#   - Check if every and each letter is already registered in the access database
#       - If there's no record of it, enter it
#           - Save every attribute plus AI analysis and
#               - Save each letter as DE0XXXX-25.pdf in folder Msg
#               - Save each letter annex in folder MsgAnnex with a subfolder named the MsgAnnexID
#           - Every new record, and only new records, must be registered in an log output file (csv, excel, etc)
#       - If there ie, ignore it

root_folder = dir.select_folder(message_title="Select download folder")
database_folder = dir.select_folder(message_title="Select access database folder")
db_access_name = "2025.08.19 2222 Modelos EMTP - copia.accdb"
# db_access_name = "2025.09.03 1926 Modelos EMTP - copia.accdb"
# db_access_name = "2025.09.09 1657 Modelos EMTP - copia.accdb"

access.conect_access(db_file=database_folder / db_access_name)
if On_Scrapper:
    # old_letters = opt.select_input_file()
    FlushFileHandler.setup_logging(root_folder / "report.txt")
    weboptions.set_options()
    browser.start_chrome()
    browser.go_search_url()
    browser.set_Msg_table(access.get_Msg_table(table_name="Msg"))

    letters, attachments, replies_to, urls = browser.get_data_by_answers_and_kw(
        correlatives,
        key_words,
        initial_date,
        final_date,
        save_attachs=True,
        folder=root_folder,
    )

if On_update_access:
    access.set_inputs(
        df_replies_to=replies_to,
        download_folder=root_folder,
        attachment_folder="MsgAnnex",
        database_folder=database_folder,
    )

    access.insert_rows_in_Msg(table_name="Msg", df_letter=letters, Registerby=2)
    access.insert_rows_in_MsgAnnex(table_name="MsgAnnex", df_annex=attachments)

if On_save_CSV:
    csv.create_all_output_csv(root_folder, letters, attachments, replies_to, urls)
